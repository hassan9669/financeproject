"""Replications, each tested after its paper's sample: 5-minute opening-range breakout, intraday VWAP trend
strategy, pre-FOMC drift, and month-end pension rebalancing (SPY vs IEF). Runs top to bottom as a report."""

import numpy as np
import pandas as pd
import statsmodels.api as sm

from research.common import FOMC_DATES, alpaca_daily_closes, load_minutes, load_vix, tstat

VAL_T = 2.24
COSTS = {"practitioner ($0.0045/share/side)": (0.0045, 0.0),
         "1 bp round trip": (0.0, 0.5),
         "3 bps round trip": (0.0, 1.5)}       # (fixed $ per share per side, bps per side)

FOMC = FOMC_DATES

def load_days(sym):
    m = load_minutes(sym)
    return dict(o=m.o, h=m.h, l=m.l, c=m.c, v=m.v, vw=m.vw, dates=m.dates, ok=m.consecutive)

def summarize(r, label):
    r = r.dropna()
    sd = r.std(ddof=1)
    sr, t = r.mean() / sd * np.sqrt(252), r.mean() / (sd / np.sqrt(len(r)))
    print(f"   {label}: {len(r)} days, Sharpe {sr:.2f} (+/- {1.96 / np.sqrt(len(r) / 252):.2f}), "
          f"t={t:.2f}, total {((1 + r).prod() - 1) * 100:.0f}%")
    return t

def orb(D, fixed, bps):
    o, h, l, c = D["o"], D["h"], D["l"], D["c"]
    d = np.sign(c[:, 4] - o[:, 0])                      # first 5-minute candle direction
    entry = o[:, 5]                                     # open of the second 5-minute candle (9:35)
    stop = np.where(d > 0, l[:, :5].min(1), h[:, :5].max(1))
    R = d * (entry - stop)                              # risk per share, must be positive
    tgt = entry + d * 10 * R
    H, L, O = h[:, 5:], l[:, 5:], o[:, 5:]
    lng = (d > 0)[:, None]
    hit_s = np.where(lng, stop[:, None] >= L, stop[:, None] <= H)
    hit_t = np.where(lng, tgt[:, None] <= H, tgt[:, None] >= L)
    n = H.shape[1]
    ks = np.where(hit_s.any(1), hit_s.argmax(1), n)
    kt = np.where(hit_t.any(1), hit_t.argmax(1), n)
    rows = np.arange(len(d))
    Os, Ot = O[rows, np.minimum(ks, n - 1)], O[rows, np.minimum(kt, n - 1)]
    stop_fill = np.where(d > 0, np.minimum(Os, stop), np.maximum(Os, stop))     # gap through the stop fills worse
    tgt_fill = np.where(d > 0, np.maximum(Ot, tgt), np.minimum(Ot, tgt))
    use_s = (ks < n) & (ks <= kt)                       # same bar: assume the stop hit first
    use_t = (kt < n) & (kt < ks)
    exit_px = np.where(use_s, stop_fill, np.where(use_t, tgt_fill, c[:, 389]))
    with np.errstate(divide="ignore", invalid="ignore"):
        size = np.minimum(4.0, 0.01 / (R / entry))      # risk 1% of equity, leverage capped at 4x
        ret = size * (d * (exit_px / entry - 1) - 2 * (fixed / entry + bps / 1e4))
    trade = (d != 0) & (R > 0)
    return pd.Series(np.where(trade, ret, 0.0), index=D["dates"]), trade.mean()

def vwap_strategy(D, fixed, bps):
    o, c, v, vw = D["o"], D["c"], D["v"], D["vw"]
    vwap = np.cumsum(vw * v, 1) / np.cumsum(v, 1)
    pos = np.sign(c[:, :389] - vwap[:, :389])           # decided at each minute's close
    fills = np.concatenate([o[:, 1:390], c[:, 389:390]], 1)   # filled at the next minute's open, flat at close
    gross = (pos * (fills[:, 1:] / fills[:, :-1] - 1)).sum(1)
    z = np.zeros((len(pos), 1))
    execs = np.abs(np.diff(np.concatenate([z, pos, z], 1), axis=1)).sum(1)
    ret = gross - execs * (fixed / o[:, 0] + bps / 1e4)
    return pd.Series(ret, index=D["dates"]), execs.mean()


vix = load_vix().assign(vix_med=lambda x: x["vix"].rolling(252).median().shift(1))

for sym in ["QQQ", "SPY"]:
    D = load_days(sym)
    print(f"\n{'=' * 18} {sym} {'=' * 18}")

    print("T1: 5-minute opening range breakout (paper sample ends Feb 2023)")
    for cname, (fx, bp) in COSTS.items():
        r, freq = orb(D, fx, bp)
        print(f"  Costs: {cname}; trades on {freq:.0%} of days")
        summarize(r[:"2023-02-28"], "2017 to Feb 2023 (in sample)")
        t = summarize(r["2023-03-01":], "Mar 2023 on (out of sample)")
        if cname.startswith("practitioner"):
            print(f"  T1 PRE-REGISTERED (t > {VAL_T}): {'PASS' if t > VAL_T else 'FAIL'}")

    print("\nT2: VWAP strategy, 1-minute checks (paper sample Jan 2018 to Sep 2023)")
    for cname, (fx, bp) in COSTS.items():
        r, ex = vwap_strategy(D, fx, bp)
        print(f"  Costs: {cname}; {ex:.1f} executions per day")
        summarize(r["2018-01-02":"2023-09-28"], "Jan 2018 to Sep 2023 (in sample)")
        t = summarize(r["2023-10-01":], "Oct 2023 on (out of sample)")
        if cname.startswith("practitioner"):
            print(f"  T2 PRE-REGISTERED (t > {VAL_T}): {'PASS' if t > VAL_T else 'FAIL'}")

    print("\nT3: pre-FOMC drift (14:00 previous day to 14:00 announcement day)")
    c = D["c"]
    pre = (c[:, 269] / np.roll(c[:, 269], 1) - 1) * 1e4
    d = pd.DataFrame({"date": D["dates"], "pre": pre, "fomc": D["dates"].isin(FOMC)})[D["ok"]]
    d["date"] = d["date"].astype("datetime64[ns]")
    d = pd.merge_asof(d.sort_values("date"), vix, on="date", allow_exact_matches=False)  # prior day's VIX
    f, nf = d[d["fomc"]], d[~d["fomc"]]
    print(f"  FOMC days matched: {len(f)} of {len(FOMC)}")
    print(f"  FOMC window: mean {f['pre'].mean():.1f} bps, t={tstat(f['pre']):.2f}; "
          f"other days: mean {nf['pre'].mean():.1f} bps")
    print(f"  T3 PRE-REGISTERED (mean > 0, t > {VAL_T}): "
          f"{'PASS' if f['pre'].mean() > 0 and tstat(f['pre']) > VAL_T else 'FAIL'}")
    hi = f[f["vix"] > f["vix_med"]]
    lo = f[f["vix"] <= f["vix_med"]]
    print(f"  VIX above median: n={len(hi)}, mean {hi['pre'].mean():.1f} bps, t={tstat(hi['pre']):.2f}")
    print(f"  VIX below median: n={len(lo)}, mean {lo['pre'].mean():.1f} bps, t={tstat(lo['pre']):.2f}")
    for a, b in [("2017", "2019"), ("2020", "2022"), ("2023", "2026")]:
        g = f[(f["date"] >= a) & (f["date"] <= f"{b}-12-31")]
        print(f"  {a} to {b}: n={len(g)}, mean {g['pre'].mean():.1f} bps")

print(f"\n{'=' * 18} T4: rebalancing (SPY vs IEF) {'=' * 18}")
px = alpaca_daily_closes(["SPY", "IEF"], "2016-12-01", "2026-11-01")
ym = px.index.to_period("M")
base = pd.DataFrame({s: ym.map(px[s].groupby(ym).last().shift(1)) for s in px}, index=px.index)
mtd = px / base - 1
w = 0.6 * (1 + mtd["SPY"]) / (0.6 * (1 + mtd["SPY"]) + 0.4 * (1 + mtd["IEF"])) - 0.6
ret = px.pct_change()
y = (ret["SPY"] - ret["IEF"]).shift(-1) * 1e4                  # next day, SPY minus bonds, bps
left = px.groupby(ym).cumcount(ascending=False)                # trading days left in month (0 = last)
t4 = pd.DataFrame({"w": w * 100, "y": y, "left": left}).dropna()
for label, g in [("last 5 days of month (PRIMARY)", t4[t4["left"] <= 4]), ("all days", t4),
                 ("last 5 days, 2024 on", t4[(t4["left"] <= 4) & (t4.index >= "2024-01-01")])]:
    m = sm.OLS(g["y"], sm.add_constant(g["w"])).fit(cov_type="HAC", cov_kwds={"maxlags": 5})
    print(f"  {label}: n={len(g)}, slope={m.params['w']:.2f} bps per 1pp overweight, HAC t={m.tvalues['w']:.2f}")
    if label.endswith("(PRIMARY)"):
        print(f"  T4 PRE-REGISTERED (slope < 0, t < -{VAL_T}): "
              f"{'PASS' if m.params['w'] < 0 and m.tvalues['w'] < -VAL_T else 'FAIL'}")
