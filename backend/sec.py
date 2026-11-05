"""SEC EDGAR client: company list, filing index, XBRL company facts and Form 4 documents. Free, official, no key.

The SEC allows 10 requests a second and asks clients to identify themselves (SEC_USER_AGENT in .env).
Everything is cached twice: in memory for speed and in Postgres so restarts don't refetch.
"""

import os
import threading
import time

import httpx

from backend import config, db  # noqa: F401  (config loads .env)
from backend.providers.alpaca import UpstreamError
from backend.providers.cached import TTLCache

MIN_INTERVAL = 0.12  # seconds between requests: about 8 a second, under the SEC's 10

_mem = TTLCache(256)
_lock = threading.Lock()
_last = 0.0
_client: httpx.Client | None = None


def _http() -> httpx.Client:
    global _client
    if _client is None:
        ua = os.environ.get("SEC_USER_AGENT") or "ExpectedMove stock app (set SEC_USER_AGENT)"
        _client = httpx.Client(headers={"User-Agent": ua, "Accept-Encoding": "gzip"}, timeout=30)
    return _client


def fetch(url: str) -> httpx.Response | None:
    """GET with the SEC rate limit. None for a missing document."""
    global _last
    with _lock:
        wait = _last + MIN_INTERVAL - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last = time.monotonic()
    try:
        r = _http().get(url)
    except httpx.HTTPError as e:
        raise UpstreamError(f"SEC EDGAR unavailable: {e}") from e
    if r.status_code == 404:
        return None
    if r.status_code != 200:
        raise UpstreamError(f"SEC EDGAR error {r.status_code}")
    return r


def cached(key: str, ttl: float, build, mem_ttl: float = 300):
    """Memory, then Postgres, then build(). build() returns JSON-able data."""

    def from_db():
        hit = db.cache_get(key)
        if hit is not None:
            return hit
        value = build()
        db.cache_put(key, value, ttl)
        return value

    return _mem.get(key, from_db, lambda _: min(ttl, mem_ttl))


def archive_url(cik: int, accession: str, document: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{document}"


# ---- the raw sources ------------------------------------------------------------------------------------


def company_list() -> list[list]:
    """[[cik, name, ticker, exchange], ...] for every SEC-registered company with a ticker."""

    def build():
        r = fetch("https://www.sec.gov/files/company_tickers_exchange.json")
        return r.json()["data"] if r else []

    return cached("sec:tickers", 24 * 3600, build, mem_ttl=3600)


def submissions(cik: int) -> dict:
    """Profile fields plus the recent filing index (up to ~1,000 filings), as a list of dicts."""

    def build():
        r = fetch(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
        if not r:
            return {}
        js = r.json()
        rec = js["filings"]["recent"]
        cols = ("form", "filingDate", "reportDate", "acceptanceDateTime", "accessionNumber", "primaryDocument",
                "primaryDocDescription", "items")  # fmt: skip
        filings = [dict(zip(cols, row, strict=True)) for row in zip(*(rec[c] for c in cols), strict=True)]
        profile = {k: js.get(k) for k in ("name", "sic", "sicDescription", "exchanges", "tickers", "fiscalYearEnd",
                                          "stateOfIncorporation", "website", "category")}  # fmt: skip
        return {"profile": profile, "filings": filings}

    return cached(f"sec:subm:{cik}", 15 * 60, build)


def company_facts(cik: int) -> dict | None:
    """The raw XBRL company facts (several MB; callers cache what they derive from it, not this)."""
    r = fetch(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
    return r.json() if r else None
