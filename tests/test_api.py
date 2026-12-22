import pytest
from fastapi.testclient import TestClient

from backend.main import app, get_market
from backend.providers import cached
from backend.providers.cached import CachedProvider
from backend.providers.calendar import last_finished_session
from tests.conftest import FakeProvider, MemoryDB


@pytest.fixture
def make_client(monkeypatch):
    mem = MemoryDB()
    for name in ("load_history", "save_history", "replace_history"):
        monkeypatch.setattr(cached.db, name, getattr(mem, name))

    def make(**kw):
        md = CachedProvider(FakeProvider(end=last_finished_session(settle=cached.SETTLE), **kw))
        app.dependency_overrides[get_market] = lambda: md
        return TestClient(app)  # no context manager: skips the lifespan, so no database is needed

    yield make
    app.dependency_overrides.clear()


@pytest.mark.parametrize(("rng", "n"), [("1M", 21), ("1Y", 252)])
def test_daily_history(make_client, rng, n):
    body = make_client().get(f"/history/aapl?range={rng}").json()
    assert body["ticker"] == "AAPL" and not body["intraday"]
    assert len(body["points"]) == n
    dates = [p["t"] for p in body["points"]]
    assert dates == sorted(dates)


@pytest.mark.parametrize("rng", ["1D", "5D"])
def test_intraday_history_is_regular_hours_only(make_client, rng):
    body = make_client().get(f"/history/AAPL?range={rng}").json()
    assert body["intraday"] and body["sessions"]
    assert body["points"]
    first_open, last_close = body["sessions"][0]["open"], body["sessions"][-1]["close"]
    assert all(first_open <= p["t"] < last_close for p in body["points"])


def test_bands(make_client):
    body = make_client().get("/bands/AAPL").json()
    assert set(body["1d"]) == {"68", "95"} and set(body["5d"]) == {"68", "95"}
    assert len(body["sessions"]) == 5 and body["sessions"][0] > body["as_of"]


def test_quote(make_client):
    body = make_client().get("/quote/AAPL").json()
    assert body["status"] in ("open", "closed")
    assert body["change"] == pytest.approx(body["price"] - body["prev_close"], abs=1e-3)
    assert body["opens"] < body["closes"]


@pytest.mark.parametrize("path", ["/history/ZZZZ", "/bands/ZZZZ", "/quote/ZZZZ"])
def test_unknown_ticker_is_404(make_client, path):
    assert make_client(known=False).get(path).status_code == 404


@pytest.mark.parametrize("ticker", ["a" * 11, "1ABC", "AA$PL", "AAPL;DROP"])
def test_malformed_tickers_are_rejected_before_any_lookup(make_client, ticker):
    assert make_client().get(f"/quote/{ticker}").status_code == 422


def test_unknown_range_is_rejected(make_client):
    assert make_client().get("/history/AAPL?range=10Y").status_code == 422


def test_watchlist_rows(make_client, monkeypatch):
    from backend import watchlist

    calendar = {"AAPL": {"date": "2027-01-27"}}
    monkeypatch.setattr(watchlist.finnhub, "analyst", lambda t: {"next": calendar.get(t)})
    monkeypatch.setattr(
        watchlist.fundamentals, "earnings", lambda t, md: {"avg_abs_move_8": 0.025, "next": {"date": "2027-02-02"}}
    )
    body = make_client().get("/watchlist?tickers=aapl, MSFT,AAPL,bad ticker!").json()
    rows = body["rows"]
    assert [r["ticker"] for r in rows] == ["AAPL", "MSFT"]  # upper-cased, de-duplicated, invalid dropped
    aapl, msft = rows
    assert aapl["price"] > 0 and 0 < aapl["expected_move"] < 0.2
    lo68, hi68 = aapl["range68"]
    lo95, hi95 = aapl["range95"]
    assert lo95 < lo68 < hi68 < hi95
    assert aapl["next_earnings"] == "2027-01-27" and aapl["earnings_estimated"] is False
    assert msft["next_earnings"] == "2027-02-02" and msft["earnings_estimated"] is True
    assert aapl["avg_earnings_move"] == 0.025


def test_watchlist_unknown_ticker_is_a_row_not_an_error(make_client, monkeypatch):
    from backend import watchlist

    monkeypatch.setattr(watchlist.finnhub, "analyst", lambda t: {"next": None})
    monkeypatch.setattr(watchlist.fundamentals, "earnings", lambda t, md: {})
    resp = make_client(known=False).get("/watchlist?tickers=ZZZZ")
    assert resp.status_code == 200
    assert "error" in resp.json()["rows"][0]
