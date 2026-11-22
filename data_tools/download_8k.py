"""Download the text of every 8-K filed by the yearly top-150 universe (universe.csv) since mid-2016: the press release
(exhibit 99.x) when there is one, otherwise the 8-K body. This is the sentiment model's historical text: unlike the news
feed, it goes back the whole research window and every document carries the SEC's acceptance time to the second.

One parquet per company in sec_8k/ (cik, accession, accepted UTC, items, document, text); finished companies are
skipped, so an interrupted run resumes. SEC fair access: about 5 requests a second with SEC_USER_AGENT from .env.

    python -m data_tools.download_8k
"""

import os
import time
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

from backend.data_sources.business import lines_of
from backend.data_sources.guidance import exhibit as press_release  # EX-99.1, else the first EX-99
from research.earnings.events import cik_map, sec_json

OUT = Path("sec_8k")
SINCE = "2016-06-01"
MAX_CHARS = 40_000
MIN_GAP = 0.125  # 8 a second: leaves room under the SEC's 10 for the website's own SEC calls on the same IP


class Sec:
    def __init__(self):
        self.s = requests.Session()
        ua = os.environ.get("SEC_USER_AGENT") or "research-8k-text research@example.com"
        self.s.headers.update({"User-Agent": ua})
        self.last = 0.0

    def get(self, url: str) -> bytes | None:
        for attempt in range(6):
            wait = self.last + MIN_GAP - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self.last = time.monotonic()
            try:
                r = self.s.get(url, timeout=60)
            except requests.RequestException:
                time.sleep(2**attempt)
                continue
            if r.status_code == 404:
                return None
            if r.status_code in (403, 429) or r.status_code >= 500:
                time.sleep(5 * (attempt + 1))
                continue
            r.raise_for_status()
            return r.content
        return None


def filings(cik: int) -> pd.DataFrame:
    """The company's 8-Ks since SINCE (amendments left out), from the cached submissions index."""
    js = sec_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", f"subm_{cik}.json")
    frames = [pd.DataFrame(js["filings"]["recent"])]
    for extra in js["filings"].get("files", []):
        frames.append(pd.DataFrame(sec_json("https://data.sec.gov/submissions/" + extra["name"], extra["name"])))
    fl = pd.concat(frames, ignore_index=True)
    fl = fl[(fl["form"] == "8-K") & (fl["filingDate"] >= SINCE)]
    return fl[["accessionNumber", "acceptanceDateTime", "items", "primaryDocument"]].drop_duplicates("accessionNumber")


def text_of(doc: bytes) -> str:
    try:
        return "\n".join(lines_of(doc))[:MAX_CHARS]
    except Exception:  # noqa: BLE001 (a malformed exhibit should not stop a 30,000-document run)
        return ""


def company(sec: Sec, cik: int) -> pd.DataFrame:
    rows = []
    for f in filings(cik).itertuples():
        acc = f.accessionNumber
        base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/"
        index = sec.get(f"{base}{acc}-index.htm")
        name = press_release(index) if index else None
        doc_name = name or f.primaryDocument
        doc = sec.get(base + doc_name) if doc_name else None
        rows.append({
            "cik": cik,
            "accession": acc,
            "accepted": pd.Timestamp(f.acceptanceDateTime[:19], tz="UTC"),  # SEC stamps are UTC
            "items": f.items or "",
            "document": "ex99" if name else "8-K",
            "text": text_of(doc) if doc else "",
        })  # fmt: skip
    return pd.DataFrame(rows)


def main() -> None:
    load_dotenv()
    OUT.mkdir(exist_ok=True)
    uni = pd.read_csv("universe.csv").drop_duplicates("instrument")
    ciks = sorted({int(c) for c in cik_map(uni["symbol"]).values() if c})
    sec = Sec()
    for k, cik in enumerate(ciks):
        path = OUT / f"{cik}.parquet"
        if path.exists():
            continue
        t0 = time.time()
        df = company(sec, cik)
        tmp = path.with_suffix(".tmp")
        df.to_parquet(tmp, index=False)
        tmp.replace(path)
        print(f"{k + 1}/{len(ciks)} CIK {cik}: {len(df)} 8-Ks, {time.time() - t0:.0f}s", flush=True)
    print("done")


if __name__ == "__main__":
    main()
