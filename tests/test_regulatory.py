from datetime import date

from backend.data_sources import regulatory

LISTING = b"""<html><body><table><tbody>
<tr class="pr-list-page-row"><td><time datetime="2026-03-13T20:07:21Z">March 13, 2026</time></td>
<td><div class='release-view__respondents'><a href='https://www.sec.gov/files/litigation/admin/2026/34-1.pdf'>The Boeing
Company and Someone</a></div><div class="view-table_subfield view-table_subfield_release_number">
<span class="view-table_subfield_label">Release No.</span>
<span class="view-table_subfield_value">34-1</span></div></td></tr>
<tr class="pr-list-page-row"><td><time datetime="2010-01-01T00:00:00Z">Jan 1, 2010</time></td>
<td><div class='release-view__respondents'><a href='/enforcement-litigation/x/lr-2'>Boeing old</a></div></td></tr>
</tbody></table></body></html>"""


def test_short_name():
    assert regulatory.short_name("WELLS FARGO & COMPANY/MN") == "WELLS FARGO"
    assert regulatory.short_name("AMAZON COM INC") == "AMAZON"
    assert regulatory.short_name("Meta Platforms, Inc.") == "Meta Platforms"


def test_terms_use_aliases():
    assert regulatory.terms_for("GOOGL", "Alphabet Inc.") == ["Alphabet", "Google"]
    assert regulatory.terms_for("NVDA", "NVIDIA CORP") == ["NVIDIA"]


def test_mentions_whole_words():
    assert regulatory.mentions("Commission fines Meta", ["Meta"])
    assert not regulatory.mentions("Metadata rules", ["Meta"])


def test_sec_listing_window():
    (item,) = regulatory.parse_sec_listing(LISTING, "Administrative proceeding", date(2021, 1, 1))
    assert item["title"] == "The Boeing Company and Someone"
    assert item["detail"] == "Administrative proceeding 34-1"


def test_bill_ids_and_quarters():
    assert regulatory.bill_id("BILLS-119hr564ih") == (119, "hr", 564)
    assert regulatory.bill_id("BILLS-119sjres12is") == (119, "sjres", 12)
    q = regulatory.quarters(
        [{"date": "2026-02-01", "kind": "congress"}, {"date": "2026-03-01", "kind": "enforcement"}],
        date(2025, 11, 5),
        date(2026, 4, 2),
    )
    assert [x["quarter"] for x in q] == ["2025 Q4", "2026 Q1", "2026 Q2"]
    assert q[1] == {"quarter": "2026 Q1", "enforcement": 1, "congress": 1}
