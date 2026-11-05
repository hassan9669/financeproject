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


def daily_bars(symbol, start="2016-01-01", end="2026-11-01"):
    rows, token = [], None
    while True:
        p = dict(timeframe="1Day", start=start, end=end, adjustment="all", feed="sip", limit=10000)
        if token:
            p["page_token"] = token
        r = get(f"{DATA}/stocks/{symbol}/bars", **p)
        if r.status_code != 200:
            return None, f"HTTP {r.status_code}"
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


r = get(f"{TRADING}/assets", status="inactive", asset_class="us_equity")
if r.status_code != 200:
    raise SystemExit(f"assets request failed: {r.status_code} {r.text[:200]}")
assets = pd.DataFrame(r.json())
print(f"Inactive US equities listed by Alpaca: {len(assets)}")
print(assets["exchange"].value_counts().to_string())

# The month is my recollection of when each was delisted; the script reports what Alpaca actually returns.
KNOWN = {"SIVB": "2023-03", "FRC": "2023-05", "SBNY": "2023-03", "BBBY": "2023-05", "TWTR": "2022-10",
         "ATVI": "2023-10", "CERN": "2022-06", "XLNX": "2022-02", "WORK": "2021-07", "SPLK": "2024-03"}
print("\nKnown delistings:")
for sym, when in KNOWN.items():
    a = get(f"{TRADING}/assets/{sym}")
    status = a.json().get("status") if a.status_code == 200 else f"HTTP {a.status_code}"
    df, msg = daily_bars(sym)
    if df is None:
        print(f"  {sym}: asset status {status}; daily bars: {msg}")
    else:
        print(f"  {sym}: asset status {status}; {len(df)} daily bars, {df['t'].iloc[0].date()} to "
              f"{df['t'].iloc[-1].date()} (expected last trade around {when}), last close {df['c'].iloc[-1]}")
    time.sleep(0.3)

major = assets[assets["exchange"].isin(["NYSE", "NASDAQ", "AMEX", "ARCA"])]
print(f"\nRandom sample of inactive symbols on major exchanges (of {len(major)}):")
if len(major) == 0:
    print("  none listed on major exchanges")
else:
    sample = major.sample(min(60, len(major)), random_state=0)
    got, last_years, failures = 0, [], []
    for sym in sample["symbol"]:
        df, msg = daily_bars(sym)
        if df is None:
            failures.append(msg)
        else:
            got += 1
            last_years.append(df["t"].iloc[-1].year)
        time.sleep(0.3)
    print(f"  {got} of {len(sample)} return daily bars ({got / len(sample):.0%})")
    if failures:
        print("  failures:", pd.Series(failures).value_counts().to_dict())
    print("  year of the last bar:", pd.Series(last_years).value_counts().sort_index().to_dict())