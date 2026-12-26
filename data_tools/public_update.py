"""Fill and refresh the public edition's tables. Every step stands alone: one failing never stops the others.

    python -m data_tools.public_update                    # everything due, once a day
    python -m data_tools.public_update closes news        # only these steps
    python -m data_tools.public_update holders            # 13F holders, once a quarter (about 200 MB of downloads)

Exits with an error if any step failed, so a scheduler (GitHub Actions, for one) reports it. Needs DATABASE_URL and
SEC_USER_AGENT, and no market-data keys.
"""

import argparse
import re
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
from defusedxml import ElementTree

from backend import db, fundamentals, insiders, sec
from backend.data_sources import congress, holdings13f, regulatory, sec_prices
from backend.providers.alpaca import UpstreamError
from backend.public import income, news, prices, store

FIRST_HALF = "202105a"  # five and a half years of closes
FTD_CACHE = Path("research/.cache/ftd")  # zips already downloaded for the research, if this machine has them
REUSED_GAP = pd.Timedelta(days=45)  # a new company under an old ticker: another issuer after a silence this long
FUNDS = {
    "S&P 500": ("S000004310", "iShares Core S&P 500 ETF"),
    "Nasdaq-100": ("0001067839", "Invesco QQQ Trust"),
    "Dow 30": ("0001041130", "SPDR Dow Jones Industrial Average ETF"),
}
MIN_MEMBERS = {"S&P 500": 480, "Nasdaq-100": 90, "Dow 30": 28}
BUY_MIN = 10_000  # dollars
BUY_DAYS = 5  # sessions of Form 4s caught up at most in one run
KEEP_BUYS = 120  # days
PERIODIC = ("10-K", "10-Q", "10-K/A", "10-Q/A", "8-K")


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def listed_keys() -> dict[str, tuple[int, str]]:
    """Price-file symbol -> (CIK, ticker) for every company the SEC lists."""
    out = {}
    for cik, _, tick, _ in sec.company_list():
        k = store.key(tick)
        if k not in out or tick == k:
            out[k] = (cik, tick)
    return out


# ---- closes and usual moves ------------------------------------------------------------------------------


def half_month(half: str, url: str) -> pd.DataFrame:
    path = FTD_CACHE / f"{half}.zip"
    content = path.read_bytes() if path.exists() else None
    if content is None:
        r = sec.fetch(url)
        if r is None:
            raise UpstreamError(f"{half} is listed but missing")
        content = r.content
    df = sec_prices.parse(content)
    df["date"] = sec_prices.price_dates(df["settle"])
    return df[["symbol", "date", "cusip", "price"]]


def disposal(cik: int, before: pd.Timestamp, after: pd.Timestamp) -> bool:
    """Whether the company filed an 8-K for a completed sale or spin-off (item 2.01) around these days."""
    a, b = before - pd.Timedelta(days=3), after + pd.Timedelta(days=6)
    return any(
        f["form"].startswith("8-K") and "2.01" in (f.get("items") or "") and a <= pd.Timestamp(f["filingDate"]) <= b
        for f in sec.submissions(cik).get("filings", [])
    )


def join(old: dict | None, new: pd.DataFrame, symbol: str = "", share_ratio=None, spun_off=None) -> tuple:
    """One stock's stored closes plus newer rows (date, cusip, price), restated if it split in between."""
    new = new.drop_duplicates("date").sort_values("date")
    if old:
        new = new[new["date"] > pd.Timestamp(old["dates"][-1])]
        if new.empty:
            return ()
    dates, cusips, raw = new["date"], new["cusip"], new["price"].astype(float)
    if old:
        dates = pd.concat([pd.Series([pd.Timestamp(old["dates"][-1])]), dates])
        cusips = pd.concat([pd.Series([old["last_cusip"]]), cusips])
        raw = pd.concat([pd.Series([old["last_raw"]]), raw])
    # another issuer after a long silence is another company that took over the ticker: drop what came before
    # (or a price twenty times higher or lower: a dead shell's ticker given to a new listing)
    gap = (dates.diff().to_numpy() > REUSED_GAP) | (np.log(raw).diff().abs().to_numpy() > np.log(20))
    issuer = cusips.str[:6].to_numpy()
    # a first price of a cent or so before trading began is not a price
    rise = np.log(raw).diff().to_numpy()
    junk = ((rise > np.log(20)) & (cusips.to_numpy() == cusips.shift().to_numpy())) | (rise > np.log(200))
    fresh = np.flatnonzero((gap & np.r_[False, issuer[1:] != issuer[:-1]]) | junk)
    start = int(fresh[-1]) if len(fresh) else 0
    kept = [x.iloc[start:].reset_index(drop=True) for x in (raw, cusips, dates)]
    never = lambda before, after: None  # noqa: E731
    adj = sec_prices.adjust_checked(*kept, symbol, share_ratio or never, spun_off or never)
    days = [d.date() for d in dates.iloc[start:]]
    closes = [float(x) for x in adj]
    if old and not start:
        factor = closes[0] / old["last_raw"]
        days = [*old["dates"][:-1], *days]
        closes = [*(float(c) * factor for c in old["closes"]), *closes[1:]]
    return days, closes, float(raw.iloc[-1]), str(cusips.iloc[-1])


def closes(rebuild: bool = False) -> str:
    """Load every half-month price file not loaded yet (all of them to rebuild), then recompute the usual moves."""
    have = set() if rebuild else {r["name"] for r in store.rows("SELECT name FROM pub_files")}
    todo = [(h, u) for h, u in sec_prices.files().items() if h >= FIRST_HALF and h not in have]
    keep = listed_keys()
    if todo:
        parts = []
        for half, url in todo:
            df = half_month(half, url)
            parts.append(df[df["symbol"].isin(keep)].astype({"symbol": "category", "price": "float32"}))
        df = pd.concat([p.astype({"symbol": str}) for p in parts], ignore_index=True)
        del parts
        cusips = df.sort_values("date").drop_duplicates("cusip", keep="last")[["cusip", "symbol"]]
        store.many(
            "INSERT INTO pub_cusips (cusip, symbol) VALUES (%s, %s) "
            "ON CONFLICT (cusip) DO UPDATE SET symbol = EXCLUDED.symbol",
            list(cusips.itertuples(index=False, name=None)),
        )
        stocks = list(df.groupby("symbol", sort=False))
        counts = sec_prices.ShareCounts()

        def share_ratio(symbol):
            return lambda before, after: counts.ratio(keep[symbol][0], before, after)

        big = {r["symbol"] for r in store.rows("SELECT DISTINCT symbol FROM pub_members")}

        def spun_off(symbol):
            return (lambda before, after: disposal(keep[symbol][0], before, after)) if symbol in big else None

        for i in range(0, len(stocks), 500):
            chunk = stocks[i : i + 500]
            stored = store.rows("SELECT * FROM pub_closes WHERE symbol = ANY(%s)", ([s for s, _ in chunk],))
            old = {} if rebuild else {r["symbol"]: r for r in stored}
            out = [(s, *row) for s, g in chunk if (row := join(old.get(s), g, s, share_ratio(s), spun_off(s)))]
            store.many(
                "INSERT INTO pub_closes (symbol, dates, closes, last_raw, last_cusip) VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (symbol) DO UPDATE SET dates = EXCLUDED.dates, closes = EXCLUDED.closes, "
                "last_raw = EXCLUDED.last_raw, last_cusip = EXCLUDED.last_cusip",
                out,
            )
        store.many("INSERT INTO pub_files (name) VALUES (%s) ON CONFLICT DO NOTHING", [(h,) for h, _ in todo])
    if not todo and store.one("SELECT 1 FROM pub_moves LIMIT 1"):
        return "no new files"
    return f"{len(todo)} new files, {moves():,} usual moves"


def moves() -> int:
    newest = store.one("SELECT max(dates[array_upper(dates, 1)]) AS d FROM pub_closes")["d"]
    symbols = [r["symbol"] for r in store.rows("SELECT symbol FROM pub_closes ORDER BY symbol")]
    out = []
    for i in range(0, len(symbols), 500):
        for r in store.rows(
            "SELECT symbol, dates, closes FROM pub_closes WHERE symbol = ANY(%s)", (symbols[i : i + 500],)
        ):
            s = pd.Series(np.asarray(r["closes"], float), index=pd.DatetimeIndex(r["dates"]))
            s = s[s.index > s.index[-1] - pd.Timedelta(days=450)]
            if (pd.Timestamp(newest) - s.index[-1]).days > 45:
                continue  # stopped trading, or too few fails to have a recent price
            m = prices.usual_moves(s)
            if m:
                year = s[s.index > s.index[-1] - pd.Timedelta(days=365)]
                out.append((r["symbol"], s.index[-1].date(), float(s.iloc[-1]), m[1][0], m[5][0], m[21][0],
                            float(year.max()), float(year.min())))  # fmt: skip
    store.swap(
        "DELETE FROM pub_moves", (),
        "INSERT INTO pub_moves (symbol, as_of, close, move1, move5, move21, high52, low52) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        out,
    )  # fmt: skip
    return len(out)


# ---- index members ---------------------------------------------------------------------------------------


def parse_nport(xml: bytes) -> tuple[date, list[tuple[str, str, float]]]:
    """(report date, [(CUSIP, name, percent of the fund)]) for the stocks a fund held."""
    root = ElementTree.fromstring(xml)
    for el in root.iter():
        el.tag = el.tag.split("}")[-1]
    when = date.fromisoformat(root.findtext(".//repPdDate"))
    held = []
    for h in root.iter("invstOrSec"):
        if h.findtext("assetCat") == "EC" and h.findtext("payoffProfile") == "Long":
            cusip, name = ((h.findtext(k) or "").strip() for k in ("cusip", "name"))
            held.append((cusip, name, float(h.findtext("pctVal") or 0)))
    return when, held


def name_key(name: str) -> str:
    """'Willis Towers Watson plc' and 'WILLIS TOWERS WATSON PLC' are one company."""
    return " ".join(w for w in fundamentals._words(regulatory.short_name(name)) if w not in {"THE", "AND"})


def members() -> str:
    notes = []
    known = {r["cusip"]: r["symbol"] for r in store.rows("SELECT cusip, symbol FROM pub_cusips")}
    by_name: dict[str, str] = {}
    for _, name, tick, exchange in sec.company_list():  # biggest companies come first, main listing before the others
        if exchange in ("NYSE", "Nasdaq"):
            by_name.setdefault(name_key(name), store.key(tick))
    for index, (cik, fund) in FUNDS.items():
        r = sec.fetch(
            f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=NPORT-P&count=10&output=atom"
        )
        links = re.findall(r"<filing-href>([^<]+)", r.text) if r else []
        doc = sec.fetch(links[0].rsplit("/", 1)[0] + "/primary_doc.xml") if links else None
        if doc is None:
            raise UpstreamError(f"no holdings report for {fund}")
        when, held = parse_nport(doc.content)
        rows = {}
        for cusip, name, weight in held:  # funds list companies registered abroad without a CUSIP: match those by name
            symbol = known.get(cusip) or by_name.get(name_key(name))
            if symbol:
                rows[symbol] = (index, symbol, weight, fund, when)
        if len(rows) < MIN_MEMBERS[index]:
            raise ValueError(f"only {len(rows)} members matched for {index}")
        store.swap("DELETE FROM pub_members WHERE index_name = %s", (index,),
                   "INSERT INTO pub_members (index_name, symbol, weight, fund, as_of) VALUES (%s, %s, %s, %s, %s)",
                   list(rows.values()))  # fmt: skip
        notes.append(f"{index} {len(rows)} of {len(held)}")
    return ", ".join(notes)


# ---- companies: next report and next quarter's income ----------------------------------------------------


def report_times(filings: list[dict], ends: list[pd.Timestamp]) -> list[pd.Timestamp]:
    """Earnings releases only: the first one 10 to 110 days after each quarter end (as fundamentals.earnings does)."""
    out, seen = [], set()
    for ts in fundamentals.release_times(filings):
        q = max((e for e in ends if timedelta(0) < ts - e <= timedelta(days=110)), default=None)
        if q is not None and (ts - q < timedelta(days=10) or q in seen):
            continue
        seen.add(q)
        out.append(ts)
    return out


def companies(rebuild: bool = False) -> str:
    """Index companies with a new filing: when they report next, and what to expect from the quarter."""
    import joblib

    saved = joblib.load(income.MODEL)
    keys = listed_keys()
    symbols = [r["symbol"] for r in store.rows("SELECT DISTINCT symbol FROM pub_members ORDER BY symbol")]
    ciks = {keys[s][0]: s for s in reversed(symbols) if s in keys}
    have = {r["cik"]: r for r in store.rows("SELECT * FROM pub_companies")}
    today = pd.Timestamp.now(tz="America/New_York").tz_localize(None).normalize()
    quarters, changed, failed = {}, {}, 0

    def look(item):
        cik, symbol = item
        sub = sec.submissions(cik)
        seen = next((f["accessionNumber"] for f in sub.get("filings", []) if f["form"] in PERIODIC), None)
        old = have.get(cik)
        gone_by = old and old["next_report"] and old["next_report"] < today.date()
        if old and old["seen"] == seen and not gone_by and not rebuild:
            return None
        q = income.company_quarters(sec.company_facts(cik) or {})
        ends = [pd.Timestamp(e) for e in q[1]["end"]] if q else []
        due = fundamentals.next_report(report_times(sub.get("filings", []), ends), today.date())
        sic = str(sub.get("profile", {}).get("sic") or "")[:2]
        return cik, symbol, seen, due, sic, q

    def safe(item):
        try:
            return look(item)
        except (UpstreamError, KeyError, ValueError, IndexError) as e:
            log(f"  {item[1]}: {type(e).__name__} {e}")
            return "failed"

    with ThreadPoolExecutor(4) as pool:
        for got in pool.map(safe, ciks.items()):
            if got == "failed":
                failed += 1
            elif got:
                cik, symbol, seen, due, sic, q = got
                quarters[cik] = q
                changed[cik] = (symbol, sic, seen, due, income.recent_changes(*q) if q else [])
    peers: dict[str, dict[int, list]] = {}
    for cik, r in have.items():
        peers.setdefault(r["sic2"], {})[cik] = r["changes"] or []
    for cik, (_, sic, _, _, ch) in changed.items():
        peers.setdefault(sic, {})[cik] = ch
    rows, forecasts = [], 0
    for cik, (symbol, sic, seen, due, ch) in changed.items():
        old = (have.get(cik) or {}).get("outlook") or {}
        track = old.get("track") or saved["track"].get(cik, [])
        q, nxt = quarters[cik], None
        if q:
            track = settle(track, old.get("next"), q[1])
            others = [c for k, c in peers.get(sic, {}).items() if k != cik]
            nxt = income.outlook(*q, others, saved["model"], today)
            forecasts += nxt is not None
        rows.append((cik, symbol, sic, seen, due["date"] if due else None, due["timing"] if due else None,
                     store.Jsonb(ch), store.Jsonb({"next": nxt, "track": track})))  # fmt: skip
    store.many(
        "INSERT INTO pub_companies (cik, symbol, sic2, seen, next_report, next_timing, changes, outlook) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (cik) DO UPDATE SET symbol = EXCLUDED.symbol, "
        "sic2 = EXCLUDED.sic2, seen = EXCLUDED.seen, next_report = EXCLUDED.next_report, "
        "next_timing = EXCLUDED.next_timing, "
        "changes = EXCLUDED.changes, outlook = EXCLUDED.outlook, updated = now()",
        rows,
    )
    if failed > 0.1 * len(ciks):
        raise UpstreamError(f"{failed} of {len(ciks)} companies failed")
    return f"{len(rows)} of {len(ciks)} updated, {forecasts} income forecasts, {failed} failed"


def settle(track: list[dict], last: dict | None, ni: pd.DataFrame) -> list[dict]:
    """Once the quarter a stored forecast was for is reported, the forecast joins the record with its outcome."""
    if not last or any(t["end"] == last["end"] for t in track):
        return track
    gap = (ni["end"] - pd.Timestamp(last["end"])).abs()
    if gap.min() > pd.Timedelta(days=12):
        return track
    actual = float(ni.loc[gap.idxmin(), "val"])
    row = {"end": last["end"], "forecast": last["net_income"], "actual": actual, "year_ago": last["net_income_ago"]}
    return [*track, row][-12:]


# ---- insider buys ----------------------------------------------------------------------------------------


def form4_paths(index: str) -> list[str]:
    """Distinct Form 4 documents in a daily EDGAR index (each is listed once per filer)."""
    paths = {}
    for line in index.splitlines():
        if line.startswith("4  "):
            path = line.split()[-1]
            paths.setdefault(path.rsplit("/", 1)[-1], path)
    return list(paths.values())


def buys_in(text: str) -> list[dict]:
    """Open-market purchases in one Form 4 submission, with the issuer's symbol."""
    m = re.search(r"<XML>\s*(.*?)\s*</XML>", text, re.S)
    if not m or "<transactionCode>P</transactionCode>" not in m[1]:
        return []
    xml = m[1].encode()
    symbol = (ElementTree.fromstring(xml).findtext("issuer/issuerTradingSymbol") or "").strip()
    rows = [r for r in insiders.parse_form4(xml) if r["code"] == "P" and r["acquired"] and r["value"]]
    # some filers put a time zone after the date
    return [r | {"symbol": store.key(symbol), "date": str(r["date"])[:10]} for r in rows if r["value"] >= BUY_MIN]


def insider_buys() -> str:
    listed = set(listed_keys())
    done = {r["name"] for r in store.rows("SELECT name FROM pub_files WHERE name LIKE 'form4:%%'")}
    today, notes = date.today(), []
    pages = {(d.year, (d.month + 2) // 3) for d in (today, today - timedelta(days=10))}
    found = {}
    for y, q in pages:
        r = sec.fetch(f"https://www.sec.gov/Archives/edgar/daily-index/{y}/QTR{q}/")
        for d in re.findall(r'href="form\.(\d{8})\.idx"', r.text) if r else []:
            found[d] = f"https://www.sec.gov/Archives/edgar/daily-index/{y}/QTR{q}/form.{d}.idx"
    for d in sorted(found)[-BUY_DAYS:]:
        if f"form4:{d}" in done:
            continue
        filed = date(int(d[:4]), int(d[4:6]), int(d[6:]))
        rows = []

        def read(path, filed=filed):
            r = sec.fetch(f"https://www.sec.gov/Archives/{path}")
            accession = path.rsplit("/", 1)[-1].removesuffix(".txt")
            folder = path.rsplit("/", 1)[0] + "/" + accession.replace("-", "")
            url = f"https://www.sec.gov/Archives/{folder}/{accession}-index.htm"
            cols = ("symbol", "insider", "role", "date", "shares", "price", "value")
            return [
                (accession, i, filed, url, *(b[c] for c in cols)) for i, b in enumerate(buys_in(r.text) if r else [])
            ]

        paths = form4_paths(sec.fetch(found[d]).text)
        with ThreadPoolExecutor(6) as pool:  # sec.fetch keeps the total under the SEC's limit
            for part in pool.map(read, paths):
                rows += [r for r in part if r[4] in listed]
        store.many(
            "INSERT INTO pub_insider_buys "
            "(accession, line, filed, url, symbol, insider, role, traded, shares, price, value) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
            rows,
        )
        store.many("INSERT INTO pub_files (name) VALUES (%s) ON CONFLICT DO NOTHING", [(f"form4:{d}",)])
        notes.append(f"{d}: {len(rows)} buys in {len(paths)} forms")
    return "; ".join(notes) or "up to date"


# ---- news, Congress, holders, housekeeping ---------------------------------------------------------------


def headlines(hours: int | None = None) -> str:
    names = {tick: name for _, name, tick, _ in sec.company_list()}
    keys = listed_keys()
    terms = {
        r["symbol"]: regulatory.terms_for(keys[r["symbol"]][1], tidy(names[keys[r["symbol"]][1]]))
        for r in store.rows("SELECT DISTINCT symbol FROM pub_members ORDER BY symbol")
        if r["symbol"] in keys
    }
    pattern, owner = news.matcher(terms)
    last = store.one("SELECT max(seen) AS t FROM pub_news")["t"]
    now = pd.Timestamp(datetime.now(UTC))
    hours = hours or (
        24 if last is None else int(min(max((now - pd.Timestamp(last)).total_seconds() / 3600 + 1, 1), 48))
    )
    rows, missed = [], 0
    with (
        httpx.Client(timeout=60, headers={"User-Agent": "news-index/1.0"}) as client,
        ThreadPoolExecutor(6) as pool,
    ):

        def read(stamp):
            try:
                content = news.fetch(client, stamp)
                return news.stories(content, pattern, owner) if content else None
            except (httpx.HTTPError, zipfile.BadZipFile):
                return None

        for part in pool.map(read, news.stamps(now, hours)):
            missed += part is None
            rows += part or []
    if missed > hours * 2:
        raise UpstreamError(f"{missed} of {hours * 4} GDELT files missing")
    store.many(
        "INSERT INTO pub_news (url, symbol, title, outlet, seen) VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
        rows,
    )
    return f"{len(rows)} stories from {hours} hours, {missed} files missing"


def tidy(name: str) -> str:
    """'NVIDIA CORP' -> 'Nvidia Corp', the way headlines write it; short all-capital names (IBM, 3M) stay."""

    def word(w: str) -> str:
        short = len(w) <= 3 and w not in {"INC", "THE", "CO", "AND"}
        return w.capitalize() if w.isupper() and not short else w

    return " ".join(word(w) for w in name.split())


def congress_trades() -> str:
    counts = congress.refresh()
    db.cache_put(congress.REFRESH_KEY, True, 36 * 3600)  # the website itself then never starts this
    return ", ".join(f"{k} {v}" for k, v in counts.items())


def quarter_holdings(path: str, known: dict[str, str]) -> tuple[date, pd.DataFrame]:
    """One 13F data set as (report date, rows of cusip, cik, shares, value), implausible positions dropped."""
    with zipfile.ZipFile(path) as z:
        covers = {c["ACCESSION_NUMBER"]: c for c in holdings13f._tsv(z, "COVERPAGE.tsv")}
        period, filings = holdings13f.pick_filings(list(holdings13f._tsv(z, "SUBMISSION.tsv")), covers)
        ciks = {acc: cik for acc, (cik, _) in filings.items()}
        cols = ["ACCESSION_NUMBER", "CUSIP", "VALUE", "SSHPRNAMT", "SSHPRNAMTTYPE", "PUTCALL"]
        parts = []
        with z.open("INFOTABLE.tsv") as fh:
            for c in pd.read_csv(
                fh, sep="\t", usecols=cols, dtype=str, chunksize=300_000, encoding_errors="replace", quoting=3
            ):
                c["CUSIP"] = c["CUSIP"].str.strip().str.upper()
                c = c[
                    c["CUSIP"].isin(known)
                    & c["ACCESSION_NUMBER"].isin(ciks)
                    & (c["SSHPRNAMTTYPE"] == "SH")
                    & c["PUTCALL"].isna()
                ]
                g = pd.DataFrame({
                    "cusip": c["CUSIP"], "cik": c["ACCESSION_NUMBER"].map(ciks),
                    "shares": pd.to_numeric(c["SSHPRNAMT"], errors="coerce"),
                    "value": pd.to_numeric(c["VALUE"], errors="coerce"),
                })  # fmt: skip
                parts.append(g[(g["shares"] > 0) & (g["value"] > 0)].groupby(["cusip", "cik"], as_index=False).sum())
    df = pd.concat(parts).groupby(["cusip", "cik"], as_index=False).sum()
    px = df["value"] / df["shares"]
    mid = px.groupby(df["cusip"]).transform("median")
    thousands = (px * 1000).between(mid / 2, mid * 2)
    df.loc[thousands, "value"] *= 1000
    df = df[(df["value"] / df["shares"]).between(mid / 2, mid * 2)]
    df["filer"] = df["cik"].map({cik: name for cik, name in filings.values()})
    return period, df


def holders() -> str:
    """The 15 largest institutional holders of every stock, with the change since the quarter before."""
    known = {r["cusip"]: r["symbol"] for r in store.rows("SELECT cusip, symbol FROM pub_cusips")}
    quarters = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, url in enumerate(holdings13f.latest_windows(2)):
            path = str(Path(tmp) / f"{i}.zip")
            holdings13f.download(url, path)
            quarters.append(quarter_holdings(path, known))
    (now, a), (before, b) = quarters
    by = {}
    for name, df in (("now", a), ("before", b)):
        df["symbol"] = df["cusip"].map(known)
        by[name] = df.groupby(["symbol", "cik"], as_index=False).agg(
            shares=("shares", "sum"), value=("value", "sum"), filer=("filer", "first")
        )
    old = {s: g.set_index("cik")["shares"] for s, g in by["before"].groupby("symbol")}
    out = []
    for symbol, g in by["now"].groupby("symbol"):
        prev = old.get(symbol, pd.Series(dtype=float))
        top = g.nlargest(holdings13f.TOP, "shares")
        out.append((symbol, store.Jsonb({
            "period": now.isoformat(), "prev_period": before.isoformat(),
            "holders": len(g), "holders_prev": len(prev),
            "shares": int(g["shares"].sum()), "shares_prev": int(prev.sum()), "value": int(g["value"].sum()),
            "top": [{"filer": r.filer, "cik": int(r.cik), "shares": int(r.shares), "value": int(r.value),
                     "prev_shares": int(prev[r.cik]) if r.cik in prev.index else None} for r in top.itertuples()],
        })))  # fmt: skip
    store.swap("DELETE FROM pub_holders", (), "INSERT INTO pub_holders (symbol, payload) VALUES (%s, %s)", out)
    return f"{len(out):,} stocks, {now}"


def tidy_up() -> str:
    with db.connect() as conn:
        a = conn.execute("DELETE FROM kv_cache WHERE expires_at < now() - interval '1 day'").rowcount
        b = conn.execute("DELETE FROM pub_news WHERE seen < now() - %s * interval '1 day'", (news.KEEP_DAYS,)).rowcount
        c = conn.execute("DELETE FROM pub_insider_buys WHERE filed < current_date - %s", (KEEP_BUYS,)).rowcount
    return f"dropped {a} expired cache entries, {b} old stories, {c} old buys"


STEPS = {
    "closes": closes,
    "members": members,
    "companies": companies,
    "insiders": insider_buys,
    "congress": congress_trades,
    "news": headlines,
    "tidy": tidy_up,
    "holders": holders,
}
DAILY = [s for s in STEPS if s != "holders"]
REBUILDS = {"closes", "companies"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("steps", nargs="*", choices=[*STEPS, []], help="default: every daily step")
    ap.add_argument("--rebuild", action="store_true", help="redo closes and companies from the start")
    args = ap.parse_args()
    names = args.steps or DAILY
    db.init_schema()
    store.init_schema()
    bad = 0
    for name in names:
        start = time.monotonic()
        try:
            note, ok = STEPS[name](**({"rebuild": True} if args.rebuild and name in REBUILDS else {})), True
        except Exception as e:  # noqa: BLE001  (the other steps still have to run; the exit code reports this one)
            note, ok = f"{type(e).__name__}: {e}", False
            bad += 1
        store.record_step(name, ok, note)
        log(f"{name}: {'ok' if ok else 'FAILED'}, {note} ({time.monotonic() - start:.0f}s)")
    db.close_pool()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
