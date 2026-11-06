from fastapi.testclient import TestClient

from backend.data_sources import finra
from backend.main import app

ROWS = [
    {
        "settlementDate": "2026-09-30",
        "currentShortPositionQuantity": 100,
        "changePercent": -5.0,
        "daysToCoverQuantity": 2.0,
    },
    {
        "settlementDate": "2026-10-15",
        "currentShortPositionQuantity": 120,
        "changePercent": 20.0,
        "daysToCoverQuantity": 2.5,
    },
]


def test_finra_symbol():
    assert finra.finra_symbol("brk-b") == finra.finra_symbol("BRK.B") == "BRKB"


def test_latest_short_interest(monkeypatch):
    monkeypatch.setattr(finra, "fetch", lambda t: ROWS if t.upper() == "AAPL" else [])
    monkeypatch.setattr(finra, "cached", lambda key, ttl, build: build())
    c = TestClient(app)
    body = c.get("/short/AAPL").json()
    assert body["settlement_date"] == "2026-10-15" and body["shares_short"] == 120 and body["days_to_cover"] == 2.5
    assert c.get("/short/ZZZZ").json()["shares_short"] is None
