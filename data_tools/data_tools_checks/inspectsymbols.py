import os
import time
import requests
import pandas as pd
from dotenv import load_dotenv

load_dotenv()
H = {"APCA-API-KEY-ID": os.getenv("ALPACA_API_KEY"), "APCA-API-SECRET-KEY": os.getenv("ALPACA_API_SECRET")}
TRADING, DATA = "https://paper-api.alpaca.markets/v2", "https://data.alpaca.markets/v2"


def get(url, **params):
    r = None
    for attempt in range(5):
        r = requests.get(url, headers=H, params=params, timeout=60)
        if r.status_code != 429:
            return r
        time.sleep(2 ** attempt)
    return r


def bars(symbol, timeframe, start, end):
    rows, token = [], None
    while True:
        p = dict(timeframe=timeframe, start=start, end=end, adjustment="all", feed="sip", limit=10000)
        if token:
            p["page_token"] = token
        r = get(f"{DATA}/stocks/{symbol}/bars", **p)
        if r.status_code != 200:
            return None, f"HTTP {r.status_code}: {r.text[:150]}"
        js = r.json()
        rows += js.get("bars") or []
        token = js.get("next_page_token")
        if not token:
            break
    if not rows:
        return None, "no bars"
    df = pd.DataFrame(rows)
    df["t"] = pd.to_datetime(df["t"])
    return df, "ok"


print("PART 1: gaps and late bars (TWTR is the clean control)")
for sym, expected in [("SBNY", "2023-03-28"), ("BBBY", "2023-05-28"), ("TWTR", "2022-10-28")]:
    df, msg = bars(sym, "1Day", "2016-01-01", "2026-11-01")
    gaps = df["t"].diff().dt.days
    big = pd.DataFrame({"bar_date": df.loc[gaps > 20, "t"].dt.date, "days_since_previous_bar": gaps[gaps > 20]})
    after = df[df["t"] > pd.Timestamp(expected, tz="UTC")]
    print(f"\n{sym}: {len(df)} bars, {len(after)} of them after {expected}")
    print("  gaps longer than 20 calendar days:", "none" if big.empty else "")
    if not big.empty:
        print(big.to_string(index=False))
    if len(after):
        print("  first and last bars after that date (close, volume):")
        print(after[["t", "c", "v"]].head(3).to_string(index=False))
        print(after[["t", "c", "v"]].tail(3).to_string(index=False))
    time.sleep(0.3)

print("\nPART 2: symbols that failed in the random sample of inactive names")
r = get(f"{TRADING}/assets", status="inactive", asset_class="us_equity")
assets = pd.DataFrame(r.json())
major = assets[assets["exchange"].isin(["NYSE", "NASDAQ", "AMEX", "ARCA"])]
for _, row in major.sample(60, random_state=0).iterrows():
    df, msg = bars(row["symbol"], "1Day", "2016-01-01", "2026-11-01")
    if df is None:
        print(f"  {row['symbol']:10s} {row['exchange']:7s} {str(row['name'])[:38]:38s} {msg}")
    time.sleep(0.3)

print("\nPART 3: do 5-minute bars exist for dead tickers?")
for sym, s, e in [("SIVB", "2022-01-01", "2022-12-31"), ("TWTR", "2022-01-01", "2022-10-31"),
                  ("CERN", "2021-01-01", "2021-12-31")]:
    df, msg = bars(sym, "5Min", s, e)
    if df is None:
        print(f"  {sym}: {msg}")
    else:
        per_day = df.groupby(df["t"].dt.date).size()
        print(f"  {sym} {s} to {e}: {len(df)} bars over {len(per_day)} days, median {per_day.median():.0f} per day "
              f"(a regular session is 78; extended hours add more)")
    time.sleep(0.3)