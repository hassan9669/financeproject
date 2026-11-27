"""After each close: add the new session's bars for every stock, then recompute every stock's expected move.

This is what makes the model self-correcting: each run judges yesterday's forecast against what happened, updates the
stock's corrections (backend/vol/selfcorrect.py) and stores the next forecast (backend/vol/precompute.py). The site
then reads the table instead of fitting a model and calling Alpaca on every page view.

    python -m data_tools.daily_update              # bars, then forecasts
    python -m data_tools.daily_update --skip-bars  # forecasts only

Run once a day, 20 minutes or more after the close (for example Windows Task Scheduler at 16:30 New York time).
A missed day is fine: the next run fills the bars and replays the missed sessions.
"""

import argparse
import time
from datetime import timedelta

import httpx
import pandas as pd

from backend import db
from backend.config import alpaca_keys
from backend.providers.alpaca import alpaca_symbol
from backend.providers.cached import ADJUST_TOLERANCE
from backend.providers.calendar import last_finished_session
from backend.vol.precompute import forecast_symbol
from data_tools.download_daily_all import BATCH, MIN_GAP, START, Throttle, fetch, frame, listed

LOOKBACK = timedelta(days=10)  # re-fetched each run: fills missed days and reveals re-adjusted history
CHUNK = 150  # stocks per database read when forecasting


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def latest_stored() -> dict[str, tuple]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT DISTINCT ON (symbol) symbol, date, close FROM daily_prices ORDER BY symbol, date DESC"
        ).fetchall()
    return {s: (d, c) for s, d, c in rows}


def update_bars(end) -> None:
    have = latest_stored()
    new = [t for t in listed() if t not in have]
    key, secret = alpaca_keys()
    client = httpx.Client(headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}, timeout=60)
    throttle = Throttle(MIN_GAP)
    stored = sorted(have)
    reseed, added = list(new), 0
    for i in range(0, len(stored), BATCH):
        batch = stored[i : i + BATCH]
        by_alpaca = {alpaca_symbol(t): t for t in batch}
        for alp, bars in fetch(client, throttle, batch, start=end - LOOKBACK).items():
            sym = by_alpaca.get(alp)
            if not sym or not bars:
                continue
            df = frame(bars, end)
            last_day, last_close = have[sym]
            overlap = df[df.index.date == last_day]
            if not overlap.empty and abs(overlap["Close"].iloc[0] / last_close - 1) > ADJUST_TOLERANCE:
                reseed.append(sym)  # a split or dividend re-adjusted the old prices: reload the whole history
                continue
            fresh = df[df.index.date > last_day]
            if not fresh.empty:
                db.save_history(sym, fresh)
                added += 1
    log(f"bars: {added:,} stocks updated, {len(reseed):,} to reload in full ({len(new):,} new listings)")
    for i in range(0, len(reseed), BATCH):
        batch = reseed[i : i + BATCH]
        by_alpaca = {alpaca_symbol(t): t for t in batch}
        for alp, bars in fetch(client, throttle, batch, start=START).items():
            sym = by_alpaca.get(alp)
            if sym and bars and not (df := frame(bars, end)).empty:
                db.replace_history(sym, df)


def histories(symbols: list[str]) -> dict[str, pd.DataFrame]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT symbol, date, open, high, low, close, volume FROM daily_prices WHERE symbol = ANY(%s) "
            "ORDER BY symbol, date",
            (symbols,),
        ).fetchall()
    df = pd.DataFrame(rows, columns=["symbol", "Date", "Open", "High", "Low", "Close", "Volume"])
    df["Date"] = pd.to_datetime(df["Date"])
    out = {}
    for sym, g in df.groupby("symbol", sort=False):
        h = g.drop(columns="symbol").set_index("Date").astype(float)
        out[sym] = h[(h[["Open", "High", "Low", "Close"]] > 0).all(axis=1) & (h["High"] >= h["Low"])]
    return out


def update_forecasts(end) -> None:
    with db.connect() as conn:
        symbols = [r[0] for r in conn.execute("SELECT symbol FROM daily_prices WHERE date = %s", (end,)).fetchall()]
    log(f"forecasts: {len(symbols):,} stocks traded on {end}")
    done = skipped = 0
    for i in range(0, len(symbols), CHUNK):
        chunk = symbols[i : i + CHUNK]
        rows = db.expected_moves(chunk)
        out = []
        for sym, prices in histories(chunk).items():
            row = rows.get(sym)
            if row and row["as_of"] >= end and row["lm5_68"] is not None:
                continue  # already up to date (a row without 5-day state is re-warmed)
            try:
                new = forecast_symbol(sym, prices, row)
            except (ValueError, ArithmeticError, KeyError):
                new = None
            if new:
                out.append(new)
            else:
                skipped += 1
        db.save_expected_moves(out)
        done += len(out)
        if (i // CHUNK) % 10 == 0:
            log(f"  {min(i + CHUNK, len(symbols)):,}/{len(symbols):,} stocks")
    log(f"forecasts: {done:,} stored, {skipped:,} with too little history")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-bars", action="store_true")
    args = ap.parse_args()
    db.init_schema()
    end = last_finished_session(settle=pd.Timedelta(minutes=20))
    if not args.skip_bars:
        update_bars(end)
    update_forecasts(end)
    db.close_pool()


if __name__ == "__main__":
    main()
