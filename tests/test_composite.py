from datetime import date

from backend.data_sources import composite


def test_points_from_nasdaq_payloads():
    intra = composite.intraday_points({"chart": [{"z": {"dateTime": "9:30 AM ET"}, "y": 24624.09}]}, date(2026, 11, 6))
    assert intra == [{"t": "2026-11-06T09:30:00-05:00", "close": 24624.09}]
    daily = composite.daily_points(
        {
            "tradesTable": {
                "rows": [{"date": "11/05/2026", "close": "24,315.00"}, {"date": "11/04/2026", "close": "25,736.51"}]
            }
        }
    )
    assert [p["t"] for p in daily] == ["2026-11-04", "2026-11-05"] and daily[1]["close"] == 24315.0
