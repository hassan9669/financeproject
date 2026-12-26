"""Tone of a company's recent 8-Ks, scored by the site's own model (research/sentiment/eightk_model.py, frozen in
sentiment_8k.joblib): TF-IDF words into a ridge fitted on each filing's market-adjusted reaction.

Validated 2022-2026 on non-earnings 8-Ks (score vs the day's reaction, monthly IC +0.045, t 3.40). It failed on
earnings releases (t 1.92: their move is about the numbers against expectations, not the wording), so those are listed
but not scored. It does not predict the days after (every drift test null), so the tone describes, it does not forecast.

The text goes through the same steps as in training: press release (EX-99) when there is one, else the 8-K body,
visible lines joined, first 40,000 characters, then clean().
"""

import re
from functools import lru_cache
from pathlib import Path

from backend import fundamentals, sec
from backend.data_sources.business import lines_of
from backend.data_sources.guidance import exhibit

MODEL_PATH = Path("sentiment_8k.joblib")
TTL = 30 * 24 * 3600  # keyed by accession number: a filing's text never changes
RAW_CHARS = 40_000  # data_tools/download_8k.py MAX_CHARS
MAX_CHARS = 8_000  # what the model reads
LATEST = 10  # filings listed
GAUGE_N = 5  # scored filings averaged for the gauge
LEAN = 0.5  # in training-score standard deviations

ITEMS = {
    "1.01": "Material agreement",
    "1.02": "Agreement ended",
    "1.03": "Bankruptcy",
    "1.04": "Mine safety",
    "1.05": "Cybersecurity incident",
    "2.01": "Acquisition or sale",
    "2.02": "Earnings",
    "2.03": "New debt",
    "2.04": "Debt called early",
    "2.05": "Restructuring",
    "2.06": "Impairment",
    "3.01": "Listing notice",
    "3.02": "Unregistered share sale",
    "3.03": "Shareholder rights",
    "4.01": "Auditor change",
    "4.02": "Restatement",
    "5.01": "Change of control",
    "5.02": "Executive or board change",
    "5.03": "Charter or bylaws",
    "5.05": "Ethics code",
    "5.07": "Shareholder vote",
    "5.08": "Director nominations",
    "7.01": "Investor disclosure",
    "8.01": "Other event",
}


def clean(text: str, document: str) -> str:
    """Model input: an 8-K body starts at its first item heading (the cover page carries no tone); digits fold to 0."""
    if document == "8-K":
        m = re.search(r"Item\s+\d\.\d\d", text)
        text = text[m.start() :] if m else text
    text = re.sub(r"\d", "0", text[:MAX_CHARS])
    return re.sub(r"\s+", " ", text)


@lru_cache(maxsize=1)
def model() -> dict | None:
    if not MODEL_PATH.exists():
        return None
    import joblib  # only when a model exists: keeps sklearn off the import path otherwise

    return joblib.load(MODEL_PATH)


def score(text: str, document: str) -> float | None:
    """Score in training standard deviations (0 = a typical filing, positive = reads like news that lifted a stock)."""
    m = model()
    if m is None or len(text) <= 200:
        return None
    x = m["vec"].transform([clean(text, document)])[:, m["keep"]]
    return float(m["model"].predict(x)[0]) / m["train_sd"]


def lean(z: float | None) -> str | None:
    if z is None:
        return None
    return "Positive" if z > LEAN else "Negative" if z < -LEAN else "Neutral"


def topic(items: str) -> str:
    codes = [c.strip() for c in (items or "").split(",") if c.strip() and c.strip() != "9.01"]
    return ", ".join(ITEMS.get(c, f"Item {c}") for c in codes) or "Exhibits only"


def _filing(cik: int, f: dict) -> dict:
    acc = f["accessionNumber"]
    earnings = "2.02" in (f.get("items") or "")

    def build():
        index = sec.fetch(sec.archive_url(cik, acc, f"{acc}-index.html"))
        name = exhibit(index.content) if index is not None else None
        doc_name = name or f.get("primaryDocument")
        doc = sec.fetch(sec.archive_url(cik, acc, doc_name)) if doc_name else None
        try:
            text = "\n".join(lines_of(doc.content))[:RAW_CHARS] if doc is not None else ""
        except Exception:  # noqa: BLE001 (a malformed exhibit gets no score, not an error page)
            text = ""
        z = None if earnings else score(text, "ex99" if name else "8-K")
        return {"z": z, "url": sec.archive_url(cik, acc, doc_name) if doc_name else None}

    scored = sec.cached(f"tone:v1:{acc}", TTL, build)
    return {
        "accession": acc,
        "filed": f["filingDate"],
        "accepted": f.get("acceptanceDateTime"),
        "topic": topic(f.get("items")),
        "earnings": earnings,
        "z": scored["z"],
        "lean": lean(scored["z"]),
        "url": scored["url"],
    }


def filing_tone(ticker: str) -> dict:
    co = fundamentals.lookup(ticker)
    base = {"ticker": ticker.upper(), "available": model() is not None, "lean": None, "z": None, "n": 0, "filings": []}
    if not base["available"]:
        return base
    recent = [f for f in sec.submissions(co["cik"]).get("filings", []) if f["form"] == "8-K"][:LATEST]
    rows = [_filing(sec.filing_cik(f, co["cik"]), f) for f in recent]
    zs = [r["z"] for r in rows if r["z"] is not None][:GAUGE_N]
    z = sum(zs) / len(zs) if zs else None
    return base | {"lean": lean(z), "z": z, "n": len(zs), "filings": rows}
