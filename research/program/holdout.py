"""One-shot holdout checks of frozen rules, 2025-07-01 onward. H1 is T18b, H2 is TV5.

python -m research.program.holdout
"""

import pandas as pd
from scipy import stats

from research.common import hac_tstat, tstat
from research.program import data, etfs, ledger, live_odds


def h1():
    g, x = etfs.month_end("IEF", start="2024-01-01")
    done = pd.Timestamp.today().to_period("M")  # the current month has not ended
    g, x = (z[(z.index >= data.HOLDOUT_START) & (z.index.to_period("M") < done)].dropna() for z in (g, x))
    net = g - etfs.COSTS["T18b"]
    p = float(stats.t.sf(tstat(net), len(net) - 1))
    hit = (net > 0).mean()
    text = (f"n={len(net)} months {net.index.min():%Y-%m} to {net.index.max():%Y-%m}, gross {g.mean():.2f} bps, "
            f"net {net.mean():.2f} t={tstat(net):.2f} p={p:.3f}, {hit:.0%} of months up; excess over control "
            f"{x.mean():.2f} t={tstat(x):.2f}")  # fmt: skip
    return p, p < 0.05 and x.mean() > 0, text


def h2():
    gain, base = live_odds.tv5(live_odds.load())
    gain, base = gain[gain.index >= data.HOLDOUT_START], base[base.index >= data.HOLDOUT_START]
    t = hac_tstat(gain)
    p = float(stats.t.sf(t, len(gain) - 1))
    text = (
        f"n={len(gain)} days {gain.index.min():%Y-%m-%d} to {gain.index.max():%Y-%m-%d}, loss "
        f"{base.mean():.4f} cut by {gain.mean():.4f} t={t:.2f}"
    )
    return p, t > 2, text


if __name__ == "__main__":
    assert data.HOLDOUT_OPEN
    ledger.require(["H1", "H2"])
    res = {}
    for k, fn in {"H1": h1, "H2": h2}.items():
        res[k] = fn()
        print(k, res[k][2])
    ledger.record(res)
