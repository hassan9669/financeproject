"""Turn raw monthly CSVs into regular-session parquet files: UTC timestamps, de-duplicated, only bars inside the
official NYSE session (holidays and early closes from the exchange calendar), tagged with their session date.

    python -m data_tools.clean_minute_bars
"""

from pathlib import Path

import pandas as pd
import pandas_market_calendars as mcal

RAW_DIR = Path("data/raw")
CLEAN_DIR = Path("clean_data")
NYSE = mcal.get_calendar("NYSE")


def clean_month(raw: Path) -> pd.DataFrame:
    df = pd.read_csv(raw)
    df["t"] = pd.to_datetime(df["t"], utc=True)
    df = df.sort_values("t").drop_duplicates(subset="t")
    _, y, m = raw.stem.split("_")
    start = pd.Timestamp(int(y), int(m), 1)
    sched = NYSE.schedule(start, start + pd.offsets.MonthEnd(0))
    parts = []
    for day, s in sched.iterrows():
        part = df[(df["t"] >= s["market_open"]) & (df["t"] < s["market_close"])].copy()
        part["date"] = day.date()
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


def main() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    raws = sorted(RAW_DIR.glob("*_*_*.csv"))
    for raw in raws:
        out = CLEAN_DIR / f"{raw.stem}.parquet"
        if not out.exists() or out.stat().st_mtime < raw.stat().st_mtime:
            clean_month(raw).to_parquet(out, index=False)
    print(f"{len(raws)} months cleaned into {CLEAN_DIR}/")


if __name__ == "__main__":
    main()
