"""Earnings event table: every earnings 8-K (item 2.02) of the yearly top-150 universe, with its reaction window.

Timing comes from the 8-K's SEC acceptance time (US/Eastern):
  before the open  (before 9:30, or on a non-trading day): reaction = previous close -> close of the next session
  after the close  (16:00 or later):                       reaction = that day's close -> next session's close
  intraday         (9:30-16:00):                           reaction = previous close -> that day's close (reported,
                                                            not modelled: the release may predate the filing)
A company filing its 8-K the morning after an after-close release lands in "before the open" of the next day,
which is the same window, so filing lag only misclassifies releases whose 8-K crosses a whole session.

Returns are log returns on split- and dividend-adjusted closes (stock_daily.parquet); excess = minus SPY.
Foreign filers (20-F/6-K: TSM, ASML, Shell...) have no 8-K earnings and so no events.

    python -m research.earnings.events          # builds research/.cache/earnings_events.parquet and prints checks
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from dotenv import load_dotenv

from research.common import alpaca_daily_closes

CACHE = Path("research/.cache/sec")
OUT = Path("research/.cache/earnings_events.parquet")
DEDUPE_DAYS = 10          # a second 2.02 8-K within 10 days of the first (corrections, re-filings) is dropped
RUNUP, DRIFT = 5, 5       # trading days before the reaction window, and after it

# Universe instruments missing from the SEC's current ticker list (acquired or delisted), checked by name.
MANUAL_CIK = {"AGN": 1578845, "CELG": 816284, "TWTR": 1418091, "SHPG": 936402, "ESRX": 1532063, "ATVI": 718877,
              "ALXN": 899866, "MYL": 1623613, "RTN": 1047122, "WLL": 1255474, "CXO": 1358071, "RDS.A": 1306965,
              "DWDP": 1666700, "RHT": 1087423, "ROKU": 1428439, "XLNX": 743988, "WORK": 1764925, "SPLK": 1353283,
              # tickers since reused by another company, so the current list maps them to the wrong filer
              "APC": 773910, "DOW": 29915}


# ---------------- SEC, cached on disk ----------------
_last = 0.0


def sec_json(url: str, name: str) -> dict:
    global _last
    path = CACHE / name
    if path.exists():
        return json.loads(path.read_text())
    wait = _last + 0.12 - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last = time.monotonic()
    headers = {"User-Agent": os.environ.get("SEC_USER_AGENT") or "earnings-research research@example.com"}
    r = requests.get(url, headers=headers, timeout=60)
    r.raise_for_status()
    path.write_text(r.text)
    return r.json()


def cik_map(symbols) -> dict:
    js = sec_json("https://www.sec.gov/files/company_tickers_exchange.json", "tickers.json")
    m = {row[2]: row[0] for row in js["data"]}
    out = {}
    for s in symbols:
        out[s] = MANUAL_CIK.get(s) or m.get(s) or m.get(s.replace(".", "-"))
    return out


def all_filings(cik: int) -> pd.DataFrame:
    """Every filing in the company's SEC submissions index: the recent block plus the older overflow pages."""
    js = sec_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", f"subm_{cik}.json")
    pages = [sec_json("https://data.sec.gov/submissions/" + f["name"], f["name"]) for f in js["filings"].get("files", [])]
    return pd.concat([pd.DataFrame(js["filings"]["recent"]), *map(pd.DataFrame, pages)], ignore_index=True)


def releases(cik: int) -> pd.DataFrame:
    """Acceptance times (US/Eastern, naive) and accession numbers of the company's 8-Ks with item 2.02."""
    fl = all_filings(cik)
    fl = fl[(fl["form"] == "8-K") & fl["items"].fillna("").str.contains("2.02")]
    ts = pd.to_datetime(fl["acceptanceDateTime"].str[:19])                # always UTC (JPM 6:30am ET = 10:30Z)
    ts = ts.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None)
    return pd.DataFrame({"accepted": ts.to_numpy(), "accession": fl["accessionNumber"].to_numpy()}).sort_values(
        "accepted").reset_index(drop=True)


# ---------------- events ----------------
def windows(accepted: pd.Series, days: pd.DatetimeIndex) -> pd.DataFrame:
    """Index positions (into the stock's trading days) of the pre-event close and the reaction close."""
    d = accepted.dt.normalize()
    mins = accepted.dt.hour * 60 + accepted.dt.minute
    pos = days.searchsorted(d)                                  # first trading day >= the acceptance date
    on_day = (pos < len(days)) & (days[np.minimum(pos, len(days) - 1)] == d)
    timing = np.where(~on_day | (mins < 570), "before open", np.where(mins >= 960, "after close", "intraday"))
    react = np.where(timing == "after close", pos + 1, pos)
    return pd.DataFrame({"timing": timing, "pre": react - 1, "react": react})


def build() -> pd.DataFrame:
    load_dotenv()
    CACHE.mkdir(parents=True, exist_ok=True)
    uni = pd.read_csv("universe.csv")
    insts = uni.drop_duplicates("instrument")
    ciks = cik_map(insts["symbol"])
    in_uni = set(zip(uni["instrument"], uni["year"], strict=True))

    px = pd.read_parquet("stock_daily.parquet", columns=["t", "c", "instrument"],
                         filters=[("instrument", "in", list(insts["instrument"]))])
    px["t"] = pd.to_datetime(px["t"]).dt.normalize()
    # end yesterday: the free plan refuses recent SIP data, and Alpaca then returns no bars rather than an error
    yesterday = (pd.Timestamp.today() - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    spy = np.log(alpaca_daily_closes(["SPY"], "2016-01-01", yesterday)["SPY"])
    assert len(spy) > 2000, f"SPY history looks short ({len(spy)} days)"

    rows = []
    for k, r in enumerate(insts.itertuples()):
        cik = ciks.get(r.symbol)
        if not cik:
            continue
        ev = releases(int(cik))
        if ev.empty:
            continue
        keep = ev["accepted"].diff().dt.days.fillna(np.inf) > DEDUPE_DAYS
        ev = ev[keep].reset_index(drop=True)
        p = px[px["instrument"] == r.instrument].drop_duplicates("t").set_index("t")["c"].sort_index()
        days, lc = p.index, np.log(p.to_numpy())
        w = windows(ev["accepted"], days)
        ok = (w["pre"] >= RUNUP) & (w["react"] + DRIFT < len(days))
        ev, w = ev[ok.to_numpy()], w[ok]
        for e, (timing, pre, react) in zip(ev.itertuples(), w.itertuples(index=False), strict=True):
            d_pre, d_re = days[pre], days[react]
            if (r.instrument, d_re.year) not in in_uni or d_pre not in spy.index or d_re not in spy.index:
                continue
            d_run, d_drift = days[pre - RUNUP], days[react + DRIFT]
            s = lambda a, b: spy.get(b, np.nan) - spy.get(a, np.nan)          # noqa: E731
            rows.append(dict(
                instrument=r.instrument, symbol=r.symbol, cik=int(cik), accession=e.accession, accepted=e.accepted,
                timing=timing, pre_date=d_pre, react_date=d_re, gap_days=(d_re - d_pre).days,
                ret=lc[react] - lc[pre], spy=s(d_pre, d_re),
                runup=lc[pre] - lc[pre - RUNUP], spy_runup=s(d_run, d_pre),
                drift=lc[react + DRIFT] - lc[react], spy_drift=s(d_re, d_drift),
                prev_day=lc[pre] - lc[pre - 1], spy_prev_day=s(days[pre - 1], d_pre)))
        if (k + 1) % 50 == 0:
            print(f"  {k + 1}/{len(insts)} instruments")
    df = pd.DataFrame(rows)
    for c in ["ret", "runup", "drift", "prev_day"]:
        df[f"x_{c}"] = df[c] - df["spy" if c == "ret" else f"spy_{c}"]
    df = df.sort_values("react_date").reset_index(drop=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT)
    return df


def checks(df: pd.DataFrame, insts: pd.DataFrame) -> None:
    print(f"\n{len(df):,} events, {df['instrument'].nunique()} instruments, "
          f"{df['react_date'].min().date()} to {df['react_date'].max().date()}")
    print("by year: " + ", ".join(f"{y} {n}" for y, n in df.groupby(df['react_date'].dt.year).size().items()))
    print("timing: " + ", ".join(f"{k} {v / len(df):.0%}" for k, v in df["timing"].value_counts().items()))
    # Sanity: the reaction window should move far more than the day before it
    for t, g in df.groupby("timing"):
        print(f"  {t:12s} n={len(g):5d}  median |excess| reaction {g['x_ret'].abs().median() * 100:.2f}%  "
              f"day before {g['x_prev_day'].abs().median() * 100:.2f}%  ratio "
              f"{g['x_ret'].abs().median() / g['x_prev_day'].abs().median():.1f}x")
    per = df.groupby([df["instrument"], df["react_date"].dt.year]).size()
    print(f"events per instrument-year: median {per.median():.0f}, share with 3-5: {per.between(3, 5).mean():.0%}")
    have = set(df["instrument"])
    missing = insts[~insts["instrument"].isin(have)]["symbol"].tolist()
    print(f"universe instruments with no events ({len(missing)}, mostly foreign filers): {', '.join(missing)}")


def main():
    df = build()
    checks(df, pd.read_csv("universe.csv").drop_duplicates("instrument"))


if __name__ == "__main__":
    main()
