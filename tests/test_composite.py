import pytest

from backend.data_sources import composite
from backend.providers.alpaca import UpstreamError

RESULT = {
    "meta": {"regularMarketPrice": 23900.0, "chartPreviousClose": 23808.48},
    "timestamp": [1793975400, 1793975700],
    "indicators": {"quote": [{"close": [23808.4785, None]}]},
}


def test_points_from_yahoo_payload():
    assert composite.yahoo_points(RESULT, True) == [{"t": "2026-11-06T09:30:00-05:00", "close": 23808.48}]
    assert composite.yahoo_points(RESULT, False) == [{"t": "2026-11-06", "close": 23808.48}]


def test_level_against_previous_close():
    lv = composite.level(RESULT)
    assert lv["level"] == 23900.0 and lv["change"] == 91.52 and lv["spark"] == [23808.48]
    assert round(lv["change_pct"], 3) == 0.384


def test_level_carries_its_session_date():
    lv = composite.level(RESULT | {"meta": RESULT["meta"] | {"regularMarketTime": 1793975700}})
    assert lv["date"] == "2026-11-06"


def test_live_close_replaces_or_extends_the_daily_chart():
    pts = [{"t": "2026-11-05", "close": 100.0}, {"t": "2026-11-06", "close": 101.0}]
    same_day = composite.with_live_close(pts, {"date": "2026-11-06", "level": 102.5})
    assert same_day[-1] == {"t": "2026-11-06", "close": 102.5} and len(same_day) == 2
    next_day = composite.with_live_close(pts, {"date": "2026-11-09", "level": 99.0})
    assert next_day[-1] == {"t": "2026-11-09", "close": 99.0} and len(next_day) == 3
    assert composite.with_live_close(pts, {"date": "2026-11-04", "level": 1.0}) == pts
    assert composite.with_live_close(pts, None) == pts


def test_level_without_previous_close_fails_loudly():
    with pytest.raises(UpstreamError):
        composite.level({"meta": {"regularMarketPrice": 1.0}})
