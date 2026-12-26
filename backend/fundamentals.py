"""Company data derived from SEC EDGAR: profile, filings, financial statements, earnings dates and key stats."""

import re
from datetime import date, timedelta

import numpy as np
import pandas as pd

from backend import sec
from backend.market import UnknownTicker
from backend.providers.cached import CachedProvider

# ---- ticker lookup ------------------------------------------------------------------------------------


def _sec_symbol(ticker: str) -> str:
    return ticker.upper().replace(".", "-")  # the SEC writes share classes as BRK-B


def lookup(ticker: str) -> dict:
    sym = _sec_symbol(ticker)
    for cik, name, tick, exchange in sec.company_list():
        if tick == sym:
            return {"cik": cik, "name": name, "ticker": tick, "exchange": exchange}
    raise UnknownTicker(f"{ticker.upper()} is not in the SEC company list")


def names() -> dict[str, str]:
    """Ticker -> company name from the SEC list (SEC writes share classes with a dash, e.g. BRK-B)."""
    return {tick: name for _, name, tick, _ in sec.company_list()}


_SUFFIX = {"CORPORATION": "CORP", "INCORPORATED": "INC", "COMPANY": "CO", "LIMITED": "LTD", "HOLDINGS": "HOLDING"}


def _words(text: str) -> list[str]:
    """Upper-case words with punctuation dropped and company suffixes in one spelling ("Corporation" -> "CORP")."""
    words = re.sub(r"[^A-Z0-9 ]", " ", text.upper().replace("&", " AND ")).split()
    return [_SUFFIX.get(w, w) for w in words]


def search(q: str, limit: int = 6) -> list[dict]:
    """Ticker matches first, then names that start with the query, then names containing every query word.
    "SanDisk Corporation", "sandisk corp" and "Sandisk" all find Sandisk Corp; suffixes like Inc or Corp are
    optional, since the SEC's spelling ("Sandisk Corp", "Apple Inc.") rarely matches what people type."""
    q = q.strip().upper()
    if not q:
        return []
    rows = sec.company_list()
    qw = [w for w in _words(q) if w not in {"INC", "CORP", "CO", "LTD", "PLC", "THE", "AND"}] or _words(q)
    exact = [r for r in rows if r[2] == q]
    prefix = sorted((r for r in rows if r[2].startswith(q) and r[2] != q), key=lambda r: len(r[2]))
    seen = {r[2] for r in exact + prefix}
    starts, contains = [], []
    for r in rows:
        if r[2] in seen:
            continue
        nw = _words(r[1] or "")
        if not all(any(w.startswith(x) for w in nw) for x in qw):
            continue
        (starts if nw and nw[0].startswith(qw[0]) else contains).append(r)
    if not (exact or prefix or starts or contains):
        # "J.P. Morgan" -> "JPMORGAN": compare with spaces and punctuation gone
        squashed = re.sub(r"[^A-Z0-9]", "", q)
        if len(squashed) >= 3:
            contains = [r for r in rows if squashed in re.sub(r"[^A-Z0-9]", "", (r[1] or "").upper())]
    return [{"ticker": r[2], "name": r[1], "exchange": r[3]} for r in (exact + prefix + starts + contains)[:limit]]


def family(exchange: str, q: str = "", page: int = 1, size: int = 50) -> dict:
    rows = [r for r in sec.company_list() if (r[3] or "").upper() == exchange.upper()]
    if q:
        Q = q.upper()
        rows = [r for r in rows if r[2].startswith(Q) or Q in r[1].upper()]
    start = (page - 1) * size
    return {
        "exchange": exchange,
        "count": len(rows),
        "page": page,
        "companies": [{"ticker": r[2], "name": r[1]} for r in rows[start : start + size]],
    }


# ---- profile and filings ------------------------------------------------------------------------------


# An exchange-traded fund files with the SEC as a trust or investment company: no industry code, and a name that says
# what it is. It has no earnings, insiders or Congress trades of its own, so the website gives it a fund page instead.
FUND_NAME = re.compile(r"\b(ETF|ETFS|TRUST|FUNDS?|ISHARES|SPDR|PORTFOLIOS?|INDEX)\b", re.I)


def profile(ticker: str) -> dict:
    co = lookup(ticker)
    p = sec.submissions(co["cik"]).get("profile", {})
    name = p.get("name") or co["name"]
    fund = not str(p.get("sic") or "").isdigit() and bool(FUND_NAME.search(name or ""))
    return {
        "kind": "fund" if fund else "company",
        "ticker": ticker.upper(),
        "cik": co["cik"],
        "name": name,
        "exchange": co["exchange"],
        "industry": (p.get("sicDescription") or "").title() or None,
        "sic": int(p["sic"]) if str(p.get("sic") or "").isdigit() else None,
        "fiscal_year_end": _fye_label(p.get("fiscalYearEnd")),
        "state": p.get("stateOfIncorporation"),
        "category": p.get("category"),
        "website": p.get("website") or None,
    }


def _fye_label(mmdd: str | None) -> str | None:
    if not mmdd or len(mmdd) != 4:
        return None
    return f"{pd.Timestamp(2001, int(mmdd[:2]), 1).strftime('%B')} {int(mmdd[2:])}"


EIGHT_K_ITEMS = {
    "1.01": "Entered a material agreement",
    "1.02": "Ended a material agreement",
    "1.03": "Bankruptcy or receivership",
    "1.05": "Cybersecurity incident",
    "2.01": "Completed an acquisition or sale of assets",
    "2.02": "Earnings release",
    "2.03": "Took on new debt or obligations",
    "2.05": "Restructuring or exit costs",
    "2.06": "Material impairment",
    "3.01": "Listing or delisting notice",
    "3.02": "Unregistered share sale",
    "3.03": "Change to shareholder rights",
    "4.01": "Changed auditor",
    "4.02": "Past financials can't be relied on (restatement)",
    "5.01": "Change in control",
    "5.02": "Executive or director change",
    "5.03": "Bylaw or fiscal year change",
    "5.07": "Shareholder vote results",
    "7.01": "Regulation FD disclosure",
    "8.01": "Other event",
    "9.01": "Financial statements and exhibits",
}

FORMS = {
    "10-K": "Annual report",
    "10-K/A": "Annual report (amended)",
    "10-Q": "Quarterly report",
    "10-Q/A": "Quarterly report (amended)",
    "3": "Insider's initial ownership",
    "4": "Insider trade",
    "5": "Insider annual ownership report",
    "144": "Planned sale of restricted shares",
    "SC 13G": "Passive stake of 5% or more",
    "SC 13G/A": "Change to a passive 5%+ stake",
    "SC 13D": "Active stake of 5% or more",
    "SC 13D/A": "Change to an active 5%+ stake",
    "SCHEDULE 13G": "Passive stake of 5% or more",
    "SCHEDULE 13G/A": "Change to a passive 5%+ stake",
    "SCHEDULE 13D": "Active stake of 5% or more",
    "SCHEDULE 13D/A": "Change to an active 5%+ stake",
    "DEF 14A": "Proxy statement for the shareholder meeting",
    "DEFA14A": "Extra proxy material",
    "S-8": "Registered shares for employee plans",
    "S-3": "Registered securities for future sale",
    "S-3ASR": "Registered securities for future sale",
    "424B2": "Prospectus for a securities offering",
    "424B5": "Prospectus for a securities offering",
    "FWP": "Offering term sheet",
    "SD": "Conflict minerals report",
    "11-K": "Employee stock plan annual report",
    "ARS": "Annual report to shareholders",
}


def _category(form: str) -> str:
    if form.startswith(("10-K", "10-Q")):
        return "periodic"
    if form.startswith("8-K"):
        return "8-K"
    if form in ("3", "4", "5", "144", "3/A", "4/A", "5/A") or "13D" in form or "13G" in form or form.startswith("13F"):
        return "ownership"
    return "other"


def _summary(f: dict) -> str:
    form = f["form"]
    if form.startswith("8-K"):
        items = [i.strip() for i in (f.get("items") or "").split(",") if i.strip() and i.strip() != "9.01"]
        text = "; ".join(EIGHT_K_ITEMS.get(i, f"Item {i}") for i in items)
        return text or "Current report"
    if form in FORMS:
        out = FORMS[form]
        if form.startswith(("10-K", "10-Q")) and f.get("reportDate"):
            out += f" for the period ending {f['reportDate']}"
        return out
    return f.get("primaryDocDescription") or form


def filings(ticker: str, limit: int = 200) -> dict:
    co = lookup(ticker)
    rows = sec.submissions(co["cik"]).get("filings", [])[:limit]
    return {
        "ticker": ticker.upper(),
        "filings": [
            {
                "filed": f["filingDate"],
                "form": f["form"],
                "category": _category(f["form"]),
                "summary": _summary(f),
                "url": sec.archive_url(sec.filing_cik(f, co["cik"]), f["accessionNumber"], f["primaryDocument"]),
            }
            for f in rows
        ],
    }


# ---- XBRL financials ----------------------------------------------------------------------------------

REVENUE = [
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "SalesRevenueGoodsNet",
    "RevenuesNetOfInterestExpense",  # banks
]
NET_INCOME = ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"]
EPS = ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted", "EarningsPerShareBasic"]
GROSS = ["GrossProfit"]
OPERATING = ["OperatingIncomeLoss"]
DPS = ["CommonStockDividendsPerShareDeclared", "CommonStockDividendsPerShareCashPaid"]
EQUITY = ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"]

QUARTER_DAYS = (80, 100)
YEAR_DAYS = (350, 380)


SPLITS = (1.5, 2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 25, 30, 40, 50)


def share_splits(gaap: dict) -> list[tuple[str, float]]:
    """(day of the first filing in new shares, old per-share figure / new one) for each split, oldest first.

    After a split, last year's EPS is reported again divided by the ratio. Two or more figures restated by the same
    clean ratio between the same two filing days mark one; a lone match is an accounting change."""
    found = []
    for tag in EPS:
        periods: dict[tuple[str, str], list[tuple[str, float]]] = {}
        for f in gaap.get(tag, {}).get("units", {}).get("USD/shares", []):
            if "start" in f:
                periods.setdefault((f["start"], f["end"]), []).append((f["filed"], float(f["val"])))
        for reported in periods.values():
            reported.sort()
            for (d0, a), (d1, b) in zip(reported[:-1], reported[1:], strict=True):
                if a * b <= 0 or d0 == d1:
                    continue
                x = a / b
                ratio = min(SPLITS, key=lambda s: abs(np.log(max(x, 1 / x) / s)))
                # the smaller figure is rounded to a cent, so a tiny one says little about the ratio
                slack = 0.02 + 0.006 / min(abs(a), abs(b))
                if x < 1 and ratio == 1.5:
                    continue  # 2-for-3 reverse splits hardly exist; restated accounts do
                if slack < 0.2 and abs(max(x, 1 / x) / ratio - 1) <= slack:
                    found.append((d0, d1, ratio if x > 1 else 1 / ratio))
    out: list[list] = []
    for d0, d1, s in sorted(found, key=lambda f: f[1]):
        for o in out:
            if o[2] == s and d0 < o[1] and o[0] < d1:  # the same split seen in another period: narrow the window
                o[0], o[1], o[3] = max(o[0], d0), min(o[1], d1), o[3] + 1
                break
        else:
            out.append([d0, d1, s, 1])
    return sorted((o[1], o[2]) for o in out if o[3] >= 2)


def durations(gaap: dict, tags: list[str], unit: str) -> pd.DataFrame:
    """Every reported (start, end) value across the tags; an earlier tag wins for the same period, and the latest
    filing wins within a tag (restatements). Per-share values are all in today's shares."""
    splits = share_splits(gaap) if unit == "USD/shares" else []
    seen: dict[tuple[str, str], tuple[str, float]] = {}
    for tag in tags:
        mine: dict[tuple[str, str], tuple[str, float]] = {}
        for f in gaap.get(tag, {}).get("units", {}).get(unit, []):
            if "start" not in f:
                continue
            key = (f["start"], f["end"])
            if key not in mine or f["filed"] > mine[key][0]:
                since = [s for day, s in splits if f["filed"] < day]
                mine[key] = (f["filed"], float(f["val"]) / float(np.prod(since)))
        for key, v in mine.items():
            seen.setdefault(key, v)
    if not seen:
        return pd.DataFrame(columns=["start", "end", "val", "days"])
    df = pd.DataFrame([(pd.Timestamp(s), pd.Timestamp(e), v) for (s, e), (_, v) in seen.items()],
                      columns=["start", "end", "val"])  # fmt: skip
    df["days"] = (df["end"] - df["start"]).dt.days
    return df.sort_values("end").reset_index(drop=True)


def quarters(df: pd.DataFrame, additive: bool = True) -> pd.Series:
    """Discrete quarterly values by period end. Q4 is usually only reported inside the annual figure, so it is
    derived as the year minus its three quarters (for EPS this is the standard approximation)."""
    q = df[df["days"].between(*QUARTER_DAYS)]
    out = dict(zip(q["end"], q["val"], strict=True))
    if additive:
        tol = pd.Timedelta(days=7)
        for _, a in df[df["days"].between(*YEAR_DAYS)].iterrows():
            if any(abs(e - a["end"]) <= tol for e in out):
                continue
            inside = q[(q["start"] >= a["start"] - tol) & (q["end"] <= a["end"] - pd.Timedelta(days=60))]
            inside = inside.drop_duplicates("end")
            if len(inside) == 3:
                out[a["end"]] = a["val"] - inside["val"].sum()
    return pd.Series(out, dtype=float).sort_index()


def annuals(df: pd.DataFrame) -> pd.Series:
    a = df[df["days"].between(*YEAR_DAYS)]
    return pd.Series(dict(zip(a["end"], a["val"], strict=True)), dtype=float).sort_index()


def latest_instant(facts: dict, ns: str, tags: list[str], unit: str, sum_classes: bool = False) -> float | None:
    """The newest point-in-time value from the newest filing. With sum_classes, entries for the same date are added
    (shares outstanding is reported once per share class, e.g. GOOGL's A, B and C)."""
    for tag in tags:
        items = [f for f in facts.get(ns, {}).get(tag, {}).get("units", {}).get(unit, []) if "start" not in f]
        if not items:
            continue
        end = max(f["end"] for f in items)
        at_end = [f for f in items if f["end"] == end]
        filed = max(f["filed"] for f in at_end)
        same = [float(f["val"]) for f in at_end if f["filed"] == filed]
        return sum(same) if sum_classes else same[-1]
    return None


def shares_outstanding(facts: dict) -> float | None:
    """Cover-page count (all classes) if filed; otherwise the balance-sheet count; otherwise weighted diluted."""
    for ns, tag, summed in (("dei", "EntityCommonStockSharesOutstanding", True),
                            ("us-gaap", "CommonStockSharesOutstanding", False)):  # fmt: skip
        v = latest_instant(facts, ns, [tag], "shares", sum_classes=summed)
        if v:
            return v
    w = durations(facts.get("us-gaap", {}), ["WeightedAverageNumberOfDilutedSharesOutstanding"], "shares")
    w = w[w["days"].between(*QUARTER_DAYS)]
    return float(w["val"].iloc[-1]) if not w.empty else None


def fiscal_label(end: pd.Timestamp, fye_mmdd: str | None) -> tuple[int, int]:
    """(fiscal year, quarter 1-4) for a quarter ending on `end`, given the fiscal year end like "0926"."""
    m, d = (int(fye_mmdd[:2]), int(fye_mmdd[2:])) if fye_mmdd and len(fye_mmdd) == 4 else (12, 31)
    mv = end.year * 12 + end.month - 1 + end.day / 31
    for y in (end.year, end.year + 1):
        fye = y * 12 + m - 1 + d / 31
        if fye >= mv - 0.5:
            q = 4 - round((fye - mv) / 3)
            return y, min(max(q, 1), 4)
    return end.year + 1, 1


def _clean(v):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return None
    return round(float(v), 6)


def financials(ticker: str) -> dict:
    co = lookup(ticker)
    fye = sec.submissions(co["cik"]).get("profile", {}).get("fiscalYearEnd")

    def build():
        facts = sec.company_facts(co["cik"])
        if not facts:
            return {"quarterly": [], "annual": [], "shares": None, "equity": None, "debt": None, "currency": "USD"}
        g = facts.get("facts", {}).get("us-gaap", {})
        series = {
            "revenue": durations(g, REVENUE, "USD"),
            "net_income": durations(g, NET_INCOME, "USD"),
            "eps": durations(g, EPS, "USD/shares"),
            "gross_profit": durations(g, GROSS, "USD"),
            "operating_income": durations(g, OPERATING, "USD"),
            "dps": durations(g, DPS, "USD/shares"),
        }
        q = pd.DataFrame({k: quarters(v) for k, v in series.items()})
        a = pd.DataFrame({k: annuals(v) for k, v in series.items()})

        def rows(df, quarterly):
            out = []
            for end, r in df.iterrows():
                if pd.isna(r.get("revenue")) and pd.isna(r.get("net_income")) and pd.isna(r.get("eps")):
                    continue
                fy, fq = fiscal_label(end, fye)
                rev = r.get("revenue")
                out.append({
                    "end": end.date().isoformat(),
                    "label": f"Q{fq} FY{str(fy)[2:]}" if quarterly else f"FY{fy}",
                    **{k: _clean(r.get(k)) for k in series},
                    "gross_margin": _clean(r.get("gross_profit") / rev) if rev else None,
                    "operating_margin": _clean(r.get("operating_income") / rev) if rev else None,
                    "net_margin": _clean(r.get("net_income") / rev) if rev else None,
                })  # fmt: skip
            return out

        debt_total = latest_instant(facts["facts"], "us-gaap", ["LongTermDebt"], "USD")
        if debt_total is None:
            parts = [latest_instant(facts["facts"], "us-gaap", [t], "USD")
                     for t in ("LongTermDebtNoncurrent", "LongTermDebtCurrent")]  # fmt: skip
            debt_total = sum(p for p in parts if p) or None
        short = [
            latest_instant(facts["facts"], "us-gaap", [t], "USD") for t in ("CommercialPaper", "ShortTermBorrowings")
        ]
        if debt_total is not None:
            debt_total += sum(s for s in short if s)
        return {
            "quarterly": rows(q, True),
            "annual": rows(a, False),
            "shares": shares_outstanding(facts["facts"]),
            "equity": latest_instant(facts["facts"], "us-gaap", EQUITY, "USD"),
            "debt": debt_total,
            "currency": "USD",
        }

    data = sec.cached(f"fin:v2:{co['cik']}", 12 * 3600, build)
    return {"ticker": ticker.upper(), **data}


def ttm(quarterly: list[dict], key: str) -> float | None:
    """Sum of the last four quarters, only if they are four consecutive quarters."""
    last4 = quarterly[-4:]
    if len(last4) < 4 or any(r.get(key) is None for r in last4):
        return None  # never fall back to older quarters: a stale TTM is worse than none
    span = (pd.Timestamp(last4[-1]["end"]) - pd.Timestamp(last4[0]["end"])).days
    return sum(r[key] for r in last4) if 250 <= span <= 300 else None


# ---- earnings dates and reactions ---------------------------------------------------------------------


def release_times(filings_list: list[dict]) -> list[pd.Timestamp]:
    """US/Eastern acceptance times of earnings releases (8-K item 2.02), oldest first."""
    ts = [pd.Timestamp(f["acceptanceDateTime"][:19]) for f in filings_list
          if f["form"] == "8-K" and "2.02" in (f.get("items") or "")]  # fmt: skip
    if not ts:
        return []
    # acceptanceDateTime is always UTC (JPM's 6:30am ET releases read 10:30Z). The old rule converted only when the
    # median hour was after 18:00, which left every pre-market reporter labelled "during market hours".
    s = pd.Series(ts).dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None)
    return sorted(s)


def timing(ts: pd.Timestamp) -> str:
    hm = ts.hour + ts.minute / 60
    return "before open" if hm < 9.5 else "after close" if hm >= 16 else "during market hours"


def reaction(ts: pd.Timestamp, closes: pd.Series) -> dict | None:
    """Close-to-close move over the session that first trades on the news."""
    idx = closes.index
    day = pd.Timestamp(ts.date())
    pos = idx.searchsorted(day)  # first session on or after the release date
    if timing(ts) == "after close":
        pos = pos + 1 if pos < len(idx) and idx[pos] == day else pos
    if pos <= 0 or pos >= len(idx):
        return None
    return {"date": idx[pos].date().isoformat(), "move": round(float(closes.iloc[pos] / closes.iloc[pos - 1] - 1), 6)}


EARN_K68, EARN_K95 = 1.12, 2.42  # earnings-band multipliers of the RMS move, see earnings() below


def earnings(ticker: str, md: CachedProvider) -> dict:
    co = lookup(ticker)
    sub = sec.submissions(co["cik"])
    times = release_times(sub.get("filings", []))
    closes = md.daily(ticker)["Close"]
    fin = financials(ticker)
    quarters_by_end = {pd.Timestamp(r["end"]): r for r in fin["quarterly"]}
    reports, seen = [], set()
    for ts in times:
        q = max((e for e in quarters_by_end if timedelta(0) < ts - e <= timedelta(days=110)), default=None)
        # an earnings release lands 10-100 days after its quarter ends; item 2.02 is also used for things like
        # delivery numbers or preliminary results days after quarter end, which are not the report
        if q is not None and (ts - q < timedelta(days=10) or q in seen):
            continue
        if q is not None:
            seen.add(q)
        rq = quarters_by_end.get(q) if q is not None else None
        reports.append({
            "released": ts.isoformat(),
            "timing": timing(ts),
            "quarter": rq["label"] if rq else None,
            "eps": rq["eps"] if rq else None,
            "revenue": rq["revenue"] if rq else None,
            "reaction": reaction(ts, closes) if not closes.empty else None,
        })  # fmt: skip
    moves = [abs(r["reaction"]["move"]) for r in reports[-8:] if r["reaction"]]
    # The earnings-day band: the ordinary volatility band covers only about half of earnings days, so this one is built
    # from the stock's own last 8 earnings moves (RMS, at least 4). Earnings moves are fat-tailed: 1x / 1.96x covered
    # only 63% / 89% across the top-150 universe in 2022-2026. The multipliers below were fitted on 2017-2021 and
    # covered 67% / 94% in 2022-2026 (research/earnings/band_calibration.py). Fractions of the price.
    sd = float(np.sqrt(np.mean(np.square(moves)))) if len(moves) >= 4 else None
    return {
        "ticker": ticker.upper(),
        "reports": reports,
        "avg_abs_move_8": round(float(np.mean(moves)), 6) if len(moves) >= 4 else None,
        "earnings_band": (
            {"68": round(EARN_K68 * sd, 6), "95": round(EARN_K95 * sd, 6), "events": len(moves)} if sd else None
        ),
        "next": next_report([pd.Timestamp(r["released"]) for r in reports]),
    }


def next_report(times: list[pd.Timestamp], today: date | None = None) -> dict | None:
    """Estimate the next earnings date from the same report a year earlier (companies keep a steady calendar)."""
    if not times:
        return None
    today = today or pd.Timestamp.now(tz="America/New_York").date()
    last = times[-1]
    if (pd.Timestamp(today) - last).days > 150:
        return None  # stopped reporting, or the history is too old to trust
    lo, hi = last + pd.Timedelta(days=45 - 365), last + pd.Timedelta(days=140 - 365)
    year_ago = [t for t in times if lo <= t <= hi]
    if year_ago:
        guess = year_ago[0] + pd.Timedelta(days=364)  # same weekday a year later
        tm = timing(year_ago[0])
    else:
        guess, tm = last + pd.Timedelta(days=91), timing(last)
    if guess.date() < today:
        return None
    return {"date": guess.date().isoformat(), "timing": tm, "confirmed": False}


# ---- key stats ----------------------------------------------------------------------------------------


def stats(ticker: str, md: CachedProvider) -> dict:
    fin = financials(ticker)
    q = fin["quarterly"]
    daily = md.daily(ticker)
    year = daily.iloc[-252:]
    rev, ni, eps = ttm(q, "revenue"), ttm(q, "net_income"), ttm(q, "eps")
    shares = fin["shares"]
    # Per-share figures must describe the share class that trades under this ticker. Where they don't (BRK-B
    # reports EPS per class A share), shares x EPS stops matching net income, and both are hidden.
    if shares and eps and ni and abs(shares * eps / ni - 1) > 0.25:
        shares, eps = None, None
    return {
        "ticker": ticker.upper(),
        "shares": shares,
        "eps_ttm": eps,
        "revenue_ttm": rev,
        "net_income_ttm": ni,
        "profit_margin": ni / rev if rev and ni is not None else None,
        "dps_ttm": ttm(q, "dps"),
        "debt_to_equity": fin["debt"] / fin["equity"] if fin["debt"] and fin["equity"] and fin["equity"] > 0 else None,
        "low_52w": float(year["Low"].min()) if not year.empty else None,
        "high_52w": float(year["High"].max()) if not year.empty else None,
        "beta": beta(daily["Close"], md.daily("SPY")["Close"]),
    }


def beta(stock: pd.Series, market: pd.Series) -> float | None:
    """Beta from up to 5 years of monthly returns against SPY (the common convention)."""
    m = pd.concat([stock, market], axis=1, join="inner").resample("ME").last().pct_change().dropna()
    if len(m) < 24:
        return None
    cov = np.cov(m.iloc[:, 0], m.iloc[:, 1])
    return round(float(cov[0, 1] / cov[1, 1]), 4)
