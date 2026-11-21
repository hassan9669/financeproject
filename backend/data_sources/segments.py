"""Revenue split by business segment, product line and region, from the XBRL instance of the latest 10-K.

The SEC's company-facts API drops every dimensional fact, so segment numbers have to come from the filing itself:
the extracted instance (`*_htm.xml`) holds each revenue fact with its context, and a context naming one axis
member (segment, product or region) is one slice. Labels for the company's own members come from its label
linkbase; standard members (srt:AmericasMember) are named from the member itself.
"""

import re
from datetime import date

from defusedxml import ElementTree

from backend import fundamentals, sec

TTL = 30 * 24 * 3600  # keyed by accession number; a filed 10-K never changes
XBRLI = "{http://www.xbrl.org/2003/instance}"
XBRLDI = "{http://xbrl.org/2006/xbrldi}"
LINK = "{http://www.xbrl.org/2003/linkbase}"
XLINK = "{http://www.w3.org/1999/xlink}"

# first tag a filing uses wins; banks report revenue net of interest expense
REVENUE_TAGS = (
    "Revenues",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenuesNetOfInterestExpense",
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
)
VIEWS = (
    ("segment", "By segment", "us-gaap:StatementBusinessSegmentsAxis"),
    ("product", "By product", "srt:ProductOrServiceAxis"),
    ("region", "By region", "srt:StatementGeographicalAxis"),
)
# a slice may also carry this axis when it says "before eliminations"; any other extra axis makes it a sub-slice
CONSOLIDATION = "srt:ConsolidationItemsAxis"
KEEP_CONSOLIDATION = {"us-gaap:OperatingSegmentsMember", "srt:OperatingSegmentsMember"}
MAX_SLICES = 8
ANNUAL_DAYS = (340, 380)


def _days(start: str, end: str) -> int:
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def humanize(member: str) -> str:
    """us-gaap:EuropeMember -> Europe; srt:AsiaPacificMember -> Asia Pacific."""
    name = member.split(":")[-1]
    name = re.sub(r"(Segment)?Member$", "", name)
    name = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", name)
    return name.strip() or member


def tidy(label: str) -> str:
    """UNITED STATES -> United States; short all-caps names (EMEA, XBOX) stay."""
    return label.title() if label.isupper() and " " in label else label


def drop_parents(values: dict[str, float], total: float | None) -> dict[str, float]:
    """Product and region lists often mix a group with its parts (Products alongside iPhone and Mac). While the
    slices add up to more than the total, drop the largest one that fits inside the excess: a parent equals the
    sum of its parts, so it is exactly the excess when the parts are all listed."""
    out = dict(values)
    if not total:
        return out
    while (excess := sum(out.values()) - total) > total * 0.02:
        fits = [m for m, v in out.items() if v <= excess * 1.03]
        if not fits:
            break
        del out[max(fits, key=out.get)]
    return out


def labels(lab_xml: bytes | None) -> dict[str, str]:
    """member qname (prefix:Name) -> its terse or standard label, from the company's label linkbase."""
    if not lab_xml:
        return {}
    root = ElementTree.fromstring(lab_xml)
    out, by_role = {}, {}
    for link in root.iter(f"{LINK}labelLink"):
        locs = {loc.get(f"{XLINK}label"): loc.get(f"{XLINK}href", "").split("#")[-1] for loc in link.iter(f"{LINK}loc")}
        texts = {}
        for lab in link.iter(f"{LINK}label"):
            texts.setdefault(lab.get(f"{XLINK}label"), []).append(
                (lab.get(f"{XLINK}role", ""), (lab.text or "").strip())
            )
        for arc in link.iter(f"{LINK}labelArc"):
            concept = locs.get(arc.get(f"{XLINK}from"))
            for role, text in texts.get(arc.get(f"{XLINK}to"), []):
                if concept and text:
                    by_role.setdefault(concept, {})[role.rsplit("/", 1)[-1]] = text
    for concept, roles in by_role.items():
        text = roles.get("terseLabel") or roles.get("label")
        if text and "_" in concept:
            prefix, name = concept.split("_", 1)
            out[f"{prefix}:{name}"] = re.sub(r"\s*\[Member\]$", "", text)
    return out


def parse(instance: bytes, names: dict[str, str]) -> dict:
    """Latest fiscal year's revenue in total and by each view's members, with the prior year for growth."""
    root = ElementTree.fromstring(instance)
    contexts = {}
    for c in root.iter(f"{XBRLI}context"):
        period = c.find(f"{XBRLI}period")
        start, end = period.findtext(f"{XBRLI}startDate"), period.findtext(f"{XBRLI}endDate")
        if not start or not end or not ANNUAL_DAYS[0] <= _days(start, end) <= ANNUAL_DAYS[1]:
            continue
        dims = {m.get("dimension"): (m.text or "").strip() for m in c.iter(f"{XBRLDI}explicitMember")}
        has_typed = any(True for _ in c.iter(f"{XBRLDI}typedMember"))
        if not has_typed:
            contexts[c.get("id")] = (end, dims)

    facts: dict[str, list] = {}
    for el in root:
        tag = el.tag.rsplit("}", 1)[-1]
        if tag in REVENUE_TAGS and el.get("contextRef") in contexts and (el.text or "").strip():
            try:
                facts.setdefault(tag, []).append((*contexts[el.get("contextRef")], float(el.text)))
            except ValueError:
                continue
    tag = next((t for t in REVENUE_TAGS if any(not dims for _, dims, _ in facts.get(t, []))), None)
    if tag is None:
        return {"tag": None, "period_end": None, "total": None, "views": []}
    rows = facts[tag]
    ends = sorted({end for end, dims, _ in rows if not dims}, reverse=True)
    latest, prior = ends[0], (ends[1] if len(ends) > 1 else None)
    total = {end: v for end, dims, v in rows if not dims}

    views = []
    for key, title, axis in VIEWS:
        cur, old = {}, {}
        for end, dims, v in rows:
            if axis not in dims:
                continue
            extra = {d: m for d, m in dims.items() if d != axis}
            if extra and (set(extra) != {CONSOLIDATION} or extra[CONSOLIDATION] not in KEEP_CONSOLIDATION):
                continue
            member = dims[axis]
            # a slice tagged both with and without "operating segments" is the same number; keep the first
            if end == latest:
                cur.setdefault(member, v)
            elif end == prior:
                old.setdefault(member, v)
        cur = drop_parents(cur, total.get(latest))
        if len(cur) < 2:
            continue
        slices = sorted(
            (
                {
                    "name": tidy(names.get(m) or humanize(m)),
                    "value": v,
                    "share": v / total[latest] if total.get(latest) else None,
                    "growth": (v / old[m] - 1) if old.get(m) else None,
                }
                for m, v in cur.items()
                if v > 0
            ),
            key=lambda s: -s["value"],
        )
        covered = sum(s["value"] for s in slices)
        views.append(
            {
                "key": key,
                "title": title,
                "slices": slices[:MAX_SLICES],
                "others": len(slices) - min(len(slices), MAX_SLICES),
                # what is left can still overlap (no clean parent to drop) or cover only part of the business
                "overlaps": bool(total.get(latest)) and covered > total[latest] * 1.02,
                "partial": bool(total.get(latest)) and covered < total[latest] * 0.9,
            }
        )
    return {"tag": tag, "period_end": latest, "total": total.get(latest), "views": views}


def _files(cik: int, accession: str) -> list[str]:
    r = sec.fetch(sec.archive_url(cik, accession, "index.json"))
    return [i["name"] for i in r.json()["directory"]["item"]] if r else []


def segments(ticker: str) -> dict:
    co = fundamentals.lookup(ticker)
    tenk = next((f for f in sec.submissions(co["cik"]).get("filings", []) if f["form"] == "10-K"), None)
    base = {"ticker": ticker.upper(), "views": [], "total": None, "period_end": None, "source": None, "filed": None}
    if not tenk:
        return base
    cik, acc = sec.filing_cik(tenk, co["cik"]), tenk["accessionNumber"]

    def build():
        files = _files(cik, acc)
        inst = next((n for n in files if n.endswith("_htm.xml")), None)
        if inst is None:  # older filings ship a plain instance next to the linkbases
            inst = next(
                (n for n in files if n.endswith(".xml") and not re.search(r"_(cal|def|lab|pre)\.xml$|^Filing", n)), None
            )
        if inst is None:
            return base
        r = sec.fetch(sec.archive_url(cik, acc, inst))
        # the label linkbase is its own file, or embedded in the schema (newer filings)
        lab_name = next((n for n in files if n.endswith("_lab.xml")), None) or next(
            (n for n in files if n.endswith(".xsd")), None
        )
        lab = sec.fetch(sec.archive_url(cik, acc, lab_name)) if lab_name else None
        out = parse(r.content, labels(lab.content if lab else None)) if r else {}
        return base | {
            "views": out.get("views") or [],
            "total": out.get("total"),
            "period_end": out.get("period_end"),
            "source": sec.archive_url(cik, acc, tenk["primaryDocument"]),
            "filed": tenk["filingDate"],
        }

    return sec.cached(f"segments:v1:{acc}", TTL, build)
