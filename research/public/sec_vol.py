"""P1 of PREREG_public.md: the size of the next 1, 5 and 21 sessions' move, from SEC closes that are weeks old.

    python -m research.public.sec_vol --grids                   # build the price grids once (cached)
    python -m research.public.sec_vol --horizon 1               # discovery (2018-2021 tested, 2017 is the first fit)
    python -m research.public.sec_vol --horizon 1 --validate    # plus the frozen choice on validation, once
    python -m research.public.sec_vol --horizon 1 --top500      # the same on the top 500 by dollar volume
"""

import argparse

import numpy as np
import pandas as pd
from sklearn.linear_model import GammaRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from backend import db
from backend.data_sources.sec_prices import adjust_splits
from backend.providers.calendar import sessions
from research.public import ftd, xbrl
from research.public.score import DISC, VAL, log_trial, paired
from research.public.treasury import ten_year

FLOOR, CAP = 1e-7, 0.25  # daily squared return: 0.03% to 50%
MAX_GAP = 10  # a return across more sessions than this is not used
FIT_ROWS = 300_000
LEVEL_N, LEVEL_PRIOR = 250, 100
VARIANTS = {"a: past moves": "past", "b: a + Treasury yields": "macro", "c: b + own level": "level"}


def universe(top500: bool) -> list[str]:
    with db.connect() as conn:
        have = [r[0] for r in conn.execute("SELECT symbol FROM expected_moves ORDER BY symbol").fetchall()]
    if top500:
        big = set(pd.read_csv("research/.cache/universe_top500.csv")["symbol"].str.replace(".", "-"))
        return [s for s in have if s.replace(".", "-") in big]
    return sorted(np.random.default_rng(1).choice(have, 1500, replace=False).tolist())


def grid_path(top500: bool):
    return xbrl.CACHE / f"vol_grids_{'top500' if top500 else 'random1500'}.npz"


def build_grids(top500: bool) -> None:
    """Stock x session arrays: SEC squared return per session, SEC log close, Alpaca log close."""
    syms = universe(top500)
    days = sessions(pd.Timestamp("2016-05-31"), pd.Timestamp("2026-11-27"))
    pos = pd.Series(np.arange(len(days)), index=days)
    key = {s.replace("-", "").replace(".", ""): i for i, s in enumerate(syms)}
    f = pd.read_parquet(ftd.OUT, columns=["date", "symbol", "cusip", "price"], filters=[("symbol", "in", list(key))])
    f = f.drop_duplicates(["symbol", "date"]).sort_values(["symbol", "date"])
    sec_r2, sec_lc, alp = (np.full((len(syms), len(days)), np.nan, np.float32) for _ in range(3))
    for sym, g in f.groupby("symbol", observed=True):
        i, p = key[sym], pos.reindex(g["date"]).to_numpy()
        ok = np.isfinite(p)
        g, p = g[ok], p[ok].astype(int)
        lc = np.log(adjust_splits(g["price"].astype(float), g["cusip"]).to_numpy())
        sec_lc[i, p] = lc
        for a, b, r in zip(p[:-1], p[1:], np.diff(lc), strict=True):
            if b - a <= MAX_GAP:  # a move across several sessions is spread evenly over them
                sec_r2[i, a + 1 : b + 1] = np.clip(r * r / (b - a), FLOOR, CAP)
    with db.connect() as conn:
        for k in range(0, len(syms), 300):
            part = {s: k + j for j, s in enumerate(syms[k : k + 300])}
            rows = conn.execute("SELECT symbol, date, close FROM daily_prices WHERE symbol = ANY(%s) AND date >= %s "
                                "AND date <= %s AND close > 0", (list(part), days[0], days[-1])).fetchall()  # fmt: skip
            a = pd.DataFrame(rows, columns=["s", "d", "c"])
            q = pos.reindex(pd.to_datetime(a["d"])).to_numpy()
            ok = np.isfinite(q)
            alp[a["s"].map(part).to_numpy()[ok], q[ok].astype(int)] = np.log(a["c"].to_numpy()[ok])
    db.close_pool()
    np.savez(grid_path(top500), days=days.to_numpy().astype("datetime64[ns]"), r2=sec_r2, lc=sec_lc, alp=alp)
    print(f"{len(syms)} stocks, SEC closes on {np.isfinite(sec_lc).mean():.0%} of stock-days, "
          f"stored closes on {np.isfinite(alp).mean():.0%}")


def public_through(days: pd.DatetimeIndex) -> np.ndarray:
    """For each session, the index of the newest session whose close was already public (-1 if none)."""
    settle = pd.DatetimeIndex(np.r_[days[1:].to_numpy(), [(days[-1] + pd.Timedelta(days=3)).to_datetime64()]])
    month = settle.to_period("M").to_timestamp()
    following = month + pd.DateOffset(months=1)
    posted = following + pd.to_timedelta(np.where(settle.day <= 15, 1, 16), unit="D")
    return np.searchsorted(posted.to_numpy(), days.to_numpy(), side="right") - 1


def trailing(x: np.ndarray, n: int, need: float = 0.4) -> np.ndarray:
    """Mean of the last n columns, ignoring gaps, where at least `need` of them exist."""
    ok = np.isfinite(x)
    cs = np.cumsum(np.where(ok, x, 0.0), axis=1, dtype=np.float64)
    cn = np.cumsum(ok, axis=1)
    lag = lambda c: np.c_[np.zeros((len(c), n), c.dtype), c[:, :-n]]  # noqa: E731
    s, k = cs - lag(cs), cn - lag(cn)
    return np.where(k >= need * n, s / np.maximum(k, 1), np.nan).astype(np.float32)


def forward(lc: np.ndarray, h: int) -> np.ndarray:
    """Return over the next h sessions."""
    out = np.full(lc.shape, np.nan, np.float32)
    out[:, :-h] = lc[:, h:] - lc[:, :-h]
    return out


def feature_set(r2: np.ndarray, through: np.ndarray, days: pd.DatetimeIndex) -> dict[str, list[np.ndarray]]:
    """Log features on the forecast day's grid, only from columns public by then."""
    idx, own = np.maximum(through, 0), []
    for n in (22, 66, 250):
        v = np.log(trailing(r2, n, 0.4 if n < 250 else 0.24)[:, idx])
        v[:, through < 0] = np.nan
        own.append(v)
    market = [np.broadcast_to(np.nanmean(v, axis=0), v.shape) for v in own]
    y = ten_year()
    y = y.reindex(days.union(y.index)).ffill()
    d2 = y.diff().pow(2).clip(lower=1e-6)
    macro = []
    for n in (5, 22, 66):
        s = np.log(d2.rolling(n).mean()).shift(1).reindex(days).to_numpy(np.float32)  # yesterday's yield at the latest
        macro.append(np.broadcast_to(s, r2.shape))
    return {"past": own + market, "macro": own + market + macro}


def walk(kind: str, feats: dict, target: np.ndarray, r2: np.ndarray, through: np.ndarray, years: np.ndarray,
         tests: list[int], h: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:  # fmt: skip
    """Out-of-sample variance and 68/95 half-widths, refit before each test year."""
    var, w68, w95 = (np.full(target.shape, np.nan, np.float32) for _ in range(3))
    cols = feats["past" if kind in ("past", "base") else "macro"]
    ok = np.logical_and.reduce([np.isfinite(c) for c in cols])
    idx, rng = np.maximum(through, 0), np.random.default_rng(0)
    for y in tests:
        first = int(np.searchsorted(years, y))
        rows = ok & np.isfinite(target)
        # an outcome counts only once its closes were public: `through` on the first forecast day, less the horizon
        rows[:, max(int(through[first]) - h + 1, 0) :] = False
        ii = np.flatnonzero(rows)
        if len(ii) > FIT_ROWS:
            ii = np.sort(rng.choice(ii, FIT_ROWS, replace=False))
        if kind == "base":
            p = np.where(ok, np.exp(cols[2]) * h, np.nan)
        else:
            m = make_pipeline(StandardScaler(), GammaRegressor(alpha=1e-4, max_iter=300))
            m.fit(np.column_stack([c.ravel()[ii] for c in cols]), np.maximum(target.ravel()[ii] ** 2, FLOOR))
            p = np.full(target.shape, np.nan, np.float32)
            need = ok & ((years <= y) if kind == "level" else (years == y) | rows)
            p[need] = m.predict(np.column_stack([c[need] for c in cols]))
        if kind == "level":  # how far off this stock's public outcomes have been, pulled towards 1
            ratio = np.full(r2.shape, np.nan, np.float32)
            ratio[:, 1:] = np.minimum(r2[:, 1:] / (p[:, :-1] / h), 50)
            level = trailing(ratio, LEVEL_N, 0.24)[:, idx]
            p = p * np.where(np.isfinite(level), (level * LEVEL_N + LEVEL_PRIOR) / (LEVEL_N + LEVEL_PRIOR), 1.0)
        z = np.abs(target.ravel()[ii]) / np.sqrt(p.ravel()[ii])
        q68, q95 = np.nanquantile(z, [0.68, 0.95])
        te = years == y
        var[:, te], w68[:, te], w95[:, te] = p[:, te], q68 * np.sqrt(p[:, te]), q95 * np.sqrt(p[:, te])
    return var, w68, w95


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--horizon", type=int, default=1, choices=[1, 5, 21])
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--top500", action="store_true")
    ap.add_argument("--grids", action="store_true")
    a = ap.parse_args()
    if a.grids:
        return build_grids(a.top500)
    h, tag = a.horizon, f"P1 h={a.horizon}" + (" top500" if a.top500 else "")
    z = np.load(grid_path(a.top500))
    days, r2, sec_lc, alp = pd.DatetimeIndex(z["days"]), z["r2"], z["lc"], z["alp"]
    years, tests = days.year.to_numpy(), list(range(2018, 2027 if a.validate else 2022))
    through = public_through(days)
    age = (np.arange(len(days)) - through)[through >= 0]
    print(f"{tag}: {len(r2)} stocks, newest public close {np.median(age):.0f} sessions old (at most {age.max()})", flush=True)
    truth, clean = forward(alp, h), forward(sec_lc, h)
    feats = feature_set(r2, through, days)
    runs = {k: walk(v, feats, clean, r2, through, years, tests, h) for k, v in {"base": "base", **VARIANTS}.items()}
    # what staleness costs: the same model on stored closes through the forecast day itself
    a2 = np.full(alp.shape, np.nan, np.float32)
    a2[:, 1:] = np.clip(np.diff(alp, axis=1) ** 2, FLOOR, CAP)
    now = np.arange(len(days))
    runs["fresh prices"] = walk("macro", feature_set(a2, now, days), truth, a2, now, years, tests, h)

    good = np.isfinite(truth) & np.logical_and.reduce([np.isfinite(r[0]) for r in runs.values()])
    y = np.maximum(truth**2, 1e-6)
    when = np.broadcast_to(days.to_numpy(), truth.shape)

    def report(lo, hi, names, period) -> dict:
        m, out = good & ((days >= lo) & (days <= hi))[None, :], {}
        loss = {k: y[m] / runs[k][0][m] + np.log(runs[k][0][m]) - np.log(y[m]) - 1 for k in names}
        for k in names:
            s = paired(loss["base"], loss[k], when[m], "D", h + 4)
            c68, c95 = ((np.abs(truth[m]) <= runs[k][i][m]).mean() for i in (1, 2))
            print(f"  {period:10s} {k:24s} QLIKE {s['model']:.4f}  gain {s['gain']:+.4f}  t {s['t']:+.2f}  covers "
                  f"{c68:.1%} / {c95:.1%}  median 68% half-width {np.median(runs[k][1][m]):.2%}", flush=True)
            log_trial(tag, k, period, s)
            out[k] = (s, c68, c95)
        return out

    d = report(*DISC, ["base", *VARIANTS, "fresh prices"], "discovery")
    best = min(VARIANTS, key=lambda k: d[k][0]["model"])
    print(f"  frozen: {best}")
    if a.validate:
        s, c68, c95 = report(*VAL, ["base", best, "fresh prices"], "validation")[best]
        ok = s["t"] > 3 and 0.66 <= c68 <= 0.70 and 0.94 <= c95 <= 0.96
        print(f"  verdict: {'PASS' if ok else 'FAIL'}")
        report(VAL[1] + pd.Timedelta(days=1), days[-1], ["base", best, "fresh prices"], "described")


if __name__ == "__main__":
    main()
