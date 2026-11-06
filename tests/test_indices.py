from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from backend.data_sources import indices
from backend.main import app

MEMBERS = {"S&P 500": ["AAPL", "BRK.B", "MSFT"], "Dow 30": ["AAPL", "TRV"], "Nasdaq-100": ["AAPL", "MSFT"]}


@pytest.fixture
def client(monkeypatch):
    """Fake scraper and an in-memory index_members table, so no internet or Postgres is needed."""
    table: dict[str, tuple[datetime, list[str]]] = {}
    fetches: list[str] = []

    def fetch(name):
        fetches.append(name)
        return MEMBERS[name]

    monkeypatch.setattr(indices, "fetch", fetch)
    monkeypatch.setattr(indices.db, "index_updated_at", lambda n: table[n][0] if n in table else None)
    monkeypatch.setattr(indices.db, "replace_index_members", lambda n, t: table.__setitem__(n, (datetime.now(UTC), t)))
    monkeypatch.setattr(indices.db, "indices_for", lambda t: sorted(n for n, (_, m) in table.items() if t in m))
    c = TestClient(app)  # no context manager: skips the lifespan
    c.fetches = fetches
    return c


def test_sp500_membership(client):
    assert client.get("/indices/brk-b").json() == ["S&P 500"]
    assert client.get("/indices/ZZZZ").json() == []
    assert client.fetches == ["S&P 500", "Dow 30", "Nasdaq-100"]  # second request served from the stored copy


def test_dow30_membership(client):
    assert client.get("/indices/TRV").json() == ["Dow 30"]
    assert client.get("/indices/AAPL").json() == ["Dow 30", "Nasdaq-100", "S&P 500"]


def test_parse_spdr_file():
    from io import BytesIO

    import pandas as pd

    sheet = pd.DataFrame(
        [
            ["Fund Name:", "SPDR S&P 500", None],
            [None, None, None],
            ["Name", "Ticker", "Identifier"],
            ["APPLE INC", "AAPL", "037833100"],
            ["BERKSHIRE HATHAWAY INC CL B", "BRK.B", "084670702"],
            ["US DOLLAR", "CASH_USD", "-"],
            [None, None, None],
            ["Before investing in a fund, read the prospectus.", None, None],
        ]
    )
    buf = BytesIO()
    sheet.to_excel(buf, header=False, index=False)
    df = indices.parse_spdr(buf.getvalue())
    assert df[["ticker", "cusip"]].values.tolist() == [["AAPL", "037833100"], ["BRK.B", "084670702"]]
