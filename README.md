# Expected Move

A small full-stack app that tells you **how far a stock is likely to move** over the next day and week, plus
the **research log** behind it: 20+ pre-registered tests of short-term SPY/QQQ trading ideas, run with
out-of-sample validation, volatility-matched controls and multiple-testing corrections.

The short version of what the research found: **volatility is forecastable, direction is not.** The app is
built on the part that survived.

## The app

A stock research site: live prices with 68% and 95% expected-move ranges for the next session and the next
five, plus earnings history, key stats, insider trades, SEC filings and news.

- **Model:** a HAR regression on log Garman-Klass variance (daily, weekly and monthly components), fit on the
  stored five years of daily bars once per session. The band widths come from multipliers calibrated
  out of sample on 20 large caps (fit on 2019-2022, tested on 2023-2026). Test coverage was 69.1% for the
  68% band and 95.7% for the 95% band, across 18,915 stock-days.
- **Prices (Alpaca):** official consolidated (SIP) daily and intraday bars, plus the live last trade from IEX.
  The free plan blocks SIP data younger than 15 minutes, so the last 15 minutes of an intraday chart come from
  IEX. Postgres stores daily bars: a new ticker is seeded with five years once, then only new sessions are
  fetched, and a split or dividend re-adjustment triggers a re-seed. The NYSE calendar handles holidays and
  early closes.
- **Company data (SEC EDGAR):** profile, XBRL financials (quarterly and annual, back to about 2009), earnings
  release dates from 8-K item 2.02, Form 4 insider trades and the filing index. Cached in Postgres.
- **Backend:** FastAPI. **Frontend:** React (Vite) and Recharts, light and dark themes.

```
web (React) ──> backend.main (FastAPI)
                  ├─ market.py        quote, chart history, expected-move bands   (Alpaca)
                  ├─ fundamentals.py  profile, financials, earnings, key stats    (SEC EDGAR)
                  ├─ insiders.py      Form 4 insider trades                       (SEC EDGAR)
                  └─ marketwide.py    news, top 10, movers, index ETFs            (Alpaca)
```

**Known limitation:** the bands ignore earnings. On earnings days the normal band covers only 51% of moves,
against a 95% target. A band built from the stock's past earnings-day moves (multiplier 2.71) covers 97%. The
app now knows earnings dates, so this is the next model to build.

## Research highlights

Full write-up, protocol and every result: [research/README.md](research/README.md).

| Question | Result |
|---|---|
| Can HAR or GARCH beat a 20-day historical-volatility forecast? | **Yes.** QLIKE loss is 14-23% lower, Diebold-Mariano t from -3.0 to -4.1 in 2022-2026 validation, SPY and QQQ |
| Does the HAR model hold up on individual stocks? | **Yes.** It beats the baseline on 19 of 20 large caps |
| Can gradient boosting find an intraday edge in 28 features? | **No.** 0 of 6 pre-registered tests pass, and the pipeline provably can't detect a 0.5 bp edge |
| Do published intraday strategies survive after their papers? | **No** for opening-range breakout, VWAP trend, noise-area momentum and late-day momentum |
| Popular retail patterns (fair-value gaps, sweeps, lower highs, indicator stacks)? | **All fail** against volatility-matched controls |
| ML return prediction plus risk early warning (Si, Wu & Zhang, 2025)? | **Does not replicate.** All 4 models lose to a zero forecast. The paper's 0.965 AUC is matched by yesterday's drawdown alone (0.966). [Details](research/README.md#paper-replication-ml-return-prediction-and-risk-early-warning) |
| Pre-FOMC drift | t = 2.81 (SPY). It passes the original 2.24 bar but not the stricter 3.0 one |

## Run it

Requires Python 3.12+, Node 22+ and Postgres.

```bash
cp .env.example .env                  # set DATABASE_URL, ALPACA_API_KEY/SECRET, SEC_USER_AGENT
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"               # add ",research" for the research scripts
uvicorn backend.main:app --reload     # http://127.0.0.1:8000/docs

cd web && npm ci && npm run dev       # http://localhost:5173
```

Tests and lint (no database or internet needed; the live Alpaca test is opt-in):

```bash
pytest -q                  # add "-m network" to hit Alpaca for real
ruff check . && ruff format --check backend tests data_tools
```

## Layout

```
backend/        FastAPI app: providers (Alpaca, Postgres cache, NYSE calendar), SEC EDGAR client, vol model
tests/          unit tests, API tests (no DB needed), DB-backed cache tests
web/            React + Vite frontend
research/       research scripts, grouped: volatility/, intraday/, daily/, replications/; shared code in common.py
data_tools/     download Alpaca 1-minute bars and clean them into regular-session parquet files
```

## Security notes

- Secrets live only in `.env` (gitignored, never committed). `.env.example` documents every variable.
- Ticker input is validated against a strict pattern before any lookup, and ranges, windows and pages are
  fixed sets or bounded, so arbitrary strings never reach a data provider.
- All SQL is parameterised. CORS is limited to configured origins and GET requests. SEC XML is parsed with
  defusedxml.
- For a public deployment, put the API behind a reverse proxy with rate limiting. An unseen ticker triggers
  outbound Alpaca and SEC requests (the SEC client is throttled to stay under its 10-per-second limit).
- Licensing: Alpaca's free data is for personal use. Showing exchange prices to the public needs a data plan
  that allows redistribution.
