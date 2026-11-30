"""Download regular-session 5-minute bars (Alpaca SIP feed, split-adjusted) for the yearly stock universe.

Universe: for each year from 2017, the top 150 instruments by 252-day dollar volume (close >= $5) at the end of the
previous year, built from stock_daily.parquet with the same rule as data_tools/build_universe.py (deleted in e6fc385)
and research/test_strategy_rotation.py. It is written to universe.csv on every run.

Bars: 9:30 to 15:55 bars only (78 a day), each instrument kept only inside the years it is in the universe and inside
its own trading span in stock_daily.parquet (so a reused ticker never picks up another company's bars). One parquet per
instrument per year in stock_5min/<year>/; finished files are skipped, so an interrupted run resumes where it stopped.
Files are written to a temporary name and renamed when complete. Delete stock_5min/<year>/ to refresh that year.

Needs ALPACA_API_KEY and ALPACA_API_SECRET in .env.

    python -m data_tools.download_intraday                  # universe.csv, download, summary
    python -m data_tools.download_intraday --universe-only  # just universe.csv, no network
"""

import argparse
import os
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

URL = "https://data.alpaca.markets/v2/stocks/bars"
OUT = Path("stock_5min")
TOP_N, FIRST_YEAR, BATCH = 150, 2017, 50
FIRST_MIN, LAST_MIN = 9 * 60 + 30, 15 * 60 + 55  # bar start times kept, US/Eastern
COLS = ["instrument", "date", "t", "o", "h", "l", "c", "v"]


def build_universe(top_n: int = TOP_N, out: str | Path = "universe.csv") -> pd.DataFrame:
    """Yearly top_n by 252-day dollar volume (close >= $5) at the previous year end, delisted names included."""
    df = pd.read_parquet("stock_daily.parquet", columns=["t", "c", "instrument", "symbol", "dv252"])
    df["t"] = pd.to_datetime(df["t"])
    span = df.groupby("instrument")["t"].agg(["min", "max"])
    rows = []
    for year in range(FIRST_YEAR, date.today().year + 1):
        cutoff = pd.Timestamp(f"{year - 1}-12-31")
        snap = df[(df["t"] <= cutoff) & (df["t"] > cutoff - pd.Timedelta(days=10))].sort_values("t")
        snap = snap.groupby("instrument").tail(1)
        snap = snap[(snap["c"] >= 5) & snap["dv252"].notna()].nlargest(top_n, "dv252")
        for r in snap.itertuples():
            rows.append(
                dict(
                    year=year,
                    instrument=r.instrument,
                    symbol=r.symbol,
                    first=span.at[r.instrument, "min"].date(),
                    last=span.at[r.instrument, "max"].date(),
                )
            )
    uni = pd.DataFrame(rows)
    uni.to_csv(out, index=False)
    return uni


def get(session: requests.Session, params: dict) -> dict:
    for attempt in range(8):
        try:
            r = session.get(URL, params=params, timeout=60)
        except requests.RequestException:
            time.sleep(2**attempt)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(float(r.headers.get("Retry-After", 2**attempt)))
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"giving up after retries: {params.get('symbols', '')[:60]}")


def regular_hours(rows: list) -> pd.DataFrame:
    f = pd.DataFrame(rows)
    t = pd.to_datetime(f["t"], utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None)
    mins = t.dt.hour * 60 + t.dt.minute
    keep = (mins >= FIRST_MIN) & (mins <= LAST_MIN)
    return pd.DataFrame(
        {"t": t[keep], "o": f["o"][keep], "h": f["h"][keep], "l": f["l"][keep], "c": f["c"][keep], "v": f["v"][keep]}
    )


def fetch_year(session: requests.Session, symbols: list, year: int) -> dict:
    # the free plan refuses SIP data from the last 15 minutes, so the current year stops 20 minutes ago
    year_end = datetime(year + 1, 1, 1, tzinfo=UTC)  # midnight UTC = 19:00/20:00 ET the day before
    end = min(year_end, datetime.now(UTC) - timedelta(minutes=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
    params = dict(
        symbols=",".join(symbols),
        timeframe="5Min",
        start=date(year, 1, 1).isoformat(),
        end=end,
        feed="sip",
        adjustment="split",
        limit=10000,
        sort="asc",
    )
    out = {s: [] for s in symbols}
    while True:
        page = get(session, params)
        for sym, rows in (page.get("bars") or {}).items():
            if rows:
                out[sym].append(regular_hours(rows))
        token = page.get("next_page_token")
        if not token:
            return out
        params["page_token"] = token


def path_for(year: int, instrument: str) -> Path:
    return OUT / str(year) / f"{instrument}.parquet"


def save(frames: list, row, year: int) -> int:
    f = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLS[2:])
    f["t"] = pd.to_datetime(f["t"])
    f["date"] = f["t"].dt.normalize()
    lo, hi = pd.Timestamp(row.first), pd.Timestamp(row.last)
    f = f[(f["date"].dt.year == year) & (f["date"] >= lo) & (f["date"] <= hi)]
    f = f.drop_duplicates("t").sort_values("t").assign(instrument=row.instrument)[COLS]
    p = path_for(year, row.instrument)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    f.to_parquet(tmp, index=False)
    tmp.replace(p)
    return len(f)


def summary() -> None:
    files = sorted(OUT.rglob("*.parquet"))
    if not files:
        print("no files")
        return
    # one file at a time: the whole set is ~30M bars, too much to hold at once on a 16 GB machine
    n = pd.concat([pd.read_parquet(f, columns=["date"]).groupby("date").size() for f in files], ignore_index=True)
    print(f"\n{len(files)} instrument-year files, {n.sum():,} bars, {len(n):,} instrument-days")
    print(f"bars per day: median {n.median():.0f}, share of days under 70 bars {(n < 70).mean() * 100:.2f}%")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--universe-only", action="store_true")
    args = ap.parse_args()
    uni = build_universe()
    print("universe.csv: " + ", ".join(f"{y} {n}" for y, n in uni.groupby("year").size().items()))
    if args.universe_only:
        return
    load_dotenv()
    session = requests.Session()
    session.headers.update(
        {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"], "APCA-API-SECRET-KEY": os.environ["ALPACA_API_SECRET"]}
    )
    for year, grp in uni.groupby("year"):
        todo = [r for r in grp.itertuples() if not path_for(year, r.instrument).exists()]
        for i in range(0, len(todo), BATCH):
            batch = todo[i : i + BATCH]
            symbols = [r.symbol for r in batch]
            assert len(set(symbols)) == len(symbols), "two universe instruments share a symbol in one year"
            got = fetch_year(session, symbols, year)
            bars = sum(save(got[r.symbol], r, year) for r in batch)
            print(
                f"{year} batch {i // BATCH + 1}/{(len(todo) + BATCH - 1) // BATCH}: {len(batch)} instruments, "
                f"{bars:,} bars"
            )
    summary()


if __name__ == "__main__":
    main()
