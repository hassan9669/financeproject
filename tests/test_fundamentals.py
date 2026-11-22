import pandas as pd
import pytest

from backend import fundamentals as F
from backend.insiders import parse_form4
from backend.marketwide import FUND


def fact(start, end, val, filed="2025-01-01"):
    return {"start": start, "end": end, "val": val, "filed": filed}


def test_q4_is_derived_from_the_annual_figure():
    g = {"Revenues": {"units": {"USD": [
        fact("2024-01-01", "2024-03-31", 10), fact("2024-04-01", "2024-06-30", 20),
        fact("2024-07-01", "2024-09-30", 30), fact("2024-01-01", "2024-12-31", 100),
    ]}}}  # fmt: skip
    q = F.quarters(F.durations(g, ["Revenues"], "USD"))
    assert list(q.values) == [10, 20, 30, 40]
    assert q.index[-1] == pd.Timestamp("2024-12-31")


def test_restatements_win_and_earlier_tags_take_priority():
    g = {
        "A": {
            "units": {
                "USD": [
                    fact("2024-01-01", "2024-03-31", 1, "2024-05-01"),
                    fact("2024-01-01", "2024-03-31", 2, "2025-05-01"),
                ]
            }
        },  # fmt: skip
        "B": {"units": {"USD": [fact("2024-01-01", "2024-03-31", 99), fact("2023-10-01", "2023-12-31", 7)]}},
    }
    q = F.quarters(F.durations(g, ["A", "B"], "USD"))
    assert q[pd.Timestamp("2024-03-31")] == 2  # newest filing of the first tag
    assert q[pd.Timestamp("2023-12-31")] == 7  # the second tag fills periods the first lacks


@pytest.mark.parametrize(
    ("end", "fye", "expected"),
    [
        ("2025-12-27", "0926", (2026, 1)),  # Apple: fiscal year ends late September
        ("2026-09-26", "0926", (2026, 4)),
        ("2026-06-30", "1231", (2026, 2)),
        ("2026-09-30", "0630", (2027, 1)),  # Microsoft
    ],
)
def test_fiscal_labels(end, fye, expected):
    assert F.fiscal_label(pd.Timestamp(end), fye) == expected


def test_ttm_never_uses_stale_quarters():
    rows = [{"end": e, "eps": v} for e, v in [("2025-03-31", 1), ("2025-06-30", 1), ("2025-09-30", 1),
                                               ("2025-12-31", 1), ("2026-03-31", None)]]  # fmt: skip
    assert F.ttm(rows, "eps") is None
    assert F.ttm(rows[:4], "eps") == 4


def test_reaction_uses_the_first_session_that_trades_on_the_news():
    closes = pd.Series([100.0, 110.0, 99.0], index=pd.to_datetime(["2026-01-05", "2026-01-06", "2026-01-07"]))
    after = F.reaction(pd.Timestamp("2026-01-06 16:30"), closes)
    before = F.reaction(pd.Timestamp("2026-01-06 07:00"), closes)
    assert after == {"date": "2026-01-07", "move": pytest.approx(-0.1)}
    assert before == {"date": "2026-01-06", "move": pytest.approx(0.1)}


def test_next_report_repeats_last_years_calendar():
    times = [pd.Timestamp(d) for d in ["2025-01-30 16:30", "2025-05-01 16:30", "2025-07-31 16:30",
                                       "2025-10-30 16:30"]]  # fmt: skip
    nxt = F.next_report(times, today=pd.Timestamp("2025-11-05").date())
    assert nxt == {"date": "2026-01-29", "timing": "after close", "confirmed": False}


FORM4 = b"""<?xml version="1.0"?>
<ownershipDocument>
  <reportingOwner>
    <reportingOwnerId><rptOwnerName>Doe Jane</rptOwnerName></reportingOwnerId>
    <reportingOwnerRelationship><isDirector>false</isDirector><isOfficer>true</isOfficer>
      <officerTitle>CFO</officerTitle></reportingOwnerRelationship>
  </reportingOwner>
  <aff10b5One>true</aff10b5One>
  <nonDerivativeTable>
    <nonDerivativeTransaction>
      <transactionDate><value>2026-10-27</value></transactionDate>
      <transactionCoding><transactionCode>S</transactionCode></transactionCoding>
      <transactionAmounts>
        <transactionShares><value>100</value></transactionShares>
        <transactionPricePerShare><value>50.5</value></transactionPricePerShare>
        <transactionAcquiredDisposedCode><value>D</value></transactionAcquiredDisposedCode>
      </transactionAmounts>
      <postTransactionAmounts><sharesOwnedFollowingTransaction><value>900</value></sharesOwnedFollowingTransaction>
      </postTransactionAmounts>
    </nonDerivativeTransaction>
  </nonDerivativeTable>
</ownershipDocument>"""


def test_form4_parsing():
    [t] = parse_form4(FORM4)
    assert t["insider"] == "Doe Jane" and t["role"] == "CFO"
    assert t["type"] == "Sell" and t["planned"] and not t["acquired"]
    assert t["value"] == pytest.approx(5050) and t["owned_after"] == 900


def test_form4_rejects_entity_expansion():
    bomb = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><ownershipDocument>&a;</ownershipDocument>'
    with pytest.raises(Exception):  # noqa: B017  defusedxml refuses entity declarations
        parse_form4(bomb)


@pytest.mark.parametrize(
    ("name", "fund"),
    [
        ("SPDR S&P 500 ETF TRUST", True),
        ("INVESCO QQQ TRUST, SERIES 1", True),
        ("NORTHERN TRUST CORP", False),
        ("Apple Inc.", False),
    ],  # fmt: skip
)
def test_fund_filter(name, fund):
    assert bool(FUND.search(name)) is fund


def test_search_matches_words_and_ignores_suffix_spelling(monkeypatch):
    from backend import fundamentals

    companies = [
        [1, "Sandisk Corp", "SNDK", "Nasdaq"],
        [2, "Apple Inc.", "AAPL", "Nasdaq"],
        [3, "Apple Hospitality REIT, Inc.", "APLE", "NYSE"],
        [4, "JPMORGAN CHASE & CO", "JPM", "NYSE"],
    ]
    monkeypatch.setattr(fundamentals.sec, "company_list", lambda: companies)
    tickers = lambda q: [r["ticker"] for r in fundamentals.search(q)]  # noqa: E731
    assert tickers("SanDisk Corporation") == ["SNDK"]
    assert tickers("sandisk") == ["SNDK"]
    assert tickers("AAPL")[0] == "AAPL"
    assert tickers("apple inc") == ["AAPL", "APLE"]
    assert tickers("J.P. Morgan") == ["JPM"]
    assert tickers("zzzz nothing") == []


def test_release_times_are_utc_for_every_reporter():
    from backend.fundamentals import release_times, timing

    pre_market = [{"form": "8-K", "items": "2.02,9.01", "acceptanceDateTime": "2026-10-13T10:30:38.000Z"}]  # JPM
    after_close = [{"form": "8-K", "items": "2.02", "acceptanceDateTime": "2026-11-02T21:30:23.000Z"}]  # AAPL
    assert [timing(t) for t in release_times(pre_market)] == ["before open"]
    assert [timing(t) for t in release_times(after_close)] == ["after close"]
    assert release_times(pre_market)[0].hour == 6
