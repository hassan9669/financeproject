import math

import numpy as np

from backend.vol import selfcorrect as sc


def test_level_rises_when_the_stock_keeps_outmoving_its_forecast():
    s = sc.replay(np.full(300, 1e-4), np.full(300, 4e-4), np.full(300, 0.0))
    assert 3.5 < s.k < 4.0  # converging on realized / forecast = 4


def test_one_freak_day_is_capped():
    s = sc.update(sc.State(), 1e-4, 1.0, 0.0)  # realized 10,000x forecast
    assert s.k == (1 - sc.LEVEL_ALPHA) + sc.LEVEL_ALPHA * sc.RATIO_CAP


def test_band_widens_after_a_miss_and_narrows_after_a_hit():
    miss = sc.update(sc.State(), 1e-4, 1e-4, 0.05)  # 5 sd move: outside both bands
    hit = sc.update(sc.State(), 1e-4, 1e-4, 0.0)
    assert miss.m68 > sc.START_MULT[68] > hit.m68
    assert miss.m95 > sc.START_MULT[95] > hit.m95


def test_bands_settle_on_their_coverage():
    rng = np.random.default_rng(0)
    r = rng.standard_t(3, 20_000) * 0.01 / math.sqrt(3)  # fat tails, true sd 1%
    s, hits68, hits95 = sc.State(), [], []
    for x in r:  # judge each day with the bands that were live that day, as the site would have served them
        sd = math.sqrt(1e-4 * s.k)
        hits68.append(abs(x) <= s.m68 * sd)
        hits95.append(abs(x) <= s.m95 * sd)
        s = sc.update(s, 1e-4, x * x, x)
    assert abs(np.mean(hits68[-10_000:]) - 0.68) < 0.02
    assert abs(np.mean(hits95[-10_000:]) - 0.95) < 0.01


def test_bad_inputs_leave_the_state_alone():
    s = sc.State()
    assert sc.update(s, 0.0, 1e-4, 0.01) is s
    assert sc.update(s, 1e-4, float("nan"), 0.01) is s


def test_5_day_band_moves_on_its_own_outcomes_and_1_day_updates_keep_it():
    miss, hit = sc.update5(sc.State(), 1e-4, 0.05), sc.update5(sc.State(), 1e-4, 0.0)
    assert miss.m5_68 > sc.START_MULT5[68] > hit.m5_68 and miss.lm68 == sc.State().lm68
    assert sc.update(miss, 1e-4, 1e-4, 0.0).lm5_68 == miss.lm5_68
    assert sc.update5(sc.State(), 1e-4, float("nan")) == sc.State()


def test_5_day_band_settles_on_its_coverage_with_the_5_session_delay():
    rng = np.random.default_rng(1)
    r = rng.standard_t(3, 20_000) * 0.02 / math.sqrt(3)  # 5-day moves, true sd 2%
    s, pending, hits = sc.State(), [], []
    for x in r:
        hits.append(abs(x) <= s.m5_68 * 0.02)
        pending.append(x)
        if len(pending) > 5:
            s = sc.update5(s, 4e-4, pending.pop(0))
    assert abs(np.mean(hits[-10_000:]) - 0.68) < 0.02
