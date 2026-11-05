import pytest

from backend.vol.service import get_bands
from tests.conftest import make_prices


def test_bands_have_the_right_shape():
    out = get_bands("fake", make_prices())
    assert out["ticker"] == "FAKE"
    for horizon in ("1d", "5d"):
        lo68, hi68 = out[horizon]["68"]
        lo95, hi95 = out[horizon]["95"]
        assert lo95 < lo68 < out["price"] < hi68 < hi95


def test_five_day_band_is_wider_than_one_day_band():
    out = get_bands("fake", make_prices())
    width = lambda h: out[h]["68"][1] - out[h]["68"][0]
    assert width("5d") > width("1d")


def test_too_little_history_is_rejected():
    with pytest.raises(ValueError):
        get_bands("fake", make_prices(days=100))
