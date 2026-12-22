"""T3: do stocks that rose overnight keep rising overnight, and intraday winners intraday? Registered as T3a, T3b.

python -m research.program.t3_tug_of_war
"""

import numpy as np
import pandas as pd

from research.program import ledger, panel

COST, LOOKBACK, NEED = 6.0, 21, 15


def parts(O, C):
    """Overnight return into day d's open and intraday return of day d."""
    on = np.full(O.shape, np.nan)
    on[1:] = O[1:] / C[:-1] - 1
    return on, C / O - 1


def shifted(x):
    return np.vstack([np.full((1, x.shape[1]), np.nan), x[:-1]])


def spreads(O, C):
    """Rows are the day the trade ends. Both signals use returns up to the previous close only."""
    on, day = parts(O, C)
    s_on, s_day = (shifted(panel.trailing_mean(x, LOOKBACK, NEED)) for x in (on, day))
    both = np.isfinite(s_on) & np.isfinite(s_day)
    s_on, s_day = np.where(both, s_on, np.nan), np.where(both, s_day, np.nan)
    f = lambda s, y: panel.quintiles(s, y)[0]  # noqa: E731
    return {"T3a": (f(s_on, on), f(s_day, on)), "T3b": (f(s_day, day), f(s_on, day))}


def main():
    ledger.require(["T3a", "T3b"])
    days, O, C, _ = panel.load()
    res = {}
    for t, (g, c) in spreads(O, C).items():
        res[t] = panel.evaluate(pd.Series(g, days), pd.Series(g - c, days), COST)
        print(f"{t}: {res[t][2]}; the control signal alone earns {np.nanmean(c):.2f} bps gross")
    ledger.record(res)


if __name__ == "__main__":
    main()
