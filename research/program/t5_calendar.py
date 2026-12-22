"""T5: turn of the month and the day before a market holiday, SPY. Registered as T5a, T5b.

python -m research.program.t5_calendar
"""

import numpy as np
import pandas as pd

from research.program import ledger, panel, spy

COST = 1.0
UNSCHEDULED = pd.to_datetime(["2018-12-05", "2025-01-09"])  # days of mourning, not on the calendar in advance


def turn_exits(days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Third session of each month (after the first month in the data)."""
    s = pd.Series(days, index=days)
    third = s.groupby(days.to_period("M")).nth(2)
    return pd.DatetimeIndex(third[third > days[0] + pd.Timedelta(days=20)])


def pre_holidays(days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Last session before every scheduled weekday closure."""
    closed = pd.bdate_range(days[0], days[-1]).difference(days).difference(UNSCHEDULED)
    pos = days.searchsorted(closed) - 1
    return days[np.unique(pos[pos >= 0])]


def main():
    ledger.require(["T5a", "T5b"])
    c, res = spy.closes(), {}
    for t, n, exits in (("T5a", 4, turn_exits(c.index)), ("T5b", 1, pre_holidays(c.index))):
        r, vol = spy.hold(c, n), spy.trailing_vol(c, n)
        banned = np.zeros(len(c), bool)
        for d in np.where(c.index.isin(exits))[0]:
            banned[max(0, d - n + 1) : d + n] = True  # any window overlapping the event window
        ev = r[r.index.isin(exits)]
        res[t] = panel.evaluate(ev, spy.matched_excess(r, vol, exits, banned), COST)
        print(f"{t}: {len(exits)} events, {int(ev.isna().sum())} dropped for early closes or missing days; {res[t][2]}")
    ledger.record(res)


if __name__ == "__main__":
    main()
