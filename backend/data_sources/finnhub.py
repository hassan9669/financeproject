"""Analyst data from Finnhub's free tier: earnings calendar, EPS surprises, recommendation trends, forward P/E.

Also company and market news. Estimates, revenue estimates and price targets are premium and are not used. Cached in
Postgres for 12 hours, since none of it changes more than once a day.
"""

import os
from datetime import UTC, date, datetime, timedelta

import requests

from backend import config  # noqa: F401  (config loads .env)
from backend.providers.alpaca import UpstreamError
from backend.sec import cached

BASE = "https://finnhub.io/api/v1"
TTL = 12 * 3600
CALENDAR_ROWS = 40  # the week's biggest reporters, ranked by expected revenue


def finnhub_symbol(ticker: str) -> str:
    return ticker.strip().upper().replace("-", ".")  # Finnhub writes share classes as BRK.B


def _get(path: str, **params):
    key = os.environ.get("FINNHUB_API_KEY")
    if not key:
        raise UpstreamError("FINNHUB_API_KEY is not set")
    try:
        r = requests.get(f"{BASE}{path}", params={**params, "token": key}, timeout=20)
    except requests.RequestException as e:
        raise UpstreamError(f"Finnhub unavailable: {e}") from e
    if r.status_code != 200:
        raise UpstreamError(f"Finnhub error {r.status_code} on {path}")
    return r.json()


def _calendar_row(r: dict) -> dict:
    return {
        "ticker": r["symbol"],
        "date": r["date"],
        "hour": {"bmo": "before open", "amc": "after close", "dmh": "during market hours"}.get(r.get("hour")),
        "eps_estimate": r.get("epsEstimate"),
        "revenue_estimate": r.get("revenueEstimate") or None,  # Finnhub sends 0 for "no estimate"
    }


def analyst(ticker: str) -> dict:
    """Next earnings with consensus EPS and revenue, beat rate, rating counts and forward P/E for one ticker."""
    sym = finnhub_symbol(ticker)

    def build():
        today = date.today()
        upcoming = (
            _get(
                "/calendar/earnings",
                symbol=sym,
                **{"from": today.isoformat()},
                to=(today + timedelta(days=200)).isoformat(),
            ).get("earningsCalendar")
            or []
        )
        # Finnhub can answer for a sibling share class (BRK.B returns BRK.A, with class A per-share EPS)
        upcoming = sorted(
            (r for r in upcoming if r["symbol"] == sym and r["date"] >= today.isoformat()), key=lambda r: r["date"]
        )
        surprises = _get("/stock/earnings", symbol=sym) or []
        quarters = [
            {
                "period": s["period"],
                "estimate": s["estimate"],
                "actual": s["actual"],
                "beat": s["actual"] > s["estimate"],
            }
            for s in surprises
            if s.get("actual") is not None and s.get("estimate") is not None
        ]
        recs = sorted(_get("/stock/recommendation", symbol=sym) or [], key=lambda r: r["period"], reverse=True)
        metric = (_get("/stock/metric", symbol=sym, metric="all") or {}).get("metric") or {}
        return {
            "ticker": ticker.upper(),
            "forward_pe": metric.get("forwardPE"),
            "next": _calendar_row(upcoming[0]) if upcoming else None,
            "beat": {"beats": sum(q["beat"] for q in quarters), "total": len(quarters), "quarters": quarters},
            "ratings": [
                {
                    "period": r["period"],
                    "strong_buy": r["strongBuy"],
                    "buy": r["buy"],
                    "hold": r["hold"],
                    "sell": r["sell"],
                    "strong_sell": r["strongSell"],
                }
                for r in recs
            ],
        }

    return cached(f"finnhub:analyst:{sym}", TTL, build)


def earnings_week() -> dict:
    """Earnings reports over the next 7 days, the biggest CALENDAR_ROWS by expected revenue, in date order."""
    start = date.today()
    end = start + timedelta(days=7)

    def build():
        rows = _get("/calendar/earnings", **{"from": start.isoformat()}, to=end.isoformat()).get("earningsCalendar")
        rows = [_calendar_row(r) for r in rows or []]
        # closed-end funds and shells with no estimates crowd out the companies people look for
        rows = [r for r in rows if r["eps_estimate"] is not None or r["revenue_estimate"]] or rows
        rows = sorted(rows, key=lambda r: r["revenue_estimate"] or 0, reverse=True)
        # Finnhub sometimes lists one report twice with different estimates: keep the one sorted first
        rows = list({(r["ticker"], r["date"]): r for r in reversed(rows)}.values())[::-1][:CALENDAR_ROWS]
        return {"from": start.isoformat(), "to": end.isoformat(), "rows": sorted(rows, key=lambda r: r["date"])}

    return cached(f"finnhub:calendar2:{start.isoformat()}", TTL, build)


NEWS_TTL = 10 * 60


def news_item(n: dict) -> dict:
    """Finnhub article in the same shape as the Alpaca (Benzinga) feed."""
    return {
        "id": f"fh-{n['id']}",
        "headline": n.get("headline") or "",
        "summary": n.get("summary") or None,
        "source": n.get("source") or None,
        "url": n.get("url"),
        "time": datetime.fromtimestamp(n["datetime"], UTC).isoformat().replace("+00:00", "Z"),
        "symbols": [s for s in (n.get("related") or "").split(",") if s],
    }


def news(ticker: str | None = None) -> list[dict]:
    """Company news over the last 7 days (Yahoo, Seeking Alpha, CNBC and others), or general market news
    (Reuters, CNBC) without a ticker. Free tier."""
    sym = finnhub_symbol(ticker) if ticker else None

    def build():
        if sym:
            today = date.today()
            rows = _get("/company-news", symbol=sym, to=today.isoformat(),
                        **{"from": (today - timedelta(days=7)).isoformat()})  # fmt: skip
        else:
            rows = _get("/news", category="general")
        return [news_item(n) for n in rows or [] if n.get("headline") and n.get("datetime")]

    return cached(f"finnhub:news:{sym or 'general'}", NEWS_TTL, build, mem_ttl=NEWS_TTL)
