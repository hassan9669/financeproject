import re
import os
import time
import requests
import pandas as pd
from dotenv import load_dotenv

load_dotenv()
H = {"APCA-API-KEY-ID": os.getenv("ALPACA_API_KEY"), "APCA-API-SECRET-KEY": os.getenv("ALPACA_API_SECRET")}
TRADING = "https://paper-api.alpaca.markets/v2"
OK_EXCH = {"NYSE", "NASDAQ", "AMEX", "ARCA"}
NAME_BAD = (r"\b(?:ETF|ETN|FUND|WARRANTS?|RIGHTS?|UNITS?|NOTES?|PREFERRED|DEPOSITARY|PROSHARES|ISHARES|SPDR|"
            r"INVESCO|VANECK|DIREXION|VANGUARD|WISDOMTREE|XTRACKERS|GLOBAL X|FIRST TRUST|SCHWAB|GRAYSCALE|SERIES \d)\b")

df = pd.read_parquet("stock_daily.parquet", columns=["symbol", "instrument", "t", "c", "v", "dv"])
uni = pd.read_csv("universe.csv", parse_dates=["last_bar"])

print("PART 1: what does the assets endpoint say about the known dead names, and which of my filters drops them?")
for s in ["SIVB", "FRC", "SBNY", "BBBY", "TWTR", "ATVI", "SPLK", "CERN", "XLNX", "WORK"]:
    r = requests.get(f"{TRADING}/assets/{s}", headers=H, timeout=60)
    if r.status_code != 200:
        print(f"  {s}: HTTP {r.status_code} (no asset record)")
    else:
        a = r.json()
        if a.get("exchange") not in OK_EXCH:
            why = "dropped by the exchange filter"
        elif re.search(NAME_BAD, a.get("name") or "", re.I):
            why = "dropped by the name filter"
        else:
            why = "passes my filters"
        print(f"  {s}: exchange {a.get('exchange')}, status {a.get('status')}, name {a.get('name')} -> {why}")
    time.sleep(0.3)

# the years are my recollection of when each deal closed
KNOWN = {"RAI": 2017, "TWX": 2018, "MON": 2018, "AET": 2018, "ESRX": 2018, "CELG": 2019, "APC": 2019, "AGN": 2020,
         "CTLT": 2024, "HES": 2025, "DFS": 2025, "JNPR": 2025, "ANSS": 2025, "WBA": 2025}
print("\nPART 2: well-known acquisitions: are they in the downloaded data, and in the universe?")
for s, yr in KNOWN.items():
    d = df[df["symbol"] == s]
    if d.empty:
        print(f"  {s}: NOT in the downloaded data (expected to end around {yr})")
        continue
    ys = sorted(uni.loc[uni["symbol"] == s, "year"].tolist())
    print(f"  {s}: {len(d)} bars, {d['t'].min().date()} to {d['t'].max().date()} (expected end around {yr}); "
          f"in the universe in: {ys if ys else 'no year'}")

for y in (2017, 2020):
    g = uni[(uni["year"] == y) & uni["gone"]]
    print(f"\nPART 3: universe {y}, names that no longer trade ({len(g)}):")
    print(g.assign(last_bar=g["last_bar"].dt.date)[["symbol", "name", "last_bar"]].to_string(index=False))

print("\nPART 4: the BRK.A oddity, last quarter of 2023")
b = df[df["symbol"].isin(["BRK.A", "BRK.B"]) & (df["t"] >= "2023-10-01") & (df["t"] <= "2023-12-31")]
print(b.groupby("symbol").agg(avg_close=("c", "mean"), avg_shares=("v", "mean"),
                              avg_dollar_volume_millions=("dv", lambda s: s.mean() / 1e6)).round(1).to_string())