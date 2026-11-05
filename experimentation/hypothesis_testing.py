import os
import time
import numpy as np
import pandas as pd
import requests
import statsmodels.formula.api as smf
import pandas_market_calendars as mcal
from scipy import stats
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
nyse = mcal.get_calendar("NYSE")
VALID = nyse.valid_days("2016-12-01", "2026-12-31").tz_localize(None)
VAL_T = 2.24
BREAK_0DTE = "2022-05-16"     # first week with SPX expirations every weekday
UA = {"User-Agent": "Hassan Research your_email@example.com"}   # SEC requires name + email
CIKS = {"AAPL": 320193, "MSFT": 789019, "AMZN": 1018724, "NVDA": 1045810,
        "GOOGL": 1652044, "META": 1326801, "TSLA": 1318605}
FOMC = pd.to_datetime([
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

def daily(sym):
    df = pd.concat([pd.read_parquet(f) for f in sorted(Path("clean_data").glob(f"{sym}_*.parquet"))],
                   ignore_index=True).sort_values("t")
    df = df[df.groupby("date")["t"].transform("size") == 390]
    o, h, l, c = (df[k].to_numpy().reshape(-1, 390) for k in ["o", "h", "l", "c"])
    dates = pd.to_datetime(df["date"].to_numpy()[::390]).astype("datetime64[ns]")
    ok = np.r_[False, np.diff(VALID.get_indexer(dates)) == 1]
    pc = np.roll(c[:, 389], 1)
    d = pd.DataFrame({"date": dates, "ok": ok,
                      "ron": o[:, 0] / pc - 1, "rfh": c[:, 29] / o[:, 0] - 1,
                      "rod": c[:, 359] / pc - 1, "lh": c[:, 389] / o[:, 360] - 1,
                      "pre": (c[:, 269] / np.roll(c[:, 269], 1) - 1) * 1e4,
                      "rng": (h.max(1) - l.min(1)) / o[:, 0] * 1e4})
    d["rel_rng"] = np.log(d["rng"] / d["rng"].rolling(20).median().shift(1))
    return d

def hac(formula, d):
    return smf.ols(formula, data=d).fit(cov_type="HAC", cov_kwds={"maxlags": 5})

def show(m, term, label, sign):
    b, t = m.params[term], m.tvalues[term]
    ok = (b < 0 and t < -VAL_T) if sign < 0 else (b > 0 and t > VAL_T)
    print(f"  {label}: coef={b:.4f}, HAC t={t:.2f} -> {'PASS' if ok else 'FAIL'}")

days = {s: daily(s) for s in ["SPY", "QQQ"]}

print("=" * 14, "H0: pre-FOMC robustness (not a new test)", "=" * 14)
for sym, d in days.items():
    g = d[d["ok"]]
    f = g[g["date"].isin(FOMC)]
    nf = g[~g["date"].isin(FOMC)]["pre"]
    x = f["pre"]
    trim = x.drop(x.abs().nlargest(3).index)
    ex20 = f[f["date"].dt.year != 2020]["pre"]
    print(f"{sym}: median {x.median():.1f} bps, positive {np.mean(x > 0):.0%}, "
          f"Wilcoxon p={stats.wilcoxon(x).pvalue:.3f}, "
          f"excess vs other days {x.mean() - nf.mean():.1f} bps (Welch p={stats.ttest_ind(x, nf, equal_var=False).pvalue:.3f}), "
          f"mean without 3 largest {trim.mean():.1f}, without 2020 {ex20.mean():.1f} (n={len(ex20)})")

print("\n" + "=" * 14, "H1: mega-cap earnings nights and QQQ overnight reversal", "=" * 14)
def to_session(ts):
    hr = ts.hour + ts.minute / 60
    day = ts.normalize()
    if hr < 9.5:
        i = VALID.searchsorted(day)                    # pre-open release -> that day's open
    elif hr >= 16:
        i = VALID.searchsorted(day, side="right")      # after-close release -> next session's open
    else:
        return pd.NaT                                  # released during trading hours: not an overnight event
    return VALID[i] if i < len(VALID) else pd.NaT

nights = []
for tk, cik in CIKS.items():
    js = requests.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers=UA, timeout=30).json()
    frames = [pd.DataFrame(js["filings"]["recent"])]
    for extra in js["filings"].get("files", []):
        time.sleep(0.2)
        frames.append(pd.DataFrame(requests.get("https://data.sec.gov/submissions/" + extra["name"],
                                                headers=UA, timeout=30).json()))
    fl = pd.concat(frames, ignore_index=True)
    fl = fl[(fl["form"] == "8-K") & fl["items"].fillna("").str.contains("2.02")]
    ts = pd.to_datetime(fl["acceptanceDateTime"].str[:19])
    hrs = ts.dt.hour + ts.dt.minute / 60
    if hrs.median() > 18:                                   # timestamps look like UTC: convert to Eastern
        ts = ts.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None)
        hrs = ts.dt.hour + ts.dt.minute / 60
    ts = ts[ts >= "2017-01-01"]
    s = ts.map(to_session).dropna()
    print(f"  {tk} ({js['name']}): {len(ts)} earnings 8-Ks since 2017, median filing hour {hrs.median():.2f} ET, "
          f"{len(s)} mapped to an overnight")
    nights += list(s)
    time.sleep(0.2)
nights = pd.DatetimeIndex(sorted(set(nights))).astype("datetime64[ns]")
print(f"  Unique earnings nights: {len(nights)}")
for sym, d in days.items():
    g = d[d["ok"]].copy()
    g["E"] = g["date"].isin(nights).astype(int)
    print(f"  {sym} sanity: mean |overnight| on earnings nights {g.loc[g.E == 1, 'ron'].abs().mean() * 1e4:.1f} bps "
          f"vs {g.loc[g.E == 0, 'ron'].abs().mean() * 1e4:.1f} other nights")
    m = hac("rfh ~ ron + ron:E + E", g)
    print(f"  {sym}: slope on other nights {m.params['ron']:.4f} (t={m.tvalues['ron']:.2f})")
    show(m, "ron:E", f"{sym} extra slope on earnings nights" + (" (PRIMARY)" if sym == "QQQ" else " (descriptive)"), -1)

print("\n" + "=" * 14, "H2: 0DTE era and rest-of-day momentum", "=" * 14)
for sym, d in days.items():
    g = d[d["ok"]].copy()
    g["post"] = (g["date"] >= BREAK_0DTE).astype(int)
    m = hac("lh ~ rod + rod:post + post", g)
    print(f"  {sym}: slope before {m.params['rod']:.4f} (t={m.tvalues['rod']:.2f}), "
          f"after {m.params['rod'] + m.params['rod:post']:.4f}")
    show(m, "rod:post", f"{sym} change after {BREAK_0DTE} (PRIMARY)", -1)

print("\n" + "=" * 14, "H3: monthly option expiration and intraday range", "=" * 14)
months = pd.period_range("2017-01", "2026-10", freq="M")
opex = []
for p in months:
    fridays = pd.date_range(p.start_time, p.end_time, freq="W-FRI")
    f3 = fridays[2]
    i = VALID.searchsorted(f3, side="right") - 1          # third Friday, or prior session if a holiday
    opex.append(VALID[i])
opex = pd.DatetimeIndex(opex).astype("datetime64[ns]")
for sym, d in days.items():
    g = d.dropna(subset=["rel_rng"]).copy()
    g["opex"] = g["date"].isin(opex).astype(int)
    fri = g[(g["date"].dt.dayofweek == 4) | (g["opex"] == 1)]
    m = hac("rel_rng ~ opex", fri)
    pct = (np.exp(m.params["opex"]) - 1) * 100
    print(f"  {sym}: OPEX days n={fri['opex'].sum()}, range vs other Fridays {pct:+.1f}%")
    show(m, "opex", f"{sym} OPEX effect on log relative range (PRIMARY)", -1)
    g["week_after"] = 0
    for e in opex:
        i = VALID.searchsorted(e)
        g.loc[g["date"].isin(VALID[i + 1:i + 6]), "week_after"] = 1
    print(f"  {sym} descriptive: range in the week after OPEX vs other days "
          f"{(np.exp(g.loc[g.week_after == 1, 'rel_rng'].mean() - g.loc[g.week_after == 0, 'rel_rng'].mean()) - 1) * 100:+.1f}%")

print("\n" + "=" * 14, "H4: quarter-end rebalancing (SPY vs IEF)", "=" * 14)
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
r = px.pct_change()
t4 = pd.DataFrame({"w": w * 100, "y": (r["SPY"] - r["IEF"]).shift(-1) * 1e4,
                   "left": px.groupby(ym).cumcount(ascending=False),
                   "qe": np.isin(px.index.month, [3, 6, 9, 12]).astype(int)}).dropna()
end = t4[t4["left"] <= 4]
m = hac("y ~ w", end[end["qe"] == 1])
print(f"  Quarter-end months, last 5 days: n={int(end['qe'].sum())}")
show(m, "w", "Quarter-end slope (PRIMARY)", -1)
m2 = hac("y ~ w", end[end["qe"] == 0])
print(f"  Other months, last 5 days (descriptive): slope={m2.params['w']:.2f}, t={m2.tvalues['w']:.2f}")