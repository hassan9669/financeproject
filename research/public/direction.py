"""P4 of PREREG_public.md: does anything in clean, public data predict a stock's direction over the next month?

    python -m research.public.direction              # discovery only
    python -m research.public.direction --validate   # opened only if a model reaches t > 2 net on discovery
"""

from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import RidgeCV

from backend.public.income import near, pick
from research.common import T_CRIT, hac_tstat
from research.earnings import events as E
from research.earnings import features as F
from research.public import xbrl
from research.public.score import DISC, VAL, log_trial, validate_flag

HOLD, COST = 21, 0.0010
PANEL = xbrl.CACHE / "direction_panel.parquet"
# the sign each feature carries in the literature, for the composite nothing is fitted to
SIGNS = {"earn_yield": 1, "sales_price": 1, "book_price": 1, "gross_assets": 1, "asset_growth": -1, "accruals": -1,
         "issuance": -1, "rev_growth": 1, "rev_accel": 1, "surprise": 1, "insider": 1, "mom": 1, "rev1m": -1,
         "vol60": -1}  # fmt: skip


def prices(uni: pd.DataFrame) -> pd.DataFrame:
    """Month-end rows of the yearly top 500 with price features and the next 21 sessions' return."""
    px = pd.read_parquet("stock_daily.parquet", columns=["t", "c", "instrument", "dv252"],
                         filters=[("instrument", "in", list(uni["instrument"].unique()))])  # fmt: skip
    px["t"] = pd.to_datetime(px["t"]).dt.normalize()
    wide = np.log(px.drop_duplicates(["instrument", "t"]).pivot(index="t", columns="instrument", values="c"))
    dv = px.drop_duplicates(["instrument", "t"]).pivot(index="t", columns="instrument", values="dv252")
    last = wide.ffill()  # a stock that stops trading inside the month is held to its last close
    r = wide.diff()
    ends = wide.index.to_series().groupby(wide.index.to_period("M")).max()
    ends = ends[[wide.index.get_loc(d) + HOLD < len(wide) for d in ends]]
    parts = []
    for d in ends[ends >= "2016-12-01"]:
        i = wide.index.get_loc(d)
        names = uni.loc[uni["year"] == d.year, "instrument"]
        names = [n for n in names if n in wide.columns and np.isfinite(wide.at[d, n])]
        parts.append(pd.DataFrame({
            "date": d, "instrument": names, "close": np.exp(wide.loc[d, names].to_numpy()), "dv252": dv.loc[d, names].to_numpy(),
            "fwd": (last.iloc[i + HOLD] - last.iloc[i])[names].to_numpy(),
            "mom": (last.iloc[i - 21] - last.iloc[i - 252])[names].to_numpy() if i >= 252 else np.nan,
            "rev1m": (last.iloc[i] - last.iloc[i - 21])[names].to_numpy() if i >= 21 else np.nan,
            "vol60": r.iloc[max(i - 59, 0) : i + 1][names].std().to_numpy(),
        }))  # fmt: skip
    return pd.concat(parts, ignore_index=True)


def yoy_steps(q: pd.DataFrame) -> list[tuple]:
    """(filed, log change on the year-ago quarter) for one company's quarters."""
    ends, val, filed, out = q["end"].to_numpy(), q["val"].to_numpy(), q["filed"].to_numpy(), []
    for i, e in enumerate(ends):
        j = near(ends, e, 350, 380)
        if j >= 0 and val[i] > 0 and val[j] > 0:
            out.append((max(filed[i], filed[j]), np.log(val[i] / val[j])))
    return out


def raw_prices(syms: pd.Series) -> pd.Series:
    """As-traded month-end closes, needed beside as-filed share counts: stock_daily is split-adjusted."""
    from research.public import ftd

    f = pd.read_parquet(ftd.OUT, columns=["date", "symbol", "price"], filters=[("symbol", "in", list(syms.unique()))])
    return f.drop_duplicates(["symbol", "date"]).sort_values("date")


DAY = np.timedelta64(1, "D")


def arrays(d: pd.DataFrame, *cols: str) -> list[np.ndarray]:
    return [d[c].to_numpy() for c in cols]


def one_company(args: tuple) -> dict[str, np.ndarray]:
    """The filing-based features of one company on each of its month-ends, from numpy arrays."""
    g, c, tr = args
    cols = [k for k in SIGNS if k not in ("mom", "rev1m", "vol60")]
    out = {k: np.full(len(g), np.nan) for k in cols}
    out["insider"][:] = 0.0
    if c is not None:
        flows = {k: arrays(pick(c, k), "filed", "end", "val") for k in ("revenue", "net_income", "gross")}
        yearly = {k: arrays(c[c["item"] == k].sort_values("end").drop_duplicates("end"), "filed", "end", "val")
                  for k in ("cfo", "ni_year")}  # fmt: skip
        points = {k: arrays(c[c["item"] == k].sort_values("filed"), "filed", "end", "val") for k in ("assets", "equity", "shares")}
        steps = yoy_steps(pick(c, "revenue"))
    if tr is not None:
        tf, ts = arrays(tr, "filed", "signed")

    def ttm(k, t):
        filed, end, val = flows[k]
        i = np.flatnonzero(filed <= t)[-4:]
        if len(i) < 4 or not 250 <= (end[i[-1]] - end[i[0]]) / DAY <= 300 or (t - end[i[-1]]) / DAY >= 200:
            return np.nan
        return val[i].sum()

    def point(k, t):
        filed, end, val = points[k]
        i = np.flatnonzero(filed <= t)
        return val[i[np.argmax(end[i])]] if len(i) else np.nan

    for n, (d, raw, dv) in enumerate(zip(g["date"].to_numpy(), g["raw"].to_numpy(), g["dv252"].to_numpy(), strict=True)):
        if tr is not None:
            out["insider"][n] = ts[(tf <= d) & (tf > d - 180 * DAY)].sum() / dv if dv > 0 else np.nan
        if c is None:
            continue
        ago = d - 365 * DAY
        sh, sh0, a, a0 = point("shares", d), point("shares", ago), point("assets", d), point("assets", ago)
        cap = sh * raw if sh > 0 and raw > 0 else np.nan
        out["earn_yield"][n], out["sales_price"][n] = ttm("net_income", d) / cap, ttm("revenue", d) / cap
        out["book_price"][n] = point("equity", d) / cap
        out["gross_assets"][n] = ttm("gross", d) / a if a > 0 else np.nan
        out["asset_growth"][n] = np.log(a / a0) if a > 0 and a0 > 0 else np.nan
        grow = np.log(sh / sh0) if sh > 0 and sh0 > 0 else np.nan
        out["issuance"][n] = grow if abs(grow) < 0.35 else np.nan  # bigger is a split or a merger
        known = [v for f, v in steps if f <= d]
        if known:
            out["rev_growth"][n] = known[-1]
        if len(known) > 1:
            out["rev_accel"][n] = known[-1] - known[-2]
        filed, end, val = flows["net_income"]
        i = np.flatnonzero(filed <= d)
        if len(i) >= 9:
            v, e = val[i], end[i]
            diffs = [v[k] - v[j] for k in range(max(len(v) - 10, 0), len(v)) if (j := near(e, e[k], 350, 380)) >= 0]
            if len(diffs) >= 5 and np.std(diffs[-9:-1]) > 0:
                out["surprise"][n] = diffs[-1] / np.std(diffs[-9:-1])
        cf, ny = (np.flatnonzero(yearly[k][0] <= d) for k in ("cfo", "ni_year"))
        if len(cf) and len(ny) and yearly["cfo"][1][cf[-1]] == yearly["ni_year"][1][ny[-1]] and a > 0:
            out["accruals"][n] = (yearly["ni_year"][2][ny[-1]] - yearly["cfo"][2][cf[-1]]) / a
    return out


def fundamentals(df: pd.DataFrame) -> pd.DataFrame:
    x = pd.read_parquet(xbrl.OUT)
    ins = F.form345(set(df["cik"].astype(int)))
    ins["signed"] = ins["value"] * np.where(ins["code"] == "P", 1, -1)
    by_x, by_i = dict(tuple(x.groupby("cik"))), dict(tuple(ins.groupby("cik")))
    groups = [(g.index, (g, by_x.get(cik), by_i.get(cik))) for cik, g in df.groupby("cik")]
    out = {k: np.full(len(df), np.nan) for k in SIGNS if k not in ("mom", "rev1m", "vol60")}
    with ProcessPoolExecutor(4) as pool:
        for (idx, _), part in zip(groups, pool.map(one_company, (a for _, a in groups), chunksize=8), strict=True):
            for k, v in part.items():
                out[k][idx] = v
    return df.assign(**out)


def panel() -> pd.DataFrame:
    if PANEL.exists():
        return pd.read_parquet(PANEL)
    uni = E.universe()
    df = prices(uni)
    ev = pd.read_parquet(E.events_path(), columns=["instrument", "symbol", "cik"]).drop_duplicates("instrument")
    df = df.merge(ev, on="instrument").sort_values("date").reset_index(drop=True)  # companies that file with the SEC
    key = df["symbol"].str.replace(r"[.\-]", "", regex=True)
    raw = raw_prices(key)
    df = pd.merge_asof(df.assign(key=key), raw.rename(columns={"date": "seen", "price": "raw"}), left_on="date",
                       right_on="seen", left_by="key", right_by="symbol", tolerance=pd.Timedelta(days=20),
                       suffixes=("", "_f"))  # fmt: skip
    df = fundamentals(df)
    df.to_parquet(PANEL, index=False)
    return df


def spread(pred: pd.Series, fwd: pd.Series, date: pd.Series, name: pd.Series) -> pd.Series:
    """Top minus bottom fifth each month, net of 10 bps a side on the share of names that change."""
    out, held = {}, (set(), set())
    for d, idx in pred.groupby(date).groups.items():
        order = pred.loc[idx].sort_values(kind="stable").index
        k = len(order) // 5
        if k < 10:
            continue
        legs = tuple(set(name.loc[ids]) for ids in (order[:k], order[-k:]))
        traded = sum(1 - len(new & old) / k for new, old in zip(legs, held, strict=True))
        out[d] = fwd.loc[order[-k:]].mean() - fwd.loc[order[:k]].mean() - 2 * COST * traded
        held = legs
    return pd.Series(out)


def matched(pred: pd.Series, fwd: pd.Series, vol: pd.Series, date: pd.Series) -> pd.Series:
    """The same spread built inside volatility terciles, so it cannot be a bet on calm or wild stocks."""
    out = {}
    for d, idx in pred.groupby(date).groups.items():
        t = pd.qcut(vol.loc[idx].rank(method="first"), 3, labels=False)
        s = []
        for q in range(3):
            order = pred.loc[idx][t == q].sort_values(kind="stable").index
            k = len(order) // 5
            if k >= 5:
                s.append(fwd.loc[order[-k:]].mean() - fwd.loc[order[:k]].mean())
        if len(s) == 3:
            out[d] = np.mean(s)
    return pd.Series(out)


def main():
    show_val = validate_flag()
    df = panel()
    feats = list(SIGNS)
    ranks = df.groupby("date")[feats].rank(pct=True) - 0.5
    x = ranks.fillna(0.0)
    y = df["fwd"] - df.groupby("date")["fwd"].transform("mean")
    yr = y.groupby(df["date"]).rank(pct=True) - 0.5
    print(f"{len(df):,} stock-months, {df['instrument'].nunique()} stocks, {df['date'].nunique()} months; share with a value: "
          + ", ".join(f"{c} {df[c].notna().mean():.0%}" for c in feats))
    preds = {"composite": (x * pd.Series(SIGNS)).sum(axis=1)}
    for kind in ("ridge", "boosting"):
        p = pd.Series(np.nan, index=df.index)
        for year in range(2018, 2027 if show_val else 2022):
            start = pd.Timestamp(year, 1, 1)
            tr = df["date"] < start - pd.Timedelta(days=35)  # the 21-session outcome has to be known
            te = df["date"].dt.year == year
            m = (RidgeCV(np.logspace(1, 5, 9)) if kind == "ridge" else
                 HistGradientBoostingRegressor(max_iter=150, learning_rate=0.03, max_leaf_nodes=8, min_samples_leaf=300,
                                               l2_regularization=10.0, random_state=0))  # fmt: skip
            p[te] = m.fit(x[tr], yr[tr]).predict(x[te])
        preds[kind] = p

    def score(name: str, lo, hi, period: str) -> tuple[float, float]:
        k = df["date"].between(lo, hi) & preds[name].notna()
        p, f, d = preds[name][k], y[k], df["date"][k]
        ic = pd.Series({t: p.loc[i].corr(f.loc[i], method="spearman") for t, i in p.groupby(d).groups.items()})
        s, v = spread(p, f, d, df["instrument"]), matched(p, f, df["vol60"][k], d)
        t_ic, t_s, t_v = (hac_tstat(z.to_numpy(), 3) for z in (ic, s, v))
        print(f"  {period:10s} {name:10s} {len(s)} months  IC {ic.mean():+.4f} (t {t_ic:+.2f})  net spread "
              f"{s.mean() * 1e4:+.0f} bps a month (t {t_s:+.2f})  inside volatility groups {v.mean() * 1e4:+.0f} bps (t {t_v:+.2f})")
        log_trial("P4 direction", name, period, {"n": int(k.sum()), "periods": len(s), "gain": float(s.mean()), "t": t_s})
        return t_s, t_v

    d = {k: score(k, *DISC, "discovery")[0] for k in preds}
    best = max(d, key=d.get)
    if d[best] <= 2:
        print(f"  no model reaches t > 2 net on discovery (best: {best}, {d[best]:+.2f}). Closed; validation stays shut.")
        return
    print(f"  frozen: {best}")
    if show_val:
        t_s, t_v = score(best, *VAL, "validation")
        print(f"  verdict: {'PASS' if t_s > T_CRIT and t_v > T_CRIT else 'FAIL'}")
        score(best, VAL[1] + pd.Timedelta(days=1), pd.Timestamp("2026-12-31"), "described")


if __name__ == "__main__":
    main()
