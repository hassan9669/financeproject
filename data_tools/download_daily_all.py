"""Download split- and dividend-adjusted daily bars from 2016 for every NYSE and Nasdaq listed company into Postgres.

Uses Alpaca's multi-symbol bars endpoint (100 symbols a request, SIP feed, same adjustment as the site) and writes
each symbol's full history with db.replace_history, so the website's daily cache reads it directly. Resumable: a
symbol already stored back to START is skipped. Throttled under the free plan's 200 requests a minute.

    python -m data_tools.download_daily_all            # everything
    python -m data_tools.download_daily_all --limit 300 # a quick sample
"""

import argparse
import time
from datetime import date

import httpx
import pandas as pd

from backend import db, sec
from backend.config import alpaca_keys
from backend.providers.alpaca import RENAME, alpaca_symbol
from backend.providers.base import PRICE_COLUMNS
from backend.providers.calendar import last_finished_session

URL = "https://data.alpaca.markets/v2/stocks/bars"
START = date(2016, 1, 4)
BATCH = 100
MIN_GAP = 60 / 180  # seconds between requests: 180 a minute, under the 200 limit
EXCHANGES = {"NYSE", "NASDAQ"}


class Throttle:
    def __init__(self, gap: float):
        self.gap, self.last = gap, 0.0

    def wait(self):
        pause = self.last + self.gap - time.monotonic()
        if pause > 0:
            time.sleep(pause)
        self.last = time.monotonic()


def listed() -> list[str]:
    rows = sec.company_list()
    return sorted({t for _, _, t, ex in rows if t and (ex or "").upper() in EXCHANGES})


def stored_from() -> dict[str, date]:
    with db.connect() as conn:
        return dict(conn.execute("SELECT symbol, min(date) FROM daily_prices GROUP BY symbol").fetchall())


def fetch(client: httpx.Client, throttle: Throttle, symbols: list[str], start: date = START) -> dict[str, list]:
    # SIP data has to be 15 minutes old on the free plan, so the end is a timestamp, not a date
    end = (pd.Timestamp.now(tz="UTC") - pd.Timedelta(minutes=16)).strftime("%Y-%m-%dT%H:%M:%SZ")
    params = {"symbols": ",".join(alpaca_symbol(s) for s in symbols), "timeframe": "1Day", "start": start.isoformat(),
              "end": end, "adjustment": "all", "feed": "sip", "limit": 10000}  # fmt: skip
    out: dict[str, list] = {}
    token = None
    while True:
        for attempt in range(6):
            throttle.wait()
            r = client.get(URL, params={**params, **({"page_token": token} if token else {})})
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(2**attempt * 5)
                continue
            break
        if r.status_code != 200:
            print(f"  skipped batch {symbols[0]}..{symbols[-1]}: {r.status_code} {r.text[:120]}")
            return out
        body = r.json()
        for sym, bars in (body.get("bars") or {}).items():
            out.setdefault(sym, []).extend(bars)
        token = body.get("next_page_token")
        if not token:
            return out


def frame(bars: list, last: date) -> pd.DataFrame:
    """Bars through the last finished session only: today's bar is still forming until the close settles."""
    df = pd.DataFrame(bars).rename(columns=RENAME)
    df.index = pd.to_datetime(df.pop("t"), utc=True)
    return df[df.index.date <= last][PRICE_COLUMNS].astype(float)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()
    db.init_schema()
    end = last_finished_session(settle=pd.Timedelta(minutes=20))
    have = stored_from()
    todo = [t for t in listed() if not (t in have and have[t] <= START)]
    if args.limit:
        todo = todo[: args.limit]
    print(f"{len(todo)} symbols to download, {START} to {end}")
    key, secret = alpaca_keys()
    client = httpx.Client(headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}, timeout=60)
    throttle = Throttle(MIN_GAP)
    stored = rows = 0
    t0 = time.monotonic()
    for i in range(0, len(todo), BATCH):
        batch = todo[i : i + BATCH]
        by_alpaca = {alpaca_symbol(t): t for t in batch}
        for alp, bars in fetch(client, throttle, batch).items():
            sym = by_alpaca.get(alp)
            df = frame(bars, end) if sym and bars else None
            if df is not None and not df.empty:
                db.replace_history(sym, df)
                stored += 1
                rows += len(df)
        done = min(i + BATCH, len(todo))
        rate = done / max(time.monotonic() - t0, 1)
        left = (len(todo) - done) / rate / 60
        print(f"{done}/{len(todo)} symbols, {stored} stored, {rows:,} rows, ~{left:.0f} min left", flush=True)
    db.close_pool()


if __name__ == "__main__":
    main()
