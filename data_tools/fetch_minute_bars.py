"""Download raw 1-minute SPY/QQQ bars (consolidated SIP feed, unadjusted) from Alpaca, one CSV per symbol per month.

Needs ALPACA_API_KEY and ALPACA_API_SECRET in .env. Months already on disk are skipped; a month is written to a
temporary file and only renamed once every page has arrived, so an interrupted run never leaves a partial file.

    python -m data_tools.fetch_minute_bars --start 2017-01 --end 2026-10
"""

import argparse
import csv
import os
import time
from datetime import date
from pathlib import Path

import requests
from dotenv import load_dotenv

SYMBOLS = ("SPY", "QQQ")
RAW_DIR = Path("data/raw")
URL = "https://data.alpaca.markets/v2/stocks/bars"
FIELDS = ["t", "o", "h", "l", "c", "v", "n", "vw"]


def months(start: str, end: str):
    y, m = map(int, start.split("-"))
    end_y, end_m = map(int, end.split("-"))
    while (y, m) <= (end_y, end_m):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def get_with_retry(session: requests.Session, params: dict) -> dict:
    for attempt in range(5):
        try:
            r = session.get(URL, params=params, timeout=60)
            r.raise_for_status()
            return r.json()
        except requests.RequestException:
            if attempt == 4:
                raise
            time.sleep(2**attempt + 1)  # back off on rate limits and transient errors
    raise AssertionError("unreachable")


def download_month(session: requests.Session, year: int, month: int) -> None:
    paths = {s: RAW_DIR / f"{s}_{year}_{month:02d}.csv" for s in SYMBOLS}
    if all(p.exists() for p in paths.values()):
        return
    nxt = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    params = {
        "symbols": ",".join(SYMBOLS),
        "timeframe": "1Min",
        "start": date(year, month, 1).isoformat(),
        "end": nxt.isoformat(),
        "feed": "sip",
        "adjustment": "raw",
        "limit": 10000,
    }
    tmp = {s: p.with_suffix(".csv.tmp") for s, p in paths.items()}
    counts = dict.fromkeys(SYMBOLS, 0)
    files = {s: open(tmp[s], "w", newline="", encoding="utf-8") for s in SYMBOLS}  # noqa: SIM115
    try:
        writers = {s: csv.DictWriter(f, fieldnames=FIELDS) for s, f in files.items()}
        for w in writers.values():
            w.writeheader()
        while True:
            page = get_with_retry(session, params)
            for s, bars in page.get("bars", {}).items():
                writers[s].writerows(bars)
                counts[s] += len(bars)
            if not page.get("next_page_token"):
                break
            params["page_token"] = page["next_page_token"]
    finally:
        for f in files.values():
            f.close()
    for s in SYMBOLS:
        tmp[s].replace(paths[s])
    print(f"{year}-{month:02d}: " + ", ".join(f"{s} {n} bars" for s, n in counts.items()))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--start", default="2017-01", help="first month, YYYY-MM")
    ap.add_argument("--end", required=True, help="last month, YYYY-MM")
    args = ap.parse_args()
    load_dotenv()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with requests.Session() as session:
        session.headers.update(
            {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"], "APCA-API-SECRET-KEY": os.environ["ALPACA_API_SECRET"]}
        )
        for y, m in months(args.start, args.end):
            download_month(session, y, m)


if __name__ == "__main__":
    main()
