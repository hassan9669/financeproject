import pandas as pd
import pandas_market_calendars as mcal
from pathlib import Path

RAW_DIR = Path("data/raw")
CLEAN_DIR = Path("clean_data")
CLEAN_DIR.mkdir(parents=True, exist_ok=True)
nyse = mcal.get_calendar("NYSE")

for sym in ["SPY", "QQQ"]:
    for y in range(2017, 2027):
        for m in range(1, 13):
            if (y, m) > (2026, 10):
                continue
            df = pd.read_csv(RAW_DIR / f"{sym}_{y}_{m:02d}.csv")
            df["t"] = pd.to_datetime(df["t"], utc=True)
            df = df.sort_values("t").drop_duplicates(subset="t")

            start = pd.Timestamp(y, m, 1)
            sched = nyse.schedule(start, start + pd.offsets.MonthEnd(0))

            parts = []
            for day, s in sched.iterrows():
                part = df[(df["t"] >= s["market_open"]) & (df["t"] < s["market_close"])].copy()
                part["date"] = day.date()
                parts.append(part)
            clean = pd.concat(parts, ignore_index=True)
            clean.to_parquet(CLEAN_DIR / f"{sym}_{y}_{m:02d}.parquet", index=False)
        print(f"{sym} {y} done")