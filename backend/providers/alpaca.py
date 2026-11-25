"""Alpaca market data.

Free plans get real-time data only from IEX (a single exchange); consolidated SIP data must be at least 15
minutes old. So: daily bars and anything older than SIP_DELAY come from SIP (the official tape), and the last
SIP_DELAY of an intraday window plus the live last trade come from IEX.
"""

import time
from datetime import date

import httpx
import pandas as pd

from backend.config import alpaca_keys
from backend.providers.base import PRICE_COLUMNS, DataProvider

BASE = "https://data.alpaca.markets/v2/stocks"
SIP_DELAY = pd.Timedelta(minutes=16)  # 15 min rule plus a margin
RETRIES, BACKOFF = 3, 1.0  # on 429: wait 1, 2, 4 seconds (or Retry-After)
RENAME = {"o": "Open", "h": "High", "l": "Low", "c": "Close", "v": "Volume"}


class UpstreamError(RuntimeError):
    """Alpaca failed in a way that isn't 'no such ticker' (outage, auth, rate limit)."""


def alpaca_symbol(ticker: str) -> str:
    return ticker.upper().replace("-", ".")  # Alpaca writes share classes as BRK.B


class AlpacaProvider(DataProvider):
    def __init__(self, client: httpx.Client | None = None):
        key, secret = alpaca_keys()
        self.client = client or httpx.Client(
            headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}, timeout=10
        )

    def _get(self, path: str, params: dict) -> dict | None:
        return self._get_url(f"{BASE}/{path}", params)

    def _get_url(self, url: str, params: dict) -> dict | None:
        # a burst (a page asking for many stocks at once) can hit the plan's request limit: back off and retry
        # instead of turning every figure on the page into n/a
        for attempt in range(RETRIES + 1):
            try:
                r = self.client.get(url, params=params)
            except httpx.HTTPError as e:
                raise UpstreamError(f"market data unavailable: {e}") from e
            if r.status_code != 429 or attempt == RETRIES:
                break
            wait = float(r.headers.get("Retry-After") or 0) or BACKOFF * 2**attempt
            time.sleep(min(wait, 8.0))
        if r.status_code in (400, 404, 422):  # malformed or unknown symbol
            return None
        if r.status_code != 200:
            raise UpstreamError(f"market data error {r.status_code}: {r.text[:200]}")
        return r.json()

    def _bars(self, ticker: str, params: dict) -> pd.DataFrame:
        rows, token = [], None
        while True:
            page = {**params, "limit": 10000, **({"page_token": token} if token else {})}
            body = self._get(f"{alpaca_symbol(ticker)}/bars", page)
            if not body:
                break
            rows += body.get("bars") or []
            token = body.get("next_page_token")
            if not token:
                break
        if not rows:
            return pd.DataFrame(columns=PRICE_COLUMNS, index=pd.DatetimeIndex([], tz="UTC"))
        df = pd.DataFrame(rows).rename(columns=RENAME)
        df.index = pd.to_datetime(df.pop("t"), utc=True)
        return df[PRICE_COLUMNS].astype(float)

    def daily(self, ticker: str, start: date, end: date) -> pd.DataFrame:
        # A bare end date means the end of that day, which can reach into the last 15 minutes that SIP blocks
        day_end = pd.Timestamp(end, tz="America/New_York") + pd.Timedelta(days=1)
        stop = min(day_end, pd.Timestamp.now(tz="UTC") - SIP_DELAY)
        params = {"timeframe": "1Day", "start": start.isoformat(), "end": _iso(stop)}
        df = self._bars(ticker, {**params, "adjustment": "all", "feed": "sip"})
        # daily bars are stamped at midnight New York time
        df.index = pd.DatetimeIndex(df.index.tz_convert("America/New_York").date, name="Date")
        return df[df.index.date <= end].dropna()

    def intraday(self, ticker: str, start: pd.Timestamp, end: pd.Timestamp, minutes: int) -> pd.DataFrame:
        split = pd.Timestamp.now(tz="UTC") - SIP_DELAY
        tf = f"{minutes}Min"
        window = lambda a, b, feed: {"timeframe": tf, "start": _iso(a), "end": _iso(b), "feed": feed}
        parts = []
        if start < min(end, split):
            parts.append(self._bars(ticker, window(start, min(end, split), "sip")))
        if end > max(start, split):
            parts.append(self._bars(ticker, window(max(start, split), end, "iex")))
        parts = [p for p in parts if not p.empty]
        if not parts:
            return pd.DataFrame(columns=PRICE_COLUMNS, index=pd.DatetimeIndex([], tz="UTC"))
        df = pd.concat(parts)
        return df[~df.index.duplicated(keep="first")].sort_index()

    def snapshot(self, ticker: str) -> dict | None:
        body = self._get(f"{alpaca_symbol(ticker)}/snapshot", {"feed": "iex"})
        trade = (body or {}).get("latestTrade")
        if not trade:
            return None
        return {"price": float(trade["p"]), "time": pd.Timestamp(trade["t"]).tz_convert("UTC")}


def _iso(ts: pd.Timestamp) -> str:
    return ts.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
