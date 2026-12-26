"""Tables of the public edition, all prefixed pub_, filled by data_tools/public_update.py."""

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from backend import db

SCHEMA = """
CREATE TABLE IF NOT EXISTS pub_files (name text PRIMARY KEY, loaded timestamptz NOT NULL DEFAULT now());
-- one row per stock: every SEC close, oldest first, restated for splits
CREATE TABLE IF NOT EXISTS pub_closes (
    symbol text PRIMARY KEY,
    dates date[] NOT NULL,
    closes real[] NOT NULL,
    last_raw double precision NOT NULL,  -- as traded, to spot a split when the next file is added
    last_cusip text NOT NULL
);
CREATE TABLE IF NOT EXISTS pub_moves (
    symbol text PRIMARY KEY,
    as_of date NOT NULL,
    close double precision NOT NULL,
    move1 double precision NOT NULL,
    move5 double precision NOT NULL,
    move21 double precision NOT NULL,
    high52 double precision NOT NULL,
    low52 double precision NOT NULL
);
CREATE TABLE IF NOT EXISTS pub_cusips (cusip text PRIMARY KEY, symbol text NOT NULL);
CREATE INDEX IF NOT EXISTS pub_cusips_symbol ON pub_cusips (symbol);
CREATE TABLE IF NOT EXISTS pub_members (
    index_name text NOT NULL,
    symbol text NOT NULL,
    weight double precision,
    fund text NOT NULL,
    as_of date NOT NULL,
    PRIMARY KEY (index_name, symbol)
);
CREATE INDEX IF NOT EXISTS pub_members_symbol ON pub_members (symbol);
CREATE TABLE IF NOT EXISTS pub_companies (
    cik bigint PRIMARY KEY,
    symbol text NOT NULL,
    sic2 text,
    seen text,               -- newest 10-K, 10-Q or 8-K already processed
    next_report date,
    next_timing text,
    changes jsonb,           -- recent year-on-year changes, for the industry medians
    outlook jsonb,           -- the forecast for the next quarter and how earlier ones turned out
    updated timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS pub_companies_symbol ON pub_companies (symbol);
CREATE TABLE IF NOT EXISTS pub_insider_buys (
    accession text NOT NULL,
    line integer NOT NULL,
    symbol text NOT NULL,
    insider text NOT NULL,
    role text,
    traded date,
    filed date NOT NULL,
    shares double precision NOT NULL,
    price double precision NOT NULL,
    value double precision NOT NULL,
    url text NOT NULL,
    PRIMARY KEY (accession, line)
);
CREATE INDEX IF NOT EXISTS pub_insider_buys_filed ON pub_insider_buys (filed);
CREATE TABLE IF NOT EXISTS pub_news (
    url text PRIMARY KEY,
    symbol text NOT NULL,
    title text NOT NULL,
    outlet text NOT NULL,
    seen timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS pub_news_symbol ON pub_news (symbol, seen);
CREATE INDEX IF NOT EXISTS pub_news_seen ON pub_news (seen);
CREATE TABLE IF NOT EXISTS pub_holders (symbol text PRIMARY KEY, payload jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS pub_status (
    step text PRIMARY KEY,
    ok boolean NOT NULL,
    note text,
    ran_at timestamptz NOT NULL DEFAULT now(),
    last_ok timestamptz
);
"""


def init_schema() -> None:
    with db.connect() as conn:
        conn.execute(SCHEMA)


def key(symbol: str) -> str:
    """One spelling for lookups: BRK-B, BRK.B and the SEC price files' BRKB are the same stock."""
    return symbol.strip().upper().replace("-", "").replace(".", "")


def rows(sql: str, params: tuple = ()) -> list[dict]:
    with db.connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params).fetchall()


def one(sql: str, params: tuple = ()) -> dict | None:
    found = rows(sql, params)
    return found[0] if found else None


def many(sql: str, params: list[tuple]) -> None:
    with db.connect() as conn, conn.cursor() as cur:
        cur.executemany(sql, params)


def swap(delete: str, delete_params: tuple, insert: str, params: list[tuple]) -> None:
    """Delete and insert in one transaction, so readers never see the gap."""
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute(delete, delete_params)
        cur.executemany(insert, params)


def record_step(step: str, ok: bool, note: str) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO pub_status (step, ok, note, last_ok) VALUES (%s, %s, %s, CASE WHEN %s THEN now() END) "
            "ON CONFLICT (step) DO UPDATE SET ok = EXCLUDED.ok, note = EXCLUDED.note, ran_at = now(), "
            "last_ok = coalesce(EXCLUDED.last_ok, pub_status.last_ok)",
            (step, ok, note[:500], ok),
        )


__all__ = ["Jsonb", "init_schema", "key", "many", "one", "record_step", "rows", "swap"]
