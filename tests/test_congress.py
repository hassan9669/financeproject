from datetime import date

from backend.data_sources import congress

# Shaped like pypdf output of a House PTR: null-padded labels, and a row split by the next page's header
TEXT = (
    "Name: Hon. Test Member\nID Owner Asset Transaction\nType\nDate Notification\nDate\nAmount Cap.\nGains >\n$200?\n"
    "JT Apple Inc. - Common Stock (AAPL)\n[ST]\nP 02/07/2026 03/01/2026 $15,001 -\n$50,000\n"
    "F\x00\x00 S\x00\x00: New\nS\x00\x00 O\x00: Schwab 1234\n"
    "Exxon Mobil Corporation Common S (partial) 04/02/2026 04/10/2026 $1,001 -\n"
    "Filing ID #20000001\nID Owner Asset Transaction\nType\nDate Notification\nDate\nAmount Cap.\nGains >\n$200?\n"
    "Stock (XOM) [ST] $15,000\nF\x00 S\x00: New\n"
    "US Treasury Bill [GS]\nP 04/02/2026 04/10/2026 $50,001 - $100,000\nF S: New\n"
    "SP Berkshire Hathaway Inc. (BRK/B) [ST]\nS 05/01/2026 05/02/2026 Over $50,000,000\nF S: New\n"
    "* For the complete list of asset type abbreviations\nDigitally Signed: Hon. Test Member"
).replace("\x00", "")


def test_parse_ptr():
    t = congress.parse_ptr(TEXT)
    assert [(x["ticker"], x["tx_type"]) for x in t] == [("AAPL", "buy"), ("XOM", "sell_partial"), ("BRK.B", "sell")]
    assert t[0]["asset"] == "Apple Inc. - Common Stock"
    assert (t[0]["tx_date"], t[0]["notified"]) == (date(2026, 2, 7), date(2026, 3, 1))
    assert (t[0]["amount_low"], t[0]["amount_high"]) == (15_001, 50_000)
    assert (t[1]["amount_low"], t[1]["amount_high"]) == (1_001, 15_000)  # bracket recovered across the page break
    assert (t[2]["amount_low"], t[2]["amount_high"]) == (50_000_000, None)


def test_party_lookup():
    table = {"GA": [("McCormick", "Republican"), ("McBath", "Democrat")], "NY": [("Velázquez", "Democrat")],
             "TX": [("Green", "Democrat"), ("Green", "Republican")]}  # fmt: skip
    # the Clerk still files both under the seats they held before the redraw
    assert congress.party_for("Lucia Kay Ms McBath", "GA07", table) == "Democrat"
    assert congress.party_for("Richard Dean Dr McCormick", "GA06", table) == "Republican"
    assert congress.party_for("Nydia M. Velazquez", "NY07", table) == "Democrat"
    assert congress.party_for("Al Green", "TX09", table) is None
    assert congress.party_for("Someone Else", "GA01", table) is None
    assert congress.party_for("Lucia Kay Ms McBath", "", table) is None
