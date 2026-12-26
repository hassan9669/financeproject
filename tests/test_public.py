"""The public edition: only free-to-republish sources, and the parsing and arithmetic behind its numbers."""

import io
import re
import subprocess
import sys
import zipfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend import fundamentals
from backend.data_sources import sec_prices
from backend.public import app as public_app
from backend.public import guard, income, market, news, prices, store
from data_tools import public_update as job

ROOT = Path(__file__).resolve().parents[1]


# ---- licences --------------------------------------------------------------------------------------------


def test_public_site_never_loads_a_source_that_bans_republishing():
    code = "import sys, backend.public.app, data_tools.public_update; print(*sys.modules)"
    loaded = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    banned = {f"backend.data_sources.{m}" for m in ("finnhub", "finra", "options", "composite")}
    assert not (banned | {"backend.news", "yfinance"}) & set(loaded.split())


def test_public_code_never_opens_the_alpaca_feed():
    files = [*(ROOT / "backend" / "public").glob("*.py"), ROOT / "data_tools" / "public_update.py"]
    text = "\n".join(f.read_text(encoding="utf-8") for f in files)
    assert "AlpacaProvider" not in text
    assert not re.search(r"FROM (daily_prices|expected_moves|index_members)", text)


# ---- prices ----------------------------------------------------------------------------------------------


def series(values, start="2024-01-02"):
    return pd.Series(np.asarray(values, float), index=prices.sessions(pd.Timestamp(start), "2026-11-27")[: len(values)])


def test_usual_move_matches_the_spread_of_a_random_walk():
    rng = np.random.default_rng(1)
    s = series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, 400))))
    moves = prices.usual_moves(s)
    assert moves[1][0] == pytest.approx(0.838 * 0.02, rel=0.12)
    assert moves[21][0] / moves[1][0] == pytest.approx(0.910 / 0.838 * np.sqrt(21))
    assert prices.usual_moves(s.iloc[:20]) is None


def test_a_move_over_missing_sessions_is_shared_between_them():
    r2 = prices.squared_moves(np.array([0.0, np.nan, np.nan, 0.06]))
    assert np.isnan(r2[0]) and r2[1:] == pytest.approx([0.06**2 / 3] * 3)


def test_record_only_uses_closes_that_were_public():
    calm, wild = np.full(420, 0.005), np.full(20, 0.08)
    sign = np.where(np.arange(440) % 2, 1, -1)
    rec = prices.record(series(100 * np.exp(np.cumsum(np.r_[calm, wild] * sign))))
    # the last sessions turned wild, but on those days the newest public close was weeks older
    assert rec["days"][-1]["h68"] < 0.01
    assert not any(abs(d["r"]) <= d["h95"] for d in rec["days"][-20:])


# ---- splits ----------------------------------------------------------------------------------------------


def split_case(values, ratio, symbol="X", days=("2026-01-05", "2026-01-06", "2026-01-07")):
    n = len(values)
    return sec_prices.adjust_checked(
        pd.Series(values, dtype=float), pd.Series(["A"] * n), pd.Series(pd.to_datetime(list(days)[:n])), symbol,
        lambda before, after: ratio,
    ).tolist()  # fmt: skip


def test_a_fall_of_a_third_is_not_a_split_when_the_shares_stayed_the_same():
    assert split_case([150, 100, 101], ratio=1.01) == [150, 100, 101]
    assert split_case([150, 100, 101], ratio=None) == [150, 100, 101]


def test_the_share_count_sets_the_ratio_when_the_split_day_also_moved():
    # 10-for-1 on a day the stock rose 20%: the price alone says 8-for-1
    assert split_case([1000, 120, 121], ratio=9.98) == pytest.approx([100, 120, 121])


def test_a_clean_split_without_share_counts_still_counts():
    assert split_case([400, 100, 101], ratio=None) == pytest.approx([100, 100, 101])


def test_a_spin_off_is_not_a_fall():
    a = (
        pd.Series([80.0, 20.0, 21.0]),
        pd.Series(["A"] * 3),
        pd.Series(pd.to_datetime(["2026-01-05", "2026-01-06", "2026-01-07"])),
    )
    same = lambda before, after: 1.0  # noqa: E731
    assert sec_prices.adjust_checked(*a, "X", same).tolist() == [80, 20, 21]
    assert sec_prices.adjust_checked(*a, "X", same, lambda *_: True).tolist() == pytest.approx([20, 20, 21])


def test_a_placeholder_first_price_is_dropped():
    new = pd.DataFrame({"date": pd.to_datetime(["2026-01-05", "2026-01-06"]), "cusip": "A", "price": [0.01, 50.0]})
    assert job.join(None, new)[1] == [50.0]


def test_known_split():
    assert split_case([755, 94], None, "SNDK", ("2026-11-19", "2026-11-20"))[0] == pytest.approx(755 / 8)


def test_share_counts_pick_the_nearest_reports_on_each_side(monkeypatch):
    c = sec_prices.ShareCounts()
    counts = {(2025, 4): (pd.Timestamp("2025-10-20"), 100.0), (2026, 1): (pd.Timestamp("2026-01-20"), 400.0)}
    monkeypatch.setattr(c, "_quarter", lambda y, q: {7: counts[y, q]} if (y, q) in counts else {})
    assert c.ratio(7, pd.Timestamp("2025-12-01"), pd.Timestamp("2025-12-02")) == 4
    assert c.ratio(8, pd.Timestamp("2025-12-01"), pd.Timestamp("2025-12-02")) is None


def test_new_closes_restate_the_stored_ones_after_a_split():
    old = {
        "dates": [date(2026, 1, 2), date(2026, 1, 5)],
        "closes": [390.0, 400.0],
        "last_raw": 400.0,
        "last_cusip": "A",
    }
    new = pd.DataFrame({"date": pd.to_datetime(["2026-01-05", "2026-01-06"]), "cusip": "A", "price": [400.0, 101.0]})
    days, closes, raw, _ = job.join(old, new, "X", lambda before, after: 4.0)
    assert days == [date(2026, 1, 2), date(2026, 1, 5), date(2026, 1, 6)]
    assert closes == pytest.approx([97.5, 100, 101]) and raw == 101


def test_a_ticker_taken_over_by_another_company_starts_again():
    new = pd.DataFrame({
        "date": pd.to_datetime(["2026-01-05", "2026-01-06", "2026-01-07"]),
        "cusip": ["111111AA", "222222AA", "222222AA"], "price": [0.01, 50.0, 51.0],
    })  # fmt: skip
    assert job.join(None, new)[1] == [50.0, 51.0]


def eps(*reports):
    return {"EarningsPerShareDiluted": {"units": {"USD/shares": [
        {"start": s, "end": e, "filed": f, "val": v} for s, e, f, v in reports
    ]}}}  # fmt: skip


def test_eps_is_restated_in_todays_shares():
    g = eps(
        ("2023-01-01", "2023-03-31", "2023-05-01", 1.00), ("2023-04-01", "2023-06-30", "2023-08-01", 2.00),
        ("2023-07-01", "2023-09-30", "2023-11-01", 3.00), ("2023-01-01", "2023-12-31", "2024-02-01", 10.00),
        ("2023-04-01", "2023-06-30", "2024-08-01", 0.20), ("2023-07-01", "2023-09-30", "2024-11-01", 0.30),
        ("2023-01-01", "2023-12-31", "2025-02-01", 1.00),
    )  # fmt: skip
    assert fundamentals.share_splits(g) == [("2024-08-01", 10)]
    q = fundamentals.quarters(fundamentals.durations(g, fundamentals.EPS, "USD/shares"))
    assert q.tolist() == pytest.approx([0.10, 0.20, 0.30, 0.40])


def test_one_restated_figure_is_not_a_split():
    g = eps(("2023-01-01", "2023-03-31", "2023-05-01", 1.0), ("2023-01-01", "2023-03-31", "2024-05-01", 0.5))
    assert fundamentals.share_splits(g) == []


# ---- income forecast -------------------------------------------------------------------------------------


def facts(tags):
    def units(first, last, base):
        ends = pd.date_range(first, last, freq="QE")
        return [
            {"start": str((e - pd.offsets.QuarterEnd()).date() + pd.Timedelta(days=1)), "end": str(e.date()),
             "filed": str((e + pd.Timedelta(days=30)).date()), "form": "10-Q", "val": base + i}
            for i, e in enumerate(ends)
        ]  # fmt: skip

    return {"facts": {"us-gaap": {t: {"units": {"USD": units(*span)}} for t, span in tags.items()}}}


def test_revenue_comes_from_the_tag_the_company_still_uses():
    f = facts({
        "SalesRevenueNet": ("2008-03-31", "2018-06-30", 100),
        "RevenueFromContractWithCustomerExcludingAssessedTax": ("2018-03-31", "2026-09-30", 500),
        "NetIncomeLoss": ("2008-03-31", "2026-09-30", 10),
    })  # fmt: skip
    rev, ni = income.company_quarters(f)
    assert rev["end"].iloc[-1] == ni["end"].iloc[-1] == pd.Timestamp("2026-09-30")
    assert pd.Timestamp(income.next_quarter(rev, ni, pd.Timestamp("2026-12-26"))) == pd.Timestamp("2026-12-31")


def test_no_forecast_for_a_company_that_stopped_filing():
    q = income.company_quarters(
        facts({"Revenues": ("2015-03-31", "2024-09-30", 1), "NetIncomeLoss": ("2015-03-31", "2024-09-30", 1)})
    )
    assert income.next_quarter(*q, pd.Timestamp("2026-12-26")) is None


def test_a_reported_quarter_joins_the_record_once():
    last = {"end": "2026-09-30", "net_income": 90.0, "net_income_ago": 70.0}
    ni = pd.DataFrame({"end": pd.to_datetime(["2026-06-30", "2026-09-29"]), "val": [80.0, 100.0]})
    track = job.settle([], last, ni)
    assert track == [{"end": "2026-09-30", "forecast": 90.0, "actual": 100.0, "year_ago": 70.0}]
    assert job.settle(track, last, ni) == track
    assert job.settle([], last, ni.iloc[:1]) == []


# ---- filings and other sources ---------------------------------------------------------------------------


def test_fund_holdings():
    xml = b"""<edgarSubmission xmlns="http://www.sec.gov/edgar/nport"><formData><genInfo><repPdDate>2026-07-31</repPdDate></genInfo>
    <invstOrSecs><invstOrSec><name>Apple Inc</name><cusip>037833100</cusip><pctVal>7.1</pctVal>
    <payoffProfile>Long</payoffProfile><assetCat>EC</assetCat></invstOrSec>
    <invstOrSec><name>A future</name><cusip>N/A</cusip><pctVal>0.1</pctVal><payoffProfile>N/A</payoffProfile>
    <assetCat>DE</assetCat></invstOrSec></invstOrSecs></formData></edgarSubmission>"""
    assert job.parse_nport(xml) == (date(2026, 7, 31), [("037833100", "Apple Inc", 7.1)])


def test_8k_feed():
    feed = b"""<feed xmlns="http://www.w3.org/2005/Atom">
    <entry><title>8-K - Example Corp (0000000123) (Filer)</title><link href="https://www.sec.gov/x-index.htm"/>
    <summary>Item 2.02: Results Item 9.01: Exhibits</summary><updated>2026-12-23T17:27:01-05:00</updated></entry>
    <entry><title>10-Q - Other (0000000456) (Filer)</title><link href="https://www.sec.gov/y"/></entry></feed>"""
    [e] = market.parse_feed(feed)
    assert (e["cik"], e["items"], e["url"]) == (123, ["2.02", "9.01"], "https://www.sec.gov/x-index.htm")


def test_treasury_yields():
    text = 'Date,"1 Mo","3 Mo","2 Yr","10 Yr","30 Yr"\n12/23/2026,4.0,3.6,3.5,4.2,4.8\n12/22/2026,4.0,3.5,,4.1,4.7\n'
    rows = market.parse_yields(text)
    assert [r["date"] for r in rows] == ["2026-12-22", "2026-12-23"]
    assert rows[0]["2-year"] is None and rows[1]["10-year"] == 4.2


FORM4 = """<SEC-DOCUMENT><XML>
<ownershipDocument><issuer><issuerTradingSymbol>brk.b</issuerTradingSymbol></issuer>
<reportingOwner><reportingOwnerId><rptOwnerName>DOE JANE</rptOwnerName></reportingOwnerId></reportingOwner>
<nonDerivativeTable><nonDerivativeTransaction><transactionDate><value>2026-12-16-05:00</value></transactionDate>
<transactionCoding><transactionCode>{code}</transactionCode></transactionCoding>
<transactionAmounts><transactionShares><value>1000</value></transactionShares>
<transactionPricePerShare><value>50</value></transactionPricePerShare>
<transactionAcquiredDisposedCode><value>A</value></transactionAcquiredDisposedCode></transactionAmounts>
</nonDerivativeTransaction></nonDerivativeTable></ownershipDocument></XML>"""


def test_insider_buys_keep_open_market_purchases_only():
    [b] = job.buys_in(FORM4.format(code="P"))
    assert (b["symbol"], b["date"], b["value"]) == (store.key("BRK-B"), "2026-12-16", 50_000)
    assert job.buys_in(FORM4.format(code="A")) == []


def test_daily_form_index_lists_each_form_once():
    index = (
        "4         A CO      1  20261216  edgar/data/1/0001-26-1.txt\n"
        "4         DOE JANE  2  20261216  edgar/data/2/0001-26-1.txt\n"
        "4/A       B CO      3  20261216  edgar/data/3/0001-26-2.txt\n"
    )
    assert job.form4_paths(index) == ["edgar/data/1/0001-26-1.txt"]


# ---- headlines -------------------------------------------------------------------------------------------


def gkg(title, orgs):
    f = [""] * 27
    f[1], f[3], f[4], f[14] = "20261225120000", "example.com", "https://example.com/a", orgs
    f[26] = f"<PAGE_TITLE>{title}</PAGE_TITLE>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("x.csv", "\t".join(f))
    return buf.getvalue()


@pytest.mark.parametrize(
    ("title", "kept"),
    [
        ("Netflix stock fell 33% in 2026 &#x2013; is it a buy?", True),
        ("3 best new Netflix series to watch this weekend", False),
        ("Pomerantz LLP alerts Netflix investors to a lawsuit", False),
        ("Netflixes everywhere as shares of time spent rise", False),
    ],
)
def test_headlines_must_name_the_company_and_read_like_business(title, kept):
    found = news.stories(gkg(title, "netflix,1;"), *news.matcher({"NFLX": ["Netflix"], "NWS": ["News"]}))
    assert bool(found) == kept


def test_travel_visas_are_not_visa():
    assert not news.is_business("Visa", "US raises Visa fees for foreign investors")
    assert news.is_business("Visa", "Visa to face antitrust lawsuit over debit cards")


def test_outlet_name_is_cut_from_the_headline():
    assert (
        news.clean_title("Nvidia beats revenue forecasts again | Example News")
        == "Nvidia beats revenue forecasts again"
    )


# ---- the website -----------------------------------------------------------------------------------------


def test_request_allowance_refills():
    now = [0.0]
    a = guard.Allowance(burst=2, refill=1, clock=lambda: now[0])
    assert [a.take("x"), a.take("x")] == [0, 0]
    assert a.take("x") > 0 and a.take("y") == 0
    now[0] = 1.0
    assert a.take("x") == 0


def test_forged_forwarded_address_is_ignored(monkeypatch):
    scope = {"headers": [(b"x-forwarded-for", b"6.6.6.6, 9.9.9.9")], "client": ("1.1.1.1", 1)}
    assert guard.visitor(scope) == "1.1.1.1"
    monkeypatch.setenv("TRUST_PROXY", "1")
    assert guard.visitor(scope) == "9.9.9.9"


@pytest.fixture
def client():
    return TestClient(public_app.app)  # without its lifespan: no database


def test_health_says_when_the_database_is_down_and_when_data_is_old(client, monkeypatch):
    def down(*_):
        raise OSError("no database")

    monkeypatch.setattr(store, "one", down)
    assert client.get("/api/health").status_code == 503
    monkeypatch.setattr(store, "one", lambda *_: {"close": date(2026, 1, 1), "age": 99})
    monkeypatch.setattr(store, "rows", lambda *_: [{"step": "news", "late": True}, {"step": "closes", "late": False}])
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["stale"] == ["news", "closing prices"]


def test_unknown_stock_and_bad_requests(client, monkeypatch):
    monkeypatch.setattr(prices, "load", lambda t: pd.Series(dtype=float, index=pd.DatetimeIndex([])))
    assert client.get("/api/price/ZZZZ").status_code == 404
    assert client.get("/api/price/1%27%20OR%201").status_code == 422
    assert client.get("/api/market/members?index=FTSE").status_code == 422
    assert client.get("/api/quote/AAPL").status_code == 404


def test_every_answer_carries_the_security_headers(client):
    h = client.get("/api/nothing").headers
    assert "default-src 'self'" in h["content-security-policy"] and h["x-content-type-options"] == "nosniff"


def test_page_titles_are_escaped(monkeypatch, tmp_path):
    (tmp_path / "index.html").write_text("<html><title>x</title></html>", encoding="utf-8")
    monkeypatch.setattr(public_app, "DIST", tmp_path)
    monkeypatch.setattr(fundamentals, "lookup", lambda t: {"name": 'A "B" <script>'})
    body, status = public_app.page_html("stock/ABC", "https://example.com")
    assert status == 200 and "<script>" not in body and "&lt;script&gt;" in body
    body, status = public_app.page_html('nope"><script>', "https://example.com")
    assert status == 404 and "<script>" not in body
