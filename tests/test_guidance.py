from backend.data_sources import guidance

INDEX = b"""<html><body><table class="tableFile">
<tr><th>Seq</th><th>Description</th><th>Document</th><th>Type</th></tr>
<tr><td>1</td><td>8-K</td><td><a href="/Archives/x/form8k.htm">form8k.htm</a></td><td>8-K</td></tr>
<tr><td>2</td><td>Press release</td><td><a href="/Archives/x/ex991.htm">ex991.htm</a></td><td>EX-99.1</td></tr>
</table></body></html>"""

RELEASE = b"""<html><body>
<p>Company Reports Record Quarter; Raises Full-Year Guidance</p>
<p>Revenue was $10.0 billion, up 12% from a year ago, the company said today in its quarterly results.</p>
<p>Financial Outlook</p>
<p>The following guidance is subject to substantial uncertainty and actual results could differ.</p>
<p>Fiscal year 2027</p>
<table><tr><td>Metric</td><td>Current</td><td>Prior</td></tr>
<tr><td>Adjusted EPS</td><td>$2.10 to $2.20</td><td>$2.00 to $2.10</td></tr></table>
<p>Revenue is expected to be between $41 billion and $42 billion for the full year.</p>
<p>Conference Call</p><p>The company will host a conference call at 5 p.m.</p>
</body></html>"""


def test_exhibit_from_index():
    assert guidance.exhibit(INDEX) == "ex991.htm"


def test_outlook_section_keeps_tables_and_stops_at_call():
    heading, lines = guidance.outlook_section(guidance.release_lines(RELEASE))
    assert heading == "Financial Outlook"
    assert "Adjusted EPS | $2.10 to $2.20 | $2.00 to $2.10" in lines
    assert lines[0] == "Fiscal year 2027"
    assert not any("uncertainty" in x or "conference call" in x for x in lines)
    assert lines[-1].startswith("Revenue is expected")


def test_headline_is_not_a_heading():
    assert not guidance.HEADING.match("Raises Full-Year Guidance")
    assert guidance.HEADING.match("Fiscal 2026 Guidance")


def test_heading_with_and_matches():
    # regression: a backspace character had replaced the \b in this pattern, so "X and Y" headings never matched
    assert guidance.HEADING.match("Guidance and Outlook")
    assert guidance.CALL.search("The company will host a conference call at 5 p.m.")


def test_reconciliation_footnote_is_boilerplate():
    assert guidance.BOILERPLATE.search("we are unable to reconcile guidance without unreasonable effort")
    assert guidance.BOILERPLATE.search("as we cannot predict certain elements")
    assert guidance.FOOTNOTE.match("(b)Refers to acquisitions, net of divestitures")
    assert not guidance.FOOTNOTE.match("(Current | Prior)")
