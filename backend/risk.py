"""Financial health and risk profile: six fiscal years of statements from SEC XBRL, the ratios built on them,
Altman Z and Piotroski F scores, and price-based risk (volatility, drawdowns, value at risk).

Banks and insurers don't file a classified balance sheet (no current assets or liabilities), so the liquidity
ratios and the Altman Z-score come back empty for them rather than wrong.
"""

import numpy as np
import pandas as pd

from backend import fundamentals as fu
from backend import sec
from backend.providers.cached import CachedProvider

YEARS = 6
TOL = pd.Timedelta(days=10)

FLOWS = {
    "revenue": (fu.REVENUE, "USD"),
    "gross_profit": (fu.GROSS, "USD"),
    "operating_income": (fu.OPERATING, "USD"),
    "net_income": (fu.NET_INCOME, "USD"),
    "eps": (fu.EPS, "USD/shares"),
    "rnd": (["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"], "USD"),
    "interest": (["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt"], "USD"),
    "pretax": ([
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
    ], "USD"),
    "tax": (["IncomeTaxExpenseBenefit"], "USD"),
    "dna": ([
        "DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
        "DepreciationAmortizationAndAccretionNet", "Depreciation",
    ], "USD"),
    "ocf": (["NetCashProvidedByUsedInOperatingActivities",
             "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"], "USD"),
    "capex": (["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"], "USD"),
    "sbc": (["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"], "USD"),
    "buybacks": (["PaymentsForRepurchaseOfCommonStock"], "USD"),
    "dividends": (["PaymentsOfDividends", "PaymentsOfDividendsCommonStock"], "USD"),
    "shares_diluted": (["WeightedAverageNumberOfDilutedSharesOutstanding"], "shares"),
}  # fmt: skip
STOCKS = {
    "assets": ["Assets"],
    "current_assets": ["AssetsCurrent"],
    "current_liabilities": ["LiabilitiesCurrent"],
    "liabilities": ["Liabilities"],
    "equity": fu.EQUITY,
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
    "short_investments": ["ShortTermInvestments", "MarketableSecuritiesCurrent",
                          "AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
    "receivables": ["AccountsReceivableNetCurrent"],
    "inventory": ["InventoryNet"],
    "debt_total": ["LongTermDebt", "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"],
    "debt_noncurrent": ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"],
    "debt_current": ["LongTermDebtCurrent", "DebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"],
    "commercial_paper": ["CommercialPaper"],
    "short_borrowings": ["ShortTermBorrowings", "OtherShortTermBorrowings"],
    "goodwill": ["Goodwill"],
    "intangibles": ["IntangibleAssetsNetExcludingGoodwill"],
    "retained_earnings": ["RetainedEarningsAccumulatedDeficit"],
}  # fmt: skip


def instants(gaap: dict, tags: list[str]) -> pd.Series:
    """Point-in-time values by date; an earlier tag wins, and the newest filing wins within a tag."""
    seen: dict[str, tuple[str, float]] = {}
    for tag in tags:
        mine: dict[str, tuple[str, float]] = {}
        for f in gaap.get(tag, {}).get("units", {}).get("USD", []):
            if "start" in f:
                continue
            if f["end"] not in mine or f["filed"] > mine[f["end"]][0]:
                mine[f["end"]] = (f["filed"], float(f["val"]))
        for end, v in mine.items():
            seen.setdefault(end, v)
    return pd.Series({pd.Timestamp(e): v for e, (_, v) in seen.items()}, dtype=float).sort_index()


def at(series: pd.Series, end: pd.Timestamp) -> float | None:
    """The value dated within TOL of `end` (fiscal years end on slightly different days)."""
    if series.empty:
        return None
    near = series[(series.index >= end - TOL) & (series.index <= end + TOL)]
    return float(near.iloc[-1]) if not near.empty else None


def div(a, b):
    return a / b if a is not None and b not in (None, 0) else None


def _num(v):
    return None if v is None or (isinstance(v, float) and not np.isfinite(v)) else round(float(v), 6)


def statements(facts: dict, fye: str | None) -> list[dict]:
    """One row per fiscal year (oldest first), raw line items only."""
    g = facts.get("facts", {}).get("us-gaap", {})
    flows = {k: fu.annuals(fu.durations(g, tags, unit)) for k, (tags, unit) in FLOWS.items()}
    ends = flows["revenue"].index.union(flows["net_income"].index)
    # drop near-duplicate year ends (52/53-week years) keeping the later one
    years: list[pd.Timestamp] = []
    for e in sorted(ends):
        if years and e - years[-1] < pd.Timedelta(days=300):
            years[-1] = e
        else:
            years.append(e)
    stocks = {k: instants(g, tags) for k, tags in STOCKS.items()}
    rows = []
    for end in years[-(YEARS + 1) :]:  # one extra year so the first shown year has a prior for growth
        r = {"end": end.date().isoformat(), "label": f"FY{fu.fiscal_label(end, fye)[0]}"}
        r |= {k: at(s, end) for k, s in flows.items()}
        r |= {k: at(s, end) for k, s in stocks.items()}
        rows.append(r)
    return rows


def debt_of(r: dict) -> float | None:
    """Total borrowings. Companies split debt across tags differently (KO files most of it as LongTermDebtNoncurrent
    and only a sliver as LongTermDebt), so the larger of the two constructions wins."""
    short = (r["commercial_paper"] or 0) + (r["short_borrowings"] or 0)
    parts = [r["debt_noncurrent"], r["debt_current"]]
    split = sum(p or 0 for p in parts) if any(p is not None for p in parts) else None
    candidates = [v for v in (r["debt_total"], split) if v is not None]
    if not candidates and not short:
        return None
    return max(candidates, default=0) + short


def ebit_of(r: dict) -> float | None:
    """Operating income, or pre-tax income plus interest for filers with no operating line (oil majors, XOM)."""
    if r["operating_income"] is not None:
        return r["operating_income"]
    return r["pretax"] + (r["interest"] or 0) if r["pretax"] is not None else None


def ratios(r: dict, prev: dict | None) -> dict:
    debt = debt_of(r)
    ebit = ebit_of(r)
    growth = div(r["revenue"], prev["revenue"]) if prev else None
    cash = (r["cash"] or 0) + (r["short_investments"] or 0) if r["cash"] is not None else None
    ebitda = ebit + r["dna"] if ebit is not None and r["dna"] is not None else None
    fcf = r["ocf"] - (r["capex"] or 0) if r["ocf"] is not None else None
    tax_rate = div(r["tax"], r["pretax"])
    tax_rate = min(max(tax_rate, 0), 0.5) if tax_rate is not None else 0.21
    invested = (debt or 0) + r["equity"] - (cash or 0) if r["equity"] is not None else None
    avg = lambda k: (r[k] + prev[k]) / 2 if prev and r[k] is not None and prev.get(k) is not None else r[k]  # noqa: E731
    liabilities = r["liabilities"]
    if liabilities is None and r["assets"] is not None and r["equity"] is not None:
        liabilities = r["assets"] - r["equity"]
    quick = None
    if r["current_liabilities"] and r["cash"] is not None:
        quick = ((r["cash"] or 0) + (r["short_investments"] or 0) + (r["receivables"] or 0)) / r["current_liabilities"]
    return {
        "ebit": ebit,
        "debt": debt,
        "cash_and_investments": cash,
        "net_debt": debt - cash if debt is not None and cash is not None else None,
        "ebitda": ebitda,
        "fcf": fcf,
        "liabilities": liabilities,
        "revenue_growth": growth - 1 if growth else None,
        "gross_margin": div(r["gross_profit"], r["revenue"]),
        "operating_margin": div(r["operating_income"], r["revenue"]),
        "net_margin": div(r["net_income"], r["revenue"]),
        "fcf_margin": div(fcf, r["revenue"]),
        "rnd_pct_revenue": div(r["rnd"], r["revenue"]),
        "sbc_pct_revenue": div(r["sbc"], r["revenue"]),
        "roe": div(r["net_income"], avg("equity")) if (avg("equity") or 0) > 0 else None,
        "roa": div(r["net_income"], avg("assets")),
        "roic": div(ebit * (1 - tax_rate), invested) if ebit is not None and (invested or 0) > 0 else None,
        "current_ratio": div(r["current_assets"], r["current_liabilities"]),
        "quick_ratio": quick,
        "debt_to_equity": div(debt, r["equity"]) if (r["equity"] or 0) > 0 else None,
        "net_debt_to_ebitda": div(debt - cash, ebitda) if debt is not None and cash is not None and (ebitda or 0) > 0
        else None,
        "interest_coverage": div(ebit, r["interest"]) if (r["interest"] or 0) > 0 else None,
        "cash_conversion": div(r["ocf"], r["net_income"]) if (r["net_income"] or 0) > 0 else None,
        "accruals": div(r["net_income"] - r["ocf"], r["assets"]) if r["net_income"] is not None and r["ocf"] is not None
        else None,
        "goodwill_pct_assets": div((r["goodwill"] or 0) + (r["intangibles"] or 0), r["assets"])
        if r["goodwill"] is not None or r["intangibles"] is not None else None,
        "share_change": div(r["shares_diluted"], prev["shares_diluted"]) - 1
        if prev and div(r["shares_diluted"], prev.get("shares_diluted")) else None,
        "shareholder_return": (r["buybacks"] or 0) + (r["dividends"] or 0)
        if r["buybacks"] is not None or r["dividends"] is not None else None,
    }  # fmt: skip


def altman_z(r: dict, market_cap: float | None) -> dict | None:
    """Original Altman Z for public companies. Zones: above 2.99 safe, 1.81 to 2.99 grey, below 1.81 distress."""
    need = ("assets", "current_assets", "current_liabilities", "retained_earnings", "ebit", "revenue")
    if any(r.get(k) is None for k in need) or not r["assets"] or not r.get("liabilities") or not market_cap:
        return None
    ta = r["assets"]
    parts = {
        "working_capital": 1.2 * (r["current_assets"] - r["current_liabilities"]) / ta,
        "retained_earnings": 1.4 * r["retained_earnings"] / ta,
        "ebit": 3.3 * r["ebit"] / ta,
        "market_cap_to_liabilities": 0.6 * market_cap / r["liabilities"],
        "sales": 1.0 * r["revenue"] / ta,
    }
    z = sum(parts.values())
    zone = "safe" if z > 2.99 else "grey" if z >= 1.81 else "distress"
    return {"score": round(z, 2), "zone": zone, "parts": {k: round(v, 3) for k, v in parts.items()}}


def piotroski(r: dict, p: dict) -> dict | None:
    """Piotroski F-score: nine pass/fail tests on profitability, leverage and efficiency, latest year vs prior."""
    if not p:
        return None

    def test(a, b, better=">"):
        if a is None or b is None:
            return None
        return a > b if better == ">" else a < b

    roa = lambda x: div(x["net_income"], x["assets"])  # noqa: E731
    lev = lambda x: div(debt_of(x) or 0, x["assets"])  # noqa: E731
    cur = lambda x: div(x["current_assets"], x["current_liabilities"])  # noqa: E731
    gm = lambda x: div(x["gross_profit"], x["revenue"])  # noqa: E731
    turn = lambda x: div(x["revenue"], x["assets"])  # noqa: E731
    tests = [
        ("Profitable (net income above zero)", test(r["net_income"], 0)),
        ("Operating cash flow above zero", test(r["ocf"], 0)),
        ("Return on assets improved", test(roa(r), roa(p))),
        ("Cash flow exceeds net income (earnings quality)", test(r["ocf"], r["net_income"])),
        ("Long-term leverage fell", test(lev(r), lev(p), "<")),
        ("Current ratio improved", test(cur(r), cur(p))),
        ("No new shares issued", None if r["shares_diluted"] is None or p["shares_diluted"] is None
         else r["shares_diluted"] <= p["shares_diluted"]),
        ("Gross margin improved", test(gm(r), gm(p))),
        ("Asset turnover improved", test(turn(r), turn(p))),
    ]  # fmt: skip
    known = [t for t in tests if t[1] is not None]
    if len(known) < 6:
        return None
    return {
        "score": sum(1 for _, ok in known if ok),
        "out_of": len(known),
        "tests": [{"test": name, "pass": ok} for name, ok in tests],
    }


def price_risk(closes: pd.Series) -> dict:
    """Volatility, drawdowns and one-day value at risk from daily closes."""
    if len(closes) < 60:
        return {}
    rets = np.log(closes).diff().dropna()
    year = rets.iloc[-252:]

    def drawdown(c: pd.Series) -> dict:
        peak = c.cummax()
        dd = c / peak - 1
        trough = dd.idxmin()
        return {"max": round(float(dd.min()), 4), "trough": trough.date().isoformat(),
                "peak": c.loc[:trough].idxmax().date().isoformat()}  # fmt: skip

    simple = closes.pct_change().dropna().iloc[-252:]
    down = year[year < 0]
    return {
        "volatility_1y": round(float(year.std() * np.sqrt(252)), 4),
        "downside_volatility_1y": round(float(down.std() * np.sqrt(252)), 4) if len(down) > 10 else None,
        "var95_1d": round(float(-np.percentile(simple, 5)), 4),
        "worst_day_1y": {"move": round(float(simple.min()), 4), "date": simple.idxmin().date().isoformat()},
        "best_day_1y": {"move": round(float(simple.max()), 4), "date": simple.idxmax().date().isoformat()},
        "drawdown_1y": drawdown(closes.iloc[-252:]),
        "drawdown_5y": drawdown(closes.iloc[-1260:]),
        "from_52w_high": round(float(closes.iloc[-1] / closes.iloc[-252:].max() - 1), 4),
    }


def profile(ticker: str, md: CachedProvider) -> dict:
    co = fu.lookup(ticker)
    fye = sec.submissions(co["cik"]).get("profile", {}).get("fiscalYearEnd")

    def build():
        facts = sec.company_facts(co["cik"])
        return statements(facts, fye) if facts else []

    raw = sec.cached(f"risk:statements:v3:{co['cik']}", 12 * 3600, build)
    years = []
    for i, r in enumerate(raw):
        prev = raw[i - 1] if i else None
        years.append(r | ratios(r, prev))
    years = years[-YEARS:]

    daily = md.daily(ticker)
    closes = daily["Close"]
    fin = fu.financials(ticker)
    shares = fin["shares"]
    eps, ni = fu.ttm(fin["quarterly"], "eps"), fu.ttm(fin["quarterly"], "net_income")
    # same guard as Key stats: when the share count is for another class (BRK-B reports class A), skip market cap
    if shares and eps and ni and abs(shares * eps / ni - 1) > 0.25:
        shares = None
    price = float(closes.iloc[-1]) if len(closes) else None
    market_cap = price * shares if price and shares else None
    # a P/E below 1 means the share count is for another class (BRK reports class A shares, BRK-B trades)
    if market_cap and ni and ni > 0 and market_cap / ni < 1:
        market_cap = None
    last = years[-1] if years else None
    prior = years[-2] if len(years) > 1 else None
    # banks and insurers have no current assets or liabilities; Piotroski and Altman are built for industrial firms
    classified = bool(last and last["current_assets"] is not None and last["current_liabilities"] is not None)
    out = {
        "ticker": ticker.upper(),
        "name": co["name"],
        "currency": "USD",
        "market_cap": market_cap,
        "years": [{k: _num(v) if not isinstance(v, str) else v for k, v in y.items()} for y in years],
        "classified": classified,
        "altman_z": altman_z(last, market_cap) if last and classified else None,
        "piotroski": piotroski(last, prior) if last and classified else None,
        "price_risk": price_risk(closes),
        "beta": fu.beta(closes, md.daily("SPY")["Close"]),
    }
    if last and market_cap:
        out["valuation"] = {
            "pe": div(market_cap, last["net_income"]) if (last["net_income"] or 0) > 0 else None,
            "ps": div(market_cap, last["revenue"]),
            "fcf_yield": div(last["fcf"], market_cap),
            "ev": market_cap + (last["net_debt"] or 0),
            "ev_to_ebitda": div(market_cap + (last["net_debt"] or 0), last["ebitda"]) if (last["ebitda"] or 0) > 0
            else None,
            "shareholder_yield": div(last["shareholder_return"], market_cap),
        }  # fmt: skip
    return out
