import os
import re
import time
import warnings
import numpy as np
import pandas as pd
import requests
from pathlib import Path
from dotenv import load_dotenv

warnings.filterwarnings("ignore")
load_dotenv()
H = {"APCA-API-KEY-ID": os.getenv("ALPACA_API_KEY"), "APCA-API-SECRET-KEY": os.getenv("ALPACA_API_SECRET")}
TRADING, DATA = "https://paper-api.alpaca.markets/v2", "https://data.alpaca.markets/v2"
START, END = "2016-01-01", "2026-11-01"
BATCH, GAP_DAYS, TOP_N = 100, 30, 150
OK_EXCH = {"NYSE", "NASDAQ", "AMEX", "ARCA"}
SYMBOL_OK = r"^[A-Z]{1,5}(?:\.[A-Z])?$"
NAME_BAD = (r"\b(?:ETF|ETN|FUND|WARRANTS?|RIGHTS?|UNITS?|NOTES?|PREFERRED|DEPOSITARY|PROSHARES|ISHARES|SPDR|"
            r"INVESCO|VANECK|DIREXION|VANGUARD|WISDOMTREE|XTRACKERS|GLOBAL X|FIRST TRUST|SCHWAB|GRAYSCALE|SERIES \d)\b")
EXTRA = ["SIVB", "FRC", "SBNY", "BBBY", "TWTR", "ATVI", "CERN", "XLNX", "WORK", "SPLK"]   # known dead names, in case the list misses them
RAW = Path("stock_daily_raw")
RAW.mkdir(exist_ok=True)


def get(url, **params):
    r = None
    for attempt in range(5):
        r = requests.get(url, headers=H, params=params, timeout=60)
        if r.status_code != 429:
            return r
        time.sleep(2 ** attempt)
    return r


def fetch(symbols):
    out, token = {}, None
    while True:
        p = dict(symbols=",".join(symbols), timeframe="1Day", start=START, end=END,
                 adjustment="all", feed="sip", limit=10000)
        if token:
            p["page_token"] = token
        r = get(f"{DATA}/stocks/bars", **p)
        if r.status_code != 200:
            return None
        js = r.json()
        for sym, rows in (js.get("bars") or {}).items():
            out.setdefault(sym, []).extend(rows)
        token = js.get("next_page_token")
        if not token:
            return out
        time.sleep(0.3)


# 1. the list of symbols
frames = []
for status in ("active", "inactive"):
    r = get(f"{TRADING}/assets", status=status, asset_class="us_equity")
    r.raise_for_status()
    frames.append(pd.DataFrame(r.json()))
assets = pd.concat(frames).drop_duplicates("id")
assets = assets[assets["exchange"].isin(OK_EXCH) & assets["symbol"].str.match(SYMBOL_OK)]
assets = assets[~assets["name"].fillna("").str.contains(NAME_BAD, case=False, regex=True)]
names = dict(zip(assets["symbol"], assets["name"]))
missing = [s for s in EXTRA if s not in names]
symbols = sorted(set(names) | set(EXTRA))
print(f"{len(symbols)} symbols after filters ({len(assets)} from Alpaca's list). "
      f"Known dead names missing from the list: {missing if missing else 'none'}")

# 2. download daily bars in batches (resumable)
n_chunks = (len(symbols) + BATCH - 1) // BATCH
for i in range(0, len(symbols), BATCH):
    f = RAW / f"chunk_{i // BATCH:04d}.parquet"
    if f.exists():
        continue
    batch = symbols[i:i + BATCH]
    out = fetch(batch)
    if out is None:                                  # one bad symbol can fail the whole batch: retry one by one
        out = {}
        for s in batch:
            one = fetch([s])
            if one:
                out.update(one)
            time.sleep(0.3)
    frames = [pd.DataFrame(rows).assign(symbol=sym) for sym, rows in out.items() if rows]
    chunk = pd.concat(frames) if frames else pd.DataFrame(columns=["t", "o", "h", "l", "c", "v", "n", "vw", "symbol"])
    chunk.to_parquet(f)
    print(f"chunk {i // BATCH + 1}/{n_chunks}: {len(chunk)} bars from {chunk['symbol'].nunique()} symbols")
    time.sleep(0.3)

# 3. clean
df = pd.concat([pd.read_parquet(f) for f in sorted(RAW.glob("chunk_*.parquet"))], ignore_index=True)
df = df[df["symbol"].notna()]
df["t"] = pd.to_datetime(df["t"]).dt.tz_convert("America/New_York").dt.normalize().dt.tz_localize(None)
before = len(df)
df = df[df["v"] > 0].sort_values(["symbol", "t"]).reset_index(drop=True)             # rule 1: no zero-volume bars
gap = df.groupby("symbol")["t"].diff().dt.days
seg = (gap > GAP_DAYS).astype(int).groupby(df["symbol"]).cumsum()                       # rule 2: a long gap starts a new instrument
df["instrument"] = df["symbol"] + "#" + seg.astype(str)
df = df[df.groupby("instrument")["t"].transform("size") >= 60].reset_index(drop=True)
df["dv"] = df["c"] * df["v"]
df["dv252"] = df.groupby("instrument")["dv"].transform(lambda s: s.rolling(252, min_periods=200).mean())
df.to_parquet("stock_daily.parquet")
multi = df.groupby("symbol")["instrument"].nunique()
print(f"\n{len(df)} clean daily bars ({before - len(df)} removed), {df['instrument'].nunique()} instruments from "
      f"{df['symbol'].nunique()} symbols")
print(f"Symbols split into more than one instrument by gaps: {int((multi > 1).sum())}, e.g. {list(multi[multi > 1].index[:10])}")

# 4. a universe for each year, chosen only with information from the end of the previous year
END_DATE = df["t"].max()
last = df.groupby("instrument")["t"].max()
rows = []
for year in range(2017, 2027):
    cutoff = pd.Timestamp(f"{year - 1}-12-31")
    snap = df[(df["t"] <= cutoff) & (df["t"] > cutoff - pd.Timedelta(days=10))]
    snap = snap.groupby("instrument").tail(1)
    snap = snap[(snap["c"] >= 5) & snap["dv252"].notna()].nlargest(TOP_N, "dv252")
    for _, r in snap.iterrows():
        rows.append(dict(year=year, instrument=r["instrument"], symbol=r["symbol"], name=names.get(r["symbol"], ""),
                         dollar_volume_m=round(r["dv252"] / 1e6, 1), last_bar=last[r["instrument"]]))
uni = pd.DataFrame(rows)
uni["gone"] = uni["last_bar"] < END_DATE - pd.Timedelta(days=30)
uni.to_csv("universe.csv", index=False)
print("\nUniverse by year (top 150 by trailing dollar volume at the end of the previous year):")
print(uni.groupby("year").agg(names=("instrument", "size"), no_longer_trading=("gone", "sum")).to_string())
print("\nThe 2024 universe, top 25 (check for ETFs or oddities that slipped through):")
print(uni[uni["year"] == 2024].head(25)[["symbol", "name", "dollar_volume_m"]].to_string(index=False))