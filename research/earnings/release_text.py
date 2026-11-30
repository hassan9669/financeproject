"""Press-release text (EX-99.1, else the 8-K body) for every event in the top-500 earnings table.

Companies already in sec_8k/ (the top-150 download, every 8-K) are read from there; the rest are downloaded, earnings
8-Ks only, with the same fetcher and text extraction as data_tools/download_8k.py, into
research/.cache/release_text/{cik}.parquet (cik, accession, text). Resumes per company.

    python -m research.earnings.release_text      # about an hour for the ~10,000 missing releases
"""

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

from data_tools.download_8k import Sec, one
from research.earnings import events as E

OUT = Path("research/.cache/release_text")
SEC_8K = Path("sec_8k")


def load() -> pd.DataFrame:
    """cik, accession, text for every event that has text."""
    cols = ["cik", "accession", "text"]
    parts = [pd.read_parquet(p) for p in [*OUT.glob("*.parquet"), *SEC_8K.glob("*.parquet")]]
    parts = [d[cols] for d in parts if set(cols) <= set(d.columns)]  # a company with no releases saved an empty file
    df = pd.concat(parts, ignore_index=True).drop_duplicates("accession")
    return df[df["text"].str.len() > 200]


def main() -> None:
    load_dotenv(".env")
    OUT.mkdir(parents=True, exist_ok=True)
    ev = pd.read_parquet(E.events_path(), columns=["cik", "accession"])
    have = {int(p.stem) for p in SEC_8K.glob("*.parquet")}
    todo = ev[~ev["cik"].isin(have)]
    print(f"{len(ev):,} events; {len(todo):,} from {todo['cik'].nunique()} companies to download", flush=True)
    sec = Sec()
    for k, (cik, g) in enumerate(todo.groupby("cik")):
        path = OUT / f"{cik}.parquet"
        if path.exists():
            continue
        fl = E.all_filings(int(cik))
        fl = fl[fl["accessionNumber"].isin(set(g["accession"]))].drop_duplicates("accessionNumber")
        fl = fl[["accessionNumber", "acceptanceDateTime", "items", "primaryDocument"]]
        t0 = time.time()
        with ThreadPoolExecutor(6) as pool:
            rows = list(pool.map(lambda f: one(sec, int(cik), f), fl.itertuples()))
        df = pd.DataFrame(rows)
        tmp = path.with_suffix(".tmp")
        df[["cik", "accession", "text"]].to_parquet(tmp, index=False)
        tmp.replace(path)
        print(f"{k + 1}/{todo['cik'].nunique()} CIK {cik}: {len(df)} releases, {time.time() - t0:.0f}s", flush=True)
    print("done")


if __name__ == "__main__":
    main()
