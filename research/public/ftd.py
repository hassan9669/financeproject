"""Every SEC fails-to-deliver file since mid-2016 as one table of closes (research/.cache/ftd/closes.parquet).

    python -m research.public.ftd      # downloads what is missing, then rebuilds the table
"""

import time
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from backend import sec
from backend.data_sources import sec_prices as sp

CACHE = Path("research/.cache/ftd")
OUT = CACHE / "closes.parquet"
FIRST = "201606a"


def download() -> list[Path]:
    CACHE.mkdir(parents=True, exist_ok=True)
    out = []
    for half, url in sp.files().items():
        if half < FIRST:
            continue
        path = CACHE / f"{half}.zip"
        if not path.exists():
            for attempt in range(4):
                try:
                    r = sec.fetch(url)
                    break
                except sec.UpstreamError:
                    time.sleep(5 * (attempt + 1))
            else:
                raise RuntimeError(f"gave up on {url}")
            if r is None:
                print("missing", half, flush=True)
                continue
            path.write_bytes(r.content)
        out.append(path)
    return sorted(out)


def build(paths: list[Path]) -> None:
    writer = None
    for p in paths:
        df = sp.parse(p.read_bytes())
        df["date"] = sp.price_dates(df["settle"])
        df = df[["date", "settle", "symbol", "cusip", "price", "fails"]].astype({"price": "float32", "fails": "float32"})
        t = pa.Table.from_pandas(df, preserve_index=False)
        writer = writer or pq.ParquetWriter(OUT, t.schema)
        writer.write_table(t.cast(writer.schema))
    writer.close()


if __name__ == "__main__":
    ps = download()
    print(f"{len(ps)} files, {ps[0].stem} to {ps[-1].stem}", flush=True)
    build(ps)
    n = pd.read_parquet(OUT, columns=["date"])
    print(f"{len(n):,} closes, {n['date'].min().date()} to {n['date'].max().date()}")
