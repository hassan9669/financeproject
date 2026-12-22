"""The only data door for research/program. Holdout rows (2025-07-01 onward) are filtered out at read or request time,
so they never reach a test. HOLDOUT_OPEN changes only after Hassan says "open the holdout"."""

import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds

from research.common import NYSE, SESSION_MINUTES, Minutes

HOLDOUT_START = pd.Timestamp("2025-07-01")
HOLDOUT_OPEN = True  # opened 2026-12-22 on Hassan's word
PERIODS = {
    "disc": (pd.Timestamp("2017-01-01"), pd.Timestamp("2021-12-31")),
    "val": (pd.Timestamp("2022-01-01"), pd.Timestamp("2025-06-30")),
}


class HoldoutLocked(RuntimeError):
    pass


def check_end(end=None) -> pd.Timestamp:
    """Last allowed date (inclusive). Asking for anything in the holdout raises."""
    last = HOLDOUT_START - pd.Timedelta(days=1)
    if end is None:
        return pd.Timestamp.today().normalize() if HOLDOUT_OPEN else last
    end = pd.Timestamp(end)
    if end > last and not HOLDOUT_OPEN:
        raise HoldoutLocked(f"{end.date()} is in the locked holdout (from {HOLDOUT_START.date()})")
    return end


def assert_clean(dates) -> None:
    if len(dates) and pd.Timestamp(pd.DatetimeIndex(dates).max()).normalize() > check_end():
        raise HoldoutLocked("holdout rows reached a test")


def read_parquet(files, col: str, columns=None, start=None, end=None, isin=None) -> pd.DataFrame:
    """Read parquet with the date limit pushed into the scan. `col` is the date or timestamp column; `isin` is an
    optional (column, values) filter."""
    stop = check_end(end) + pd.Timedelta(days=1)
    d = ds.dataset([str(f) for f in files], format="parquet")
    typ = d.schema.field(col).type

    def lit(x):
        if pa.types.is_string(typ) or pa.types.is_large_string(typ):
            return pa.scalar(x.strftime("%Y-%m-%d"), typ)
        if pa.types.is_timestamp(typ) and typ.tz:
            return pa.scalar(x.tz_localize("America/New_York"), typ)
        return pa.scalar(x.date() if pa.types.is_date(typ) else x.to_pydatetime(), typ)

    flt = ds.field(col) < lit(stop)
    if start is not None:
        flt &= ds.field(col) >= lit(pd.Timestamp(start))
    if isin is not None:
        flt &= ds.field(isin[0]).isin(list(isin[1]))
    return d.to_table(columns=columns, filter=flt).to_pandas()


def load_minutes(sym: str, end=None) -> Minutes:
    """Holdout-safe version of research.common.load_minutes."""
    df = read_parquet(sorted(Path("clean_data").glob(f"{sym}_*.parquet")), "date", end=end).sort_values("t")
    df = df[df.groupby("date")["t"].transform("size") == SESSION_MINUTES]
    arr = {k: df[k].to_numpy().reshape(-1, SESSION_MINUTES) for k in ["o", "h", "l", "c", "v", "vw"]}
    dates = pd.to_datetime(df["date"].to_numpy()[::SESSION_MINUTES])
    assert_clean(dates)
    valid = NYSE.valid_days(dates.min(), dates.max()).tz_localize(None)
    return Minutes(dates=dates, consecutive=np.r_[False, np.diff(valid.get_indexer(dates)) == 1], **arr)


def load_vix(start="2009-01-01", end=None) -> pd.Series:
    """Daily VIX close from Yahoo (FRED refuses automated requests), requested only up to the last allowed date."""
    return load_daily_yahoo("^VIX", start=start, end=end)["Close"].rename("vix")


def load_daily_yahoo(ticker: str, start="1993-01-01", end=None) -> pd.DataFrame:
    """Adjusted daily OHLCV, requested only up to the last allowed date."""
    import yfinance as yf

    stop = check_end(end) + pd.Timedelta(days=1)  # yfinance's end is exclusive
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        df = yf.download(ticker, start=start, end=str(stop.date()), auto_adjust=True, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.index = pd.to_datetime(df.index).tz_localize(None)
    assert_clean(df.index)
    return df[["Open", "High", "Low", "Close", "Volume"]].dropna()
