"""Earnings event table: every earnings 8-K (item 2.02) of the yearly top-N universe, with its reaction window.

Timing comes from the 8-K's SEC acceptance time (US/Eastern):
  before the open  (before 9:30, or on a non-trading day): reaction = previous close -> close of the next session
  after the close  (16:00 or later):                       reaction = that day's close -> next session's close
  intraday         (9:30-16:00):                           reaction = previous close -> that day's close (reported,
                                                            not modelled: the release may predate the filing)
A company filing its 8-K the morning after an after-close release lands in "before the open" of the next day,
which is the same window, so filing lag only misclassifies releases whose 8-K crosses a whole session.

Returns are log returns on split- and dividend-adjusted closes (stock_daily.parquet); excess = minus SPY.
Foreign filers (20-F/6-K: TSM, ASML, Shell...) have no 8-K earnings and so no events.

Universe: top 150 is universe.csv (shared with the intraday and 8-K downloads); any other size is built with the same
rule into research/.cache/universe_top{N}.csv. Top 500 is the earnings model's universe from 2026-11-30 (a power
decision logged in PREREG_earnings.md).

    python -m research.earnings.events --top 500   # research/.cache/earnings_events_top500.parquet, plus checks
    python -m research.earnings.events --top 150   # the original research/.cache/earnings_events.parquet
"""
import argparse
import json
import os
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from dotenv import load_dotenv

from data_tools.download_intraday import build_universe
from research.common import alpaca_daily_closes

CACHE = Path("research/.cache/sec")
TOP = 500  # the earnings model's universe; 150 was the original pre-registered size
DEDUPE_DAYS = 10          # a second 2.02 8-K within 10 days of the first (corrections, re-filings) is dropped
RUNUP, DRIFT = 5, 5       # trading days before the reaction window, and after it

# Universe instruments missing from the SEC's current ticker list (acquired or delisted), checked by name.
MANUAL_CIK = {"AGN": 1578845, "CELG": 816284, "TWTR": 1418091, "SHPG": 936402, "ESRX": 1532063, "ATVI": 718877,
              "ALXN": 899866, "MYL": 1623613, "RTN": 1047122, "WLL": 1255474, "CXO": 1358071, "RDS.A": 1306965,
              "DWDP": 1666700, "RHT": 1087423, "ROKU": 1428439, "XLNX": 743988, "WORK": 1764925, "SPLK": 1353283,
              # tickers since reused by another company, so the current list maps them to the wrong filer
              "APC": 773910, "DOW": 29915}


def events_path(top: int = TOP) -> Path:
    return Path("research/.cache/earnings_events.parquet" if top == 150 else f"research/.cache/earnings_events_top{top}.parquet")


def universe(top: int = TOP) -> pd.DataFrame:
    if top == 150:
        return pd.read_csv("universe.csv")
    path = Path(f"research/.cache/universe_top{top}.csv")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        build_universe(top, path)
    return pd.read_csv(path)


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
    for attempt in range(6):  # SEC drops connections under load: back off and retry rather than lose the run
        try:
            r = requests.get(url, headers=headers, timeout=60)
            if r.status_code not in (429, 500, 502, 503, 504):
                break
        except requests.RequestException:
            if attempt == 5:
                raise
        time.sleep(2 ** attempt * 5)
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


# ---------------- delisted names: Alpaca's asset name -> SEC's name list ----------------
NAME_NOISE = re.compile(r"\b(COMMON STOCK|COMMON SHARES|ORDINARY SHARES|CLASS [A-C]|SERIES [A-C]|NEW|THE|INC|INCORPORATED|"
                        r"CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|PLC|LP|LLC|NV|SA|AG|HOLDINGS?|GROUP|TRUST|DE|DEL)\b")


def norm_name(s: str) -> str:
    s = re.sub(r"[^A-Z0-9 ]", " ", s.upper().replace("&", " AND "))
    return " ".join(NAME_NOISE.sub(" ", s).split())


def alpaca_names() -> dict:
    """Symbol -> every name Alpaca has had under it (active and inactive assets), cached."""
    path = CACHE / "alpaca_assets.json"
    if not path.exists():
        h = {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"], "APCA-API-SECRET-KEY": os.environ["ALPACA_API_SECRET"]}
        rows = []
        for status in ("active", "inactive"):
            r = requests.get("https://paper-api.alpaca.markets/v2/assets", headers=h, timeout=120,
                             params={"status": status, "asset_class": "us_equity"})
            r.raise_for_status()
            rows += [{"symbol": a["symbol"], "name": a.get("name") or ""} for a in r.json()]
        path.write_text(json.dumps(rows))
    out = {}
    for a in json.loads(path.read_text()):
        out.setdefault(a["symbol"], set()).add(a["name"])
    return out


def sec_names() -> dict:
    """Normalized company name -> CIKs, from the SEC's full name list (every filer, current and former names)."""
    path = CACHE / "cik-lookup-data.txt"
    if not path.exists():
        headers = {"User-Agent": os.environ.get("SEC_USER_AGENT") or "earnings-research research@example.com"}
        r = requests.get("https://www.sec.gov/Archives/edgar/cik-lookup-data.txt", headers=headers, timeout=600)
        r.raise_for_status()
        path.write_bytes(r.content)
    out = {}
    for line in path.read_text(encoding="latin-1").splitlines():
        name, _, rest = line.rstrip(":").rpartition(":")
        if rest.isdigit():
            out.setdefault(norm_name(name), set()).add(int(rest))
    return out


# Delisted symbols Alpaca keeps no name for. Still checked like any match: the filer must release inside the span.
# Not here on purpose: banks that filed with the FDIC, not the SEC (FRC, SBNY), foreign filers, and Altaba (AABA, a
# fund with no earnings releases).
NAME_HINTS = {"SIVB": ["SVB Financial Group"], "BBBY": ["Bed Bath & Beyond"], "TSS": ["Total System Services"],
              "FDC": ["First Data"], "DVMT": ["Dell Technologies"], "CAVM": ["Cavium"], "WP": ["Worldpay"],
              "TSRO": ["Tesaro"], "DATA": ["Tableau Software"], "EVHC": ["Envision Healthcare"], "FNSR": ["Finisar"],
              "SCG": ["SCANA"], "GGP": ["GGP"], "ETP": ["Energy Transfer Partners"], "URBN": ["Urban Outfitters"],
              "DINO": ["HF Sinclair", "HollyFrontier"], "QDEL": ["QuidelOrtho", "Quidel"], "XL": ["XL Group"],
              "LB": ["L Brands"]}  # fmt: skip


def candidates(symbol: str, first_guess, by_name: dict, names: dict) -> list[int]:
    """CIKs to try in order: the manual or current-ticker map, then filers whose name matches Alpaca's name."""
    out = [int(first_guess)] if first_guess else []
    for n in [*names.get(symbol, ()), *NAME_HINTS.get(symbol, [])]:
        key = norm_name(n)
        if len(key) >= 3:  # an empty or tiny key ("The Limited, Inc." normalizes to "") matches unrelated filers
            out += sorted(by_name.get(key, ()))
    return list(dict.fromkeys(out))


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


def build(top: int = TOP) -> tuple[pd.DataFrame, list]:
    load_dotenv()
    CACHE.mkdir(parents=True, exist_ok=True)
    uni = universe(top)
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

    by_name, names = sec_names(), alpaca_names()
    rows, suspect = [], []
    for k, r in enumerate(insts.itertuples()):
        # The first candidate whose earnings releases overlap this instrument's trading. A filer that never released
        # inside the span is another company (a reused ticker, or a name match to the wrong filer).
        cik, ev, tried = None, pd.DataFrame(), candidates(r.symbol, ciks.get(r.symbol), by_name, names)
        for c in tried[:6]:
            e_ = releases(c)
            if not e_.empty and e_["accepted"].between(pd.Timestamp(r.first),
                                                       pd.Timestamp(r.last) + pd.Timedelta(days=5)).any():
                cik, ev = c, e_
                break
        if cik is None:
            if tried:
                suspect.append(f"{r.symbol} (tried CIK {', '.join(map(str, tried[:6]))}; traded {r.first} to {r.last})")
            continue
        if cik != ciks.get(r.symbol):
            print(f"  {r.symbol}: CIK {cik} by name ({'; '.join(sorted(names.get(r.symbol, ())))[:80]})")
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
    out = events_path(top)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out)
    return df, suspect


def checks(df: pd.DataFrame, insts: pd.DataFrame, suspect: list) -> None:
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
    dead = insts[insts["symbol"].isin(missing) & (pd.to_datetime(insts["last"]) < pd.to_datetime(insts["last"]).max() - pd.Timedelta(days=30))]
    print(f"  of which delisted ({len(dead)}): {', '.join(dead['symbol'])}")
    print(f"no filer with releases inside the trading span ({len(suspect)}): {'; '.join(suspect) or 'none'}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=TOP)
    top = ap.parse_args().top
    df, suspect = build(top)
    checks(df, universe(top).drop_duplicates("instrument"), suspect)


if __name__ == "__main__":
    main()
