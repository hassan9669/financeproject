import numpy as np
import pandas as pd
import pytest

from backend.vol.record import replay, summary
from tests.conftest import make_prices


def test_ranges_never_use_the_day_they_are_scored_on():
    a, b = make_prices(days=800), make_prices(days=800)
    b.iloc[-1] = b.iloc[-1] * 1.4  # a shock on the last day may change its outcome, never its range
    x, y = replay(a)[-1], replay(b)[-1]
    assert (x["h68"], x["h95"]) == (y["h68"], y["h95"]) and x["r"] != y["r"]


def test_coverage_is_near_nominal_and_counts_add_up():
    out = summary("fake", make_prices(days=1250))
    assert out["ticker"] == "FAKE" and out["sessions"] == len(out["days"]) == 250
    assert 0.58 < out["inside68"] / 250 < 0.78 and out["inside95"] / 250 > 0.9
    assert out["days"][-1]["d"] == out["as_of"]


@pytest.mark.parametrize(("days", "ok"), [(60, False), (120, True), (320, False), (400, True)])
def test_young_stocks(days, ok):
    prices = make_prices(days=days)
    if ok:
        assert len(replay(prices)) >= 60
    else:
        with pytest.raises(ValueError):
            replay(prices)


def test_the_forecast_matches_what_the_nightly_job_serves():
    from backend.vol.precompute import bands_from_row, forecast_symbol

    prices = make_prices(days=1250)
    row = forecast_symbol("FAKE", prices, None)
    extra = pd.concat([prices, prices.iloc[[-1]].set_axis([prices.index[-1] + pd.offsets.BDay()])])
    # same corrections; the nightly model is refitted on all prices, the replay's is not, so allow a small gap
    served = np.log(bands_from_row(row)["1d"]["68"][1] / row["price"])
    assert replay(extra)[-1]["h68"] == pytest.approx(served, rel=0.12)
