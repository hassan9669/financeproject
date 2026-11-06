import math
from datetime import date

from backend.data_sources import options


def snap(bid, ask, iv):
    return {"latestQuote": {"bp": bid, "ap": ask}, "impliedVolatility": iv}


def test_parse_occ():
    assert options.parse_occ("AAPL261111C00352500") == ("AAPL", date(2026, 11, 11), "C", 352.5)
    assert options.parse_occ("AAPL1261111P00100000")[0] == "AAPL1"


def test_chain_filters_bad_quotes_and_adjusted_roots():
    rows = options.chain_rows(
        {
            "XYZ261120C00100000": snap(4.9, 5.1, 0.4),
            "XYZ261120P00100000": snap(0, 5.1, 0.4),  # no bid
            "XYZ261120C00105000": snap(1.0, 3.0, 0.4),  # spread too wide
            "XYZ261120P00105000": snap(5.0, 5.2, None),  # no IV
            "XYZ1261120C00100000": snap(4.9, 5.1, 0.4),  # adjusted contract
            "XYZ261127C00100000": snap(5.9, 6.1, 0.4),
        }
    )
    assert [(r["expiry"].day, r["type"], r["strike"]) for r in rows] == [(20, "C", 100.0), (27, "C", 100.0)]


def test_event_move_strips_ordinary_volatility():
    # after-close report Thu 11-12: pre expiry Wed 11-11, post expiry Fri 11-13 (covers the Fri reaction)
    chain = {
        "XYZ261111C00100000": snap(1.95, 2.05, 0.30),
        "XYZ261111P00100000": snap(1.95, 2.05, 0.30),
        "XYZ261113C00100000": snap(4.95, 5.05, 0.60),
        "XYZ261113P00100000": snap(4.95, 5.05, 0.60),
    }
    today = date(2026, 11, 6)
    m = options.implied_move(options.chain_rows(chain), 100.0, date(2026, 11, 12), "after close", today)
    assert m["expiry"] == "2026-11-13" and m["pre_expiry"] == "2026-11-11"
    assert math.isclose(m["raw_move"], 0.10)
    expected = math.sqrt(2 / math.pi) * math.sqrt((0.6**2 - 0.3**2) * options.years(today, date(2026, 11, 13)))
    assert math.isclose(m["event_move"], expected)


def test_interpolates_between_strikes():
    chain = {
        "XYZ261113C00100000": snap(5.9, 6.1, 0.5),
        "XYZ261113P00100000": snap(3.9, 4.1, 0.5),  # straddle 10 at 100
        "XYZ261113C00110000": snap(2.9, 3.1, 0.5),
        "XYZ261113P00110000": snap(8.9, 9.1, 0.5),  # straddle 12 at 110
    }
    a = options.atm(options.chain_rows(chain), date(2026, 11, 13), 105.0)
    assert math.isclose(a["straddle"], 11.0)


def test_before_open_report_uses_same_day_expiry():
    assert options.reaction_window(date(2026, 11, 13), "before open") == (date(2026, 11, 12), date(2026, 11, 13))
    assert options.reaction_window(date(2026, 11, 13), "after close") == (date(2026, 11, 13), date(2026, 11, 16))
