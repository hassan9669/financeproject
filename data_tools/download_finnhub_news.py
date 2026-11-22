"""Download a year of Finnhub company news (Yahoo, Reuters, CNBC, Seeking Alpha and others, tagged by ticker) for every
stock still listed in the universe (universe.csv). The free tier keeps about a year per ticker, so this is the
headline set for checking the sentiment model on real news rather than press releases.

One parquet per ticker in finnhub_news/; finished tickers are skipped. About 55 calls a minute (the free limit is 60).
A window that comes back near Finnhub's per-call cap is split in half until it does not, so busy names lose nothing.

    python -m data_tools.download_finnhub_news
"""

import os
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

URL = "https://finnhub.io/api/v1/company-news"
OUT = Path("finnhub_news")
DAYS = 365
WINDOW = 7
CAP = 240  # a reply this long may be truncated: split the window
MIN_GAP = 1.1


class Finnhub:
    def __init__(self):
        self.key = os.environ["FINNHUB_API_KEY"]
        self.s = requests.Session()
        self.last = 0.0

    def get(self, symbol: str, start: date, end: date) -> list[dict]:
        for attempt in range(8):
            wait = self.last + MIN_GAP - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self.last = time.monotonic()
            try:
                r = self.s.get(URL, params={"symbol": symbol, "from": start.isoformat(), "to": end.isoformat(),
                                            "token": self.key}, timeout=60)  # fmt: skip
            except requests.RequestException:
                time.sleep(2**attempt)
                continue
            if r.status_code == 429:
                time.sleep(30)
                continue
            if r.status_code >= 500:
                time.sleep(2**attempt)
                continue
            if r.status_code != 200:
                return []
            return r.json() or []
        return []


def window(fh: Finnhub, symbol: str, start: date, end: date) -> list[dict]:
    rows = fh.get(symbol, start, end)
    if len(rows) >= CAP and end > start:
        mid = start + (end - start) / 2
        return window(fh, symbol, start, mid) + window(fh, symbol, mid + timedelta(days=1), end)
    return rows


def ticker(fh: Finnhub, symbol: str) -> pd.DataFrame:
    today = date.today()
    rows = []
    start = today - timedelta(days=DAYS)
    while start <= today:
        end = min(start + timedelta(days=WINDOW - 1), today)
        rows += window(fh, symbol.replace("-", "."), start, end)
        start = end + timedelta(days=1)
    df = pd.DataFrame(
        [
            {
                "id": n["id"],
                "time": datetime.fromtimestamp(n["datetime"], UTC),
                "headline": n.get("headline") or "",
                "summary": n.get("summary") or "",
                "source": n.get("source") or "",
                "related": n.get("related") or "",
                "category": n.get("category") or "",
                "url": n.get("url") or "",
                "ticker": symbol,
            }
            for n in rows
            if n.get("headline") and n.get("datetime")
        ]
    )
    return df.drop_duplicates("id").sort_values("time") if len(df) else df


def main() -> None:
    load_dotenv()
    OUT.mkdir(exist_ok=True)
    uni = pd.read_csv("universe.csv").drop_duplicates("instrument")
    listed = uni[pd.to_datetime(uni["last"]) >= pd.Timestamp.today() - pd.Timedelta(days=60)]
    symbols = sorted(set(listed["symbol"]))
    fh = Finnhub()
    for k, sym in enumerate(symbols):
        path = OUT / f"{sym}.parquet"
        if path.exists():
            continue
        t0 = time.time()
        df = ticker(fh, sym)
        tmp = path.with_suffix(".tmp")
        df.to_parquet(tmp, index=False)
        tmp.replace(path)
        print(f"{k + 1}/{len(symbols)} {sym}: {len(df):,} stories, {time.time() - t0:.0f}s", flush=True)
    print("done")


if __name__ == "__main__":
    main()
