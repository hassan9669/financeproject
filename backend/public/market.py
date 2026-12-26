"""Market-wide pages and lists of the public edition: the pub_ tables, the SEC's live feed and the Treasury."""

import csv
import io
import re
from datetime import date, timedelta

import httpx
import pandas as pd
from defusedxml import ElementTree

from backend import fundamentals, sec
from backend.data_sources.filing_tone import topic
from backend.providers.alpaca import UpstreamError
from backend.public import news, prices, store

FEED = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=8-K&owner=include&count=100&start={start}&output=atom"
ATOM = "{http://www.w3.org/2005/Atom}"
YIELDS = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all"
TERMS = [("3 Mo", "3-month"), ("2 Yr", "2-year"), ("10 Yr", "10-year"), ("30 Yr", "30-year")]
ROUTINE = {"9.01", "7.01", "8.01"}  # items that say little on their own
INDEXES = ("S&P 500", "Nasdaq-100", "Dow 30")


def _names() -> dict[str, tuple[str, str]]:
    """Lookup key -> (ticker, company name). An exact ticker beats a share class that only collapses to it."""
    out = {}
    for _, name, tick, _ in sec.company_list():
        k = store.key(tick)
        if k not in out or tick == k:
            out[k] = (tick, name)
    return out


def share_classes() -> tuple[dict[str, int], dict[int, list[str]]]:
    """(lookup key -> company, company -> lookup keys): GOOG and GOOGL share their reports, forecasts and news."""
    company, keys = {}, {}
    for cik, _, tick, _ in sec.company_list():
        k = store.key(tick)
        if k not in company:
            company[k] = cik
            keys.setdefault(cik, []).append(k)
    return company, keys


# ---- lists of stocks -------------------------------------------------------------------------------------


def stock_rows(tickers: list[str]) -> list[dict]:
    """Close, usual move and next report for each ticker, in the order asked."""
    keys = [store.key(t) for t in tickers]
    moves = {r["symbol"]: r for r in store.rows("SELECT * FROM pub_moves WHERE symbol = ANY(%s)", (keys,))}
    company, _ = share_classes()
    due = {
        r["cik"]: r["next_report"]
        for r in store.rows(
            "SELECT cik, next_report FROM pub_companies WHERE cik = ANY(%s) AND next_report >= current_date",
            ([company[k] for k in keys if k in company],),
        )
    }
    names = _names()
    out = []
    for t, k in zip(tickers, keys, strict=True):
        m = moves.get(k)
        out.append({
            "ticker": t,
            "name": names.get(k, (t, None))[1],
            "close": m["close"] if m else None,
            "as_of": m["as_of"].isoformat() if m else None,
            "move": m["move1"] if m else None,
            "move5": m["move5"] if m else None,
            "next_report": due[company[k]].isoformat() if company.get(k) in due else None,
        })  # fmt: skip
    return out


def members(index: str) -> dict:
    rows = store.rows(
        "SELECT symbol, weight, fund, as_of FROM pub_members WHERE index_name = %s ORDER BY weight DESC NULLS LAST",
        (index,),
    )
    names = _names()
    stocks = stock_rows([names.get(r["symbol"], (r["symbol"],))[0] for r in rows])
    return {
        "index": index,
        "fund": rows[0]["fund"] if rows else None,
        "as_of": rows[0]["as_of"].isoformat() if rows else None,
        "rows": [s | {"weight": r["weight"]} for s, r in zip(stocks, rows, strict=True)],
    }


def indices_for(ticker: str) -> list[str]:
    found = store.rows("SELECT index_name FROM pub_members WHERE symbol = %s", (store.key(ticker),))
    have = {r["index_name"] for r in found}
    return [i for i in INDEXES if i in have]


def reporting(days: int = 14) -> dict:
    """Index companies expected to report soon, dated from their own report a year ago."""
    rows = store.rows(
        "SELECT symbol, next_report, next_timing FROM pub_companies WHERE next_report BETWEEN current_date AND "
        "current_date + %s ORDER BY next_report, symbol",
        (days,),
    )
    names = _names()
    weight = {
        r["symbol"]: r["w"] for r in store.rows("SELECT symbol, max(weight) AS w FROM pub_members GROUP BY symbol")
    }
    stocks = stock_rows([names.get(r["symbol"], (r["symbol"],))[0] for r in rows])
    out = [
        s | {"date": r["next_report"].isoformat(), "timing": r["next_timing"], "weight": weight.get(r["symbol"])}
        for s, r in zip(stocks, rows, strict=True)
    ]
    return {"rows": out, "days": days}


# ---- filings, insider buys, Congress ---------------------------------------------------------------------


def parse_feed(content: bytes) -> list[dict]:
    """8-K entries of an EDGAR feed page."""
    out = []
    for e in ElementTree.fromstring(content).iter(f"{ATOM}entry"):
        m = re.match(r"8-K(?:/A)? - .*\((\d{10})\) \(Filer\)$", (e.findtext(f"{ATOM}title") or "").strip())
        link = e.find(f"{ATOM}link")
        if not m or link is None:
            continue
        codes = re.findall(r"Item (\d\.\d\d)", e.findtext(f"{ATOM}summary") or "")
        out.append({"cik": int(m[1]), "time": e.findtext(f"{ATOM}updated"), "items": codes, "url": link.get("href")})
    return out


def latest_filings(limit: int = 40) -> dict:
    """The newest 8-Ks from listed companies, index members first within the same page of the feed."""

    def build():
        entries = []
        for start in (0, 100, 200):
            r = sec.fetch(FEED.format(start=start))
            page = parse_feed(r.content) if r else []
            entries += page
            if not page:
                break
        listed = {}
        for cik, name, tick, exchange in sec.company_list():
            if exchange in ("NYSE", "Nasdaq"):
                listed.setdefault(cik, (tick, name))
        big = {r["symbol"] for r in store.rows("SELECT DISTINCT symbol FROM pub_members")}
        seen, out = set(), []
        for e in entries:
            if e["cik"] not in listed or e["url"] in seen:
                continue
            seen.add(e["url"])
            tick, name = listed[e["cik"]]
            telling = [c for c in e["items"] if c not in ROUTINE]
            out.append(
                {
                    "ticker": tick,
                    "name": name,
                    "time": e["time"],
                    "topic": topic(",".join(telling or e["items"])),
                    "url": e["url"],
                    "index": store.key(tick) in big,
                    "routine": not telling,
                }
            )
        return out

    rows = sec.cached("pub:8k-feed", 10 * 60, build, mem_ttl=120)
    rows = sorted(rows, key=lambda r: (not r["index"], r["routine"]))[:limit]
    return {"rows": sorted(rows, key=lambda r: r["time"], reverse=True)}


def insider_buys(days: int = 14, limit: int = 40) -> dict:
    """The largest open-market purchases reported lately, one row per insider and stock."""
    rows = store.rows(
        "SELECT symbol, insider, max(role) AS role, max(filed) AS filed, max(traded) AS traded, sum(shares) AS shares, "
        "sum(value) AS value, sum(value) / sum(shares) AS price, (array_agg(url ORDER BY value DESC))[1] AS url "
        "FROM pub_insider_buys b WHERE filed > current_date - %s "
        # a price far from the stock's own is another security of the same issuer, such as preferred shares
        "AND NOT EXISTS (SELECT 1 FROM pub_moves m WHERE m.symbol = b.symbol AND b.price NOT BETWEEN m.close / 3 AND "
        "m.close * 3) GROUP BY symbol, insider ORDER BY value DESC LIMIT %s",
        (days, limit),
    )
    names = _names()
    out = []
    for r in rows:
        tick, name = names.get(r["symbol"], (r["symbol"], None))
        out.append({**r, "ticker": tick, "name": name, "filed": r["filed"].isoformat(),
                    "traded": r["traded"].isoformat() if r["traded"] else None})  # fmt: skip
    return {"rows": out, "days": days}


def congress(limit: int = 40) -> dict:
    """The newest trades reported by House members."""
    rows = store.rows(
        "SELECT member, party, district, ticker, kind, tx_type, tx_date, filed, amount_low, amount_high "
        "FROM congress_trades WHERE filed IS NOT NULL ORDER BY filed DESC, amount_low DESC LIMIT %s",
        (limit,),
    )
    names = _names()
    return {"rows": [r | {"name": names.get(store.key(r["ticker"]), (None, None))[1]} for r in rows]}


def parse_yields(text: str) -> list[dict]:
    """Rows of the Treasury's CSV, oldest first: {"date", "3-month", ...} in percent."""
    out = []
    for r in csv.DictReader(io.StringIO(text)):
        m, d, y = r["Date"].split("/")
        out.append({"date": f"{y}-{m}-{d}", **{label: float(r[c]) if r.get(c) else None for c, label in TERMS}})
    return sorted(out, key=lambda r: r["date"])


def yields() -> dict:
    """US Treasury yields: the last year of daily closes."""

    def build():
        rows = []
        for y in (date.today().year - 1, date.today().year):
            query = {"type": "daily_treasury_yield_curve", "field_tdr_date_value": y, "_format": "csv"}
            try:
                r = httpx.get(YIELDS.format(y=y), params=query, timeout=30, follow_redirects=True,
                              headers={"User-Agent": "Mozilla/5.0"})  # fmt: skip
                r.raise_for_status()
                rows += parse_yields(r.text)
            except (httpx.HTTPError, ValueError, KeyError) as e:
                if not rows:
                    raise UpstreamError(f"Treasury yields unavailable: {type(e).__name__}") from e
        since = (date.today() - timedelta(days=370)).isoformat()
        return [r for r in rows if r["date"] >= since]

    rows = sec.cached("pub:yields", 6 * 3600, build, mem_ttl=1800)
    return {"terms": [label for _, label in TERMS], "rows": rows}


# ---- one stock -------------------------------------------------------------------------------------------


def stats(ticker: str) -> dict:
    """Key statistics, with everything priced on the last SEC close."""
    out = fundamentals.stats(ticker, prices.SecPrices())
    s = prices.load(ticker)
    if s.empty:
        return out | {"close": None, "as_of": None}
    year = s[s.index > s.index[-1] - pd.Timedelta(days=365)]
    return out | {
        "close": round(float(s.iloc[-1]), 4),
        "as_of": s.index[-1].date().isoformat(),
        "low_52w": round(float(year.min()), 4),
        "high_52w": round(float(year.max()), 4),
    }


def earnings(ticker: str) -> dict:
    """Past reports, with the next-session move where the SEC has the close on both sides of it.

    No earnings-day range: built on SEC closes it held 64% and 92% of the time instead of 68% and 95% (P5)."""
    out = fundamentals.earnings(ticker, prices.SecPrices(gaps=True))
    for r in out["reports"]:
        if r["reaction"] and not pd.notna(r["reaction"]["move"]):
            r["reaction"] = None
    moves = [abs(r["reaction"]["move"]) for r in out["reports"][-12:] if r["reaction"]]
    return out | {
        "earnings_band": None,
        "avg_abs_move_8": round(sum(moves) / len(moves), 6) if len(moves) >= 4 else None,
        "moves_known": len(moves),
    }


def outlook(ticker: str) -> dict:
    """The forecast for the next quarter and how the earlier ones turned out."""
    cik = share_classes()[0].get(store.key(ticker))
    row = store.one("SELECT outlook FROM pub_companies WHERE cik = %s", (cik,)) if cik else None
    data = (row or {}).get("outlook") or {}
    return {"ticker": ticker.upper(), "next": data.get("next"), "track": data.get("track", [])[-8:]}


def holders(ticker: str) -> dict:
    row = store.one("SELECT payload FROM pub_holders WHERE symbol = %s", (store.key(ticker),))
    base = {"ticker": ticker.upper(), "covered": False, "period": None, "prev_period": None, "top": []}
    return base | row["payload"] | {"covered": True} if row else base


def headlines(ticker: str | None = None, limit: int = 40) -> dict:
    """Stories collected from GDELT, newest first."""
    pick = "SELECT url, symbol, title, outlet, seen FROM pub_news "
    if ticker:
        company, keys = share_classes()
        k = store.key(ticker)
        same = keys.get(company.get(k), [k])
        rows = store.rows(pick + "WHERE symbol = ANY(%s) ORDER BY seen DESC LIMIT 400", (same,))
    else:
        rows = store.rows(pick + "ORDER BY seen DESC LIMIT 400")
    names = _names()
    items = [
        {
            "id": r["url"],
            "url": r["url"],
            "headline": r["title"],
            "source": r["outlet"],
            "time": r["seen"].isoformat(),
            "ticker": names.get(r["symbol"], (r["symbol"],))[0],
        }
        for r in news.distinct(rows)[:limit]
    ]
    return {"ticker": ticker.upper() if ticker else None, "items": items}
