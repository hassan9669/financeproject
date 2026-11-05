import time
import numpy as np
import pandas as pd
import requests
import yfinance as yf
import statsmodels.api as sm
import pandas_market_calendars as mcal

TICKERS = ["AAPL", "MSFT", "AMZN", "NVDA", "GOOGL", "META", "TSLA", "JPM", "XOM", "JNJ",
           "PG", "KO", "WMT", "UNH", "HD", "BA", "NFLX", "AMD", "INTC", "DIS"]
START, START_OOS, REFIT = "2015-01-01", "2019-01-01", 21
UA = {"User-Agent": "Hassan Research your_email@example.com"}   # SEC requires name + email
VALID = mcal.get_calendar("NYSE").valid_days("2014-12-01", "2026-12-31").tz_localize(None)

def load(tk):
    df = yf.download(tk, start=START, auto_adjust=True, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df[["Open", "High", "Low", "Close"]].dropna()
    df.index = pd.to_datetime(df.index).tz_localize(None)
    pc = df["Close"].shift(1)
    ron = np.log(df["Open"] / pc)
    gk = ron ** 2 + 0.5 * np.log(df["High"] / df["Low"]) ** 2 \
        - (2 * np.log(2) - 1) * np.log(df["Close"] / df["Open"]) ** 2     # Garman-Klass + overnight
    return pd.DataFrame({"gk": gk, "ret": np.log(df["Close"] / pc)}).dropna()

def to_session(ts):
    hr = ts.hour + ts.minute / 60
    day = ts.normalize()
    i = VALID.searchsorted(day, side="right") if hr >= 16 else VALID.searchsorted(day)
    return VALID[i] if i < len(VALID) else pd.NaT       # after close -> next session; otherwise same day

def earnings_days(cik):
    js = requests.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers=UA, timeout=30).json()
    frames = [pd.DataFrame(js["filings"]["recent"])]
    for extra in js["filings"].get("files", []):
        time.sleep(0.2)
        frames.append(pd.DataFrame(requests.get("https://data.sec.gov/submissions/" + extra["name"],
                                                headers=UA, timeout=30).json()))
    fl = pd.concat(frames, ignore_index=True)
    fl = fl[(fl["form"] == "8-K") & fl["items"].fillna("").str.contains("2.02")]
    ts = pd.to_datetime(fl["acceptanceDateTime"].str[:19])
    if (ts.dt.hour + ts.dt.minute / 60).median() > 18:          # stored as UTC: convert to Eastern
        ts = ts.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None)
    return pd.DatetimeIndex(ts.map(to_session).dropna().unique())

def har(d, h):
    lg = np.log(d["gk"].clip(lower=1e-10))
    X = pd.DataFrame({"d": lg, "w": lg.rolling(5).mean(), "m": lg.rolling(22).mean()}).shift(1)
    y = np.log(d["gk"].rolling(h).mean().shift(-(h - 1)).clip(lower=1e-10))   # mean variance over t..t+h-1
    out = pd.Series(np.nan, index=d.index)
    start = int(np.searchsorted(d.index, pd.Timestamp(START_OOS)))
    for s in range(start, len(d), REFIT):
        e = min(s + REFIT, len(d))
        tr = X.iloc[:s - h + 1].assign(y=y).dropna()              # targets fully observed before s
        m = sm.OLS(tr["y"], sm.add_constant(tr[["d", "w", "m"]])).fit()
        pred = m.predict(sm.add_constant(X.iloc[s:e], has_constant="add"))
        out.iloc[s:e] = h * np.exp(pred + 0.5 * m.mse_resid)
    return out

def hac_t(x):
    return sm.OLS(np.asarray(x), np.ones(len(x))).fit(cov_type="HAC", cov_kwds={"maxlags": 5}).tvalues[0]

t2c = {v["ticker"]: v["cik_str"] for v in
       requests.get("https://www.sec.gov/files/company_tickers.json", headers=UA, timeout=30).json().values()}
rows, pooled = [], []
for tk in TICKERS:
    d = load(tk)
    E = earnings_days(t2c[tk])
    time.sleep(0.2)
    r2 = d["ret"] ** 2
    f = pd.DataFrame({"hist20": r2.rolling(20).mean().shift(1),
                      "ewma": r2.ewm(alpha=0.06, adjust=False).mean().shift(1),
                      "har": har(d, 1), "har5": har(d, 5)})
    d["earn"] = d.index.isin(E)
    past_e = r2[d["earn"]]
    d["earn_sd"] = np.sqrt(past_e.rolling(8, min_periods=4).mean().shift(1)).reindex(d.index)  # past events only
    d["r5"] = d["ret"].rolling(5).sum().shift(-4)
    d["earn5"] = d["earn"].astype(int).rolling(5).sum().shift(-4) > 0
    oos = (d.index >= START_OOS) & f.notna().all(axis=1) & (r2 > 0)
    g, fo = d[oos], f[oos]
    loss = {m: g["ret"] ** 2 / fo[m] + np.log(fo[m]) for m in ["hist20", "ewma", "har"]}  # QLIKE up to a constant
    ne, ea = ~g["earn"], g["earn"]
    sd = np.sqrt(fo["har"])
    cov = lambda mask, s, k: np.mean(np.abs(g["ret"][mask]) <= k * s[mask]) if mask.any() else np.nan
    e_ok = ea & g["earn_sd"].notna()
    w5 = g["r5"].notna() & ~g["earn5"]
    row = dict(ticker=tk, days=len(g), earn_days=int(ea.sum()),
               ewma_t=hac_t(loss["ewma"] - loss["hist20"]), har_t=hac_t(loss["har"] - loss["hist20"]),
               cov68=cov(ne, sd, 1), cov95=cov(ne, sd, 1.96),
               earn_cov95_har=cov(ea, sd, 1.96), earn_cov95_band=cov(e_ok, g["earn_sd"], 1.96),
               week_cov68=np.mean(np.abs(g["r5"][w5]) <= np.sqrt(fo["har5"][w5])),
               week_cov95=np.mean(np.abs(g["r5"][w5]) <= 1.96 * np.sqrt(fo["har5"][w5])))
    rows.append(row)
    pooled.append(pd.DataFrame({
        "date": g.index, "ticker": tk,
        "z": (g["ret"] / sd).to_numpy(), "earn": g["earn"].to_numpy(bool),
        "z_earn": (g["ret"] / g["earn_sd"]).to_numpy(),
        "z5": (g["r5"] / np.sqrt(fo["har5"])).to_numpy(), "earn5": g["earn5"].to_numpy(bool)}))
    print(f"{tk} done: {len(g)} days, {int(ea.sum())} earnings days")

res = pd.DataFrame(rows).set_index("ticker")
print("\n" + res.round(2).to_string())
beats = (res["har_t"] < -2).sum()
print(f"\nHAR beats the 20-day baseline (DM t < -2) on {beats} of {len(res)} stocks")
print(f"Average coverage, non-earnings days: 1 sd {res['cov68'].mean():.1%} (68% target), "
      f"1.96 sd {res['cov95'].mean():.1%} (95% target)")
print(f"Earnings days, 1.96 sd: HAR band {res['earn_cov95_har'].mean():.1%}, "
      f"past-earnings band {res['earn_cov95_band'].mean():.1%} (95% target)")
print(f"Weekly band (windows without earnings): 1 sd {res['week_cov68'].mean():.1%}, 1.96 sd {res['week_cov95'].mean():.1%}")
ok = beats >= 15 and abs(res['cov68'].mean() - 0.68) <= 0.03 and abs(res['cov95'].mean() - 0.95) <= 0.03
print(f"LAUNCH BAR (beats baseline on 15+ stocks and coverage within 3 points): {'MET' if ok else 'NOT MET'}")

P = pd.concat(pooled, ignore_index=True)
cal, test = P[P["date"] < "2023-01-01"], P[P["date"] >= "2023-01-01"]
checks = [("daily", "z", lambda x: ~x["earn"], (0.68, 0.95)),
          ("weekly", "z5", lambda x: ~x["earn5"] & x["z5"].notna(), (0.68, 0.95)),
          ("earnings", "z_earn", lambda x: x["earn"] & x["z_earn"].notna(), (0.95,))]
all_ok = True
print("\nCalibration: multipliers fit on 2019-2022, tested on 2023-2026")
for label, col, mask, qs in checks:
    zc, zt = cal.loc[mask(cal), col].abs(), test.loc[mask(test), col].abs()
    for q in qs:
        k = np.nanquantile(zc, q)
        cov = np.mean(zt <= k)
        ok = abs(cov - q) <= 0.03
        all_ok &= ok
        print(f"  {label} {q:.0%} band: multiplier {k:.2f} (textbook {1.0 if q == 0.68 else 1.96}), "
              f"test coverage {cov:.1%} on {len(zt)} obs -> {'OK' if ok else 'OFF'}")
print(f"CALIBRATED LAUNCH BAR: {'MET' if all_ok else 'NOT MET'}")