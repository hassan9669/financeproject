"""Download every Benzinga news item Alpaca has (headline, summary, tickers, timestamps), one parquet per month in
news_archive/. Alpaca's news history on this plan starts at the end of April 2026 (older queries return nothing), so
run this regularly: the archive only grows forward. Unfiltered by ticker on purpose: stories keep the ticker of their
day (FB before META), so a filtered pull would silently lose renamed and delisted companies. Finished months are
skipped and a month is written under a temporary name first, so an interrupted run resumes where it stopped. The
current month is always refetched.

Needs ALPACA_API_KEY and ALPACA_API_SECRET in .env.

    python -m data_tools.download_news                 # 2026-04 (where Alpaca's history starts) to this month
"""

import argparse
import os
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

URL = "https://data.alpaca.markets/v1beta1/news"
OUT = Path("news_archive")
MIN_GAP = 0.32  # seconds between requests: under Alpaca's 200 a minute


def months(start: str):
    y, m = map(int, start.split("-"))
    today = date.today()
    while (y, m) <= (today.year, today.month):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


class Client:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update(
            {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"], "APCA-API-SECRET-KEY": os.environ["ALPACA_API_SECRET"]}
        )
        self.last = 0.0

    def get(self, params: dict) -> dict:
        for attempt in range(8):
            wait = self.last + MIN_GAP - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self.last = time.monotonic()
            try:
                r = self.s.get(URL, params=params, timeout=60)
            except requests.RequestException:
                time.sleep(2**attempt)
                continue
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(float(r.headers.get("Retry-After", 2**attempt)))
                continue
            r.raise_for_status()
            return r.json()
        raise RuntimeError(f"giving up after retries: {params.get('start')}")


def fetch_month(client: Client, y: int, m: int) -> pd.DataFrame:
    start = datetime(y, m, 1, tzinfo=UTC)
    end = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=UTC)
    end = min(end, datetime.now(UTC) - timedelta(minutes=20))
    params = {
        "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "limit": 50,
        "sort": "asc",
        "include_content": "false",
    }
    rows = []
    while True:
        page = client.get(params)
        for n in page.get("news", []):
            rows.append(
                {
                    "id": n["id"],
                    "created_at": n["created_at"],
                    "updated_at": n.get("updated_at"),
                    "headline": n.get("headline") or "",
                    "summary": n.get("summary") or "",
                    "symbols": ",".join(n.get("symbols") or []),
                    "source": n.get("source") or "",
                    "author": n.get("author") or "",
                    "url": n.get("url") or "",
                }
            )
        token = page.get("next_page_token")
        if not token:
            break
        params["page_token"] = token
    df = pd.DataFrame(rows)
    if len(df):
        df["created_at"] = pd.to_datetime(df["created_at"], utc=True)
        df["updated_at"] = pd.to_datetime(df["updated_at"], utc=True, errors="coerce")
        df = df.drop_duplicates("id").sort_values("created_at")
    return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2026-04")
    args = ap.parse_args()
    load_dotenv()
    OUT.mkdir(exist_ok=True)
    client = Client()
    this_month = (date.today().year, date.today().month)
    total = 0
    for y, m in months(args.start):
        path = OUT / f"{y}-{m:02d}.parquet"
        if path.exists() and (y, m) != this_month:
            continue
        t0 = time.time()
        df = fetch_month(client, y, m)
        tmp = path.with_suffix(".tmp")
        df.to_parquet(tmp, index=False)
        tmp.replace(path)
        total += len(df)
        print(f"{y}-{m:02d}: {len(df):,} stories, {time.time() - t0:.0f}s", flush=True)
    print(f"done, {total:,} stories fetched this run")


if __name__ == "__main__":
    main()
