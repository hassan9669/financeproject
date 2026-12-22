"""T16: do large overnight gaps with no earnings release reverse during the day? Registered as T16.

python -m research.program.t16_gaps
"""

import numpy as np
import pandas as pd

from research.program import bars, data, ledger, panel

COST, BIG, SMALL, MIN_SIDE, RECENT = 6.0, 0.02, 0.01, 3, 100
POINTS = {"open": (0, "o"), "o935": (1, "o"), "close": (77, "c")}


def earnings(names):
    """(reaction day, reported in the previous 100 sessions), days x stocks."""
    days = panel.sessions()
    ev = data.read_parquet(["research/.cache/earnings_events_top500.parquet"], "react_date",
                           columns=["instrument", "react_date"])  # fmt: skip
    data.assert_clean(ev["react_date"])
    d = days.get_indexer(pd.DatetimeIndex(ev["react_date"]).as_unit("ns"))
    k = pd.Index(names).get_indexer(ev["instrument"])
    today, recent = np.zeros((2, len(days), len(names)), bool)
    for i, j in zip(d, k, strict=True):
        if i >= 0 and j >= 0:
            today[i, j] = True
            recent[i + 1 : i + 1 + RECENT, j] = True
    return today, recent


def fade(P, use, vol):
    """Buy stocks that gapped down, short those that gapped up, 9:35 to the close; and the same on small-gap stocks of
    similar volatility."""
    gap = P["open"] / bars.lag(P["close"]) - 1
    y, out, match = P["close"] / P["o935"] - 1, np.full(len(gap), np.nan), np.full(len(gap), np.nan)
    for d in range(1, len(gap)):
        ok = np.isfinite(gap[d]) & np.isfinite(vol[d]) & np.isfinite(P["o935"][d])
        if ok.sum() < 100 or not np.isfinite(y[d, ok]).any():
            continue
        x = gap[d] - np.median(gap[d, ok])
        dn, up = np.where(ok & use[d] & (x < -BIG))[0], np.where(ok & use[d] & (x > BIG))[0]
        pool = np.where(ok & (np.abs(x) < SMALL))[0]
        if min(len(dn), len(up)) < MIN_SIDE or len(pool) < MIN_SIDE:
            continue
        out[d] = (np.nanmean(y[d, dn]) - np.nanmean(y[d, up])) * 1e4
        near = [pool[np.abs(vol[d, pool][None] - vol[d, a][:, None]).argmin(1)] for a in (dn, up)]
        match[d] = (np.nanmean(y[d, near[0]]) - np.nanmean(y[d, near[1]])) * 1e4
    return out, match


def main():
    ledger.require(["T16"])
    names, P = bars.load(POINTS)
    today, recent = earnings(names)
    days, vol = panel.sessions(), bars.daily_vol(P["close"])
    g, m = fade(P, recent & ~today, vol)
    e, _ = fade(P, today, vol)
    print(
        f"gaps on earnings days for comparison: n={np.isfinite(e).sum()}, gross {np.nanmean(e):.1f} bps, t={panel.tstat(e):.2f}"
    )
    res = panel.evaluate(pd.Series(g, days), pd.Series(g - m, days), COST)
    print(f"T16: {res[2]}; break-even {np.nanmean(g) / 4:.2f} bps per side")
    ledger.record({"T16": res})


if __name__ == "__main__":
    main()
