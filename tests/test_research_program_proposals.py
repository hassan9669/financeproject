"""T8 to T16 on made-up data: timing of every signal, and planted effects versus noise."""

import numpy as np
import pandas as pd
import pytest

from research.common import tstat
from research.program import panel, t8_end_of_day, t10_vol_state, t16_gaps


def points(effect=0.0, n=250, k=130, seed=0):
    """Prices through the day; `effect` is the share of the move so far that reverses in the traded window."""
    rng = np.random.default_rng(seed)
    e = lambda s: rng.standard_normal((n, k)) * s  # noqa: E731
    P = {x: np.zeros((n, k)) for x in ("open", "o935", "p1525", "p1535", "o1550", "c1555", "close")}
    on, last, late = e(0.012), np.zeros(k), np.zeros(k)
    a, b, c, d, f = e(0.002), e(0.01), e(0.001), e(0.002), e(0.001)
    g = e(0.002)
    for t in range(n):
        gap = on[t] - effect * late
        P["open"][t] = last + gap
        P["o935"][t] = P["open"][t] + a[t]
        P["p1525"][t] = P["o935"][t] + b[t] - effect * gap
        P["p1535"][t] = P["p1525"][t] + c[t]
        P["o1550"][t] = P["p1535"][t] + d[t] - effect * (P["p1525"][t] - last)
        P["c1555"][t] = P["o1550"][t] + g[t]
        late = g[t] * 5
        P["close"][t] = P["c1555"][t] + f[t]
        last = P["close"][t]
    return {x: 50 * np.exp(v) for x, v in P.items()}


@pytest.mark.parametrize(("effect", "found"), [(0.3, True), (0.0, False)])
@pytest.mark.parametrize("test", ["T8", "T13", "T16"])
def test_finds_only_planted_reversal(test, effect, found):
    P = points(effect)
    if test == "T16":
        g, _ = t16_gaps.fade(P, np.ones(P["open"].shape, bool), np.full(P["open"].shape, 0.02))
    else:
        sig, y, vol = t8_end_of_day.trades(P)[test]
        g, _ = panel.quintiles(sig, y, 100, vol)
    assert np.isfinite(g).sum() > 100
    assert (tstat(g) > 5) if found else (abs(tstat(g)) < 3)


def test_stock_signals_ignore_later_prices():
    P, Q = points(), points()
    d = 100
    for x in ("p1535", "o1550", "c1555", "close"):
        Q[x][d] *= 1.3
    a, b = t8_end_of_day.trades(P)["T8"], t8_end_of_day.trades(Q)["T8"]
    assert np.allclose(a[0][d], b[0][d]) and np.allclose(a[2][d], b[2][d])
    Q = points()
    Q["close"][d] *= 1.3
    Q["open"][d + 1] *= 1.3
    assert np.allclose(t8_end_of_day.trades(P)["T13"][0][d + 1], t8_end_of_day.trades(Q)["T13"][0][d + 1])


def test_index_signals_ignore_later_prices():
    idx = pd.bdate_range("2017-01-02", periods=400)
    rng = np.random.default_rng(2)
    p = {k: pd.Series(100 * np.exp(rng.standard_normal(400) * 0.01), idx) for k in ("open", "p1530", "p1531", "close")}
    base_high, base = t10_vol_state.high_vol(p["close"], 1), t10_vol_state.big_move(p)
    q = {k: v.copy() for k, v in p.items()}
    q["close"].iloc[300:] *= 2
    assert t10_vol_state.high_vol(q["close"], 1).iloc[300] == base_high.iloc[300]
    assert t10_vol_state.big_move(q)["T12a"][1].iloc[300] == base["T12a"][1].iloc[300]
    r, big, _ = base["T12b"]
    move = p["p1530"].iloc[299] / p["close"].iloc[298] - 1
    assert big.iloc[300] == (abs(move) > 0.01)
    assert r.iloc[300] == pytest.approx(-np.sign(move) * (p["open"].iloc[300] / p["close"].iloc[299] - 1) * 1e4)
