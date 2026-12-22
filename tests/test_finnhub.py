from fastapi.testclient import TestClient

from backend.data_sources import finnhub
from backend.main import app

FAKE = {
    "/calendar/earnings": {
        "earningsCalendar": [
            {"symbol": "AAPL", "date": "2999-01-27", "hour": "amc", "epsEstimate": 2.9, "revenueEstimate": 155e9},
            {"symbol": "TINY", "date": "2999-01-26", "hour": "", "epsEstimate": -0.1, "revenueEstimate": 0},
        ]
    },
    "/stock/earnings": [
        {"period": "2026-09-30", "estimate": 2.0, "actual": 2.1},
        {"period": "2026-06-30", "estimate": 1.9, "actual": 1.8},
        {"period": "2026-03-31", "estimate": 1.9, "actual": 1.9},  # in line is not a beat
    ],
    "/stock/recommendation": [
        {"period": "2026-10-01", "strongBuy": 1, "buy": 2, "hold": 3, "sell": 4, "strongSell": 5},
        {"period": "2026-11-01", "strongBuy": 11, "buy": 19, "hold": 15, "sell": 3, "strongSell": 1},
    ],
    "/stock/metric": {"metric": {"forwardPE": 35.7}},
}


def client(monkeypatch):
    monkeypatch.setattr(finnhub, "_get", lambda path, **_: FAKE[path])
    monkeypatch.setattr(finnhub, "cached", lambda key, ttl, build: build())
    return TestClient(app)


def test_analyst(monkeypatch):
    a = client(monkeypatch).get("/analyst/AAPL").json()
    assert a["forward_pe"] == 35.7
    assert a["next"]["date"] == "2999-01-27" and a["next"]["hour"] == "after close"  # other tickers' rows ignored
    assert (a["beat"]["beats"], a["beat"]["total"]) == (1, 3)
    assert a["ratings"][0]["period"] == "2026-11-01" and a["ratings"][0]["strong_buy"] == 11


def test_earnings_week(monkeypatch):
    rows = client(monkeypatch).get("/market/earnings").json()["rows"]
    assert [r["ticker"] for r in rows] == ["TINY", "AAPL"]  # date order
    assert rows[0]["hour"] is None and rows[0]["revenue_estimate"] is None  # Finnhub's 0 means no estimate


def test_earnings_week_lists_each_report_once(monkeypatch):
    from backend.data_sources import finnhub

    rows = [
        {"symbol": "MSS", "date": "2026-12-21", "epsEstimate": e, "revenueEstimate": r}
        for e, r in ((0.2, 22), (0.6, 26))
    ]
    monkeypatch.setattr(finnhub, "_get", lambda *a, **k: {"earningsCalendar": rows})
    monkeypatch.setattr(finnhub, "cached", lambda key, ttl, build: build())
    got = finnhub.earnings_week()["rows"]
    assert [(r["ticker"], r["revenue_estimate"]) for r in got] == [("MSS", 26)]


def test_earnings_week_leaves_out_reports_without_estimates(monkeypatch):
    rows = [
        {"symbol": "FUND", "date": "2026-12-21", "epsEstimate": None, "revenueEstimate": 0},
        {"symbol": "AAPL", "date": "2026-12-21", "epsEstimate": 2.9, "revenueEstimate": 155e9},
    ]
    monkeypatch.setitem(FAKE, "/calendar/earnings", {"earningsCalendar": rows})
    got = client(monkeypatch).get("/market/earnings").json()["rows"]
    assert [r["ticker"] for r in got] == ["AAPL"]
