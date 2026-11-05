import pandas as pd
import numpy as np
import pandas_market_calendars as mcal
import statsmodels.api as sm
from pathlib import Path

COST_BPS = 3.0
OOS_START = "2020-06-01"   # Baltussen et al.'s sample ends May 2020
MIN_OBS = 500              # paper's minimum history for its expanding window
nyse = mcal.get_calendar("NYSE")

def load_days(sym):
    df = pd.concat(
        [pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
        ignore_index=True,
    ).sort_values("t")
    sizes = df.groupby("date")["t"].transform("size")
    df = df[sizes == 390]
    o = df["o"].to_numpy().reshape(-1, 390)
    c = df["c"].to_numpy().reshape(-1, 390)
    dates = pd.to_datetime(df["date"].to_numpy()[::390])
    # keep a day only if the previous kept day is the immediately preceding NYSE session
    valid = nyse.valid_days(dates.min(), dates.max()).tz_localize(None)
    pos = valid.get_indexer(dates)
    ok = np.r_[False, np.diff(pos) == 1]
    return o, c, dates, ok

def build(sym):
    o, c, dates, ok = load_days(sym)
    prev_close = np.roll(c[:, 389], 1)
    d = pd.DataFrame({
        "date": dates,
        "rod": c[:, 359] / prev_close - 1,         # prev close -> 15:30 (paper's r_ROD)
        "lh": c[:, 389] / o[:, 360] - 1,           # 15:30 -> 16:00 (r_LH)
        "ovn": (o[:, 0] / prev_close - 1) * 1e4,   # close -> open, in bps
        "intra": (c[:, 389] / o[:, 0] - 1) * 1e4,  # open -> close, in bps
    })
    return d[ok].reset_index(drop=True)

def tstat(x):
    x = np.asarray(x, dtype=float)
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))

def oos_stats(d):
    """Expanding-window forecasts: each day is predicted using only earlier days."""
    x, y = d["rod"].to_numpy(), d["lh"].to_numpy()
    n = len(d)
    yhat, ybar = np.full(n, np.nan), np.full(n, np.nan)
    for t in range(MIN_OBS, n):
        xs, ys = x[:t], y[:t]
        b = np.cov(xs, ys, ddof=1)[0, 1] / xs.var(ddof=1)
        a = ys.mean() - b * xs.mean()
        yhat[t], ybar[t] = a + b * x[t], ys.mean()
    out = d[["date"]].copy()
    out["se_model"] = (y - yhat) ** 2
    out["se_mean"] = (y - ybar) ** 2
    out["cw"] = out["se_mean"] - (out["se_model"] - (ybar - yhat) ** 2)  # Clark-West term
    return out.dropna()

for sym in ["SPY", "QQQ"]:
    d = build(sym)
    print(f"\n=== {sym}: {len(d)} usable days ===")

    print("\nTEST 1: rest-of-day predictor (slope x100 is comparable to the paper's tables)")
    results = {}
    for label, g in [("In the paper's sample (to May 2020)", d[d["date"] < OOS_START]),
                     ("OUT OF SAMPLE (Jun 2020 on)", d[d["date"] >= OOS_START])]:
        m = sm.OLS(g["lh"], sm.add_constant(g["rod"])).fit(cov_type="HAC", cov_kwds={"maxlags": 5})
        results[label] = (m.params["rod"], m.tvalues["rod"])
        print(f"{label}: n={len(g)}, slope x100={m.params['rod']*100:.2f}, "
              f"HAC t={m.tvalues['rod']:.2f}, R2={m.rsquared*100:.2f}%")

    oos = oos_stats(d)
    for label, g in [("Expanding window, all", oos),
                     ("Expanding window, Jun 2020 on", oos[oos["date"] >= OOS_START])]:
        r2 = 1 - g["se_model"].sum() / g["se_mean"].sum()
        print(f"{label}: OOS R2={r2*100:.2f}%, Clark-West t={tstat(g['cw']):.2f}, n={len(g)}")

    pnl = np.sign(d["rod"]) * d["lh"] * 1e4
    for label, g in [("all", pnl), ("Jun 2020 on", pnl[d["date"] >= OOS_START])]:
        print(f"Timing strategy {label}: gross {g.mean():.2f} bps, "
              f"net {(g - COST_BPS).mean():.2f} bps, t(net)={tstat(g - COST_BPS):.2f}")

    slope, t = results["OUT OF SAMPLE (Jun 2020 on)"]
    print(f"TEST 1 PRE-REGISTERED (slope > 0 and t > 2.24, Jun 2020 on): "
          f"{'PASS' if slope > 0 and t > 2.24 else 'FAIL'}")

    print("\nTEST 2: overnight vs. intraday, bps per day on raw prices")
    d["year"] = d["date"].dt.year
    print(d.groupby("year").agg(overnight=("ovn", "mean"), intraday=("intra", "mean")).round(2).to_string())
    net = d["ovn"] - COST_BPS
    print(f"Overnight: gross {d['ovn'].mean():.2f} bps/day, net {net.mean():.2f}, t(net)={tstat(net):.2f}")
    print(f"TEST 2 PRE-REGISTERED (net > 0 and t > 2.24): "
          f"{'PASS' if net.mean() > 0 and tstat(net) > 2.24 else 'FAIL'}")