"""T7: do stocks keep drifting in the direction of their earnings reaction? Registered as T7a (5 sessions), T7b (60).

python -m research.program.t7_pead
"""

import numpy as np
import pandas as pd

from research.program import data, ledger, panel

HOLDS = {"T7a": 5, "T7b": 60}
SIDE_COST = 5.0  # bps per side; a round trip in both legs is 4 sides, spread over the holding period
LOOKBACK, MIN_EVENTS, MIN_SIDE = 63, 100, 10


def load():
    """Sessions, closes (days x stocks) and events (day row, stock column, reaction minus SPY)."""
    ev = data.read_parquet(["research/.cache/earnings_events_top500.parquet"], "react_date",
                           columns=["instrument", "react_date", "x_ret"], start="2017-01-01").dropna()  # fmt: skip
    data.assert_clean(ev["react_date"])
    names = sorted(ev["instrument"].unique())
    px = data.read_parquet(["stock_daily.parquet"], "t", columns=["t", "c", "instrument"], start="2016-12-01",
                           isin=("instrument", names))  # fmt: skip
    px["t"] = pd.to_datetime(px["t"]).dt.normalize()
    data.assert_clean(px["t"])
    days = panel.sessions()
    C = px.drop_duplicates(["t", "instrument"]).pivot(index="t", columns="instrument", values="c")
    C.index = C.index.as_unit("ns")
    C = C.reindex(index=days, columns=names).to_numpy()
    d = days.get_indexer(pd.DatetimeIndex(ev["react_date"]).as_unit("ns"))
    k = pd.Index(names).get_indexer(ev["instrument"])
    return days, C, d[d >= 0], k[d >= 0], ev["x_ret"].to_numpy()[d >= 0]


def sides(d, x):
    """+1 / -1 / 0 per event: against the 20th and 80th percentiles of reactions in the 63 sessions before it."""
    out = np.zeros(len(d), int)
    for i in range(len(d)):
        past = x[(d >= d[i] - LOOKBACK) & (d < d[i])]
        if len(past) >= MIN_EVENTS:
            lo, hi = np.quantile(past, [0.2, 0.8])
            out[i] = int(x[i] >= hi) - int(x[i] <= lo)
    return out


def portfolio(C, d, k, x, hold):
    """Daily long-minus-short return in bps, and the same on volatility-matched stocks with recent earnings that are
    not held. A stock bought at the reaction-day close earns from the next session for `hold` sessions."""
    r = np.full(C.shape, np.nan)
    r[1:] = C[1:] / C[:-1] - 1
    vol = pd.DataFrame(r).rolling(21, min_periods=15).std().shift(1).to_numpy()
    pos, recent = np.zeros(C.shape, np.int8), np.zeros(C.shape, bool)
    order = np.argsort(d, kind="stable")  # a newer event replaces an older one
    for i, s in zip(order, sides(d, x)[order], strict=True):
        recent[d[i] + 1 : d[i] + 101, k[i]] = True
        pos[d[i] + 1 :, k[i]] = 0
        pos[d[i] + 1 : d[i] + 1 + hold, k[i]] = s
    out, match = np.full((2, len(C)), np.nan)
    for t in range(1, len(C)):
        ok = np.isfinite(r[t]) & np.isfinite(vol[t])
        lng, sht = (np.where(ok & (pos[t] == s))[0] for s in (1, -1))
        pool = np.where(ok & recent[t] & (pos[t] == 0))[0]
        if min(len(lng), len(sht), len(pool)) < MIN_SIDE:
            continue
        out[t] = (r[t, lng].mean() - r[t, sht].mean()) * 1e4
        near = [pool[np.abs(vol[t, pool][None] - vol[t, a][:, None]).argmin(1)] for a in (lng, sht)]
        match[t] = (r[t, near[0]].mean() - r[t, near[1]].mean()) * 1e4
    return out, match


def main():
    ledger.require(HOLDS)
    days, C, d, k, x = load()
    print(f"{len(d)} events, {C.shape[1]} stocks, last event {days[d.max()].date()}")
    res = {}
    for t, h in HOLDS.items():
        g, m = portfolio(C, d, k, x, h)
        res[t] = panel.evaluate(pd.Series(g, days), pd.Series(g - m, days), 4 * SIDE_COST / h)
        print(f"{t}: {res[t][2]}")
    ledger.record(res)


if __name__ == "__main__":
    main()
