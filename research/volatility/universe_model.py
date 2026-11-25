"""Can a stronger expected-move model beat the website's per-stock HAR across the whole market?

Universe: every NYSE/Nasdaq stock in daily_prices (~7,100 symbols, split- and dividend-adjusted SIP bars from 2016).
Only currently listed names, so there is survivorship bias; it affects all models alike.

Each row is a stock-day t; the forecast is for day t+1 and uses data through the close of t only.
Models, all refit once a year on data before that year (walk-forward):
  site     the website's model: per-stock OLS of log Garman-Klass variance on its daily/weekly/monthly averages,
           needs 300 days of history, bands 0.90 / 2.01 sd as served (and a recalibrated variant)
  pooled   one HAR fitted across all stocks, plus the market's (cross-sectional median) daily/weekly/monthly
           variance; needs only 22 days of history
  xgb      gradient-boosted trees on richer features (quarterly variance, jumps, overnight gaps, downside
           variance, liquidity, price level, listing age, market variance, weekday)
  +aci     any model with self-correcting bands: each stock's band multiplier moves up after a miss and down after a
           hit (adaptive conformal inference), so a stock whose moves outgrow its forecast gets wider bands within days

Served configs: what the website actually runs (backend/vol/precompute.py), scored as is. Under 300 prices the base is
the 22-day average; from 300 it is the HAR as served. Both get level weight 0.01 and band step 0.02 starting at
0.90 / 2.01. The 5-day bands are 5-day HAR (or 5 x the 22-day average) times the 1-day level correction, with fixed
0.87 / 1.91 multipliers, scored against the next 5 sessions.

Scoring: QLIKE loss against next-day Garman-Klass variance (robust to the noise in that proxy), close-to-close
coverage of the 68% / 95% bands, band width, and per-stock calibration (share of stock-years whose 68% coverage
is within 5 points of 68%). Paired comparisons use the daily cross-sectional mean loss difference with Newey-West
t-statistics. Constants (log-bias, band multipliers, ACI step) are set on discovery 2018-2021 forecasts only; the
verdict comes from validation 2022-2026 at |t| > 3.

    python -m research.volatility.universe_model
"""

import gc
import io
import sys
import time

import numpy as np
import pandas as pd
import pyarrow.csv as pacsv
import xgboost as xgb

from backend import db
from research.common import GK_K, T_CRIT, hac_tstat

YEARS = range(2018, 2027)
DISC = range(2018, 2022)  # discovery forecasts (2017 is training warm-up)
VALID = range(2022, 2027)
FLOOR = 1e-7  # daily variance floor (0.03% sd): flat, halted days
SITE_MIN = 300  # the website's minimum price history
SITE_MULT = (0.90, 2.01)
SITE_MULT5 = (0.87, 1.91)
SERVED_ALPHA, SERVED_STEP = 0.01, 0.02  # backend/vol/selfcorrect.py
XGB_FEATURES = ["d", "w", "m", "q", "jmax", "lron", "lneg", "absr", "ldv", "lpx", "age", "mkt_d", "mkt_w", "mkt_m", "dow"]
XGB_ROWS = 2_000_000
ACI_STEPS = (0.0, 0.005, 0.01, 0.02, 0.05, 0.1)
LEVEL_ALPHAS = (0.01, 0.03, 0.1)


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ---- data -------------------------------------------------------------------------------------------------------


CHUNK = 800  # symbols per database read: the whole table never sits in memory at once
KEEP = ["d", "w", "m", "q", "jmax", "lron", "lneg", "absr", "ldv", "lpx", "age", "naive", "y", "gk_next", "r_next", "gk5", "r5"]


def symbols() -> list[str]:
    with db.connect() as conn:
        return [r[0] for r in conn.execute("SELECT DISTINCT symbol FROM daily_prices ORDER BY symbol").fetchall()]


def load_chunk(syms: list[str]) -> pd.DataFrame:
    buf = io.BytesIO()
    sql = ("COPY (SELECT symbol, date, open, high, low, close, volume FROM daily_prices WHERE symbol = ANY(%s) "
           "ORDER BY symbol, date) TO STDOUT WITH (FORMAT csv)")  # fmt: skip
    with db.connect() as conn, conn.cursor() as cur, cur.copy(sql, (syms,)) as cp:
        for chunk in cp:
            buf.write(bytes(chunk))
    buf.seek(0)
    names = ["sym", "date", "o", "h", "l", "c", "v"]
    df = pacsv.read_csv(buf, read_options=pacsv.ReadOptions(column_names=names)).to_pandas()
    del buf
    df["date"] = pd.to_datetime(df["date"])
    df["sym"] = df["sym"].astype("category")
    ok = (df.o > 0) & (df.h > 0) & (df.l > 0) & (df.c > 0) & (df.h >= df.l) & (df.v > 0)
    return df[ok].reset_index(drop=True)


def roll(x: pd.Series, g: np.ndarray, pos: np.ndarray, n: int) -> np.ndarray:
    """Trailing n-row mean within each symbol, NaN until n rows exist. Uses group cumsums (fast on many rows)."""
    cs = x.groupby(g).cumsum()
    prev = cs.groupby(g).shift(n).fillna(0.0)
    out = ((cs - prev) / n).to_numpy(copy=True)
    out[pos < n - 1] = np.nan
    return out


def chunk_features(df: pd.DataFrame, offset: int) -> pd.DataFrame:
    """Per-symbol features for one chunk (everything except the market columns, which need every stock)."""
    g = df["sym"].cat.codes.to_numpy()
    new = np.r_[True, g[1:] != g[:-1]]
    pc = df["c"].shift(1).to_numpy(copy=True)
    pc[new] = np.nan
    o, h, lo, c = (df[k].to_numpy() for k in ("o", "h", "l", "c"))
    ret = np.log(c / pc)
    ron = np.log(o / pc)
    gk = ron**2 + 0.5 * np.log(h / lo) ** 2 - GK_K * np.log(c / o) ** 2
    df = df.assign(ret=ret, ron=ron, gk=np.maximum(gk, FLOOR))
    df = df[~new].reset_index(drop=True)  # first row of each symbol has no previous close
    g = df["sym"].cat.codes.to_numpy()
    pos = df.groupby(g).cumcount().to_numpy()
    lg = pd.Series(np.log(df["gk"].to_numpy()))

    f = pd.DataFrame({"g": (g + offset).astype(np.int32), "date": df["date"]})  # stock id, unique across chunks
    f["d"] = lg.to_numpy()
    f["w"] = roll(lg, g, pos, 5)
    f["m"] = roll(lg, g, pos, 22)
    f["q"] = roll(lg, g, pos, 66)
    # groupby-rolling returns rows in group order; realign to row order (SQL and pandas may sort symbols differently)
    f["jmax"] = lg.groupby(g).rolling(22, min_periods=5).max().reset_index(level=0, drop=True).sort_index().to_numpy()
    f["lron"] = np.log(df["ron"].to_numpy() ** 2 + FLOOR)
    neg = pd.Series(np.minimum(df["ret"].to_numpy(), 0) ** 2)
    f["lneg"] = np.log(roll(neg, g, pos, 22) + FLOOR)
    f["absr"] = np.abs(df["ret"].to_numpy())
    f["ldv"] = np.log(roll(pd.Series(df["c"].to_numpy() * df["v"].to_numpy()), g, pos, 22) + 1)
    f["lpx"] = np.log(df["c"].to_numpy())
    f["age"] = np.log1p(pos)
    f["naive"] = roll(df["gk"], g, pos, 22)  # 22-day average variance: the simplest forecast
    # tomorrow: target, its return, its proxy variance, its weekday; drop gaps of more than a week (halts)
    nxt = lambda s, k=1: pd.Series(s).groupby(g).shift(-k).to_numpy()  # noqa: E731
    f["y"] = nxt(lg.to_numpy())
    f["gk_next"] = np.exp(f["y"])
    f["r_next"] = nxt(df["ret"].to_numpy())
    dnext = pd.Series(df["date"]).groupby(g).shift(-1)
    # the next 5 sessions: summed variance and return, dropped if they span more than 12 calendar days
    f["gk5"] = sum(nxt(df["gk"].to_numpy(), k) for k in range(1, 6))
    f["r5"] = sum(nxt(df["ret"].to_numpy(), k) for k in range(1, 6))
    f.loc[((pd.Series(df["date"]).groupby(g).shift(-5) - df["date"]).dt.days > 12).to_numpy(), "gk5"] = np.nan
    f["dow"] = dnext.dt.day_of_week.to_numpy()
    f["year"] = dnext.dt.year.to_numpy()
    keep = f["y"].notna() & ((dnext - df["date"]).dt.days <= 7).to_numpy() & f["m"].notna()
    f = f[keep].reset_index(drop=True)
    f[KEEP] = f[KEEP].astype(np.float32)
    f["dow"] = f["dow"].astype(np.int8)
    f["year"] = f["year"].astype(np.int16)
    return f


def features(sample: int | None = None) -> pd.DataFrame:
    syms = symbols()
    if sample:  # smoke test on a random sample of symbols
        syms = sorted(np.random.default_rng(1).choice(syms, sample, replace=False).tolist())
    parts = []
    for i in range(0, len(syms), CHUNK):
        parts.append(chunk_features(load_chunk(syms[i : i + CHUNK]), offset=i))
        log(f"  features {min(i + CHUNK, len(syms)):,}/{len(syms):,} symbols")
    db.close_pool()
    f = pd.concat(parts, ignore_index=True)
    del parts
    # the market: cross-sectional mean log variance each day, then its weekly and monthly averages
    mk = f.groupby("date")["d"].mean()
    mk = pd.DataFrame({"mkt_d": mk, "mkt_w": mk.rolling(5).mean(), "mkt_m": mk.rolling(22).mean()}).astype(np.float32)
    return f.join(mk, on="date")


# ---- models -----------------------------------------------------------------------------------------------------


def site_model(f: pd.DataFrame, horizon: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """Per-stock HAR, refit yearly. Returns log-variance forecasts and the as-served variance (h * exp(pred + mse/2)).
    For horizon 5 the target is log mean variance over the next 5 sessions, as in backend/vol/model.fit_har."""
    pred = np.full(len(f), np.nan, dtype=np.float32)
    served = np.full(len(f), np.nan, dtype=np.float32)
    X = np.c_[np.ones(len(f)), f[["d", "w", "m"]].to_numpy()]
    y = f["y"].to_numpy() if horizon == 1 else np.log(f["gk5"].to_numpy() / 5)
    g = f["g"].to_numpy()
    ng = g.max() + 1
    for year in YEARS:
        tr = (f["year"].to_numpy() < year) & np.isfinite(y)
        te = f["year"].to_numpy() == year
        # per-symbol normal equations from grouped sums: X'X (4x4), X'y, y'y, n
        xtx = np.zeros((ng, 4, 4))
        for i in range(4):
            for j in range(i, 4):
                s = np.bincount(g[tr], X[tr, i] * X[tr, j], minlength=ng)
                xtx[:, i, j] = xtx[:, j, i] = s
        xty = np.stack([np.bincount(g[tr], X[tr, i] * y[tr], minlength=ng) for i in range(4)], 1)
        yty = np.bincount(g[tr], y[tr] ** 2, minlength=ng)
        n = np.bincount(g[tr], minlength=ng)
        fit = n >= SITE_MIN - 23  # rows that survive the 22-day warm-up of 300 prices
        b = np.full((ng, 4), np.nan)
        b[fit] = np.linalg.solve(xtx[fit] + 1e-9 * np.eye(4), xty[fit][..., None])[..., 0]
        ssr = yty - 2 * (b * xty).sum(1) + np.einsum("gi,gij,gj->g", b, xtx, b)
        mse = ssr / np.maximum(n - 4, 1)
        p = (X[te] * b[g[te]]).sum(1)
        pred[te] = p
        served[te] = horizon * np.exp(p + 0.5 * mse[g[te]])
    return pred, served


POOLED = ["d", "w", "m", "mkt_d", "mkt_w", "mkt_m"]


def pooled_model(f: pd.DataFrame) -> np.ndarray:
    pred = np.full(len(f), np.nan, dtype=np.float32)
    X = np.c_[np.ones(len(f)), f[POOLED].to_numpy()]
    ok = ~np.isnan(X).any(1)
    y = f["y"].to_numpy()
    for year in YEARS:
        tr = (f["year"].to_numpy() < year) & ok
        te = (f["year"].to_numpy() == year) & ok
        b = np.linalg.lstsq(X[tr], y[tr], rcond=None)[0]
        pred[te] = X[te] @ b
    return pred


def xgb_model(f: pd.DataFrame) -> np.ndarray:
    pred = np.full(len(f), np.nan, dtype=np.float32)
    y = f["y"].to_numpy(np.float32)
    rows = lambda idx: f[XGB_FEATURES].iloc[idx].to_numpy(np.float32)  # noqa: E731  only one year's rows at a time
    rng = np.random.default_rng(7)
    params = {"objective": "reg:squarederror", "tree_method": "hist", "max_depth": 6, "eta": 0.05,
              "subsample": 0.8, "colsample_bytree": 0.8, "min_child_weight": 200, "nthread": 16}  # fmt: skip
    for year in YEARS:
        tr = np.flatnonzero(f["year"].to_numpy() < year)
        if len(tr) > XGB_ROWS:
            tr = np.sort(rng.choice(tr, XGB_ROWS, replace=False))
        te = np.flatnonzero(f["year"].to_numpy() == year)
        train = xgb.DMatrix(rows(tr), y[tr])
        booster = xgb.train(params, train, num_boost_round=400)
        del train
        pred[te] = booster.predict(xgb.DMatrix(rows(te)))
        del booster
        gc.collect()
        log(f"  xgb {year}: trained on {len(tr):,} rows")
    return pred


# ---- calibration and scoring -------------------------------------------------------------------------------------


def calibrate(f, pred, rows):
    """Log-bias and band multipliers from discovery forecasts only."""
    m = rows & np.isfinite(pred)
    bias = np.log(np.mean(np.exp(f["y"].to_numpy()[m] - pred[m])))
    z = np.abs(f["r_next"].to_numpy()[m]) / np.sqrt(np.exp(pred[m] + bias))
    return bias, (float(np.quantile(z, 0.68)), float(np.quantile(z, 0.95)))


def mults(f, var, rows):
    m = rows & np.isfinite(var)
    z = np.abs(f["r_next"].to_numpy()[m]) / np.sqrt(var[m])
    return float(np.quantile(z, 0.68)), float(np.quantile(z, 0.95))


def interval_score(f, var, mult, level, rows, r=None):
    """Winkler score of the symmetric band: its width plus 2/alpha times any miss. Lower is better; it rewards
    narrow bands only when they still hold the move, so a jittery multiplier cannot game it."""
    m = rows & np.isfinite(var)
    h = (mult[m] if np.ndim(mult) else mult) * np.sqrt(var[m])
    r = np.abs((f["r_next"].to_numpy() if r is None else r)[m])
    return float(np.mean(2 * h + (2 / (1 - level)) * np.maximum(r - h, 0)) * 100)


def aci(f, var, mult, level, step):
    """Per-stock self-correcting multiplier: log m moves by step * (miss - (1 - level)) after every day."""
    dates = f["date"].to_numpy()
    order = np.lexsort((f["g"].to_numpy(), dates))
    d_sorted = dates[order]
    starts = np.r_[0, np.flatnonzero(d_sorted[1:] != d_sorted[:-1]) + 1, len(order)]
    z = np.abs(f["r_next"].to_numpy()) / np.sqrt(var)
    lm = np.full(f["g"].max() + 1, np.log(mult))
    out = np.full(len(f), np.nan, dtype=np.float32)
    gs = f["g"].to_numpy()
    for a, b in zip(starts[:-1], starts[1:], strict=False):
        idx = order[a:b]
        idx = idx[np.isfinite(z[idx])]
        gi = gs[idx]
        cur = np.exp(lm[gi])
        out[idx] = cur
        miss = z[idx] > cur
        lm[gi] += step * (miss - (1 - level))
    return out


def level_correct(f, var, alpha):
    """Scale each stock's forecast by its exponentially weighted realized / forecast ratio through yesterday, so a
    stock that keeps moving more (or less) than forecast gets its variance level corrected as new days come in."""
    ratio = pd.Series(np.clip(f["gk_next"].to_numpy() / var, 0, 50))
    # starts at 1 and moves by alpha a day (no adjust), so a handful of early days cannot swing a new listing
    k = ratio.groupby(f["g"].to_numpy()).transform(
        lambda s: s.shift(1).fillna(1.0).ewm(alpha=alpha, adjust=False, ignore_na=True).mean())
    return (var * k.to_numpy()).astype(np.float32)


def score(f, var, m68, m95, rows, horizon=1):
    cols = ("gk_next", "r_next") if horizon == 1 else ("gk5", "r5")
    gk, r = (f[c].to_numpy() for c in cols)
    m = rows & np.isfinite(var) & np.isfinite(gk)
    m68_full, r_full = m68, r
    gk, r, v = gk[m], np.abs(r[m]), var[m]
    m68 = m68[m] if np.ndim(m68) else m68
    m95 = m95[m] if np.ndim(m95) else m95
    ratio = gk / v
    sd = np.sqrt(v)
    hit = r <= m68 * sd
    sy = pd.DataFrame({"g": f["g"].to_numpy()[m], "y": f["year"].to_numpy()[m], "h": hit}).groupby(["g", "y"])["h"]
    cov_sy = sy.mean()[sy.size() >= 100]
    return {"rows": int(m.sum()), "qlike": float(np.mean(ratio - np.log(ratio) - 1)),
            "is68": interval_score(f, var, m68_full, 0.68, m, r_full),
            "cov68": float(hit.mean()), "cov95": float((r <= m95 * sd).mean()),
            "width68": float(np.mean(m68 * sd) * 100),
            "calibrated": float((np.abs(cov_sy - 0.68) <= 0.05).mean())}  # fmt: skip


def qlike(f, var, horizon=1):
    ratio = f["gk_next" if horizon == 1 else "gk5"].to_numpy() / var
    return ratio - np.log(ratio) - 1


def dm(f, loss_a, loss_b, rows, maxlags=5):
    """t-stat of the daily cross-sectional mean of (a - b); negative means a beats b."""
    m = rows & np.isfinite(loss_a) & np.isfinite(loss_b)
    daily = pd.Series(loss_a[m] - loss_b[m]).groupby(f["date"].to_numpy()[m]).mean()
    return float(daily.mean()), hac_tstat(daily.to_numpy(), maxlags=maxlags)


def table(title, rows):
    log(title)
    print(f"  {'model':22} {'rows':>10} {'QLIKE':>7} {'IS68':>6} {'cov68':>6} {'cov95':>6} {'width68':>8} {'stock-yrs ok':>12}")
    for name, s in rows:
        print(f"  {name:22} {s['rows']:>10,} {s['qlike']:>7.4f} {s['is68']:>6.2f} {s['cov68']:>6.1%} {s['cov95']:>6.1%} "
              f"{s['width68']:>7.2f}% {s['calibrated']:>12.1%}")  # fmt: skip


def main():
    log("building features from daily_prices")
    f = features(int(sys.argv[1]) if len(sys.argv) > 1 else None)
    log(f"{f['g'].nunique():,} symbols, {len(f):,} stock-days with features, {f.memory_usage().sum() / 2**30:.1f} GB")

    yr = f["year"].to_numpy()
    disc, valid = np.isin(yr, list(DISC)), np.isin(yr, list(VALID))

    log("site model (per-stock HAR)")
    site_pred, site_served = site_model(f)
    log("pooled HAR")
    pooled_pred = pooled_model(f)
    log("gradient boosting")
    xgb_pred = xgb_model(f)

    models = {}
    for name, pred in (("site", site_pred), ("pooled", pooled_pred), ("xgb", xgb_pred)):
        bias, (m68, m95) = calibrate(f, pred, disc)
        models[name] = {"var": np.exp(pred + bias), "m68": m68, "m95": m95}
        log(f"  {name}: bias {bias:+.3f}, multipliers {m68:.2f} / {m95:.2f}")
    naive = f["naive"].to_numpy()
    _, (n68, n95) = calibrate(f, np.log(naive), disc)
    models["naive 22-day"] = {"var": naive, "m68": n68, "m95": n95}
    models["site as served"] = {"var": site_served, "m68": SITE_MULT[0], "m95": SITE_MULT[1]}

    # self-correcting, part 1: each stock's variance level tracks how its realized variance compared with the forecast
    # (an exponentially weighted average of realized / forecast, through yesterday only). Weight set on discovery.
    for name in ("site", "pooled", "xgb"):
        mdl = models[name]
        best = None
        for alpha in LEVEL_ALPHAS:
            v = level_correct(f, mdl["var"], alpha)
            q = score(f, v, mdl["m68"], mdl["m95"], disc)["qlike"]
            if best is None or q < best[0]:
                best = (q, alpha, v)
        m68, m95 = mults(f, best[2], disc)
        models[f"{name} +sc"] = {"var": best[2], "m68": m68, "m95": m95}
        log(f"  {name} +sc: level weight {best[1]}, multipliers {m68:.2f} / {m95:.2f}")

    # self-correcting, part 2: each stock's band multiplier moves up after a miss and down after a hit. The step is
    # set on discovery by per-stock calibration, then run unchanged through validation
    for name in ("site +sc", "pooled +sc", "xgb +sc"):
        mdl = models[name]
        best = None
        for step in ACI_STEPS:
            a68 = aci(f, mdl["var"], mdl["m68"], 0.68, step)
            s = interval_score(f, mdl["var"], a68, 0.68, disc)
            if best is None or s < best[0]:
                best = (s, step, a68)
        a95 = aci(f, mdl["var"], mdl["m95"], 0.95, best[1])
        models[f"{name}+aci"] = {"var": mdl["var"], "m68": best[2], "m95": a95}
        log(f"  {name}+aci: step {best[1]}")

    shown = ["site as served", "naive 22-day", "site", "pooled", "xgb", "site +sc", "pooled +sc", "xgb +sc",
             "site +sc+aci", "pooled +sc+aci", "xgb +sc+aci"]  # fmt: skip
    # 1) rows the website can serve today (300+ days of history)
    common = np.isfinite(site_pred)
    for label, period in (("DISCOVERY 2018-2021", disc), ("VALIDATION 2022-2026", valid)):
        table(f"{label}, stocks with 300+ days (site can serve)",
              [(k, score(f, models[k]["var"], models[k]["m68"], models[k]["m95"], period & common)) for k in shown])
    # 2) rows the website cannot serve: new listings
    young = ~common & np.isfinite(pooled_pred)
    table("VALIDATION, stocks with under 300 days (site shows n/a)",
          [(k, score(f, models[k]["var"], models[k]["m68"], models[k]["m95"], valid & young))
           for k in ("naive 22-day", "pooled", "xgb", "pooled +sc+aci", "xgb +sc+aci")])

    # 3) paired tests in validation on common rows, against the site as served
    base = qlike(f, models["site as served"]["var"])
    log(f"paired QLIKE vs site as served, validation (t < -{T_CRIT} = significantly better)")
    for k in ("site", "pooled", "xgb", "site +sc", "pooled +sc", "xgb +sc", "naive 22-day"):
        d, t = dm(f, qlike(f, models[k]["var"]), base, valid & common)
        print(f"  {k:14} mean diff {d:+.4f}  t = {t:+.1f}")
    for a, b in (("xgb +sc", "pooled +sc"), ("xgb +sc", "site +sc"), ("xgb +sc", "xgb")):
        d, t = dm(f, qlike(f, models[a]["var"]), qlike(f, models[b]["var"]), valid & common)
        print(f"  {a} vs {b}: mean diff {d:+.4f}  t = {t:+.1f}")
    d, t = dm(f, qlike(f, models["xgb +sc"]["var"]), qlike(f, models["naive 22-day"]["var"]), valid & young)
    print(f"  under 300 days, xgb +sc vs naive: mean diff {d:+.4f}  t = {t:+.1f}")

    # 4) where the site's model struggles: validation by segment
    px = np.exp(f["lpx"].to_numpy())
    dv = f["ldv"].to_numpy()
    lo_dv = dv < np.nanquantile(dv[valid & common], 1 / 3)
    for label, seg in (("price under $5", px < 5), ("lowest-liquidity third", lo_dv), ("price $5+", px >= 5)):
        table(f"VALIDATION segment: {label}",
              [(k, score(f, models[k]["var"], models[k]["m68"], models[k]["m95"], valid & common & seg))
               for k in ("site as served", "site +sc+aci", "pooled +sc+aci", "xgb +sc+aci")])

    # 5) what the site actually serves, constants as shipped. Age as the site counts it: prices through that day
    n_prices = np.expm1(f["age"].to_numpy()) + 2
    est, yng = n_prices >= SITE_MIN, n_prices < SITE_MIN
    served = {}
    for name, base in (("served young", naive), ("served HAR", site_served)):
        k = level_correct(f, base, SERVED_ALPHA) / base
        var = base * k
        served[name] = {"var": var, "k": k, "m68": aci(f, var, SITE_MULT[0], 0.68, SERVED_STEP),
                        "m95": aci(f, var, SITE_MULT[1], 0.95, SERVED_STEP)}  # fmt: skip
    sv = lambda k, rows: score(f, served[k]["var"], served[k]["m68"], served[k]["m95"], rows)  # noqa: E731
    md = lambda k, rows: score(f, models[k]["var"], models[k]["m68"], models[k]["m95"], rows)  # noqa: E731
    table("GAP 1: VALIDATION, under 300 prices (what the site serves young stocks)",
          [("served young", sv("served young", valid & yng))]
          + [(k, md(k, valid & yng)) for k in ("naive 22-day", "pooled +sc+aci", "xgb +sc+aci")])
    table("VALIDATION, 300+ prices (what the site serves established stocks)",
          [("served HAR", sv("served HAR", valid & est))]
          + [(k, md(k, valid & est)) for k in ("site as served", "site +sc+aci")])
    log("paired QLIKE, validation, under 300 prices")
    sy = qlike(f, served["served young"]["var"])
    for a, la, lb in (("served young vs naive 22-day", sy, qlike(f, naive)),
                      ("xgb +sc vs served young", qlike(f, models["xgb +sc"]["var"]), sy),
                      ("pooled +sc vs served young", qlike(f, models["pooled +sc"]["var"]), sy)):  # fmt: skip
        d, t = dm(f, la, lb, valid & yng)
        print(f"  {a:30} mean diff {d:+.4f}  t = {t:+.1f}")
    del sy

    # 6) 5-day bands: base x the 1-day level correction (as served) vs base alone, fixed 0.87 / 1.91
    log("5-day per-stock HAR")
    _, har5 = site_model(f, horizon=5)
    rows5, tests5 = [], []
    for label, base5, k, seg in (("HAR", har5, served["served HAR"]["k"], est),
                                 ("young", 5 * naive, served["served young"]["k"], yng)):  # fmt: skip
        for name, v in ((f"5d {label}", base5), (f"5d {label} x k (served)", base5 * k)):
            rows5.append((name, score(f, v, *SITE_MULT5, valid & seg, horizon=5)))
        tests5.append((label, *dm(f, qlike(f, base5 * k, 5), qlike(f, base5, 5), valid & seg, maxlags=10)))
    table("GAP 2: VALIDATION, 5-day bands", rows5)
    for label, d, t in tests5:
        print(f"  5d {label} x k vs 5d {label}: mean diff {d:+.4f}  t = {t:+.1f} (overlapping windows, HAC 10 lags)")


if __name__ == "__main__":
    main()
