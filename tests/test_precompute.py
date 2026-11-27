import math

import numpy as np
import pandas as pd

from backend.vol import precompute as pc
from backend.vol import selfcorrect as sc


def prices(n: int, sd: float = 0.01, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = 50 * np.exp(np.cumsum(rng.normal(0, sd, n)))
    open_ = close * np.exp(rng.normal(0, sd / 4, n))
    hi = np.maximum(open_, close) * np.exp(np.abs(rng.normal(0, sd / 2, n)))
    lo = np.minimum(open_, close) * np.exp(-np.abs(rng.normal(0, sd / 2, n)))
    idx = pd.bdate_range("2020-01-02", periods=n)
    return pd.DataFrame({"Open": open_, "High": hi, "Low": lo, "Close": close, "Volume": 1e6}, index=idx)


def test_new_listing_gets_a_range_after_a_month():
    assert pc.forecast_symbol("NEW", prices(20), None) is None
    row = pc.forecast_symbol("NEW", prices(40), None)
    assert row["model"] == "young" and row["base_var1"] > 0


def test_established_stock_uses_har_and_warms_up_its_corrections():
    row = pc.forecast_symbol("OLD", prices(900), None)
    assert row["model"] == "har"
    assert (row["k"], row["lm68"]) != (1.0, math.log(sc.START_MULT[68]))  # the warm-up replay moved them


def test_next_day_learns_only_the_new_session():
    p = prices(901)
    today = pc.forecast_symbol("OLD", p.iloc[:900], None)
    tomorrow = pc.forecast_symbol("OLD", p, today)
    assert tomorrow["as_of"] == p.index[-1].date()
    expected = (1 - sc.LEVEL_ALPHA) * today["k"]
    assert abs(tomorrow["k"] - expected) <= sc.LEVEL_ALPHA * sc.RATIO_CAP  # one update, not a replay


def test_crossing_300_days_restarts_the_corrections():
    p = prices(301)
    young = pc.forecast_symbol("IPO", p.iloc[:299], None)
    grown = pc.forecast_symbol("IPO", p, young | {"k": 9.0})
    assert grown["model"] == "har" and grown["k"] != 9.0


def test_bands_bracket_the_price_and_widen_with_the_horizon():
    b = pc.bands_from_row(pc.forecast_symbol("OLD", prices(900), None))
    lo68, hi68 = b["1d"]["68"]
    lo95, hi95 = b["1d"]["95"]
    assert lo95 < lo68 < b["price"] < hi68 < hi95
    assert b["5d"]["68"][1] - b["5d"]["68"][0] > hi68 - lo68


def test_site_serves_young_stocks_and_established_ones_from_the_nightly_row(monkeypatch):
    from backend import market
    from backend.vol.precompute import forecast_symbol

    old = prices(900)
    as_of = old.index[-1].date()
    stored = {"OLD": forecast_symbol("OLD", old, None)}
    monkeypatch.setattr(market.db, "expected_moves", lambda syms: {s: stored[s] for s in syms if s in stored})
    monkeypatch.delenv("EXPECTED_MOVE_SELF_CORRECT", raising=False)
    young = prices(60)
    got = market._stored_bands("IPO", young, young.index[-1].date())
    assert got and got["1d"]["68"][0] < got["price"] < got["1d"]["68"][1]
    assert market._stored_bands("OLD", old, as_of)["as_of"] == as_of  # on by default: the nightly row serves it
    monkeypatch.setenv("EXPECTED_MOVE_SELF_CORRECT", "0")
    assert market._stored_bands("OLD", old, as_of) is None  # switched off: the old model serves it


def test_level_correction_scales_the_1_day_band_only():
    row = pc.forecast_symbol("OLD", prices(900), None)
    plain, scaled = pc.bands_from_row({**row, "k": 1.0}), pc.bands_from_row({**row, "k": 4.0})
    assert scaled["1d"]["68"][1] > plain["1d"]["68"][1]
    assert scaled["5d"] == plain["5d"]


def test_5_day_corrections_warm_up_and_old_rows_are_rewarmed():
    p = prices(900)
    row = pc.forecast_symbol("OLD", p, None)
    assert row["lm5_68"] != math.log(sc.START_MULT5[68])
    stale = pc.forecast_symbol("OLD", p.iloc[:899], None) | {"lm5_68": None, "lm5_95": None, "k": 9.0}
    rewarmed = pc.forecast_symbol("OLD", p, stale)
    assert rewarmed["k"] != 9.0 and rewarmed["lm5_68"] == row["lm5_68"]
    assert pc.bands_from_row(stale)["5d"]["68"][0] < stale["price"]  # an old row still serves 5-day bands
