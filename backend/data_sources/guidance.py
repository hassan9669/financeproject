"""Forward guidance from the latest earnings press release: exhibit 99.1 of the most recent 8-K with item 2.02.

The release's own words, not a summary: the "Outlook" or "Guidance" section when the release has one, otherwise
the sentences that state an expectation with a number in them. Many companies (Apple, Microsoft) only guide on
the call ("call": the release's sentence saying so), so no numbers is a normal result.
"""

import re

from lxml import html

from backend import fundamentals, sec
from backend.data_sources.business import lines_of

TTL = 30 * 24 * 3600  # keyed by accession number
MAX_CHARS = 2400
MAX_SENTENCES = 8
# "Outlook", "Business Outlook", "Fiscal 2026 Guidance", "Full Year Outlook"; not headlines like "Reaffirms Guidance"
HEADING = re.compile(
    r"^((business|financial|fiscal|full[- ]year|annual|quarterly|company|updated|current|\w+ quarter|20\d\d|"
    r"fy\s?\d{2,4}|q[1-4]|and|year)\s+){0,4}(outlook|guidance)(\s+(for|and)\b.{0,50})?:?$"
    r"|^(looking ahead|forward guidance)\b.{0,40}$",
    re.I,
)
DATELINE = re.compile(r"^[A-Z][A-Za-z .,']+[,\-–—]+\s*\(?[A-Z][a-z]+\.? \d{1,2}, \d{4}")
# where the outlook section ends
SECTION_END = re.compile(
    r"^(conference call|webcast|earnings (call|webcast)|about\s|forward[- ]looking|non-gaap|use of non|"
    r"(cautionary|safe harbor)|investor (relations|contact)|media contact|reconciliation|condensed consolidated)",
    re.I,
)
EXPECT = re.compile(r"\b(expects?|expected|anticipates?|forecasts?|projects?|guidance|outlook|targets?)\b", re.I)
HORIZON = re.compile(r"\b(quarter|fiscal|full[- ]year|year|20\d\d|q[1-4])\b", re.I)
NUMBER = re.compile(r"\$\s?\d|\d(\.\d+)?\s?(%|percent|billion|million)", re.I)
BOILERPLATE = re.compile(
    r"forward-looking|safe harbor|actual results|risks and uncertainties|undue reliance|no obligation"
    r"|substantial (risk|uncertainty)|differ materially"
    # reconciliation footnotes say "guidance" too ("unable to reconcile ... without unreasonable effort")
    r"|reconcil|unreasonable effort|(unable to|cannot) (predict|provide|forecast)|as defined above",
    re.I,
)
SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z“\"(])")
CALL = re.compile(r"\b(conduct|host|hold)s? (a|its) conference call", re.I)
FOOTNOTE = re.compile(r"^\(?(\d{1,2}|[a-z])\)\s?(?=[A-Z])")  # "(1) Excludes…", "(b)Refers to…"
CALL_ONLY = re.compile(r"guidance.{0,120}(conference call|earnings call|webcast)", re.I)
CELL = " @@cell@@ "  # marks table cell ends while the text is flattened (lxml drops control characters)


def exhibit(index_html: bytes) -> str | None:
    """The file name of exhibit 99.1 (or the first EX-99) from a filing's index page."""
    page = html.fromstring(index_html)
    best = None
    for row in page.xpath("//table[contains(@class,'tableFile')]//tr[td]"):
        cells = [c.text_content().strip() for c in row.xpath("td")]
        link = row.xpath(".//a/@href")
        if len(cells) < 4 or not link:
            continue
        kind = cells[3].upper()
        name = link[0].rsplit("/", 1)[-1]
        if kind == "EX-99.1":
            return name
        if kind.startswith("EX-99") and best is None:
            best = name
    return best


def release_lines(doc: bytes) -> list[str]:
    """Visible text one block per line, with table cells kept apart ("Adjusted EPS | $0.62 to $0.64")."""
    marked = re.sub(rb"</t[dh]>", CELL.encode() + b"</td>", doc, flags=re.I)
    out = []
    for ln in lines_of(marked):
        cells = [c.strip() for c in ln.split(CELL.strip())]
        cells = [c for c in cells if c and c not in ("$", "%", ")")]
        if cells:
            out.append(" | ".join(cells))
    return out


def _clean(line: str) -> str:
    return re.sub(r"^[•●▪–—\-*·•]+\s*", "", line).strip()


def _section(lines: list[str]) -> list[str]:
    out, total = [], 0
    for i, raw in enumerate(lines):
        nxt = _clean(raw)
        if not nxt or SECTION_END.match(nxt) or DATELINE.match(nxt) or CALL.search(nxt):
            break
        if FOOTNOTE.match(nxt):
            continue
        short = len(nxt) < 80 and not nxt.endswith((".", ":", ";")) and not NUMBER.search(nxt)
        if short and not (HORIZON.search(nxt) or HEADING.match(nxt)):
            following = next((_clean(x) for x in lines[i + 1 :] if _clean(x)), "")
            if out and NUMBER.search(following) and len(following) < 200:
                out.append(nxt)  # a table's column headers ("Current | Prior") or a row label above its values
                continue
            if out:
                break
            continue
        if nxt[0] in "\"“'‘" or len(nxt) < 4:
            continue  # management quotes and page numbers
        if BOILERPLATE.search(nxt) and not NUMBER.search(nxt):
            continue  # "these expectations are subject to substantial uncertainty"
        out.append(nxt)
        total += len(nxt)
        if total >= MAX_CHARS:
            break
    return out


def outlook_section(lines: list[str]) -> tuple[str | None, list[str]]:
    """The heading and lines of the release's outlook section, or (None, []). Sub-headings that name a period
    ("Fourth Quarter 2026 Guidance", "Fiscal year 2027") stay in; any other short heading ends the section.
    Releases often say "guidance" in a highlights box too, so every candidate is read and the one with the most
    forward-looking lines wins (the later one on a tie, since the full section follows the summary)."""
    best, best_score = (None, []), 0
    for i, ln in enumerate(lines):
        if len(ln) > 80 or not HEADING.match(ln.strip(" .")):
            continue
        out = _section(lines[i + 1 :])
        score = sum(bool(EXPECT.search(x)) + 0.5 * bool(NUMBER.search(x)) for x in out)
        if score and score >= best_score:
            best, best_score = (ln.strip(" .:"), out), score
    return best


def expectation_sentences(lines: list[str]) -> list[str]:
    """Sentences anywhere in the release that state an expectation for a period, with a number."""
    out, seen = [], set()
    for ln in lines:
        for s in SENTENCE.split(ln):
            s = s.strip()
            if (
                40 <= len(s) <= 500
                and EXPECT.search(s)
                and HORIZON.search(s)
                and NUMBER.search(s)
                and not BOILERPLATE.search(s)
                and s not in seen
            ):
                seen.add(s)
                out.append(s)
                if len(out) >= MAX_SENTENCES:
                    return out
    return out


def guidance(ticker: str) -> dict:
    co = fundamentals.lookup(ticker)
    release = next(
        (
            f
            for f in sec.submissions(co["cik"]).get("filings", [])
            if f["form"] == "8-K" and "2.02" in (f.get("items") or "")
        ),
        None,
    )
    base = {"ticker": ticker.upper(), "kind": "none", "heading": None, "lines": [], "source": None, "filed": None}
    if not release:
        return base
    cik, acc = sec.filing_cik(release, co["cik"]), release["accessionNumber"]

    def build():
        index = sec.fetch(sec.archive_url(cik, acc, f"{acc}-index.html"))
        name = exhibit(index.content) if index is not None else None
        if not name:
            return base | {"filed": release["filingDate"]}
        url = sec.archive_url(cik, acc, name)
        doc = sec.fetch(url)
        lines = release_lines(doc.content) if doc is not None else []
        heading, section = outlook_section(lines)
        if section:
            return base | {
                "kind": "section",
                "heading": heading,
                "lines": section,
                "source": url,
                "filed": release["filingDate"],
            }
        sentences = expectation_sentences(lines)
        on_call = next((s for ln in lines for s in SENTENCE.split(ln) if CALL_ONLY.search(s)), None)
        return base | {
            "kind": "sentences" if sentences else "call" if on_call else "none",
            "lines": sentences or ([on_call.strip()] if on_call else []),
            "source": url,
            "filed": release["filingDate"],
        }

    return sec.cached(f"guidance:v4:{acc}", TTL, build)
