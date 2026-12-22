from pathlib import Path

import numpy as np
import pandas as pd

from research.program import live_odds
from research.program.followups import last_days, window_control


def test_last_days_marks_each_month_end():
    d = pd.bdate_range("2024-01-29", "2024-03-04")
    assert list(d[last_days(d) == 1].strftime("%m-%d")) == ["01-31", "02-29", "03-04"]


def test_window_control_skips_days_that_overlap_the_event():
    d = pd.bdate_range("2024-01-01", periods=250)
    pos = pd.Series(0, d)
    pos.iloc[150] = 1
    r = pd.Series(np.tile([1.0, -1.0], 125), d)
    r.iloc[148:153] = 1000.0  # only the event itself may use these
    got = window_control(r, pos, 3)
    assert abs(got.iloc[0] - 1000) <= 1


def test_fit_recovers_the_slope_on_the_move_so_far():
    rng = np.random.default_rng(0)
    z = rng.normal(size=(200_000, 1))
    y = rng.normal(size=z.shape) * np.sqrt(0.3 + 0.1 * z**2)
    a, b, avg = live_odds.fit(z, y)
    assert abs(a[0] - 0.3) < 0.01 and abs(b[0] - 0.1) < 0.01 and abs(avg[0] - 0.4) < 0.01


def test_site_uses_the_checked_constants():
    js = Path("web/src/stock/normality.js").read_text(encoding="utf-8")
    for t, a, b in zip(live_odds.TIMES, *live_odds.SITE, strict=True):
        assert f"[{t}, {a:g}, {b:g}]" in js
