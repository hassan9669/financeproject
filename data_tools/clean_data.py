import pandas as pd
import pandas_market_calendars as mcal
from pathlib import Path

RAW_DIR = Path("data")
CLEAN_DIR = Path("clean_data")
CLEAN_DIR.mkdir(parents=True, exist_ok=True)

# get official nyse trading
nyse = mcal.get_calendar("NYSE")

for month in range(1, 4):
    year = 2025

    schedule = nyse.schedule(
        start_date=f"{year}-{month:02d}-01",
        end_date=f"{year}-{month:02d}-31"
        if month == 1 or month == 3
        else f"{year}-{month:02d}-28"
    )

    for symbol in ["SPY", "QQQ"]:
        filename = RAW_DIR / "raw" / f"{symbol}_{year}_{month:02d}.csv"

        df = pd.read_csv(filename)
        df["t"] = pd.to_datetime(df["t"], utc=True)

        df = df.sort_values("t")
        duplicates = df["t"].duplicated().sum()
        df = df.drop_duplicates(subset="t")

        sessions = []

        for _, session in schedule.iterrows():
            mask = (
                (df["t"] >= session["market_open"]) &
                (df["t"] < session["market_close"])
            )
            sessions.append(df.loc[mask])

        clean = pd.concat(sessions, ignore_index=True)

        expected = sum(
            int(
                (row["market_close"] - row["market_open"])
                .total_seconds() / 60
            )
            for _, row in schedule.iterrows()
        )

        missing = expected - len(clean)

        output = CLEAN_DIR / f"{symbol}_{year}_{month:02d}.parquet"
        clean.to_parquet(output, index=False)

        print(f"{symbol} {year}-{month:02d}")
        print(f"Expected: {expected}")
        print(f"Actual: {len(clean)}")
        print(f"Missing: {missing}")
        print(f"Duplicates removed: {duplicates}\n")
