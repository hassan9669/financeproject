import os
import numpy as np
import pandas as pd
import requests
import statsmodels.api as sm
import pandas_market_calendars as mcal
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
nyse = mcal.get_calendar("NYSE")
VAL_T = 2.24
COSTS = {"practitioner ($0.0045/share/side)": (0.0045, 0.0),
         "1 bp round trip": (0.0, 0.5),
         "3 bps round trip": (0.0, 1.5)}       # (fixed $ per share per side, bps per side)

FOMC = pd.to_datetime([  # scheduled announcement days (second meeting day), from federalreserve.gov
    "2017-02-01","2017-03-15","2017-05-03","2017-06-14","2017-07-26","2017-09-20","2017-11-01","2017-12-13",
    "2018-01-31","2018-03-21","2018-05-02","2018-06-13","2018-08-01","2018-09-26","2018-11-08","2018-12-19",
    "2019-01-30","2019-03-20","2019-05-01","2019-06-19","2019-07-31","2019-09-18","2019-10-30","2019-12-11",
    "2020-01-29","2020-04-29","2020-06-10","2020-07-29","2020-09-16","2020-11-05","2020-12-16",
    "2021-01-27","2021-03-17","2021-04-28","2021-06-16","2021-07-28","2021-09-22","2021-11-03","2021-12-15",
    "2022-01-26","2022-03-16","2022-05-04","2022-06-15","2022-07-27","2022-09-21","2022-11-02","2022-12-14",
    "2023-02-01","2023-03-22","2023-05-03","2023-06-14","2023-07-26","2023-09-20","2023-11-01","2023-12-13",
    "2024-01-31","2024-03-20","2024-05-01","2024-06-12","2024-07-31","2024-09-18","2024-11-07","2024-12-18",
    "2025-01-29","2025-03-19","2025-05-07","2025-06-18","2025-07-30","2025-09-17","2025-10-29","2025-12-10",
    "2026-01-28","2026-03-18","2026-04-29","2026-06-17","2026-07-29","2026-09-16","2026-10-28"])

def load_days(sym):
    df = pd.concat([pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
                   ignore_index=True).sort_values("t")
    df = df[df.groupby("date")["t"].transform("size") == 390]
    D = {k: df[k].to_numpy().reshape(-1, 390) for k in ["o", "h", "l", "c", "v", "vw"]}
    D["dates"] = pd.to_datetime(df["date"].to_numpy()[::390])
    valid = nyse.valid_days(D["dates"].min(), D["dates"].max()).tz_localize(None)
    D["ok"] = np.r_[False, np.diff(valid.get_indexer(D["dates"])) == 1]   # previous kept day = previous session
    return D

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
    hit_s = np.where(lng, L <= stop[:, None], H >= stop[:, None])
    hit_t = np.where(lng, H >= tgt[:, None], L <= tgt[:, None])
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

def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))

vix = pd.read_csv("https://fred.stlouisfed.org/graph/fredgraph.csv?id=VIXCLS", na_values=".")
vix.columns = ["date", "vix"]
vix["date"] = pd.to_datetime(vix["date"]).astype("datetime64[ns]")
vix = vix.dropna().sort_values("date")
vix["vix_med"] = vix["vix"].rolling(252).median().shift(1)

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
H = {"APCA-API-KEY-ID": os.getenv("ALPACA_API_KEY"), "APCA-API-SECRET-KEY": os.getenv("ALPACA_API_SECRET")}
p = {"symbols": "SPY,IEF", "timeframe": "1Day", "start": "2016-12-01", "end": "2026-11-01",
     "adjustment": "all", "feed": "sip", "limit": 10000}
bars = {"SPY": [], "IEF": []}
while True:
    js = requests.get("https://data.alpaca.markets/v2/stocks/bars", headers=H, params=p, timeout=60).json()
    for s, b in js.get("bars", {}).items():
        bars[s] += b
    if not js.get("next_page_token"):
        break
    p["page_token"] = js["next_page_token"]
px = pd.DataFrame({s: pd.Series({pd.Timestamp(x["t"]).tz_convert("America/New_York").normalize().tz_localize(None):
                                 x["c"] for x in b}) for s, b in bars.items()}).sort_index().dropna()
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