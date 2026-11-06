"""Institutional holders from SEC Form 13F data sets (one zip per quarter of filings, all filers).

13F filings name securities by CUSIP, not ticker. The CUSIP -> ticker map comes from State Street's daily holdings
files for SPTM (S&P 1500), SPY and DIA, so roughly every S&P 1500 stock is covered; others show as not covered.

Loading is a batch job (python -m data_tools.load_13f), run once a quarter. Each zip is streamed: only rows for
mapped CUSIPs reach Postgres, through COPY into a staging table, and are summed per filer there.
"""

import csv
import io
import logging
import re
import zipfile
from collections import Counter
from datetime import date, datetime

from backend import db, sec
from backend.data_sources.indices import normalize, spdr_holdings

log = logging.getLogger(__name__)

INDEX_URL = "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"
CUSIP_FUNDS = ("sptm", "spy", "dia")
TOP = 15
csv.field_size_limit(10_000_000)


def refresh_cusips() -> int:
    rows = {}
    for fund in CUSIP_FUNDS:
        for r in spdr_holdings(fund).itertuples():
            rows.setdefault(r.cusip, (r.cusip, r.ticker, r.name))
    db.replace_cusip_map(list(rows.values()))
    return len(rows)


def latest_windows(n: int = 2) -> list[str]:
    """URLs of the newest n quarterly zips, newest first."""
    r = sec._http().get(INDEX_URL, follow_redirects=True)
    r.raise_for_status()
    links = set(re.findall(r'href="([^"]+?(\d{2}[a-z]{3}\d{4})-\d{2}[a-z]{3}\d{4}_form13f\.zip)"', r.text, re.I))
    ranked = sorted(links, key=lambda x: datetime.strptime(x[1].lower(), "%d%b%Y"), reverse=True)
    return [u if u.startswith("http") else f"https://www.sec.gov{u}" for u, _ in ranked[:n]]


def download(url: str, path: str) -> None:
    with sec._http().stream("GET", url, follow_redirects=True, timeout=600) as r:
        r.raise_for_status()
        with open(path, "wb") as f:
            for chunk in r.iter_bytes(1 << 20):
                f.write(chunk)


def _tsv(z: zipfile.ZipFile, name: str):
    with z.open(name) as fh:
        yield from csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace"), delimiter="\t")


def _day(s: str) -> date:
    return datetime.strptime(s, "%d-%b-%Y").date()


def pick_filings(submissions: list[dict], covers: dict[str, dict]) -> tuple[date, dict[str, tuple[int, str]]]:
    """The window's main report date, and accession -> (cik, filer) for the one original holdings report per filer.

    Amendments are skipped (most add a few late lines; restatements are rare), as are notice-only filings.
    """
    keep = []
    for s in submissions:
        c = covers.get(s["ACCESSION_NUMBER"])
        if not c or not s["SUBMISSIONTYPE"].startswith("13F-HR") or c["ISAMENDMENT"] == "Y":
            continue
        if c["REPORTTYPE"] not in ("13F HOLDINGS REPORT", "13F COMBINATION REPORT"):
            continue
        keep.append((s, c))
    period = Counter(s["PERIODOFREPORT"] for s, _ in keep).most_common(1)[0][0]
    latest: dict[int, tuple] = {}
    for s, c in keep:
        if s["PERIODOFREPORT"] != period:
            continue
        cik, filed = int(s["CIK"]), _day(s["FILING_DATE"])
        if cik not in latest or filed > latest[cik][0]:
            latest[cik] = (filed, s["ACCESSION_NUMBER"], c["FILINGMANAGER_NAME"].strip())
    return _day(period), {acc: (cik, name) for cik, (_, acc, name) in latest.items()}


def holding_rows(infotable, filings: dict[str, tuple[int, str]], cusips: set[str]):
    """(cik, filer, cusip, shares, value) for share positions in mapped CUSIPs. Options and bond lines skipped."""
    for r in infotable:
        f = filings.get(r["ACCESSION_NUMBER"])
        cusip = r["CUSIP"].strip().upper()
        if not f or cusip not in cusips or r["SSHPRNAMTTYPE"] != "SH" or r["PUTCALL"].strip():
            continue
        try:
            shares, value = int(float(r["SSHPRNAMT"])), int(float(r["VALUE"]))
        except ValueError:
            continue
        yield f[0], f[1], cusip, shares, value


def load_zip(path: str) -> tuple[date, int]:
    """Load one quarterly zip, replacing that report date's holdings. Returns (report date, filer-stock rows)."""
    cusips = set(db.cusip_map())
    with zipfile.ZipFile(path) as z:
        covers = {c["ACCESSION_NUMBER"]: c for c in _tsv(z, "COVERPAGE.tsv")}
        period, filings = pick_filings(list(_tsv(z, "SUBMISSION.tsv")), covers)
        log.info("13F %s: %d filers", period, len(filings))
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                "CREATE TEMP TABLE staging_13f (cik bigint, filer text, cusip text, shares bigint, value bigint) "
                "ON COMMIT DROP"
            )
            with cur.copy("COPY staging_13f (cik, filer, cusip, shares, value) FROM STDIN") as cp:
                for row in holding_rows(_tsv(z, "INFOTABLE.tsv"), filings, cusips):
                    cp.write_row(row)
            cur.execute("DELETE FROM holdings_13f WHERE period = %s", (period,))
            cur.execute(
                "INSERT INTO holdings_13f (period, cik, filer, cusip, shares, value) "
                "SELECT %s, cik, max(filer), cusip, sum(shares), sum(value) FROM staging_13f GROUP BY cik, cusip",
                (period,),
            )
            n = cur.rowcount
    dropped = db.drop_bad_holdings(period)
    log.info("13F %s: %d rows, %d dropped as implausible", period, n, dropped)
    return period, n - dropped


def holders_for(ticker: str) -> dict:
    """Largest 13F holders at the latest report date, with changes against the quarter before."""
    periods = db.holdings_periods()
    base = {"ticker": ticker.upper(), "covered": False, "period": None, "prev_period": None, "top": []}
    if not periods:
        return base
    cur_p = periods[0]
    prev_p = periods[1] if len(periods) > 1 else None
    res = db.holders(normalize(ticker), cur_p, prev_p or cur_p, TOP)
    if res is None:
        return base | {"period": cur_p.isoformat()}
    now, before = res["totals"][cur_p], res["totals"][prev_p or cur_p]
    return base | {
        "covered": True,
        "period": cur_p.isoformat(),
        "prev_period": prev_p.isoformat() if prev_p else None,
        "holders": now["holders"],
        "holders_prev": before["holders"] if prev_p else None,
        "shares": int(now["shares"]),
        "shares_prev": int(before["shares"]) if prev_p else None,
        "value": int(now["value"]),
        "top": [
            {
                "filer": t["filer"],
                "cik": t["cik"],
                "shares": int(t["shares"]),
                "value": int(t["value"]),
                "prev_shares": int(t["prev_shares"]) if prev_p and t["prev_shares"] is not None else None,
            }
            for t in res["top"]
        ],
    }
