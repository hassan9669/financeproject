"""The company's own description of its business: the opening of Item 1 of its latest 10-K, taken verbatim.

No summarizing model: this is the filing's text, trimmed to the first few paragraphs, with a link to the source.
Foreign filers (20-F, 40-F) put this elsewhere and are not covered.
"""

import re

from lxml import html

from backend import fundamentals, sec

TTL = 30 * 24 * 3600  # a given 10-K never changes; the key includes its accession number
MAX_CHARS = 1400
BLOCK_END = re.compile(r"</(p|div|tr|li|h\d|table)>|<br\s*/?>", re.I)
# "Item 1. Business", "Item 1. Business Description", "Items 1 and 2. Business and Properties"
ITEM_1 = re.compile(r"^items?\s*1(\s*(and|&)\s*2)?\s*[.:\-–—]?\s*business\b[^.]{0,30}\.?$", re.I)
ITEM_1A = re.compile(r"^item\s*1a\b", re.I)


def decode(doc: bytes) -> str:
    """Filings are UTF-8 or Windows-1252 (older and hand-made exhibits); curly quotes break if guessed wrong."""
    try:
        return doc.decode("utf-8")
    except UnicodeDecodeError:
        return doc.decode("cp1252", errors="replace")


def lines_of(doc: bytes) -> list[str]:
    """Visible text, one line per block element, whitespace collapsed."""
    text = BLOCK_END.sub("\n", decode(doc))
    text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text)  # inline-XBRL 10-Ks start with an XML declaration
    body = html.fromstring(text)
    for bad in body.xpath("//script|//style|//*[local-name()='header']"):
        bad.drop_tree()
    out = [re.sub(r"\s+", " ", ln).strip() for ln in body.text_content().splitlines()]
    return [ln for ln in out if ln]


def item1_paragraphs(lines: list[str]) -> list[str]:
    """Paragraphs after the "Item 1. Business" heading. The table of contents has the same heading followed
    straight away by "Item 1A", so the first heading with real paragraphs before Item 1A wins."""
    for i, ln in enumerate(lines):
        if not ITEM_1.match(ln):
            continue
        paras = []
        for nxt in lines[i + 1 :]:
            if ITEM_1A.match(nxt):
                break
            if len(nxt) >= 160 and not nxt.lower().startswith("table of contents"):
                paras.append(nxt)
            if sum(map(len, paras)) >= MAX_CHARS:
                break
        if paras:
            return paras
    return []


def trim(paras: list[str]) -> list[str]:
    out, total = [], 0
    for p in paras:
        if total and total + len(p) > MAX_CHARS:
            break
        out.append(p)
        total += len(p)
    return out


def business(ticker: str) -> dict:
    co = fundamentals.lookup(ticker)
    tenk = next((f for f in sec.submissions(co["cik"]).get("filings", []) if f["form"] == "10-K"), None)
    base = {"ticker": ticker.upper(), "paragraphs": [], "source": None, "filed": None}
    if not tenk:
        return base
    url = sec.archive_url(sec.filing_cik(tenk, co["cik"]), tenk["accessionNumber"], tenk["primaryDocument"])

    def build():
        r = sec.fetch(url)
        paras = trim(item1_paragraphs(lines_of(r.content))) if r is not None else []
        return base | {"paragraphs": paras, "source": url, "filed": tenk["filingDate"]}

    return sec.cached(f"business:{tenk['accessionNumber']}", TTL, build)
