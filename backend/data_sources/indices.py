"""S&P 500, Dow 30 and Nasdaq-100 membership, scraped from Wikipedia and stored in Postgres (refreshed weekly)."""

import logging
from datetime import UTC, datetime, timedelta
from io import StringIO

import pandas as pd
import requests

from backend import db

log = logging.getLogger(__name__)

MAX_AGE = timedelta(days=7)
# Wikipedia rejects the default python-requests User-Agent.
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
}
# Display name -> (page URL, id of the members table, ticker column).
SOURCES = {
    "S&P 500": ("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", "constituents", "Symbol"),
    "Dow 30": ("https://en.wikipedia.org/wiki/Dow_Jones_Industrial_Average", "constituents", "Symbol"),
    "Nasdaq-100": ("https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies", "constituents", "Ticker"),
}


def normalize(ticker: str) -> str:
    """One spelling for share classes: BRK-B, BRK.B and brk.b all become BRK.B."""
    return ticker.strip().upper().replace("-", ".")


def fetch(index_name: str) -> list[str]:
    url, table_id, column = SOURCES[index_name]
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    table = pd.read_html(StringIO(resp.text), attrs={"id": table_id})[0]
    tickers = sorted({normalize(str(s)) for s in table[column].dropna()})
    if not tickers:
        raise ValueError(f"no members parsed for {index_name}")
    return tickers


def refresh(index_name: str) -> None:
    """Re-scrape if stored data is missing or older than MAX_AGE. On failure, keep serving the stale list."""
    updated = db.index_updated_at(index_name)
    if updated is not None and datetime.now(UTC) - updated < MAX_AGE:
        return
    try:
        db.replace_index_members(index_name, fetch(index_name))
    except (requests.RequestException, ValueError, KeyError) as e:
        log.warning("index refresh failed for %s: %s", index_name, e)


def indices_for(ticker: str) -> list[str]:
    """Names of the indices containing the ticker, e.g. ["Dow 30", "S&P 500"]; empty if none."""
    for name in SOURCES:
        refresh(name)
    return db.indices_for(normalize(ticker))
