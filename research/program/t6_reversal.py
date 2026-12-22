"""T6: do yesterday's losers beat yesterday's winners, net of costs? Registered as T6a, T6b.

python -m research.program.t6_reversal
"""

import numpy as np
import pandas as pd

from research.program import ledger, panel

COST = 6.0


def lag(x, n):
    return np.vstack([np.full((n, x.shape[1]), np.nan), x[:-n]])


def spreads(O, C, V):
    """Rows are the exit day e. Signal: close-to-close return of e-2; buy at the open of e-1, sell at the open of e."""
    ret = C / lag(C, 1) - 1
    vol = pd.DataFrame(ret).rolling(21, min_periods=15).std().to_numpy()
    y, sig, v = O / lag(O, 1) - 1, -lag(ret, 2), lag(vol, 2)
    liq = lag(panel.trailing_mean(V, 21, 15), 2)
    liq = np.where(np.isfinite(sig) & np.isfinite(v), liq, np.nan)
    top = pd.DataFrame(-liq).rank(axis=1, method="first").to_numpy() <= 50
    return {"T6a": panel.quintiles(sig, y, 100, v), "T6b": panel.quintiles(np.where(top, sig, np.nan), y, 40, v)}


def main():
    ledger.require(["T6a", "T6b"])
    days, O, C, V = panel.load()
    res = {}
    for t, (g, m) in spreads(O, C, V).items():
        res[t] = panel.evaluate(pd.Series(g, days), pd.Series(g - m, days), COST)
        print(f"{t}: {res[t][2]}; break-even {np.nanmean(g) / 4:.2f} bps per side")
    ledger.record(res)


if __name__ == "__main__":
    main()
