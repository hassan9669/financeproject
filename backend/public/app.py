"""The public site: the API under /api and the built website, from one process.

npm --prefix web run build:public
uvicorn backend.public.app:app --port 8100
"""

import html
import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path as File
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Path, Query
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from backend import db, fundamentals, insiders, market, risk
from backend.data_sources import business, congress, guidance, regulatory, risk_factors, segments
from backend.providers.alpaca import UpstreamError
from backend.public import market as pub
from backend.public import prices, store
from backend.public.guard import Guard

log = logging.getLogger(__name__)

Ticker = Annotated[str, Path(pattern=r"^[A-Za-z][A-Za-z0-9.\-]{0,9}$")]
Index = Literal["S&P 500", "Nasdaq-100", "Dow 30"]
DIST = File(__file__).resolve().parents[2] / "web" / "dist-public"
STALE_CLOSE_DAYS = 45  # the newest SEC price file should never be older than this
STALE_JOB_DAYS = 3


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    db.init_schema()
    store.init_schema()
    yield
    db.close_pool()


app = FastAPI(title="Expected Move", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(Guard)
api = APIRouter(prefix="/api")


@app.exception_handler(market.UnknownTicker)
@app.exception_handler(ValueError)
async def missing(_, e: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(e)}, status_code=404)


@app.exception_handler(UpstreamError)
async def upstream(_, e: Exception) -> JSONResponse:
    log.warning("source failed: %s", e)
    return JSONResponse({"detail": "The source is not answering right now. Try again in a few minutes."}, 502)


# ---- one stock -------------------------------------------------------------------------------------------


@api.get("/price/{ticker}")
def price(ticker: Ticker) -> dict:
    """SEC closes, the usual move and how its range has held."""
    return prices.price(ticker)


@api.get("/search")
def search(q: Annotated[str, Query(max_length=40)] = "") -> dict:
    return {"results": fundamentals.search(q)}


@api.get("/profile/{ticker}")
def profile(ticker: Ticker) -> dict:
    return fundamentals.profile(ticker)


@api.get("/stats/{ticker}")
def stats(ticker: Ticker) -> dict:
    return pub.stats(ticker)


@api.get("/business/{ticker}")
def business_description(ticker: Ticker) -> dict:
    return business.business(ticker)


@api.get("/segments/{ticker}")
def revenue_segments(ticker: Ticker) -> dict:
    return segments.segments(ticker)


@api.get("/guidance/{ticker}")
def company_guidance(ticker: Ticker) -> dict:
    return guidance.guidance(ticker)


@api.get("/regulatory/{ticker}")
def regulatory_pressure(ticker: Ticker) -> dict:
    return regulatory.regulatory(ticker)


@api.get("/risk/{ticker}")
def risk_profile(ticker: Ticker) -> dict:
    out = risk.profile(ticker, prices.SecPrices())
    s = prices.load(ticker)
    return out | {"price_risk": prices.price_risk(s), "as_of": s.index[-1].date().isoformat() if len(s) else None}


@api.get("/risk-factors/{ticker}")
def company_risk_factors(ticker: Ticker) -> dict:
    return risk_factors.risk_factors(ticker)


@api.get("/financials/{ticker}")
def financials(ticker: Ticker) -> dict:
    return fundamentals.financials(ticker)


@api.get("/earnings/{ticker}")
def earnings(ticker: Ticker) -> dict:
    return pub.earnings(ticker)


@api.get("/outlook/{ticker}")
def outlook(ticker: Ticker) -> dict:
    """Next quarter's income forecast and the record of earlier ones."""
    return pub.outlook(ticker)


@api.get("/filings/{ticker}")
def filings(ticker: Ticker) -> dict:
    return fundamentals.filings(ticker)


@api.get("/indices/{ticker}")
def index_membership(ticker: Ticker) -> list[str]:
    return pub.indices_for(ticker)


@api.get("/congress/{ticker}")
def congress_trades(ticker: Ticker) -> dict:
    return congress.trades_for(ticker)


@api.get("/holders/{ticker}")
def holders(ticker: Ticker) -> dict:
    return pub.holders(ticker)


@api.get("/insiders/{ticker}")
def insider_trades(ticker: Ticker, window: Literal["90d", "1y"] = "90d") -> dict:
    return insiders.insiders(ticker, window)


@api.get("/news/{ticker}")
def ticker_news(ticker: Ticker) -> dict:
    return pub.headlines(ticker)


# ---- the whole market ------------------------------------------------------------------------------------


@api.get("/watchlist")
def watchlist(tickers: Annotated[str, Query(max_length=400)] = "") -> dict:
    asked = []
    for t in tickers.upper().split(","):
        t = t.strip()
        if re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", t) and t not in asked:
            asked.append(t)
    return {"rows": pub.stock_rows(asked[:50])}


@api.get("/market/members")
def market_members(index: Index) -> dict:
    return pub.members(index)


@api.get("/market/family/{exchange}")
def market_family(
    exchange: Literal["NYSE", "Nasdaq"],
    q: Annotated[str, Query(max_length=40)] = "",
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
) -> dict:
    out = fundamentals.family(exchange, q, page)
    return out | {"companies": pub.stock_rows([c["ticker"] for c in out["companies"]])}


@api.get("/market/reports")
def market_reports() -> dict:
    return pub.reporting()


@api.get("/market/filings")
def market_filings() -> dict:
    return pub.latest_filings()


@api.get("/market/insiders")
def market_insiders() -> dict:
    return pub.insider_buys()


@api.get("/market/congress")
def market_congress() -> dict:
    return pub.congress()


@api.get("/market/news")
def market_news() -> dict:
    return pub.headlines()


@api.get("/market/yields")
def market_yields() -> dict:
    return pub.yields()


@api.get("/health")
def health() -> JSONResponse:
    """503 only when the database is down, so a host does not restart the app over late data; `stale` lists that."""
    try:
        row = store.one("SELECT max(as_of) AS close, current_date - max(as_of) AS age FROM pub_moves")
        steps = store.rows(
            "SELECT step, now() - coalesce(last_ok, 'epoch') > %s * interval '1 day' AS late FROM pub_status "
            "WHERE step <> 'holders'",  # quarterly
            (STALE_JOB_DAYS,),
        )
    except Exception as e:  # noqa: BLE001  (any failure to read means the site cannot work)
        log.error("health check failed: %s", e)
        return JSONResponse({"status": "down"}, 503)
    stale = [s["step"] for s in steps if s["late"]]
    if row["age"] is None or row["age"] > STALE_CLOSE_DAYS:
        stale.append("closing prices")
    newest = row["close"].isoformat() if row["close"] else None
    return JSONResponse({"status": "stale" if stale else "ok", "stale": stale, "newest_close": newest})


@api.get("/{path:path}")
def no_such_endpoint(path: str) -> None:
    raise HTTPException(404, "No such endpoint")


app.include_router(api)

# ---- the website -----------------------------------------------------------------------------------------

STOCK_PAGE = re.compile(r"^stock/([A-Za-z][A-Za-z0-9.\-]{0,9})(?:/(?:financials|ownership|news))?/?$")
PAGES = {
    "": ("Expected Move", "How far a stock usually moves, what it earns, and who is buying it, from public filings."),
    "browse": ("Browse stocks", "The S&P 500, Nasdaq-100, Dow 30, NYSE and Nasdaq, each with its usual daily move."),
    "earnings": ("Earnings, next 14 days", "Index companies expected to report in the next two weeks."),
    "activity": ("Insider buys and Congress trades", "The latest trades by company insiders and House members."),
    "about": ("About, sources and privacy", "Where every number comes from, how the forecasts have done, and privacy."),
}


def page_html(path: str, origin: str) -> tuple[str, int]:
    """index.html with this page's own title and link-preview tags."""
    m, status = STOCK_PAGE.match(path), 200
    if m:
        ticker = m[1].upper()
        try:
            name = fundamentals.lookup(ticker)["name"]
            title = f"{ticker}: {name}"
            about = f"{name}: usual daily move, earnings, financials, insider trades and filings."
        except market.UnknownTicker:
            title, about, status = f"{ticker} not found", PAGES[""][1], 404
        except UpstreamError:
            title, about = ticker, PAGES[""][1]
    elif path.strip("/") in PAGES:
        title, about = PAGES[path.strip("/")]
    else:
        title, about, status = "Page not found", PAGES[""][1], 404
    title, about, url = (html.escape(x, quote=True) for x in (title, about, f"{origin}/{path}"))
    tags = (
        f'<title>{title}</title><meta name="description" content="{about}">'
        f'<meta property="og:title" content="{title}"><meta property="og:description" content="{about}">'
        f'<meta property="og:type" content="website"><meta property="og:url" content="{url}">'
        f'<meta property="og:image" content="{html.escape(origin, quote=True)}/logo.png">'
        f'<meta name="twitter:card" content="summary"><link rel="canonical" href="{url}">'
    )
    doc = (DIST / "index.html").read_text(encoding="utf-8")
    return re.sub(r"<title>.*?</title>", lambda _: tags, doc, count=1, flags=re.S), status


def _origin(host: str, scheme: str) -> str:
    import os

    return (os.environ.get("SITE_URL") or f"{scheme}://{host}").rstrip("/")


if DIST.exists():
    from starlette.requests import Request

    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")
    FILES = {f.name for f in DIST.iterdir() if f.is_file() and f.name != "index.html"}

    @app.get("/robots.txt")
    def robots(request: Request) -> Response:
        origin = _origin(request.url.netloc, request.url.scheme)
        return PlainTextResponse(f"User-agent: *\nDisallow: /api/\nSitemap: {origin}/sitemap.xml\n")

    @app.get("/sitemap.xml")
    def sitemap(request: Request) -> Response:
        origin = html.escape(_origin(request.url.netloc, request.url.scheme))
        members = [r["ticker"] for i in pub.INDEXES[:2] for r in pub.members(i)["rows"]]
        paths = [*PAGES, *(f"stock/{t}" for t in dict.fromkeys(members))]
        urls = "".join(f"<url><loc>{origin}/{html.escape(p)}</loc></url>" for p in paths)
        body = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
        return Response(body, media_type="application/xml")

    @app.get("/{path:path}")
    def site(path: str, request: Request) -> Response:
        if path in FILES:
            return FileResponse(DIST / path, headers={"cache-control": "public, max-age=86400"})
        body, status = page_html(path, _origin(request.url.netloc, request.url.scheme))
        return HTMLResponse(body, status, headers={"cache-control": "no-cache"})
