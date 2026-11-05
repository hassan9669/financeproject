"""Postgres storage for daily prices, behind a shared connection pool."""

from contextlib import AbstractContextManager

import pandas as pd
import psycopg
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


def cache_put(key: str, value, ttl_seconds: float) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO kv_cache (key, value, expires_at) VALUES (%s, %s, now() + make_interval(secs => %s)) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, expires_at = EXCLUDED.expires_at",
            (key, Jsonb(value), ttl_seconds),
        )
