"""Postgres storage (prices, caches, index members, Congress trades, 13F holdings), behind a shared connection pool."""

from contextlib import AbstractContextManager

import pandas as pd
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from backend.config import database_url
from backend.providers.base import PRICE_COLUMNS

SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_prices (
    symbol text NOT NULL,
    date date NOT NULL,
    open double precision NOT NULL,
    high double precision NOT NULL,
    low double precision NOT NULL,
    close double precision NOT NULL,
    volume bigint NOT NULL,
    PRIMARY KEY (symbol, date)
);
CREATE TABLE IF NOT EXISTS kv_cache (
    key text PRIMARY KEY,
    value jsonb NOT NULL,
    expires_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS index_members (
    index_name text NOT NULL,
    ticker text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (index_name, ticker)
);
CREATE INDEX IF NOT EXISTS index_members_ticker ON index_members (ticker);
CREATE TABLE IF NOT EXISTS congress_filings (
    doc_id text PRIMARY KEY,
    chamber text NOT NULL,
    member text NOT NULL,
    filed date,
    status text NOT NULL,  -- parsed, paper (scanned image, no text) or failed
    trades integer NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS congress_trades (
    doc_id text NOT NULL REFERENCES congress_filings (doc_id) ON DELETE CASCADE,
    chamber text NOT NULL,
    member text NOT NULL,
    party text,
    district text,
    ticker text NOT NULL,
    asset text NOT NULL,
    kind text NOT NULL,  -- stock or option
    tx_type text NOT NULL,  -- buy, sell, sell_partial or exchange
    tx_date date,
    notified date,
    filed date,
    amount_low bigint,
    amount_high bigint
);
CREATE INDEX IF NOT EXISTS congress_trades_ticker ON congress_trades (ticker, tx_date);
CREATE TABLE IF NOT EXISTS cusip_tickers (
    cusip text PRIMARY KEY,
    ticker text NOT NULL,
    name text
);
CREATE INDEX IF NOT EXISTS cusip_tickers_ticker ON cusip_tickers (ticker);
CREATE TABLE IF NOT EXISTS holdings_13f (
    period date NOT NULL,
    cik bigint NOT NULL,
    filer text NOT NULL,
    cusip text NOT NULL,
    shares bigint NOT NULL,
    value bigint NOT NULL,
    PRIMARY KEY (period, cik, cusip)
);
CREATE INDEX IF NOT EXISTS holdings_13f_cusip ON holdings_13f (cusip, period);

-- each stock's precomputed expected move and its self-correction state, one row, rewritten after every close
CREATE TABLE IF NOT EXISTS expected_moves (
    symbol text PRIMARY KEY,
    as_of date NOT NULL,
    price double precision NOT NULL,
    base_var1 double precision NOT NULL,
    base_var5 double precision NOT NULL,
    k double precision NOT NULL,
    lm68 double precision NOT NULL,
    lm95 double precision NOT NULL,
    model text NOT NULL,
    updated timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE expected_moves ADD COLUMN IF NOT EXISTS lm5_68 double precision;
ALTER TABLE expected_moves ADD COLUMN IF NOT EXISTS lm5_95 double precision;
"""

UPSERT = """
INSERT INTO daily_prices (symbol, date, open, high, low, close, volume)
VALUES (%s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (symbol, date) DO UPDATE SET
    open = EXCLUDED.open, high = EXCLUDED.high, low = EXCLUDED.low,
    close = EXCLUDED.close, volume = EXCLUDED.volume
"""

_pool: ConnectionPool | None = None


def connect() -> AbstractContextManager[psycopg.Connection]:
    """Borrow a pooled connection; it commits on clean exit and rolls back on error."""
    global _pool
    if _pool is None:
        _pool = ConnectionPool(database_url(), min_size=1, max_size=10, open=True)
    return _pool.connection()


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def init_schema() -> None:
    with connect() as conn:
        conn.execute(SCHEMA)


def _rows(symbol: str, df: pd.DataFrame) -> list[tuple]:
    return [
        (symbol, ts.date(), float(o), float(h), float(l), float(c), int(v))
        for ts, o, h, l, c, v in df[PRICE_COLUMNS].itertuples()
    ]


def save_history(symbol: str, df: pd.DataFrame) -> None:
    """Add or update rows."""
    with connect() as conn, conn.cursor() as cur:
        cur.executemany(UPSERT, _rows(symbol, df))


def replace_history(symbol: str, df: pd.DataFrame) -> None:
    """Swap a symbol's whole history in one transaction (after a split or dividend re-adjusts old prices)."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM daily_prices WHERE symbol = %s", (symbol,))
        cur.executemany(UPSERT, _rows(symbol, df))


def load_history(symbol: str) -> pd.DataFrame:
    with connect() as conn:
        rows = conn.execute(
            "SELECT date, open, high, low, close, volume FROM daily_prices WHERE symbol = %s ORDER BY date",
            (symbol,),
        ).fetchall()
    df = pd.DataFrame(rows, columns=["Date", *PRICE_COLUMNS])
    df.index = pd.to_datetime(df.pop("Date"))
    return df.astype({c: float for c in PRICE_COLUMNS})


def cache_get(key: str):
    """A cached JSON value, or None if missing or expired."""
    with connect() as conn:
        row = conn.execute("SELECT value FROM kv_cache WHERE key = %s AND expires_at > now()", (key,)).fetchone()
    return row[0] if row else None


def index_updated_at(index_name: str):
    """When an index's members were last stored (timezone-aware), or None if never."""
    with connect() as conn:
        row = conn.execute("SELECT max(updated_at) FROM index_members WHERE index_name = %s", (index_name,)).fetchone()
    return row[0]


def replace_index_members(index_name: str, tickers: list[str]) -> None:
    """Swap an index's whole member list in one transaction."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM index_members WHERE index_name = %s", (index_name,))
        cur.executemany(
            "INSERT INTO index_members (index_name, ticker, updated_at) VALUES (%s, %s, now())",
            [(index_name, t) for t in tickers],
        )


def index_members(index_name: str) -> list[str]:
    with connect() as conn:
        rows = conn.execute("SELECT ticker FROM index_members WHERE index_name = %s ORDER BY ticker", (index_name,))
        return [r[0] for r in rows.fetchall()]


def indices_for(ticker: str) -> list[str]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT index_name FROM index_members WHERE ticker = %s ORDER BY index_name", (ticker,)
        ).fetchall()
    return [r[0] for r in rows]


def cache_put(key: str, value, ttl_seconds: float) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO kv_cache (key, value, expires_at) VALUES (%s, %s, now() + make_interval(secs => %s)) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, expires_at = EXCLUDED.expires_at",
            (key, Jsonb(value), ttl_seconds),
        )


# ---- Congress trades ----------------------------------------------------------------------------------------

TRADE_INSERT = """
INSERT INTO congress_trades (doc_id, chamber, member, party, district, ticker, asset, kind, tx_type, tx_date,
                             notified, filed, amount_low, amount_high)
VALUES (%(doc_id)s, %(chamber)s, %(member)s, %(party)s, %(district)s, %(ticker)s, %(asset)s, %(kind)s, %(tx_type)s,
        %(tx_date)s, %(notified)s, %(filed)s, %(amount_low)s, %(amount_high)s)
"""
TRADE_SELECT = """
SELECT doc_id, chamber, member, party, district, ticker, asset, kind, tx_type, tx_date, notified, filed,
       amount_low, amount_high
FROM congress_trades WHERE ticker = %s AND tx_date >= %s AND tx_date <= current_date ORDER BY tx_date DESC, member
"""


def congress_known_docs() -> set[str]:
    with connect() as conn:
        return {r[0] for r in conn.execute("SELECT doc_id FROM congress_filings").fetchall()}


def save_congress_filing(filing: dict, status: str, trades: list[dict]) -> None:
    """Store one disclosure and its trades in one transaction, replacing any earlier copy."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM congress_filings WHERE doc_id = %s", (filing["doc_id"],))
        cur.execute(
            "INSERT INTO congress_filings (doc_id, chamber, member, filed, status, trades) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (filing["doc_id"], filing["chamber"], filing["member"], filing["filed"], status, len(trades)),
        )
        cur.executemany(TRADE_INSERT, trades)


def congress_trades(ticker: str, since) -> list[dict]:
    with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(TRADE_SELECT, (ticker, since))
        return cur.fetchall()


def congress_coverage() -> dict:
    """How many filings were read, and how many were scanned paper that could not be."""
    with connect() as conn:
        rows = conn.execute("SELECT status, count(*), min(filed), max(filed) FROM congress_filings GROUP BY status")
        return {s: {"filings": n, "first": a, "last": b} for s, n, a, b in rows.fetchall()}


# ---- 13F holdings -------------------------------------------------------------------------------------------


def replace_cusip_map(rows: list[tuple[str, str, str]]) -> None:
    """Swap the whole CUSIP -> (ticker, name) map in one transaction."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM cusip_tickers")
        cur.executemany("INSERT INTO cusip_tickers (cusip, ticker, name) VALUES (%s, %s, %s)", rows)


def cusip_map() -> dict[str, str]:
    with connect() as conn:
        return dict(conn.execute("SELECT cusip, ticker FROM cusip_tickers").fetchall())


def drop_bad_holdings(period) -> int:
    """Delete positions whose implied price (value / shares) is more than 2x away from the median for that stock.

    Some filers type shares into the value column or report in thousands; one such line can claim more shares than
    the company has. Returns the number of rows removed.
    """
    with connect() as conn:
        # values reported in thousands (the pre-2023 rule) are about 1000x too small: fix those instead of dropping
        conn.execute(
            """
            WITH med AS (
                SELECT cusip, percentile_cont(0.5) WITHIN GROUP (ORDER BY value::float8 / shares) AS px
                FROM holdings_13f WHERE period = %(p)s AND shares > 0 AND value > 0 GROUP BY cusip
            )
            UPDATE holdings_13f h SET value = h.value * 1000 FROM med
            WHERE h.period = %(p)s AND h.cusip = med.cusip AND h.shares > 0 AND h.value > 0
              AND h.value::float8 * 1000 / h.shares BETWEEN med.px / 2 AND med.px * 2
            """,
            {"p": period},
        )
        cur = conn.execute(
            """
            WITH med AS (
                SELECT cusip, percentile_cont(0.5) WITHIN GROUP (ORDER BY value::float8 / shares) AS px
                FROM holdings_13f WHERE period = %(p)s AND shares > 0 AND value > 0 GROUP BY cusip
            )
            DELETE FROM holdings_13f h USING med
            WHERE h.period = %(p)s AND h.cusip = med.cusip
              AND (h.shares <= 0 OR h.value <= 0 OR h.value::float8 / h.shares NOT BETWEEN med.px / 2 AND med.px * 2)
            """,
            {"p": period},
        )
        return cur.rowcount


def holdings_periods() -> list:
    """Report dates loaded, newest first."""
    with connect() as conn:
        return [r[0] for r in conn.execute("SELECT DISTINCT period FROM holdings_13f ORDER BY period DESC").fetchall()]


def holders(ticker: str, period, prev_period, limit: int) -> dict | None:
    """Largest 13F holders of a ticker for one report date, with each one's shares a quarter earlier."""
    with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cusips = [r["cusip"] for r in cur.execute("SELECT cusip FROM cusip_tickers WHERE ticker = %s", (ticker,))]
        if not cusips:
            return None
        totals = {}
        for p in (period, prev_period):
            cur.execute(
                "SELECT count(DISTINCT cik) AS holders, coalesce(sum(shares), 0) AS shares, "
                "coalesce(sum(value), 0) AS value FROM holdings_13f WHERE period = %s AND cusip = ANY(%s)",
                (p, cusips),
            )
            totals[p] = cur.fetchone()
        cur.execute(
            """
            SELECT cur.cik, cur.filer, cur.shares, cur.value, prev.shares AS prev_shares
            FROM (SELECT cik, max(filer) AS filer, sum(shares) AS shares, sum(value) AS value
                  FROM holdings_13f WHERE period = %s AND cusip = ANY(%s) GROUP BY cik) cur
            LEFT JOIN (SELECT cik, sum(shares) AS shares
                       FROM holdings_13f WHERE period = %s AND cusip = ANY(%s) GROUP BY cik) prev USING (cik)
            ORDER BY cur.shares DESC LIMIT %s
            """,
            (period, cusips, prev_period, cusips, limit),
        )
        return {"totals": totals, "top": cur.fetchall()}


EM_COLS = ("symbol", "as_of", "price", "base_var1", "base_var5", "k", "lm68", "lm95", "lm5_68", "lm5_95", "model")
EM_SELECT = """
SELECT symbol, as_of, price, base_var1, base_var5, k, lm68, lm95, lm5_68, lm5_95, model
FROM expected_moves WHERE symbol = ANY(%s)
"""
EM_UPSERT = """
INSERT INTO expected_moves (symbol, as_of, price, base_var1, base_var5, k, lm68, lm95, lm5_68, lm5_95, model)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (symbol) DO UPDATE SET as_of = EXCLUDED.as_of, price = EXCLUDED.price, base_var1 = EXCLUDED.base_var1,
    base_var5 = EXCLUDED.base_var5, k = EXCLUDED.k, lm68 = EXCLUDED.lm68, lm95 = EXCLUDED.lm95,
    lm5_68 = EXCLUDED.lm5_68, lm5_95 = EXCLUDED.lm5_95, model = EXCLUDED.model, updated = now()
"""


def expected_moves(symbols: list[str]) -> dict[str, dict]:
    """Stored expected-move rows by symbol (missing symbols are simply absent)."""
    if not symbols:
        return {}
    with connect() as conn:
        rows = conn.execute(EM_SELECT, (symbols,)).fetchall()
    return {r[0]: dict(zip(EM_COLS, r, strict=True)) for r in rows}


def save_expected_moves(rows: list[dict]) -> None:
    with connect() as conn, conn.cursor() as cur:
        cur.executemany(EM_UPSERT, [tuple(r[c] for c in EM_COLS) for r in rows])
