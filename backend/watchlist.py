"""One row per stock for the watchlist and the list pages (most traded, earnings): price, today's move, the model's
expected move, the next earnings date and the earnings-day band, gathered in one call. Each stock and each source
fails on its own, so one bad ticker never empties the list."""

import contextlib
import math
from concurrent.futures import ThreadPoolExecutor

from backend import fundamentals, market
from backend.data_sources import finnhub
from backend.providers.alpaca import UpstreamError

MAX_TICKERS = 25
KNOWN_FAILURES = (market.UnknownTicker, ValueError, LookupError, UpstreamError)


def _row(md, ticker: str) -> dict:
    row = {"ticker": ticker}
    try:
        q = market.quote(md, ticker)
    except KNOWN_FAILURES as e:
        return row | {"error": str(e)}
    row |= {"price": q["price"], "change_pct": q["change_pct"], "status": q["status"], "session": q["session"]}

    # the 68% half-width over the range's middle: the same expected move the stock page headline shows
    try:
        b = market.bands(md, ticker)
        lo, hi = b["1d"]["68"]
        row |= {
            "expected_move": (hi - lo) / (hi + lo),
            "forecast_session": b["sessions"][0],
            "range68": [lo, hi],  # in dollars, for alerts on leaving the range
            "range95": list(b["1d"]["95"]),
        }
    except KNOWN_FAILURES:
        row |= {"expected_move": None, "forecast_session": None, "range68": None, "range95": None}

    # the same half-width for the session the quote is about: once it has closed, the forecast above is for the next one
    row["usual_move"] = row["expected_move"] if row["forecast_session"] == q["session"] else None
    if row["usual_move"] is None:
        with contextlib.suppress(*KNOWN_FAILURES):
            last = market.record(md, ticker)["days"][-1]
            row["usual_move"] = math.tanh(last["h68"]) if last["d"] == q["session"] else None

    # next earnings: the confirmed calendar date first, else the estimate from last year's release dates
    confirmed = None
    with contextlib.suppress(*KNOWN_FAILURES):
        confirmed = (finnhub.analyst(ticker).get("next") or {}).get("date")
    history = {}
    with contextlib.suppress(*KNOWN_FAILURES):
        history = fundamentals.earnings(ticker, md)
    estimate = (history.get("next") or {}).get("date")
    row |= {
        "next_earnings": confirmed or estimate,
        "earnings_estimated": not confirmed and bool(estimate),
        "avg_earnings_move": history.get("avg_abs_move_8"),
        "earnings_band": history.get("earnings_band"),  # 68/95 half-widths for the first session after a release
    }
    return row


def rows(md, tickers: list[str]) -> list[dict]:
    """Rows in the order asked for; each stock is fetched in parallel (every source underneath is cached)."""
    with ThreadPoolExecutor(max_workers=6) as ex:
        return list(ex.map(lambda t: _row(md, t), tickers[:MAX_TICKERS]))
