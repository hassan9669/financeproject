"""How the expected move has done on one stock: the last year's ranges next to what the price then did.

A replay, not a log of what the site served: each session's range comes from the same model and self-correction the
site uses, with the model fitted only on prices from before the scored window, and the corrections learned day by day.
Moves and range half-widths are log returns.
"""

import math

import pandas as pd

from backend.vol import selfcorrect as sc
from backend.vol.precompute import MIN_YOUNG, WARMUP, _outcomes, base_forecasts
from backend.vol.service import MIN_HISTORY

MIN_DAYS = 60  # fewer scored sessions than this say nothing about coverage


def replay(prices: pd.DataFrame, window: int = WARMUP) -> list[dict]:
    """One dict per scored session, oldest first: d (date), r (move), h68 and h95 (half-widths forecast the evening
    before). Raises ValueError when the stock is too young to score."""
    if len(prices) >= MIN_HISTORY:
        split = max(MIN_HISTORY, len(prices) - window)
        first = split
    else:  # the model for young stocks is a plain average, so there is no fit to keep out of the window
        split, first = None, MIN_YOUNG
    if len(prices) - first < MIN_DAYS:
        raise ValueError("too little price history to score the forecast yet")
    base, _ = base_forecasts(prices, fit_until=split)
    out, prev, state, days = _outcomes(prices), base["v1"].shift(1), sc.State(), []
    for d in prices.index[first:]:
        v, ret, rv = prev.get(d), float(out.at[d, "ret"]), float(out.at[d, "rv"])
        if v is None or not (math.isfinite(v) and v > 0 and math.isfinite(ret)):
            continue
        sd = math.sqrt(v * state.k)
        h68, h95 = state.m68 * sd, state.m95 * sd
        days.append({"d": d.date(), "r": round(ret, 5), "h68": round(h68, 5), "h95": round(h95, 5)})
        state = sc.update(state, float(v), rv, ret)
    return days


def summary(ticker: str, prices: pd.DataFrame) -> dict:
    days = replay(prices)
    return {
        "ticker": ticker.upper(),
        "as_of": prices.index[-1].date(),
        "sessions": len(days),
        "inside68": sum(abs(x["r"]) <= x["h68"] for x in days),
        "inside95": sum(abs(x["r"]) <= x["h95"] for x in days),
        "days": days,
    }
