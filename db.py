import os
import psycopg
import pandas as pd
from dotenv import load_dotenv

load_dotenv()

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
"""


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"])


def init_schema():
    with connect() as conn:
        conn.execute(SCHEMA)


def latest_date(symbol):
    with connect() as conn:
        row = conn.execute("SELECT max(date) FROM daily_prices WHERE symbol = %s", (symbol,)).fetchone()
    return row[0]


def save_history(symbol, df):
    rows = [(symbol, d.date(), float(o), float(h), float(l), float(c), int(v))
            for d, o, h, l, c, v in zip(df.index, df["Open"], df["High"], df["Low"], df["Close"], df["Volume"])]
    with connect() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO daily_prices (symbol, date, open, high, low, close, volume)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (symbol, date) DO UPDATE SET
                   open = EXCLUDED.open, high = EXCLUDED.high, low = EXCLUDED.low,
                   close = EXCLUDED.close, volume = EXCLUDED.volume""",
                rows,
            )


def load_history(symbol, start):
    with connect() as conn:
        rows = conn.execute(
            "SELECT date, open, high, low, close, volume FROM daily_prices "
            "WHERE symbol = %s AND date >= %s ORDER BY date",
            (symbol, pd.Timestamp(start).date()),
        ).fetchall()
    df = pd.DataFrame(rows, columns=["Date", "Open", "High", "Low", "Close", "Volume"])
    df.index = pd.to_datetime(df.pop("Date"))
    return df