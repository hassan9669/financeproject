"""Insider trades from SEC Form 4 filings: each filing's XML is parsed once and cached for good."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from defusedxml import ElementTree

from backend import fundamentals, sec

WINDOWS = {"90d": 90, "1y": 365, "5y": 5 * 365}
MAX_FILINGS = 250  # cap on a cold fetch (about 30s at the SEC rate limit); later loads come from the cache

CODES = {
    "P": "Buy",
    "S": "Sell",
    "A": "Award",
    "M": "Option exercise",
    "F": "Tax withholding",
    "G": "Gift",
    "D": "Returned to company",
    "C": "Conversion",
    "X": "Option exercise",
    "J": "Other",
}


def _text(node, path: str) -> str | None:
    el = node.find(path)
    return el.text.strip() if el is not None and el.text and el.text.strip() else None


def _num(node, path: str) -> float | None:
    t = _text(node, path)
    try:
        return float(t) if t is not None else None
    except ValueError:
        return None


def _true(v: str | None) -> bool:
    return (v or "").strip().lower() in ("1", "true")


def parse_form4(xml: bytes) -> list[dict]:
    """Non-derivative transactions from one Form 4."""
    root = ElementTree.fromstring(xml)
    owners = root.findall("reportingOwner")
    names = [_text(o, "reportingOwnerId/rptOwnerName") for o in owners]
    rel = owners[0].find("reportingOwnerRelationship") if owners else None
    roles = []
    if rel is not None:
        if _true(_text(rel, "isOfficer")):
            roles.append(_text(rel, "officerTitle") or "Officer")
        if _true(_text(rel, "isDirector")):
            roles.append("Director")
        if _true(_text(rel, "isTenPercentOwner")):
            roles.append("10% owner")
        if _true(_text(rel, "isOther")) and not roles:
            roles.append(_text(rel, "otherText") or "Other")
    footnotes = " ".join((f.text or "") for f in root.iter("footnote"))
    plan = _true(_text(root, "aff10b5One")) or "10b5-1" in footnotes

    out = []
    for t in root.iter("nonDerivativeTransaction"):
        code = _text(t, "transactionCoding/transactionCode")
        shares = _num(t, "transactionAmounts/transactionShares/value")
        price = _num(t, "transactionAmounts/transactionPricePerShare/value")
        if not code or not shares:
            continue
        out.append({
            "date": _text(t, "transactionDate/value"),
            "insider": " / ".join(n for n in names if n) or "Unknown",
            "role": ", ".join(roles) or None,
            "code": code,
            "type": CODES.get(code, code),
            "planned": plan and code == "S",
            "acquired": _text(t, "transactionAmounts/transactionAcquiredDisposedCode/value") == "A",
            "shares": shares,
            "price": price,
            "value": shares * price if price else None,
            "owned_after": _num(t, "postTransactionAmounts/sharesOwnedFollowingTransaction/value"),
        })  # fmt: skip
    return out


def _filing(cik: int, f: dict) -> list[dict]:
    # primaryDocument points at the styled HTML view (xslF345X05/...); the raw XML has the same name one level up
    cik = sec.filing_cik(f, cik)
    url = sec.archive_url(cik, f["accessionNumber"], f["primaryDocument"].split("/")[-1])

    def build():
        r = sec.fetch(url)
        rows = parse_form4(r.content) if r else []
        for row in rows:
            row["url"] = sec.archive_url(cik, f["accessionNumber"], f["primaryDocument"])
        return rows

    return sec.cached(f"f4:{f['accessionNumber']}", 10 * 365 * 24 * 3600, build, mem_ttl=600)


def insiders(ticker: str, window: str = "90d") -> dict:
    co = fundamentals.lookup(ticker)
    since = (date.today() - timedelta(days=WINDOWS[window])).isoformat()
    forms = [f for f in sec.submissions(co["cik"]).get("filings", []) if f["form"] == "4" and f["filingDate"] >= since]
    truncated = len(forms) > MAX_FILINGS
    forms = forms[:MAX_FILINGS]
    with ThreadPoolExecutor(max_workers=6) as pool:  # the shared limiter in sec.fetch keeps us under the SEC cap
        rows = [row for batch in pool.map(lambda f: _filing(co["cik"], f), forms) for row in batch]
    rows = [r for r in rows if (r["date"] or "") >= since]
    rows.sort(key=lambda r: r["date"] or "", reverse=True)

    # Net buying/selling counts open-market trades only (P and S); awards, exercises and tax withholding are not
    # a view on the stock
    buys = sum(r["value"] or 0 for r in rows if r["code"] == "P")
    sells = sum(r["value"] or 0 for r in rows if r["code"] == "S")
    return {
        "ticker": ticker.upper(),
        "window": window,
        "filings": len(forms),
        "truncated": truncated,
        "buy_value": buys,
        "sell_value": sells,
        "net_value": buys - sells,
        "transactions": rows,
    }
