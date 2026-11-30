"""House members' stock trades (PTRs) as an earnings feature family, from 2016 on.

The website's database only holds 2025 on, so research keeps its own copy: each year's PTRs are downloaded and parsed
into research/.cache/congress/{year}.parquet. Nothing is written to the database. Electronic filings only (paper
filings are scanned images with no text layer). The website's parser expects the 2025 layout; older PDFs come out of
the text layer with scrambled letter case ("(CaT) [sT] s 09/12/2019"), so research uses a case-blind pattern that
only needs the ticker, the asset class, the transaction type and the two dates.

Features, as of the event's asof (pre_date - 10 days, as in features.py), counting trades by the FILING date (the
day the public could see them), stock trades only, over the previous 180 days:
  cong_buys, cong_sells   member-trades in the stock (a sale or partial sale counts as a sell)
  cong_net                (buys - sells) / (buys + sells), 0 when there are none
  cong_members            distinct members trading the stock

    python -m research.earnings.congress --download   # 2016-2024 (about 1-2 hours, resumes)
    python -m research.earnings.congress              # build the feature table
"""

import argparse
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from backend.data_sources import congress as C
from backend.data_sources.indices import HEADERS
from research.earnings import features as F

DIR = F.CACHE / "congress"
YEARS = range(2016, 2027)
WINDOW = 180
WORKERS = 3
ROW = re.compile(r"\(([A-Za-z][A-Za-z0-9.\-/]{0,9})\)\s*\[(st|op)\]\s*(s\s*\(partial\)|p|s|e)\s+"
                 r"(\d{2}/\d{2}/\d{4})\s+(\d{2}/\d{2}/\d{4})", re.I)


def parse(text: str) -> list[dict]:
    text = re.sub(r"Filing ID #\d+", " ", text)
    out = []
    for m in ROW.finditer(text):
        tx = m[3].lower().replace(" ", "")
        out.append(dict(ticker=m[1].upper(), kind="option" if m[2].lower() == "op" else "stock",
                        tx_type={"p": "buy", "s": "sell", "s(partial)": "sell_partial", "e": "exchange"}[tx],
                        tx_date=m[4], notified=m[5]))
    return out


def one(f: dict) -> list[dict]:
    url = C.HOUSE_PTR.format(year=f["year"], doc=f["doc_id"])
    for attempt in range(4):
        try:
            r = requests.get(url, headers=HEADERS, timeout=60)
            if r.status_code == 404:
                return []
            r.raise_for_status()
            time.sleep(C.PAUSE)
            trades = parse(C.pdf_text(r.content))
            return [dict(t, doc_id=f["doc_id"], member=f["member"], filed=f["filed"]) for t in trades]
        except Exception:  # noqa: BLE001 (one bad PDF should not stop the year)
            time.sleep(2 ** attempt)
    return []


def download(year: int) -> Path:
    path = DIR / f"{year}.parquet"
    if path.exists():
        return path
    filings = C.house_filings(year)
    t0 = time.time()
    with ThreadPoolExecutor(WORKERS) as pool:
        rows = [t for ts in pool.map(one, filings) for t in ts]
    df = pd.DataFrame(rows)
    df.to_parquet(path, index=False)
    print(f"{year}: {len(filings)} PTRs, {len(df)} trades, {time.time() - t0:.0f}s", flush=True)
    return path


def trades() -> pd.DataFrame:
    df = pd.concat([pd.read_parquet(p) for p in sorted(DIR.glob("*.parquet"))], ignore_index=True)
    df = df[(df["kind"] == "stock") & df["tx_type"].isin(["buy", "sell", "sell_partial"])].dropna(subset=["filed"])
    df["filed"] = pd.to_datetime(df["filed"])
    df["side"] = np.where(df["tx_type"] == "buy", 1, -1)
    return df[["ticker", "member", "filed", "side"]]


def features(ev: pd.DataFrame, tr: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(0.0, index=ev.index, columns=["cong_buys", "cong_sells", "cong_net", "cong_members"])
    by = {k: g.sort_values("filed") for k, g in tr.groupby("ticker")}
    for i, sym, asof in zip(ev.index, ev["symbol"], ev["asof"], strict=True):
        g = by.get(sym)
        if g is None:
            g = by.get(str(sym).replace(".", "-"))
        if g is None:
            continue
        w = g[(g["filed"] > asof - pd.Timedelta(days=WINDOW)) & (g["filed"] <= asof)]
        if len(w):
            b, s = (w["side"] > 0).sum(), (w["side"] < 0).sum()
            out.loc[i] = [b, s, (b - s) / (b + s), w["member"].nunique()]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--download", action="store_true")
    args = ap.parse_args()
    DIR.mkdir(parents=True, exist_ok=True)
    if args.download:
        for y in YEARS:
            download(y)
        return
    ev = F.load_events()
    tr = trades()
    print(f"{len(tr):,} stock trades by House members, filed {tr['filed'].min().date()} to {tr['filed'].max().date()}")
    f = features(ev, tr)
    pd.concat([ev[["instrument", "accession", "react_date"]], f], axis=1).to_parquet(F.out_path("congress"), index=False)
    any_ = (f["cong_buys"] + f["cong_sells"] > 0).groupby(ev["react_date"].dt.year.to_numpy()).mean()
    print("share of events with any member trade in the 180 days before asof:")
    print(any_.round(3).to_string())


if __name__ == "__main__":
    main()
