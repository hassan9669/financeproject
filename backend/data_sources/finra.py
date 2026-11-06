"""Short interest for exchange-listed stocks from FINRA's free consolidated short-interest API (twice monthly)."""

from datetime import date, timedelta

import requests

from backend.providers.alpaca import UpstreamError
from backend.sec import cached

URL = "https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest"
HEADERS = {"User-Agent": "financeproject research client", "Accept": "application/json"}
TTL = 12 * 3600  # new figures land about twice a month, roughly 8 business days after each settlement date
LOOKBACK_DAYS = 75  # covers a late publication plus a skipped cycle


def finra_symbol(ticker: str) -> str:
    """FINRA drops the share-class separator: BRK-B and BRK.B are BRKB."""
    return ticker.strip().upper().replace("-", "").replace(".", "")


def fetch(ticker: str) -> list[dict]:
    end = date.today()
    body = {
        "limit": 50,
        "compareFilters": [{"compareType": "EQUAL", "fieldName": "symbolCode", "fieldValue": finra_symbol(ticker)}],
        "dateRangeFilters": [
            {
                "fieldName": "settlementDate",
                "startDate": (end - timedelta(days=LOOKBACK_DAYS)).isoformat(),
                "endDate": end.isoformat(),
            }
        ],
    }
    try:
        r = requests.post(URL, headers=HEADERS, json=body, timeout=30)
    except requests.RequestException as e:
        raise UpstreamError(f"FINRA unavailable: {e}") from e
    if r.status_code == 204:  # no rows: not exchange-listed, or not reported in the window
        return []
    if r.status_code != 200:
        raise UpstreamError(f"FINRA error {r.status_code}")
    return r.json()


def short_interest(ticker: str) -> dict:
    """Latest reported short position. All fields are None when FINRA has nothing for the ticker."""

    def build():
        rows = fetch(ticker)
        if not rows:
            return {
                "ticker": ticker.upper(),
                "settlement_date": None,
                "shares_short": None,
                "change_pct": None,
                "days_to_cover": None,
            }
        last = max(rows, key=lambda r: r["settlementDate"])
        return {
            "ticker": ticker.upper(),
            "settlement_date": last["settlementDate"],
            "shares_short": last["currentShortPositionQuantity"],
            "change_pct": last["changePercent"],
            "days_to_cover": last["daysToCoverQuantity"],
        }

    return cached(f"finra:short:{finra_symbol(ticker)}", TTL, build)
