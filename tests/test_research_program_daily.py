"""T3 to T6 on made-up data: planted effects are found, noise is not, and nothing looks ahead."""

import numpy as np
import pandas as pd
import pytest

from research.common import NYSE, tstat
from research.program import panel, spy, t3_tug_of_war, t4_macro_days, t5_calendar, t6_reversal, t7_pead

DAYS = NYSE.valid_days("2017-01-01", "2025-06-30").tz_localize(None).as_unit("ns")


def prices(n=260, k=120, drift=0.0, reversal=0.0, seed=0):
    rng = np.random.default_rng(seed)
    on = rng.standard_normal((n, k)) * 0.006 + rng.standard_normal(k) * drift
    day = rng.standard_normal((n, k)) * 0.01
    for d in range(2, n):
        day[d] -= reversal * (on[d - 1] + day[d - 1])
    C = 50 * np.exp(np.cumsum(on + day, axis=0))
    return C / np.exp(day), C


@pytest.mark.parametrize(("drift", "found"), [(0.002, True), (0.0, False)])
def test_t3_overnight(drift, found):
    g, _ = t3_tug_of_war.spreads(*prices(drift=drift))["T3a"]
    assert (tstat(g) > 8) if found else (abs(tstat(g)) < 3)


@pytest.mark.parametrize(("rev", "found"), [(0.3, True), (0.0, False)])
def test_t6_reversal(rev, found):
    O, C = prices(reversal=rev)
    for g, m in t6_reversal.spreads(O, C, np.random.default_rng(3).random(O.shape)).values():
        assert (tstat(g) > 8) if found else (abs(tstat(g)) < 3)
        assert abs(np.nanmean(m)) < 25


def test_signals_do_not_look_ahead():
    """Changing prices after the entry changes the outcome row only through the exit price."""
    O, C = prices()
    e = 200
    seen = []
    orig = panel.quintiles
    for bump in (1.0, 1.5):
        O2, C2 = O.copy(), C.copy()
        O2[e], C2[e:], O2[e + 1 :] = O[e] * bump, C[e:] * bump, O[e + 1 :] * bump
        rows = []
        panel.quintiles = lambda s, y, *a, rows=rows, **k: (rows.append(s[e].copy()), orig(s, y, *a, **k))[1]
        try:
            t3_tug_of_war.spreads(O2, C2)
            t6_reversal.spreads(O2, C2, np.ones(O.shape) + np.arange(O.shape[1]))
        finally:
            panel.quintiles = orig
        seen.append(rows)
    for i, (a, b) in enumerate(zip(*seen, strict=True)):
        assert np.array_equal(a, b, equal_nan=True), i


def test_release_dates():
    for d, n in ((t4_macro_days.CPI, 102), (t4_macro_days.PAYROLLS, 102)):
        assert len(d) == n and d.is_unique and d.is_monotonic_increasing and (d.day_of_week < 5).all()
        assert (d.to_period("M").value_counts() == 1).all()
    for d in t4_macro_days.PAYROLLS:  # third Friday after the week holding the 12th of the previous month
        twelfth = (d.to_period("M") - 1).to_timestamp() + pd.Timedelta(days=11)
        saturday = twelfth + pd.Timedelta(days=(5 - twelfth.day_of_week) % 7)
        gap = (d - (saturday + pd.Timedelta(days=20))).days
        assert gap in (0, -1, 7), d


def test_calendar_events():
    pre = t5_calendar.pre_holidays(DAYS)
    for d in ("2017-01-13", "2019-07-03", "2021-04-01", "2024-11-27"):
        assert pd.Timestamp(d) in pre
    assert pd.Timestamp("2018-12-04") not in pre and pd.Timestamp("2025-01-08") not in pre
    turn = t5_calendar.turn_exits(DAYS)
    assert turn[0] == pd.Timestamp("2017-02-03") and pd.Timestamp("2025-06-04") in turn


def test_spy_hold_and_vol_timing():
    c = pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(0).standard_normal(300) * 0.01)), DAYS[:300])
    assert spy.hold(c, 4).iloc[50] == pytest.approx((c.iloc[50] / c.iloc[46] - 1) * 1e4)
    c2 = c.copy()
    c2.iloc[47:] *= 1.2
    assert spy.trailing_vol(c2, 4).iloc[50] == spy.trailing_vol(c, 4).iloc[50]


@pytest.mark.parametrize(("drift", "found"), [(0.003, True), (0.0, False)])
def test_t7_drift(drift, found):
    rng = np.random.default_rng(5)
    r = rng.standard_normal((300, 1500)) * 0.01
    d = np.sort(rng.integers(5, 290, 7000))
    k, x = rng.integers(0, 1500, 7000), rng.standard_normal(7000) * 0.05
    for i in range(len(d)):
        r[d[i] + 1 : d[i] + 6, k[i]] += np.sign(x[i]) * drift
    g, m = t7_pead.portfolio(50 * np.exp(np.cumsum(r, axis=0)), d, k, x, 5)
    assert np.isfinite(g).sum() > 200
    assert (tstat(g - m) > 8) if found else (abs(tstat(g)) < 3)


def test_t7_earns_nothing_from_the_reaction_day_itself():
    rng = np.random.default_rng(6)
    d, k = np.repeat(np.arange(5, 100), 80), rng.integers(0, 1500, 95 * 80)
    x = rng.standard_normal(len(d)) * 0.05
    r = np.zeros((120, 1500))
    r[d, k] = x  # the whole move happens on the reaction day
    g, _ = t7_pead.portfolio(50 * np.exp(np.cumsum(r, axis=0)) * np.exp(rng.random((120, 1500)) * 1e-6), d, k, x, 1)
    assert abs(np.nanmean(g)) < 60  # against roughly 1400 bps if the reaction leaked in
