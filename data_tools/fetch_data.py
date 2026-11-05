from fileinput import filename
import os
import requests
import time
from pathlib import Path
from datetime import date
from dotenv import load_dotenv
import csv

load_dotenv()

SYMBOLS = ["SPY", "QQQ"]
START_YEAR = 2017
END_YEAR = 2026
START_MONTH = 1
END_MONTH = 10

RAW_DIR = Path("data/raw")
RAW_DIR.mkdir(parents=True, exist_ok=True)

URL = "https://data.alpaca.markets/v2/stocks/bars"

HEADERS = {
    "APCA-API-KEY-ID": os.getenv("ALPACA_API_KEY"),
    "APCA-API-SECRET-KEY": os.getenv("ALPACA_API_SECRET")
}

FIELDS = ["t", "o", "h", "l", "c", "v", "n", "vw"]


def next_month(year, month):
    if month == 12:
        return year + 1, 1
    return year, month + 1


def download_month(year, month):
    next_year, next_m = next_month(year, month)

    paths = {
        symbol: RAW_DIR / f"{symbol}_{year}_{month:02d}.csv"
        for symbol in SYMBOLS
    }

    # Only skip when every file for the month exists
    if all(path.exists() for path in paths.values()):
        print(f"Skipping {year}-{month:02d}: already downloaded")
        return

    print(f"\nDownloading {year}-{month:02d}")

    params = {
        "symbols": ",".join(SYMBOLS),
        "timeframe": "1Min",
        "start": date(year, month, 1).isoformat(),
        "end": date(next_year, next_m, 1).isoformat(),
        "feed": "sip",
        "adjustment": "raw",
        "limit": 10000
    }

    # Temporary files protect completed downloads
    temp_paths = {
        symbol: path.with_suffix(".csv.tmp")
        for symbol, path in paths.items()
    }

    files = {}
    counts = {symbol: 0 for symbol in SYMBOLS}

    try:
        writers = {}

        for symbol in SYMBOLS:
            f = open(temp_paths[symbol], "w", newline="", encoding="utf-8")
            files[symbol] = f

            writers[symbol] = csv.DictWriter(f, fieldnames=FIELDS)
            writers[symbol].writeheader()

        page_token = None
        pages = 0

        while True:
            if page_token:
                params["page_token"] = page_token
            else:
                params.pop("page_token", 1)

            # Retry temporary errors and rate limits
            for attempt in range(5):
                try:
                    response = requests.get(
                        URL, headers=HEADERS, params=params, timeout=60
                    )

                    if response.status_code == 429 or response.status_code >= 500:
                        response.raise_for_status()

                    response.raise_for_status()
                    break

                except requests.RequestException:
                    if attempt == 4:
                        raise
                    time.sleep(2 ** attempt + 1)

            result = response.json()
            pages += 1

            for symbol, bars in result.get("bars", {}).items():
                writers[symbol].writerows(bars)
                counts[symbol] += len(bars)

            print(f"Page {pages} downloaded")

            page_token = result.get("next_page_token")
            if not page_token:
                break

    finally:
        for f in files.values():
            f.close()

    # Mark files complete only after all pages succeed
    for symbol in SYMBOLS:
        temp_paths[symbol].replace(paths[symbol])
        print(f"{symbol}: {counts[symbol]} bars saved")


year, month = START_YEAR, START_MONTH

while (year, month) <= (END_YEAR, END_MONTH):
    download_month(year, month)
    year, month = next_month(year, month)

print("\nAll requested months downloaded!")
