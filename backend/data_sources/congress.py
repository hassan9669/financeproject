"""Stock trades by members of Congress, from House Periodic Transaction Reports (PTRs).

The House Clerk publishes a yearly index of every disclosure (a zip holding an XML file); each PTR is a PDF. Filings
made electronically have a text layer that is parsed; paper filings are scanned images and are recorded as "paper" with
no trades. Party comes from the public congress-legislators dataset (current members only).

Senate PTRs are not included: the Senate search site requires accepting its terms of use first.
"""

import io
import logging
import re
import threading
import time
import unicodedata
import zipfile
from datetime import date, datetime, timedelta

import requests
from defusedxml import ElementTree
from pypdf import PdfReader

from backend import db
from backend.data_sources.indices import HEADERS, normalize

log = logging.getLogger(__name__)

HOUSE_INDEX = "https://disclosures-clerk.house.gov/public_disc/financial-pdfs/{year}FD.zip"
HOUSE_PTR = "https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/{year}/{doc}.pdf"
LEGISLATORS = "https://unitedstates.github.io/congress-legislators/legislators-current.json"
REFRESH_KEY = "congress:refreshed"
REFRESH_EVERY = 24 * 3600
PAUSE = 0.25  # seconds between PDF downloads, to be polite to the Clerk's server

# Disclosure amounts are fixed brackets; the lower bound identifies the bracket even when the PDF splits the text
BRACKETS = {
    1_001: 15_000,
    15_001: 50_000,
    50_001: 100_000,
    100_001: 250_000,
    250_001: 500_000,
    500_001: 1_000_000,
    1_000_001: 5_000_000,
    5_000_001: 25_000_000,
    25_000_001: 50_000_000,
}
TX_TYPES = {"P": "buy", "S": "sell", "S (partial)": "sell_partial", "E": "exchange"}

# The column header repeats at the top of every page and can land in the middle of a row
PAGE_HEADER = re.compile(r"Filing ID #\d+\s*(?:ID\s+Owner\s+Asset.*?Gains\s*>\s*\$200\?)?", re.S)
RECORD_END = re.compile(r"^F\s*S\s*:.*$", re.M)  # the "Filing Status: New" line closing each row
ASSET = re.compile(r"\(([A-Z][A-Z0-9.\-/]{0,9})\)\s*\[(ST|OP)\]")
TX = re.compile(
    r"(?<![A-Za-z])(S \(partial\)|P|S|E)\s+(\d{2}/\d{2}/\d{4})\s+(\d{2}/\d{2}/\d{4})\s+(?:\$([\d,]+)|Over \$([\d,]+))"
)

_lock = threading.Lock()


def _date(s: str) -> date | None:
    for fmt in ("%m/%d/%Y",):
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            pass
    return None


def house_filings(year: int) -> list[dict]:
    """Every PTR in the House index for a year."""
    resp = requests.get(HOUSE_INDEX.format(year=year), headers=HEADERS, timeout=60)
    resp.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(resp.content)) as z:
        root = ElementTree.fromstring(z.read(f"{year}FD.xml"))
    out = []
    for m in root.iter("Member"):
        if (m.findtext("FilingType") or "").strip() != "P":
            continue
        name = " ".join(p for p in ((m.findtext("First") or "").strip(), (m.findtext("Last") or "").strip()) if p)
        out.append(
            {
                "doc_id": (m.findtext("DocID") or "").strip(),
                "chamber": "House",
                "member": name,
                "district": (m.findtext("StateDst") or "").strip(),
                "filed": _date(m.findtext("FilingDate") or ""),
                "year": year,
            }
        )
    return [f for f in out if f["doc_id"]]


def parties() -> dict[str, list[tuple[str, str]]]:
    """State -> [(last name, party)] for current House members."""
    try:
        people = requests.get(LEGISLATORS, timeout=30).json()
    except (requests.RequestException, ValueError) as e:
        log.warning("legislators list unavailable: %s", e)
        return {}
    out: dict[str, list[tuple[str, str]]] = {}
    for p in people:
        t = p["terms"][-1]
        if t["type"] == "rep":
            out.setdefault(t["state"], []).append((p["name"]["last"], t.get("party")))
    return out


def _plain(name: str) -> str:
    folded = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return f" {re.sub(r'[^a-z]+', ' ', folded.lower()).strip()} "


def party_for(member: str, district: str, table: dict) -> str | None:
    """By surname within the state, never by district: the Clerk's records keep a member's old district after a
    redraw (Lucy McBath and Rich McCormick swapped GA06 and GA07). None when no name, or two parties, match."""
    found = {party for last, party in table.get((district or "")[:2], []) if _plain(last) in _plain(member)}
    return found.pop() if len(found) == 1 else None


def pdf_text(content: bytes) -> str:
    # the Clerk's PDFs pad label words with null characters ("F\0\0\0 S\0\0: New" is "Filing Status: New")
    text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(content)).pages)
    return text.replace("\x00", "")


def parse_ptr(text: str) -> list[dict]:
    """Stock and option trades from the text of an electronically filed PTR. Other assets (bonds, funds) skipped."""
    first = re.search(r"Gains\s*>\s*\$200\?", text)
    if not first:
        return []
    body = PAGE_HEADER.sub(" ", text[first.end() :])
    trades = []
    for record in RECORD_END.split(body)[:-1]:  # the piece after the last row is the signature block
        asset, tx = ASSET.search(record), TX.search(record)
        if not asset or not tx:
            continue
        low = int((tx[4] or tx[5]).replace(",", ""))
        # the record also holds the previous row's trailing "S O:" (sub-holding), "D:" and "C:" lines
        head = record[: asset.start()].replace(tx[0], " ")
        lines = [ln for ln in head.splitlines() if not re.match(r"^\s*(S\s*O|D|C|L)\s*:", ln)]
        name = re.sub(r"\s+", " ", " ".join(lines)).strip()
        name = re.sub(r"^(SP|JT|DC)\s+", "", name)
        name = re.sub(r"\s*\$[\d,]+\s*-?\s*$", "", name)  # an amount split across a page break
        trades.append(
            {
                "ticker": normalize(asset[1]),
                "asset": name[-200:] or asset[1],
                "kind": "option" if asset[2] == "OP" else "stock",
                "tx_type": TX_TYPES[tx[1]],
                "tx_date": _date(tx[2]),
                "notified": _date(tx[3]),
                "amount_low": low,
                "amount_high": None if tx[5] else BRACKETS.get(low),
            }
        )
    return trades


def refresh(years: list[int] | None = None, limit: int | None = None) -> dict:
    """Download and parse every House PTR not stored yet. Returns counts by outcome."""
    today = date.today()
    years = years or [today.year - 1, today.year]
    known = db.congress_known_docs()
    table = parties()
    counts = {"parsed": 0, "paper": 0, "failed": 0, "trades": 0}
    done = 0
    for year in years:
        for f in house_filings(year):
            if f["doc_id"] in known or (limit is not None and done >= limit):
                continue
            done += 1
            try:
                resp = requests.get(HOUSE_PTR.format(year=f["year"], doc=f["doc_id"]), headers=HEADERS, timeout=30)
                resp.raise_for_status()
                text = pdf_text(resp.content)
            except Exception as e:  # noqa: BLE001  (a broken PDF must not stop the run)
                log.warning("PTR %s failed: %s", f["doc_id"], e)
                db.save_congress_filing(f, "failed", [])
                counts["failed"] += 1
                continue
            finally:
                time.sleep(PAUSE)
            if len(text.strip()) < 50:
                db.save_congress_filing(f, "paper", [])
                counts["paper"] += 1
                continue
            party = party_for(f["member"], f["district"], table)
            trades = [
                t | {k: f[k] for k in ("doc_id", "chamber", "member", "district", "filed")} | {"party": party}
                for t in parse_ptr(text)
            ]
            db.save_congress_filing(f, "parsed", trades)
            counts["parsed"] += 1
            counts["trades"] += len(trades)
    return counts


def refresh_in_background() -> None:
    """At most once a day, pick up new filings without making the request wait."""
    if db.cache_get(REFRESH_KEY) is not None or not _lock.acquire(blocking=False):
        return
    db.cache_put(REFRESH_KEY, True, REFRESH_EVERY)

    def run():
        try:
            log.info("congress refresh: %s", refresh())
        except Exception as e:  # noqa: BLE001
            log.warning("congress refresh failed: %s", e)
        finally:
            _lock.release()

    threading.Thread(target=run, daemon=True).start()


def trades_for(ticker: str) -> dict:
    """A ticker's trades by House members over the last 12 months, newest first. Dates are as filed; the few
    future-dated ones (member typos) are left out."""
    refresh_in_background()
    since = date.today() - timedelta(days=365)
    rows = db.congress_trades(normalize(ticker), since)
    for r in rows:
        delay = (r["notified"] - r["tx_date"]).days if r["notified"] and r["tx_date"] else None
        r["delay_days"] = delay if delay is not None and delay >= 0 else None  # negative: a mistyped date as filed
    cov = db.congress_coverage()
    return {
        "ticker": ticker.upper(),
        "since": since.isoformat(),
        "buys": sum(r["tx_type"] == "buy" for r in rows),
        "sells": sum(r["tx_type"] in ("sell", "sell_partial") for r in rows),
        "trades": rows,
        "coverage": {
            "chambers": ["House"],
            "filings_read": cov.get("parsed", {}).get("filings", 0),
            "paper_skipped": cov.get("paper", {}).get("filings", 0),
            "latest_filing": cov.get("parsed", {}).get("last"),
        },
    }
