"""Market-wide data from Alpaca: news, most-traded and movers lists, and the index ETFs for "markets today"."""

import re

import pandas as pd

from backend import db, market, sec
from backend.providers.alpaca import SIP_DELAY, alpaca_symbol
from backend.providers.cached import CachedProvider, TTLCache
from backend.providers.calendar import opened_sessions

V1 = "https://data.alpaca.markets/v1beta1"
V2 = "https://data.alpaca.markets/v2/stocks"
INDEX_ETFS = [("SPY", "S&P 500"), ("QQQ", "Nasdaq-100"), ("DIA", "Dow 30"), ("IWM", "Russell 2000")]
MIN_PRICE = 5.0  # leave out penny stocks and warrants

_cache = TTLCache(256)


def _get(md: CachedProvider, url: str, params: dict) -> dict:
    """Raw GET through the provider's authenticated client (these endpoints aren't part of the provider contract)."""
    return md.inner._get_url(url, params) or {}


FUND = re.compile(r"\b(ETF|ETN|FUND|SPDR|ISHARES|PROSHARES|DIREXION|INVESCO QQQ)\b|\bTRUST,? SERIES", re.I)


def _companies() -> dict[str, tuple[str, str]]:
    """ticker -> (name, exchange) for SEC-registered operating companies (funds and ETFs dropped by name)."""
    return {r[2]: (r[1], r[3]) for r in sec.company_list() if not FUND.search(r[1] or "")}


# ---- news ---------------------------------------------------------------------------------------------


def news(md: CachedProvider, ticker: str | None = None, limit: int = 50) -> dict:
    def build():
        params = {"limit": limit, "sort": "desc", "include_content": "false"}
        if ticker:
            params["symbols"] = alpaca_symbol(ticker)
        items = _get(md, f"{V1}/news", params).get("news", [])
        return [
            {
                "id": n["id"],
                "headline": n["headline"],
                "summary": n.get("summary") or None,
                "source": n.get("source") or n.get("author"),
                "url": n.get("url"),
                "time": n["created_at"],
                "symbols": n.get("symbols", []),
            }
            for n in items
        ]

    return {
        "ticker": ticker.upper() if ticker else None,
        "items": _cache.get(("news", ticker, limit), build, lambda _: 60),
    }


# ---- prices for many symbols at once ------------------------------------------------------------------


def _prices(md: CachedProvider, symbols: list[str]) -> dict[str, dict]:
    """Live price (IEX last trade while trading, official close otherwise) and previous official close."""
    if not symbols:
        return {}
    now = pd.Timestamp.now(tz="UTC")
    cur = opened_sessions(1, now).iloc[-1]
    day = cur.name.date()
    trading = now < cur["market_close"]
    alp = [alpaca_symbol(s) for s in symbols]
    bars = _get(md, f"{V2}/bars", {
        "symbols": ",".join(alp), "timeframe": "1Day", "adjustment": "all", "feed": "sip", "limit": 10000,
        "start": (now - pd.Timedelta(days=10)).strftime("%Y-%m-%d"),
        "end": (now - SIP_DELAY).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }).get("bars", {})  # fmt: skip
    snaps = _get(md, f"{V2}/snapshots", {"symbols": ",".join(alp), "feed": "iex"}) if trading else {}
    out = {}
    for s, a in zip(symbols, alp, strict=True):
        daily = [(pd.Timestamp(b["t"]).tz_convert("America/New_York").date(), b["c"]) for b in bars.get(a, [])]
        before = [c for d, c in daily if d < day]
        if not before:
            continue
        on_day = [c for d, c in daily if d == day]
        trade = (snaps.get(a) or {}).get("latestTrade") if trading else None
        price = trade["p"] if trade else (on_day[-1] if on_day else before[-1])
        out[s] = {"price": price, "prev_close": before[-1], "change_pct": (price / before[-1] - 1) * 100}
    return out


# ---- lists --------------------------------------------------------------------------------------------


def top(md: CachedProvider, n: int = 10) -> dict:
    """The most-traded companies today (by share volume), skipping ETFs, funds and sub-$5 stocks."""

    def build():
        actives = _get(md, f"{V1}/screener/stocks/most-actives", {"by": "volume", "top": 100}).get("most_actives", [])
        cos = _companies()
        picks = [a for a in actives if a["symbol"].replace(".", "-") in cos][: n * 3]
        prices = _prices(md, [a["symbol"] for a in picks])
        rows = []
        for a in picks:
            p = prices.get(a["symbol"])
            if not p or p["price"] < MIN_PRICE:
                continue
            name, exchange = cos[a["symbol"].replace(".", "-")]
            move = p["change_pct"]
            rows.append({
                "ticker": a["symbol"].replace(".", "-"),
                "name": name,
                "exchange": exchange,
                **p,
                "volume": a["volume"],
                "reason": f"{a['volume'] / 1e6:,.0f}M shares traded today, {'up' if move >= 0 else 'down'} "
                          f"{abs(move):.1f}%",
            })  # fmt: skip
            if len(rows) == n:
                break
        return rows

    return {
        "ranking": "Most traded companies today by share volume",
        "rows": _cache.get(("top", n), build, lambda _: 60),
    }


def movers(md: CachedProvider, exchange: str | None = None, n: int = 5) -> dict:
    """Biggest gainers and losers today, optionally on one exchange."""

    def build():
        raw = _get(md, f"{V1}/screener/stocks/movers", {"top": 50})
        cos = _companies()

        def pick(side):
            out = []
            for m in raw.get(side, []):
                sym = m["symbol"].replace(".", "-")
                co = cos.get(sym)
                if not co or m["price"] < MIN_PRICE or (exchange and (co[1] or "").upper() != exchange.upper()):
                    continue
                out.append({"ticker": sym, "name": co[0], "exchange": co[1], "price": m["price"],
                            "change_pct": m["percent_change"]})  # fmt: skip
            return out[:n]

        return {"gainers": pick("gainers"), "losers": pick("losers")}

    return {"exchange": exchange, **_cache.get(("movers", exchange, n), build, lambda _: 60)}


def index_members(md: CachedProvider, index_name: str) -> list[dict]:
    """Every member of an index with its live price and today's change, biggest gain first."""

    def build():
        members = db.index_members(index_name)
        cos = _companies()
        snaps: dict = {}
        for i in range(0, len(members), 200):
            chunk = ",".join(alpaca_symbol(t) for t in members[i : i + 200])
            snaps |= _get(md, f"{V2}/snapshots", {"symbols": chunk, "feed": "iex"})
        rows = []
        for sym, s in snaps.items():
            prev = (s.get("prevDailyBar") or {}).get("c")
            price = (s.get("latestTrade") or {}).get("p") or (s.get("dailyBar") or {}).get("c")
            if not prev or not price:
                continue
            t = sym.replace(".", "-")
            co = cos.get(t) or (t, None)
            rows.append({"ticker": t, "name": co[0], "exchange": co[1], "price": price,
                         "change_pct": (price / prev - 1) * 100})  # fmt: skip
        rows.sort(key=lambda r: r["change_pct"], reverse=True)
        return rows

    return _cache.get(("index_members", index_name), build, lambda _: 60)


def index_movers(md: CachedProvider, index_name: str, n: int = 5) -> dict:
    """Biggest gainers and losers among an index's members."""
    rows = index_members(md, index_name)
    return {"index": index_name,
            "gainers": [r for r in rows if r["change_pct"] > 0][:n],
            "losers": [r for r in reversed(rows) if r["change_pct"] < 0][:n]}  # fmt: skip


def summary(md: CachedProvider) -> dict:
    """Index ETFs with today's change and an intraday sparkline."""
    rows = []
    for sym, label in INDEX_ETFS:
        q = market.quote(md, sym)
        h = market.history(md, sym, "1D")
        pts = h["points"][:: max(1, len(h["points"]) // 78)]  # about one point every 5 minutes
        rows.append({
            "ticker": sym, "label": label, "price": q["price"], "change": q["change"],
            "change_pct": q["change_pct"], "status": q["status"], "spark": [p["close"] for p in pts],
        })  # fmt: skip
    return {"rows": rows}
