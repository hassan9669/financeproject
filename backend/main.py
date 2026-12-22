import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Path, Query
from fastapi.middleware.cors import CORSMiddleware

from backend import db, fundamentals, insiders, market, marketwide, risk, watchlist
from backend.config import cors_origins
from backend.data_sources import (
    business,
    composite,
    congress,
    filing_tone,
    finnhub,
    finra,
    guidance,
    holdings13f,
    indices,
    options,
    regulatory,
    risk_factors,
    segments,
)
from backend.news import merge as news_merge
from backend.providers.alpaca import AlpacaProvider, UpstreamError
from backend.providers.cached import CachedProvider
from backend.schemas import Bands, History, Quote

TICKER_PATTERN = r"^[A-Za-z][A-Za-z0-9.\-]{0,9}$"  # e.g. AAPL, BRK-B, BRK.B
Ticker = Annotated[str, Path(pattern=TICKER_PATTERN)]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    db.init_schema()
    yield
    db.close_pool()


app = FastAPI(title="Expected Move API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_methods=["GET"],
    allow_headers=["Content-Type"],
)


@lru_cache
def get_market() -> CachedProvider:
    """The one place that names the data source. Tests override this dependency."""
    return CachedProvider(AlpacaProvider())


Market = Annotated[CachedProvider, Depends(get_market)]


def _serve(fn, *args):
    """Run a data function and turn its known failures into HTTP errors."""
    try:
        return fn(*args)
    except market.UnknownTicker as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:  # e.g. too little history for the volatility model
        raise HTTPException(status_code=404, detail=str(e)) from e
    except UpstreamError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e


@app.get("/history/{ticker}", response_model=History)
def history(
    ticker: Ticker,
    md: Market,
    range: Annotated[Literal[market.RANGES], Query()] = "1Y",  # noqa: A002
) -> dict:
    return _serve(market.history, md, ticker, range)


@app.get("/bands/{ticker}", response_model=Bands)
def bands(ticker: Ticker, md: Market) -> dict:
    return _serve(market.bands, md, ticker)


@app.get("/record/{ticker}")
def forecast_record(ticker: Ticker, md: Market) -> dict:
    """How often this stock's expected ranges have held over the last year."""
    return _serve(market.record, md, ticker)


@app.get("/quote/{ticker}", response_model=Quote)
def quote(ticker: Ticker, md: Market) -> dict:
    return _serve(market.quote, md, ticker)


@app.get("/splits/{ticker}")
def recent_splits(ticker: Ticker, md: Market) -> dict:
    """Stock splits in the last 90 days, so the page can say why the price scale changed."""
    return {"ticker": ticker.upper(), "splits": _serve(marketwide.splits, md, ticker)}


@app.get("/watchlist")
def watchlist_rows(md: Market, tickers: Annotated[str, Query(max_length=400)] = "") -> dict:
    """Price, today's move, expected move and next earnings for each comma-separated ticker (up to 25)."""
    asked = []
    for t in tickers.split(","):
        t = t.strip().upper()
        if t and re.fullmatch(TICKER_PATTERN, t) and t not in asked:
            asked.append(t)
    return {"rows": watchlist.rows(md, asked)}


# ---- company data (SEC EDGAR) -------------------------------------------------------------------------


@app.get("/search")
def search(q: Annotated[str, Query(max_length=40)] = "") -> dict:
    return {"results": _serve(fundamentals.search, q)}


@app.get("/profile/{ticker}")
def profile(ticker: Ticker) -> dict:
    return _serve(fundamentals.profile, ticker)


@app.get("/stats/{ticker}")
def stats(ticker: Ticker, md: Market) -> dict:
    return _serve(fundamentals.stats, ticker, md)


@app.get("/business/{ticker}")
def business_description(ticker: Ticker) -> dict:
    """Opening paragraphs of Item 1 (Business) from the latest 10-K, verbatim."""
    return _serve(business.business, ticker)


@app.get("/segments/{ticker}")
def revenue_segments(ticker: Ticker) -> dict:
    """Latest fiscal year's revenue by business segment, product and region, from the 10-K's XBRL."""
    return _serve(segments.segments, ticker)


@app.get("/guidance/{ticker}")
def company_guidance(ticker: Ticker) -> dict:
    """The outlook section of the latest earnings press release (8-K exhibit 99.1), verbatim."""
    return _serve(guidance.guidance, ticker)


@app.get("/filing-tone/{ticker}")
def company_filing_tone(ticker: Ticker) -> dict:
    """Tone of the latest 8-Ks from a reaction-trained model; earnings releases are listed, not scored."""
    return _serve(filing_tone.filing_tone, ticker)


@app.get("/regulatory/{ticker}")
def regulatory_pressure(ticker: Ticker) -> dict:
    """SEC enforcement, European Commission decisions, bills and hearings naming the company, last 5 years."""
    return _serve(regulatory.regulatory, ticker)


@app.get("/risk/{ticker}")
def risk_profile(ticker: Ticker, md: Market) -> dict:
    """Six fiscal years of statements and ratios, Altman Z, Piotroski F, valuation and price risk."""
    return _serve(risk.profile, ticker, md)


@app.get("/risk-factors/{ticker}")
def company_risk_factors(ticker: Ticker) -> dict:
    """Risk factor headings from Item 1A of the latest 10-K, grouped as the filing groups them."""
    return _serve(risk_factors.risk_factors, ticker)


@app.get("/financials/{ticker}")
def financials(ticker: Ticker) -> dict:
    return _serve(fundamentals.financials, ticker)


@app.get("/earnings/{ticker}")
def earnings(ticker: Ticker, md: Market) -> dict:
    return _serve(fundamentals.earnings, ticker, md)


@app.get("/filings/{ticker}")
def filings(ticker: Ticker) -> dict:
    return _serve(fundamentals.filings, ticker)


@app.get("/indices/{ticker}")
def index_membership(ticker: Ticker) -> list[str]:
    return _serve(indices.indices_for, ticker)


@app.get("/short/{ticker}")
def short(ticker: Ticker) -> dict:
    return _serve(finra.short_interest, ticker)


@app.get("/analyst/{ticker}")
def analyst(ticker: Ticker) -> dict:
    return _serve(finnhub.analyst, ticker)


@app.get("/implied-move/{ticker}")
def implied_move(ticker: Ticker, md: Market) -> dict:
    """Options-implied move for the next earnings report (Alpaca indicative option chain)."""
    spot = _serve(market.quote, md, ticker)["price"]
    return _serve(options.earnings_move, ticker, spot, _serve(finnhub.analyst, ticker)["next"])


@app.get("/congress/{ticker}")
def congress_trades(ticker: Ticker) -> dict:
    """House members' trades in the last 12 months (House PTRs; Senate not included)."""
    return _serve(congress.trades_for, ticker)


@app.get("/holders/{ticker}")
def holders(ticker: Ticker) -> dict:
    """Largest institutional holders from the latest 13F data set loaded."""
    return _serve(holdings13f.holders_for, ticker)


@app.get("/insiders/{ticker}")
def insider_trades(ticker: Ticker, window: Literal[tuple(insiders.WINDOWS)] = "90d") -> dict:
    return _serve(insiders.insiders, ticker, window)


# ---- news and market-wide (Alpaca) --------------------------------------------------------------------


def _news(md: CachedProvider, ticker: str | None) -> dict:
    """Benzinga (via Alpaca) plus Finnhub's sources, newest first. Either feed can be down without failing the page."""
    feeds, errors = [], []
    for fetch in (lambda: marketwide.news(md, ticker)["items"], lambda: finnhub.news(ticker)):
        try:
            feeds.append(fetch())
        except UpstreamError as e:
            errors.append(str(e))
    if not feeds:
        raise UpstreamError("; ".join(errors))
    return {"ticker": ticker.upper() if ticker else None, "items": news_merge(*feeds)}


@app.get("/news/{ticker}")
def ticker_news(ticker: Ticker, md: Market) -> dict:
    return _serve(_news, md, ticker)


@app.get("/market/news")
def market_news(md: Market) -> dict:
    return _serve(_news, md, None)


@app.get("/market/earnings")
def market_earnings() -> dict:
    week = _serve(finnhub.earnings_week)
    names = fundamentals.names()
    return week | {"rows": [r | {"name": names.get(r["ticker"].replace(".", "-"))} for r in week["rows"]]}


@app.get("/market/top")
def market_top(md: Market) -> dict:
    return _serve(marketwide.top, md)


@app.get("/market/movers")
def market_movers(
    md: Market,
    exchange: Literal["NYSE", "Nasdaq"] | None = None,
    index: Literal["S&P 500", "Dow 30", "Nasdaq-100"] | None = None,
) -> dict:
    if index:
        indices.indices_for("AAPL")  # makes sure the member lists are stored and fresh
        return _serve(marketwide.index_movers, md, index)
    return _serve(marketwide.movers, md, exchange)


@app.get("/market/members")
def market_members(md: Market, index: Literal["S&P 500", "Dow 30", "Nasdaq-100"]) -> dict:
    """Every member of an index with live price and today's change."""
    indices.indices_for("AAPL")  # makes sure the member lists are stored and fresh
    return {"index": index, "rows": _serve(marketwide.index_members, md, index)}


@app.get("/market/composite")
def market_composite(
    range: Literal["1D", "1M", "1Y", "5Y"] = "1Y",  # noqa: A002
    index: Literal["Nasdaq", "NYSE", "S&P 500", "Dow 30"] = "Nasdaq",
) -> dict:
    """Real index levels in points (Yahoo): ^IXIC, ^NYA, ^GSPC or ^DJI."""
    return _serve(composite.history, range, index)


@app.get("/market/indices")
def market_indices() -> dict:
    """The four headline indices with today's level, change and an intraday sparkline."""
    return _serve(composite.levels)


@app.get("/market/family/{exchange}")
def market_family(
    exchange: Literal["NYSE", "Nasdaq"],
    q: Annotated[str, Query(max_length=40)] = "",
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
) -> dict:
    return _serve(fundamentals.family, exchange, q, page)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
