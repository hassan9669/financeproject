"""T8: do the day's losers beat its winners in the last half hour? T13: does the 15:50-15:55 move reverse overnight?

python -m research.program.t8_end_of_day T8     (or T13)
"""

import sys

import pandas as pd

from research.program import bars, ledger, panel

COST = 6.0
POINTS = {
    "p1525": (71, "c"),
    "p1535": (73, "o"),
    "o1550": (76, "o"),
    "c1555": (76, "c"),
    "close": (77, "c"),
    "open": (0, "o"),
}


def trades(P):
    """{id: (signal, outcome, vol)}, long high signal. T13 rows are the day the position is sold."""
    vol = bars.daily_vol(P["close"])
    late = P["c1555"] / P["o1550"] - 1
    return {
        "T8": (-(P["p1525"] / bars.lag(P["close"]) - 1), P["close"] / P["p1535"] - 1, vol),
        "T13": (-bars.lag(late), P["open"] / bars.lag(P["close"]) - 1, bars.lag(vol)),
    }


def main(t):
    ledger.require([t])
    _, P = bars.load(POINTS)
    sig, y, vol = trades(P)[t]
    g, m = panel.quintiles(sig, y, 100, vol)
    days = panel.sessions()
    res = panel.evaluate(pd.Series(g, days), pd.Series(g - m, days), COST)
    print(f"{t}: {res[2]}; break-even {pd.Series(g).mean() / 4:.2f} bps per side")
    ledger.record({t: res})


if __name__ == "__main__":
    main(sys.argv[1])
