"""S&P 500, Dow 30 and Nasdaq-100 membership from the index funds and the index owner, stored in Postgres weekly.

S&P 500 and Dow 30 come from State Street's daily SPY and DIA holdings files, Nasdaq-100 from Nasdaq's own list.
The SPDR files also carry each holding's CUSIP, which the 13F loader uses to map filings to tickers.
"""

import logging
import re
from datetime import UTC, datetime, timedelta
from io import BytesIO

import pandas as pd
import requests

from backend import db

log = logging.getLogger(__name__)

MAX_AGE = timedelta(days=7)
# Both sites reject the default python-requests User-Agent.
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
}
SPDR_URL = (
    "https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/holdings-daily-us-en-{}.xlsx"
)
NASDAQ100_URL = "https://api.nasdaq.com/api/quote/list-type/nasdaq100"
SOURCES = {"S&P 500": "spy", "Dow 30": "dia", "Nasdaq-100": None}  # display name -> SPDR fund (None: Nasdaq list)
TICKER = re.compile(r"^[A-Z][A-Z0-9.]{0,9}$")
CUSIP = re.compile(r"^[0-9A-Z]{9}$")


def normalize(ticker: str) -> str:
    """One spelling for share classes: BRK-B, BRK.B and brk.b all become BRK.B."""
    return ticker.strip().upper().replace("-", ".").replace("/", ".")


def parse_spdr(content: bytes) -> pd.DataFrame:
    """Rows of a SPDR daily holdings file as columns ticker, cusip, name (stocks only, cash lines dropped)."""
    raw = pd.read_excel(BytesIO(content), header=None, dtype=str)
    head = raw.index[raw[0].astype(str).str.strip() == "Name"]
    if head.empty:
        raise ValueError("SPDR holdings file has no header row")
    df = raw.iloc[head[0] + 1 :, :3].set_axis(["name", "ticker", "cusip"], axis=1).dropna(subset=["ticker"])
    df["ticker"] = df["ticker"].map(normalize)
    df["cusip"] = df["cusip"].fillna("").str.strip().str.upper()
    return df[df["ticker"].str.match(TICKER) & df["cusip"].str.match(CUSIP)].reset_index(drop=True)


def spdr_holdings(fund: str) -> pd.DataFrame:
    resp = requests.get(SPDR_URL.format(fund), headers=HEADERS, timeout=30)
    resp.raise_for_status()
    return parse_spdr(resp.content)


def fetch(index_name: str) -> list[str]:
    fund = SOURCES[index_name]
    if fund:
        tickers = set(spdr_holdings(fund)["ticker"])
    else:
        resp = requests.get(NASDAQ100_URL, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        tickers = {normalize(r["symbol"]) for r in resp.json()["data"]["data"]["rows"]}
    if len(tickers) < 25:  # every index here has at least 30 members; fewer means a broken file
        raise ValueError(f"only {len(tickers)} members parsed for {index_name}")
    return sorted(tickers)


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
