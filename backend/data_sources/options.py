"""Options-implied earnings move from Alpaca's option chain (indicative feed, the one the free plan includes).

Two numbers:
- raw move: at-the-money straddle / spot for the first expiry after the earnings reaction. A straddle prices the
  expected absolute move to expiry, so this includes ordinary days as well as the earnings day.
- event move: the earnings day alone. With a flat base volatility s1 (read from the last expiry before earnings)
  the post-earnings expiry's total variance is s2^2*T2 = s1^2*T2 + E, so E = (s2^2 - s1^2) * T2, and the expected
  absolute move of a normal with variance E is sqrt(2/pi) * sqrt(E).
"""

import math
import re
from collections import Counter
from datetime import date, timedelta

import httpx

from backend.config import alpaca_keys
from backend.providers.alpaca import UpstreamError, alpaca_symbol
from backend.providers.calendar import next_sessions
from backend.sec import cached

URL = "https://data.alpaca.markets/v1beta1/options/snapshots/{}"
TTL = 30 * 60  # indicative quotes are delayed anyway
MAX_SPREAD = 0.25  # skip quotes whose bid-ask spread is over 25% of the mid
OCC = re.compile(r"^(?P<root>[A-Z.]+?\d?)(?P<d>\d{6})(?P<t>[CP])(?P<k>\d{8})$")


def parse_occ(symbol: str) -> tuple[str, date, str, float] | None:
    """AAPL261111C00352500 -> ("AAPL", 2026-11-11, "C", 352.5)."""
    m = OCC.match(symbol)
    if not m:
        return None
    d = m["d"]
    return m["root"], date(2000 + int(d[:2]), int(d[2:4]), int(d[4:])), m["t"], int(m["k"]) / 1000


def chain_rows(snapshots: dict) -> list[dict]:
    """Usable contracts only: a two-sided quote with a sane spread and an implied volatility."""
    parsed = [(parse_occ(s), v) for s, v in snapshots.items()]
    parsed = [(p, v) for p, v in parsed if p]
    if not parsed:
        return []
    # adjusted contracts after splits or mergers trade under a variant root (AAPL1); keep the standard one
    root = Counter(p[0] for p, _ in parsed).most_common(1)[0][0]
    rows = []
    for (r, expiry, kind, strike), v in parsed:
        q, iv = v.get("latestQuote") or {}, v.get("impliedVolatility")
        bid, ask = q.get("bp") or 0, q.get("ap") or 0
        if r != root or bid <= 0 or ask < bid or not iv:
            continue
        mid = (bid + ask) / 2
        if (ask - bid) / mid > MAX_SPREAD:
            continue
        rows.append({"expiry": expiry, "type": kind, "strike": strike, "mid": mid, "iv": iv})
    return rows


def atm(rows: list[dict], expiry: date, spot: float) -> dict | None:
    """Straddle price and IV at the money, interpolated between the strikes either side of spot."""
    calls = {r["strike"]: r for r in rows if r["expiry"] == expiry and r["type"] == "C"}
    puts = {r["strike"]: r for r in rows if r["expiry"] == expiry and r["type"] == "P"}
    strikes = sorted(set(calls) & set(puts))
    if not strikes:
        return None

    def at(k):
        return calls[k]["mid"] + puts[k]["mid"], (calls[k]["iv"] + puts[k]["iv"]) / 2

    below = [k for k in strikes if k <= spot]
    above = [k for k in strikes if k >= spot]
    if below and above and below[-1] != above[0]:
        lo, hi = below[-1], above[0]
        w = (spot - lo) / (hi - lo)
        (s_lo, v_lo), (s_hi, v_hi) = at(lo), at(hi)
        return {"straddle": s_lo + w * (s_hi - s_lo), "iv": v_lo + w * (v_hi - v_lo)}
    k = min(strikes, key=lambda k: abs(k - spot))
    if abs(k - spot) / spot > 0.05:  # nearest usable strike too far from spot to call it at the money
        return None
    s, v = at(k)
    return {"straddle": s, "iv": v}


def reaction_window(earnings: date, hour: str | None) -> tuple[date, date]:
    """(last day a pre-earnings expiry may fall on, first day a post-earnings expiry may fall on).

    Before open: the move happens on the report day. After close: on the next session. Unknown or during market
    hours: assume the move can land on either day, so the pre expiry must end before the report day and the post
    expiry must cover the next session.
    """
    nxt = next_sessions(earnings, 1)[0]
    before = earnings - timedelta(days=1)
    if hour == "before open":
        return before, earnings
    if hour == "after close":
        return earnings, nxt
    return before, nxt


def years(today: date, expiry: date) -> float:
    return ((expiry - today).days + 0.5) / 365  # options stop trading at the close of expiry day


def implied_move(rows: list[dict], spot: float, earnings: date, hour: str | None, today: date) -> dict:
    last_pre, first_post = reaction_window(earnings, hour)
    expiries = sorted({r["expiry"] for r in rows})
    post = next((e for e in expiries if e >= first_post and atm(rows, e, spot)), None)
    pre = next((e for e in reversed(expiries) if today <= e <= last_pre and atm(rows, e, spot)), None)
    out = {
        "expiry": None,
        "straddle": None,
        "raw_move": None,
        "pre_expiry": None,
        "iv_pre": None,
        "iv_post": None,
        "event_move": None,
    }
    if not post:
        return out
    p = atm(rows, post, spot)
    out |= {
        "expiry": post.isoformat(),
        "straddle": round(p["straddle"], 4),
        "raw_move": p["straddle"] / spot,
        "iv_post": p["iv"],
    }
    if pre:
        q = atm(rows, pre, spot)
        event_var = (p["iv"] ** 2 - q["iv"] ** 2) * years(today, post)
        out |= {"pre_expiry": pre.isoformat(), "iv_pre": q["iv"]}
        if event_var > 0:
            out["event_move"] = math.sqrt(2 / math.pi) * math.sqrt(event_var)
    return out


def fetch_chain(ticker: str, spot: float, first: date, last: date) -> dict:
    key, secret = alpaca_keys()
    params = {
        "feed": "indicative",
        "limit": 1000,
        "expiration_date_gte": first.isoformat(),
        "expiration_date_lte": last.isoformat(),
        "strike_price_gte": round(spot * 0.85, 2),
        "strike_price_lte": round(spot * 1.15, 2),
    }
    snapshots: dict = {}
    with httpx.Client(headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}, timeout=20) as c:
        for _ in range(20):  # page cap
            try:
                r = c.get(URL.format(alpaca_symbol(ticker)), params=params)
            except httpx.HTTPError as e:
                raise UpstreamError(f"options data unavailable: {e}") from e
            if r.status_code in (400, 404, 422):
                return snapshots
            if r.status_code != 200:
                raise UpstreamError(f"options data error {r.status_code}")
            body = r.json()
            snapshots |= body.get("snapshots") or {}
            if not body.get("next_page_token"):
                break
            params["page_token"] = body["next_page_token"]
    return snapshots


def earnings_move(ticker: str, spot: float, earnings: dict | None) -> dict:
    """Implied move for the next earnings report. `earnings` is the Finnhub "next" row (date, hour) or None."""
    base = {"ticker": ticker.upper(), "earnings_date": None, "spot": spot, "feed": "indicative"}
    if not earnings:
        return base | implied_move([], spot, date.today(), None, date.today())
    e_date, hour = date.fromisoformat(earnings["date"]), earnings.get("hour")

    def build():
        today = date.today()
        _, first_post = reaction_window(e_date, hour)
        rows = chain_rows(fetch_chain(ticker, spot, today, first_post + timedelta(days=45)))
        return (
            base | {"earnings_date": e_date.isoformat(), "hour": hour} | implied_move(rows, spot, e_date, hour, today)
        )

    return cached(f"options:move:{alpaca_symbol(ticker)}:{e_date.isoformat()}", TTL, build)
