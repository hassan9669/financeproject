"""Self-correcting expected moves: each stock's forecast learns from every new day.

Two corrections ride on top of any variance forecast, one number each per stock, updated after each session:
  level  k     an exponentially weighted average of realized / forecast variance. A stock that keeps moving more
               (or less) than its model says gets its whole forecast scaled up (or down) within weeks.
  band   m68   the 68% and 95% band multipliers (kept in logs). After a close outside the band the multiplier
         m95   steps up, after a close inside it steps down a little (adaptive conformal inference), so each
               stock's band holds about 68% / 95% of its own closes, not just on average across the market.

Constants come from research/volatility/universe_model.py, chosen on 2018-2021 forecasts only, and held up in
2022-2026 validation on ~7,000 stocks (QLIKE t = -3.9 vs the old model, 92% of stock-years well calibrated).
"""

import math
from dataclasses import dataclass

import numpy as np

LEVEL_ALPHA = 0.01  # weight of each new day in the level correction
BAND_STEP = 0.02  # log-multiplier step per hit or miss
RATIO_CAP = 50.0  # one freak day (a halt, a buyout) can move the level by at most this much x alpha
START_MULT = {68: 0.90, 95: 2.01}  # the old model's calibrated multipliers, where every stock starts


@dataclass
class State:
    k: float = 1.0
    lm68: float = math.log(START_MULT[68])
    lm95: float = math.log(START_MULT[95])

    @property
    def m68(self) -> float:
        return math.exp(self.lm68)

    @property
    def m95(self) -> float:
        return math.exp(self.lm95)


def update(state: State, base_var: float, realized_var: float, realized_ret: float) -> State:
    """Learn from one finished session. `base_var` is the model's own forecast for it, before any correction: the
    level learns against that, and the bands are judged on the corrected variance (base x k) that was served."""
    if not (base_var > 0 and math.isfinite(realized_var) and math.isfinite(realized_ret)):
        return state
    ratio = min(max(realized_var / base_var, 0.0), RATIO_CAP)
    sd = math.sqrt(base_var * state.k)
    miss68 = abs(realized_ret) > state.m68 * sd
    miss95 = abs(realized_ret) > state.m95 * sd
    return State(
        k=(1 - LEVEL_ALPHA) * state.k + LEVEL_ALPHA * ratio,
        lm68=state.lm68 + BAND_STEP * (miss68 - (1 - 0.68)),
        lm95=state.lm95 + BAND_STEP * (miss95 - (1 - 0.95)),
    )


def replay(base_var: np.ndarray, realized_var: np.ndarray, realized_ret: np.ndarray, state: State | None = None
           ) -> State:  # fmt: skip
    """Run the corrections through a history of (base forecast, outcome) days, oldest first, to warm a stock up."""
    s = state or State()
    for v, rv, r in zip(base_var, realized_var, realized_ret, strict=True):
        s = update(s, float(v), float(rv), float(r))
    return s
