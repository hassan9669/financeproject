"""Index tests that depend on market volatility or a large move. T10: overnight gap into CPI and payrolls when volatility
is high. T11: reversal in the 50 most liquid stocks when volatility is high. T12: large moves by 15:30.

python -m research.program.t10_vol_state T10     (or T11, T12)
"""

import sys

import numpy as np
import pandas as pd

from research.program import data, ledger, panel, spy
from research.program.t4_macro_days import CPI, FOMC, PAYROLLS
from research.program.t6_reversal import spreads

BIG = 0.01


def index_prices(sym):
    m, days = data.load_minutes(sym), panel.sessions()
    f = lambda a: pd.Series(a, index=m.dates.as_unit("ns")).reindex(days)  # noqa: E731
    return {"open": f(m.o[:, 0]), "p1530": f(m.o[:, 360]), "p1531": f(m.o[:, 361]), "close": f(m.c[:, 389])}


def high_vol(close: pd.Series, n: int) -> pd.Series:
    """Is 20-day volatility n sessions ago above the median of the 252 values before it (at least 120)?"""
    v = spy.trailing_vol(close, 0)
    return (v > v.rolling(252, min_periods=120).median().shift(1)).shift(n, fill_value=False)


def t10():
    res, high = {}, high_vol(index_prices("SPY")["close"], 1)
    ev = CPI.union(PAYROLLS)
    for s in ("SPY", "QQQ"):
        p = index_prices(s)
        gap = (p["open"] / p["close"].shift(1) - 1) * 1e4
        ann = gap.index.isin(ev.union(FOMC))
        hit = gap.index[gap.index.isin(ev) & high.to_numpy()]
        ex = spy.matched_excess(gap, spy.trailing_vol(p["close"], 1), hit, ann | ~high.to_numpy())
        res[f"T10-{s}"] = panel.evaluate(gap[gap.index.isin(hit)], ex, 1.0)
        low = gap[gap.index.isin(ev) & ~high.to_numpy()]
        print(f"{s}: calm-market releases for comparison, gross {low.mean():.1f} bps, t={panel.tstat(low):.2f}")
    return res


def t11():
    days, O, C, V = panel.load()
    high = high_vol(index_prices("SPY")["close"], 2).to_numpy()
    g, m = spreads(O, C, V)["T6b"]
    g, ex = pd.Series(g, days), pd.Series(g - m, days)
    print(f"low volatility days for comparison, gross {g[~high].mean():.2f} bps, t={panel.tstat(g[~high]):.2f}")
    return {"T11": panel.evaluate(g[high], ex[high], 6.0)}


def big_move(p):
    """Signed returns in bps: follow the move from 15:31 to the close, and fade it from the close to the next open."""
    move = p["p1530"] / p["close"].shift(1) - 1
    follow = np.sign(move) * (p["close"] / p["p1531"] - 1) * 1e4
    fade = -np.sign(move.shift(1)) * (p["open"] / p["close"].shift(1) - 1) * 1e4
    return {"T12a": (follow, move.abs() > BIG, 0), "T12b": (fade, move.shift(1).abs() > BIG, 1)}


def t12():
    res = {}
    for s in ("SPY", "QQQ"):
        p = index_prices(s)
        for t, (r, big, n) in big_move(p).items():
            vol = spy.trailing_vol(p["close"], n + 1)
            ex = spy.matched_excess(r, vol, r.index[big], big.to_numpy())
            res[f"{t}-{s}"] = panel.evaluate(r[big], ex, 1.0)
    return res


def main(t):
    _, rows = ledger.read()
    ids = [i for i in rows if i == t or i.startswith((f"{t}-", f"{t}a-", f"{t}b-"))]
    ledger.require(ids)
    res = {"T10": t10, "T11": t11, "T12": t12}[t]()
    if set(res) != set(ids):
        raise RuntimeError(f"results {sorted(res)} do not match registered {sorted(ids)}")
    for i, r in res.items():
        print(f"{i}: {r[2]}")
    ledger.record(res)


if __name__ == "__main__":
    main(sys.argv[1])
