"""Can the site's volatility forecast be improved? TV1 VIX, TV2 the whole market's volatility, TV3 cleaning earnings days
out of the inputs, TV4 the calendar.

Base: the site's per-stock HAR, refitted each January on earlier data, then a pooled recalibration on its own inputs.
Each test adds a few inputs to that recalibration, fitted only on earlier years' out-of-sample forecasts. Both then get the
site's level correction. Score: QLIKE against next-day Garman-Klass variance, averaged across stocks, one number a day.

python -m research.program.vol_forecast
"""

import numpy as np
import pandas as pd
from scipy import stats

from research.common import GK_K, NYSE, hac_tstat
from research.program import data, ledger
from research.program.stocks import EVENTS
from research.program.t4_macro_days import CPI, FOMC, PAYROLLS

IDS = ["TV1", "TV2", "TV3", "TV4"]
FLOOR, ALPHA, CAP, NEED, TOP = 1e-7, 0.01, 50.0, 200, 1500


def load():
    px = data.read_parquet(["stock_daily.parquet"], "t", columns=["t", "o", "h", "l", "c", "dv252", "instrument"],
                           start="2016-01-01")  # fmt: skip
    data.assert_clean(px["t"])
    px["t"] = px["t"].dt.normalize()
    best = (
        px.groupby("instrument")["dv252"].max().nlargest(3 * TOP).index
    )  # enough columns to hold every year's top 1500
    px = px[px["instrument"].isin(best)]
    W = {k: px.pivot(index="t", columns="instrument", values=k) for k in ("o", "h", "l", "c", "dv252")}
    ron, hl, co = np.log(W["o"] / W["c"].shift(1)), np.log(W["h"] / W["l"]), np.log(W["c"] / W["o"])
    gk = (ron**2 + 0.5 * hl**2 - GK_K * co**2).clip(lower=FLOOR)
    top = W["dv252"].where(W["c"] >= 5).rank(axis=1, ascending=False) <= TOP
    return gk.index.as_unit("ns"), gk.columns.to_numpy(), np.log(gk.to_numpy()), top.to_numpy()


def har_inputs(lg):
    f = pd.DataFrame(lg)
    return np.stack([lg, f.rolling(5).mean().to_numpy(), f.rolling(22).mean().to_numpy()], axis=-1)


def har(days, lg, X):
    """Log forecast for t+1 made at the close of t, per stock, refitted each January on earlier rows only."""
    y, out = np.vstack([lg[1:], np.full((1, lg.shape[1]), np.nan)]), np.full(lg.shape, np.nan)
    ok = np.isfinite(y) & np.isfinite(X).all(-1)
    for year in range(2017, days[-1].year + 1):
        rows, past = np.where(days.year == year)[0], np.arange(len(days)) < np.searchsorted(days.year, year) - 1
        for k in np.where((ok & past[:, None]).sum(0) >= NEED)[0]:
            i = ok[:, k] & past
            A = np.c_[np.ones(i.sum()), X[i, k]]
            b, *_ = np.linalg.lstsq(A, y[i, k], rcond=None)
            s2 = ((y[i, k] - A @ b) ** 2).sum() / (len(A) - 4)
            out[rows, k] = np.c_[np.ones(len(rows)), X[rows, k]] @ b + 0.5 * s2
    return out


def recalibrate(days, F, lg, Z, use):
    """Pooled OLS of (log outcome - log forecast) on Z, fitted on earlier years and applied to each year from 2018."""
    y, out = np.vstack([lg[1:], np.full((1, lg.shape[1]), np.nan)]), np.full(F.shape, np.nan)
    good = use & np.isfinite(F) & np.isfinite(Z).all(-1)
    for year in range(2018, days[-1].year + 1):
        fit = good & np.isfinite(y) & (np.arange(len(days)) < np.searchsorted(days.year, year) - 1)[:, None]
        now = good & (days.year == year)[:, None]
        if fit.sum() < 1000:
            continue
        A = np.c_[np.ones(fit.sum()), Z[fit]]
        b = np.linalg.solve(A.T @ A, A.T @ (y - F)[fit])
        new = F[fit] + A @ b
        shift = np.log(np.minimum(np.exp(y[fit] - new), CAP).mean())
        out[now] = F[now] + np.c_[np.ones(now.sum()), Z[now]] @ b + shift
    return out


def level(G, lg):
    """The site's level correction: a slow average of outcome over forecast, per stock."""
    y, k, out = np.vstack([lg[1:], np.full((1, lg.shape[1]), np.nan)]), np.ones(G.shape[1]), np.full(G.shape, np.nan)
    for d in range(len(G)):
        out[d] = G[d] + np.log(k)
        r = np.minimum(np.exp(y[d] - G[d]), CAP)
        k = np.where(np.isfinite(r), (1 - ALPHA) * k + ALPHA * r, k)
    return out


def loss(G, lg):
    d = np.vstack([lg[1:], np.full((1, lg.shape[1]), np.nan)]) - G
    return np.exp(d) - d - 1


def gain(days, F, lg, own, extra, use):
    """Daily mean loss of the base minus the extended model (positive: the extra inputs help), and the base's loss."""
    # both use exactly the same stock-days
    use = use & np.isfinite(extra).all(-1)
    a = loss(level(recalibrate(days, F, lg, own, use), lg), lg)
    b = loss(level(recalibrate(days, F, lg, np.concatenate([own, extra], -1), use), lg), lg)
    both = np.isfinite(a) & np.isfinite(b)
    n = both.sum(1)
    m = lambda x: np.where(both, x, 0).sum(1) / np.where(n >= 20, n, np.nan)  # noqa: E731
    dated = days[1:].append(days[-1:] + pd.Timedelta(days=1))
    return pd.Series(m(a) - m(b), dated).iloc[:-1].dropna(), pd.Series(m(a), dated).iloc[:-1].dropna()


def vix_inputs(days, k):
    v = 2 * np.log(data.load_vix(start="2015-06-01") / 100 / np.sqrt(252))
    z = pd.DataFrame({"now": v, "month": v.rolling(22).mean()}).reindex(days).to_numpy()
    return np.repeat(z[:, None], k, axis=1)


def market_inputs(lg, use):
    med = np.nanmedian(np.where(use, lg, np.nan), axis=1)[:, None]
    return np.repeat(har_inputs(med), lg.shape[1], axis=1)


def earnings_inputs(days, names, lg, X):
    """How much an earnings day in the last 22 sessions lifts each input, and which stock-days have one."""
    ev = data.read_parquet([EVENTS], "react_date", columns=["instrument", "react_date"])
    d = days.get_indexer(pd.DatetimeIndex(ev["react_date"]).as_unit("ns"))
    k = pd.Index(names).get_indexer(ev["instrument"])
    d, k = d[(d >= 0) & (k >= 0)], k[(d >= 0) & (k >= 0)]
    hit = np.zeros(lg.shape, bool)
    hit[d, k] = True
    before = np.vstack([np.full((1, lg.shape[1]), np.nan), X[:-1, :, 2]])
    clean = np.where(hit, before, lg)
    recent = pd.DataFrame(hit.astype(float)).rolling(22, min_periods=1).max().to_numpy() > 0
    return X - har_inputs(clean), recent


def calendar_inputs(days, k):
    """What is known in advance about the next session."""
    nxt = NYSE.valid_days(days[0], days[-1] + pd.Timedelta(days=10)).tz_localize(None).as_unit("ns")
    nxt = nxt[nxt.searchsorted(days, side="right")]
    gap = (nxt - days).days
    early = NYSE.early_closes(NYSE.schedule(days[0], nxt[-1])).index.as_unit("ns")
    third = (nxt.day_of_week == 4) & (nxt.day >= 15) & (nxt.day <= 21)
    z = np.stack([gap == 3, gap > 3, gap == 2, nxt.day_of_week == 1, nxt.day_of_week == 2, nxt.day_of_week == 3,
                  nxt.isin(FOMC), nxt.isin(CPI), nxt.isin(PAYROLLS), third, nxt.isin(early),
                  (nxt.month == 12) & (nxt.day >= 24)], axis=-1).astype(float)  # fmt: skip
    return np.repeat(z[:, None], k, axis=1)


def evaluate(g, base):
    ts, ps, text = [], [], []
    for name, (a, b) in data.PERIODS.items():
        x = g[(g.index >= a) & (g.index <= b)]
        ts.append(hac_tstat(x))
        ps.append(float(stats.t.sf(ts[-1], len(x) - 1)))
        text.append(
            f"{name} n={len(x)} days, loss {base.reindex(x.index).mean():.4f} cut by {x.mean():.4f} t={ts[-1]:.2f}"
        )
    t = hac_tstat(g)
    text.append(f"pooled {g.mean() / base.mean():.1%} lower loss, t={t:.2f}")
    return max(ps), min(ts) > 2 and t > 3, "; ".join(text)


def main():
    ledger.require(IDS)
    days, names, lg, use = load()
    own = har_inputs(lg)
    F, k = har(days, lg, own), lg.shape[1]
    earn, recent = earnings_inputs(days, names, lg, own)
    runs = {"TV1": (vix_inputs(days, k), use), "TV2": (market_inputs(lg, use), use), "TV3": (earn, use & recent),
            "TV4": (calendar_inputs(days, k), use)}  # fmt: skip
    res = {}
    for t, (extra, rows) in runs.items():
        g, base = gain(days, F, lg, own, extra, rows)
        data.assert_clean(g.index)
        res[t] = evaluate(g, base)
        print(f"{t}: {res[t][2]}")
    ledger.record(res)


if __name__ == "__main__":
    main()
