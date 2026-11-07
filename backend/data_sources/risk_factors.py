"""The company's own risk factors: the headings of Item 1A in its latest 10-K, grouped under the filing's section
titles where it uses them.

Risk factor headings are set in bold or italic in nearly every 10-K, followed by plain body paragraphs, so the
extractor reads formatting rather than guessing from text alone.
"""

import re

from lxml import html

from backend import fundamentals, sec

TTL = 30 * 24 * 3600  # keyed by accession number; a filed 10-K never changes
BLOCKS = {"p", "div", "li", "td", "h1", "h2", "h3", "h4", "h5", "h6"}
START = re.compile(r"^item\s*1a\s*[.:\-–—]?\s*(risk\s+factors)?\.?$", re.I)
TITLE = re.compile(r"^risk\s+factors\.?$", re.I)
STOP = re.compile(r"^item\s*(1b|1c|2)\b", re.I)
BOLD = re.compile(r"font-weight\s*:\s*(bold|[6-9]00)", re.I)
ITALIC = re.compile(r"font-style\s*:\s*italic", re.I)
MAX_FACTORS = 60
# introductions, cross references and page furniture that are often set in bold or italic too
NOISE = re.compile(
    r"carefully consider|should be (read|considered)|the following (risk|summar|discussion)|set forth (below|in)"
    r"|subject in its entirety|table of contents|form 10-k|^page \d|forward-looking statements",
    re.I,
)


def _styled(el, block) -> bool:
    """Whether a text node's element sits inside bold or italic formatting, up to its block."""
    node = el
    while node is not None:
        if node.tag in ("b", "strong", "i", "em"):
            return True
        style = node.get("style") or ""
        if BOLD.search(style) or ITALIC.search(style):
            return True
        if node is block:
            return False
        node = node.getparent()
    return False


def blocks(doc: bytes) -> list[tuple[str, float]]:
    """(text, share of characters in bold or italic) for every innermost block element, in document order."""
    text = re.sub(r"^\s*<\?xml[^>]*\?>", "", doc.decode("utf-8", errors="replace"))
    root = html.fromstring(text)
    for bad in root.xpath("//script|//style|//*[local-name()='header']"):
        bad.drop_tree()
    out = []
    for el in root.iter():
        if not isinstance(el.tag, str) or el.tag not in BLOCKS:
            continue
        if any(isinstance(c.tag, str) and c.tag in BLOCKS for c in el.iterdescendants()):
            continue
        total = styled = 0
        for node in el.iter():
            if not isinstance(node.tag, str):
                continue
            # a node's own text takes its formatting; its tail (text after it) takes the parent's
            pieces = [(node.text, node)]
            if node is not el:
                pieces.append((node.tail, node.getparent()))
            for piece, owner in pieces:
                n = len(piece.strip()) if piece else 0
                if not n or owner is None:
                    continue
                total += n
                if _styled(owner, el):
                    styled += n
        t = re.sub(r"\s+", " ", el.text_content()).strip()
        if t:
            out.append((t, styled / total if total else 0.0))
    return out


def section(bl: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """The longest run between an "Item 1A. Risk Factors" heading and Item 1B/1C/2 (the table of contents has a
    zero-length run)."""
    best: list[tuple[str, float]] = []
    for i, (t, _) in enumerate(bl):
        is_start = START.match(t) and ("risk factors" in t.lower() or (i + 1 < len(bl) and TITLE.match(bl[i + 1][0])))
        if not is_start:
            continue
        run = []
        for nt, sh in bl[i + 1 :]:
            if STOP.match(nt):
                break
            run.append((nt, sh))
        if len(run) > len(best):
            best = run
    return best


def parse(bl: list[tuple[str, float]]) -> list[dict]:
    """Groups of risk factor headings: [{"group": "Business Risks" | None, "risks": [...]}]."""
    groups: list[dict] = [{"group": None, "risks": []}]
    seen: set[str] = set()
    for i, (t, share) in enumerate(bl):
        if share < 0.8 or TITLE.match(t) or NOISE.search(t) or not re.search(r"[a-z]", t, re.I):
            continue
        nxt = bl[i + 1] if i + 1 < len(bl) else ("", 0.0)
        caps = t.isupper() and len(t) < 120
        # all-caps lines are section titles when they name risks ("FINANCIAL RISKS"); otherwise they are the risk
        # headings themselves, as in Pfizer's "MANAGED CARE TRENDS"
        if (caps and "RISK" in t) or (not caps and len(t) < 90 and not t.endswith(".") and nxt[1] >= 0.8):
            groups.append({"group": (t.capitalize() if caps else t).rstrip(":"), "risks": []})
        elif (10 if caps else 25) <= len(t) <= 500 and t.lower() not in seen:
            seen.add(t.lower())
            groups[-1]["risks"].append(t.capitalize() if caps else t)
    # the summary list at the top repeats every heading that follows it
    groups = [g for g in groups if g["risks"] and "summary" not in (g["group"] or "").lower()]
    # when nothing is styled as a heading the result is noise; better to show nothing
    return groups if sum(len(g["risks"]) for g in groups) >= 5 else []


def risk_factors(ticker: str) -> dict:
    co = fundamentals.lookup(ticker)
    tenk = next((f for f in sec.submissions(co["cik"]).get("filings", []) if f["form"] == "10-K"), None)
    base = {"ticker": ticker.upper(), "groups": [], "count": 0, "source": None, "filed": None}
    if not tenk:
        return base
    url = sec.archive_url(sec.filing_cik(tenk, co["cik"]), tenk["accessionNumber"], tenk["primaryDocument"])

    def build():
        r = sec.fetch(url)
        groups = parse(section(blocks(r.content))) if r is not None else []
        kept, n = [], 0
        for g in groups:
            risks = g["risks"][: max(MAX_FACTORS - n, 0)]
            if risks:
                kept.append({"group": g["group"], "risks": risks})
                n += len(risks)
        return base | {"groups": kept, "count": n, "source": url, "filed": tenk["filingDate"]}

    return sec.cached(f"riskfactors:v5:{tenk['accessionNumber']}", TTL, build)
