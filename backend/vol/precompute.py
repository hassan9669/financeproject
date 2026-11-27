"""Each stock's expected move, computed once a day after the close instead of on every page view.

forecast_symbol() is pure: price history plus yesterday's stored row in, today's row out. The row carries the
self-correction state (backend/vol/selfcorrect.py) and the base forecasts for the next session and the next 5.
Base model: the per-stock HAR the site has always used once a stock has 300 days; from 23 days, the stock's own
22-day average variance, so a new listing gets a range within about a month instead of after 300 days.
"""

import math

import numpy as np
import pandas as pd

from backend.vol import selfcorrect as sc
from backend.vol.model import _har_inputs, fit_har, garman_klass
from backend.vol.service import MIN_HISTORY

MIN_YOUNG = 23  # 22 daily variances plus the first day, which has no previous close
WARMUP = 250  # sessions replayed to set a new stock's corrections, with a model fitted before them


def _har_base(gk: pd.Series, horizon: int, fit_on: pd.Series) -> pd.Series:
    """Base variance over the next `horizon` sessions for every day, from data through that day only."""
    model = fit_har(fit_on, horizon)
    x = _har_inputs(gk)
    p = model["params"]
    pred = p["const"] + x["d"] * p["d"] + x["w"] * p["w"] + x["m"] * p["m"]
    return horizon * np.exp(pred + 0.5 * model["mse"])


def _naive_base(gk: pd.Series, horizon: int) -> pd.Series:
    return horizon * gk.rolling(22).mean()


def base_forecasts(prices: pd.DataFrame, fit_until: int | None = None) -> tuple[pd.DataFrame, str]:
    """Rows: the day the forecast is made (data through that close); columns v1, v5. `fit_until` keeps the HAR fit
    to the first rows only, so warm-up days are forecast out of sample."""
    gk = garman_klass(prices)
    if len(prices) >= MIN_HISTORY:
        fit_on = gk.iloc[:fit_until] if fit_until else gk
        return pd.DataFrame({"v1": _har_base(gk, 1, fit_on), "v5": _har_base(gk, 5, fit_on)}), "har"
    return pd.DataFrame({"v1": _naive_base(gk, 1), "v5": _naive_base(gk, 5)}), "young"


def _outcomes(prices: pd.DataFrame) -> pd.DataFrame:
    """Each session's realized variance and close-to-close return, and the return over the 5 sessions it ends
    (NaN when those 5 sessions span a halt)."""
    c, d = prices["Close"], prices.index.to_series()
    ret5 = np.log(c / c.shift(5)).where((d - d.shift(5)).dt.days <= sc.MAX_SPAN5)
    return pd.DataFrame({"rv": garman_klass(prices), "ret": np.log(c / c.shift(1)).iloc[1:], "ret5": ret5.iloc[1:]})


def forecast_symbol(symbol: str, prices: pd.DataFrame, row: dict | None) -> dict | None:
    """Today's row for one stock, or None when there is too little history. `row` is yesterday's stored row."""
    if len(prices) < MIN_YOUNG:
        return None
    last = prices.index[-1]
    out = _outcomes(prices)
    if row is not None and row["model"] != ("har" if len(prices) >= MIN_HISTORY else "young"):
        row = None  # just crossed 300 days: its corrections were learned against the other base, so start over
    if row is not None and row.get("lm5_68") is None:
        row = None  # stored before the 5-day corrections existed: warm them up like a new stock
    if row is None:
        # new stock: fit on the history before the warm-up window, replay the window to set its corrections
        split = len(prices) - WARMUP if len(prices) - WARMUP >= MIN_HISTORY else None
        warm, kind = base_forecasts(prices, fit_until=split)
        days = out.index[-WARMUP:] if split else out.index[MIN_YOUNG:]
        state = sc.State()
    else:
        warm, kind = base_forecasts(prices)
        days = out.index[out.index > pd.Timestamp(row["as_of"])]
        state = sc.State(k=row["k"], lm68=row["lm68"], lm95=row["lm95"], lm5_68=row["lm5_68"], lm5_95=row["lm5_95"])
    # each day is judged against the forecast made at the previous close, and closes the 5-day forecast made 5 back
    prev, prev5 = warm["v1"].shift(1), warm["v5"].shift(5)
    for d in days:
        v = prev.get(d)
        if v is not None and math.isfinite(v):
            state = sc.update(state, float(v), float(out.at[d, "rv"]), float(out.at[d, "ret"]))
        v5 = prev5.get(d)
        if v5 is not None and math.isfinite(v5):
            state = sc.update5(state, float(v5), float(out.at[d, "ret5"]))
    base, kind = base_forecasts(prices) if row is None else (warm, kind)
    v1, v5 = float(base["v1"].iloc[-1]), float(base["v5"].iloc[-1])
    if not (math.isfinite(v1) and v1 > 0):
        return None
    return {"symbol": symbol, "as_of": last.date(), "price": float(prices["Close"].iloc[-1]), "base_var1": v1,
            "base_var5": v5 if math.isfinite(v5) else 5 * v1, "k": state.k, "lm68": state.lm68, "lm95": state.lm95,
            "lm5_68": state.lm5_68, "lm5_95": state.lm5_95, "model": kind}  # fmt: skip


def bands_from_row(row: dict) -> dict:
    """The /bands response shape, from a stored row: 68% and 95% price ranges for the next session and the next 5.
    The level correction k scales the 1-day band only: on 5-day bands it made QLIKE worse (universe_model t = +2.0).
    A row stored before the 5-day corrections existed starts from their fitted multipliers."""
    price, k = row["price"], row["k"]
    out = {"ticker": row["symbol"], "price": round(price, 2), "as_of": row["as_of"]}
    for h, var, mults in (
        ("1d", row["base_var1"] * k, (math.exp(row["lm68"]), math.exp(row["lm95"]))),
        (
            "5d",
            row["base_var5"],
            (
                math.exp(row.get("lm5_68") or math.log(sc.START_MULT5[68])),
                math.exp(row.get("lm5_95") or math.log(sc.START_MULT5[95])),
            ),
        ),
    ):
        sd = math.sqrt(var)
        out[h] = {str(lv): (round(price * math.exp(-m * sd), 2), round(price * math.exp(m * sd), 2))
                  for lv, m in zip((68, 95), mults, strict=True)}  # fmt: skip
    return out
