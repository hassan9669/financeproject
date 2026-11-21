"""Shared data loading and statistics for the research scripts. Run scripts from the project root:

    python -m research.volatility.forecast_comparison
"""
import os
import time
import warnings
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd
import pandas_market_calendars as mcal
import statsmodels.api as sm

DATA_DIR = Path("clean_data")
FIGURES_DIR = Path("research/figures")
SYMBOLS = ("SPY", "QQQ")
SESSION_MINUTES = 390
NYSE = mcal.get_calendar("NYSE")

# Research protocol (see research/README.md)
DISCOVERY = (2017, 2021)
VALIDATION = (2022, 2026)
T_CRIT = 3.0

GK_K = 2 * np.log(2) - 1        # Garman-Klass close-open coefficient


@dataclass(frozen=True)
class Minutes:
    """Regular-session 1-minute bars, one row per full 390-minute day. Arrays are (n_days, 390)."""
    dates: pd.DatetimeIndex
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    v: np.ndarray
    vw: np.ndarray
    consecutive: np.ndarray     # True where the previous row is the immediately preceding NYSE session

    @property
    def years(self) -> np.ndarray:
        return np.asarray(self.dates.year)

    def bars(self, minutes: int) -> "Bars":
        """Aggregate into `minutes`-wide bars (5 -> 78 bars a day)."""
        n, nb = len(self.o), SESSION_MINUTES // minutes
        blk = lambda a: a.reshape(n, nb, minutes)
        return Bars(O=self.o[:, ::minutes], H=blk(self.h).max(2), L=blk(self.l).min(2),
                    C=self.c[:, minutes - 1::minutes], V=blk(self.v).sum(2), minutes=minutes)


@dataclass(frozen=True)
class Bars:
    O: np.ndarray
    H: np.ndarray
    L: np.ndarray
    C: np.ndarray
    V: np.ndarray
    minutes: int


@cache
def load_minutes(sym: str) -> Minutes:
    files = sorted(DATA_DIR.glob(f"{sym}_*.parquet"))
    if not files:
        raise FileNotFoundError(f"no {sym}_*.parquet files in {DATA_DIR}/ (run data_tools/fetch_data.py first)")
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True).sort_values("t")
    df = df[df.groupby("date")["t"].transform("size") == SESSION_MINUTES]       # drop early closes and gappy days
    arr = {k: df[k].to_numpy().reshape(-1, SESSION_MINUTES) for k in ["o", "h", "l", "c", "v", "vw"]}
    dates = pd.to_datetime(df["date"].to_numpy()[::SESSION_MINUTES])
    valid = NYSE.valid_days(dates.min(), dates.max()).tz_localize(None)
    consecutive = np.r_[False, np.diff(valid.get_indexer(dates)) == 1]
    return Minutes(dates=dates, consecutive=consecutive, **arr)


def load_daily_yahoo(ticker: str, start: str = "1993-01-01", volume: bool = False) -> pd.DataFrame:
    """Adjusted daily OHLC (and Volume if asked) from Yahoo, finished sessions only."""
    import yfinance as yf

    from backend.providers.calendar import last_finished_session
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")                  # yfinance emits pandas deprecation noise
        df = yf.download(ticker, start=start, auto_adjust=True, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df[["Open", "High", "Low", "Close"] + (["Volume"] if volume else [])].dropna()
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df[df.index.date <= last_finished_session()]


@cache
def load_vix() -> pd.DataFrame:
    """Daily VIX close from FRED, columns [date, vix]."""
    vix = pd.read_csv("https://fred.stlouisfed.org/graph/fredgraph.csv?id=VIXCLS", na_values=".")
    vix.columns = ["date", "vix"]
    vix["date"] = pd.to_datetime(vix["date"]).astype("datetime64[ns]")
    return vix.dropna().sort_values("date").reset_index(drop=True)


def tstat(x) -> float:
    """One-sample t-statistic of the mean, ignoring NaNs."""
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) < 3 or x.std(ddof=1) == 0:
        return np.nan
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))


def hac_tstat(x, maxlags: int = 5) -> float:
    """t-statistic of the mean with Newey-West standard errors (for overlapping or autocorrelated series)."""
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    m = sm.OLS(x, np.ones(len(x))).fit(cov_type="HAC", cov_kwds={"maxlags": maxlags})
    return float(m.tvalues[0])


def nearest_by_vol(pool: np.ndarray, vol: np.ndarray, day: int, n: int) -> np.ndarray:
    """Volatility-matched controls: the `n` days in `pool` whose trailing volatility is closest to `day`'s, in logs.

    Callers build `pool` with the other matching constraints (same year, not a signal day, same entry minute...).
    """
    gap = np.abs(np.log(np.maximum(vol[pool], 1e-6)) - np.log(max(vol[day], 1e-6)))
    return pool[np.argsort(gap)[:n]]


def verdict(passed: bool) -> str:
    return "PASS" if passed else "FAIL"


def pre_hour_vol(c1: np.ndarray, m0: int) -> np.ndarray:
    """Volatility of the hour before minute `m0`, for every day: RMS of 1-minute log returns, in bps."""
    lo = max(1, m0 - 60)
    r = np.log(c1[:, lo:m0] / c1[:, lo - 1:m0 - 1])
    return np.sqrt((r ** 2).mean(1)) * 1e4


# Scheduled FOMC announcement days (second meeting day), from federalreserve.gov
FOMC_DATES = pd.to_datetime([
    "2017-02-01","2017-03-15","2017-05-03","2017-06-14","2017-07-26","2017-09-20","2017-11-01","2017-12-13",
    "2018-01-31","2018-03-21","2018-05-02","2018-06-13","2018-08-01","2018-09-26","2018-11-08","2018-12-19",
    "2019-01-30","2019-03-20","2019-05-01","2019-06-19","2019-07-31","2019-09-18","2019-10-30","2019-12-11",
    "2020-01-29","2020-04-29","2020-06-10","2020-07-29","2020-09-16","2020-11-05","2020-12-16",
    "2021-01-27","2021-03-17","2021-04-28","2021-06-16","2021-07-28","2021-09-22","2021-11-03","2021-12-15",
    "2022-01-26","2022-03-16","2022-05-04","2022-06-15","2022-07-27","2022-09-21","2022-11-02","2022-12-14",
    "2023-02-01","2023-03-22","2023-05-03","2023-06-14","2023-07-26","2023-09-20","2023-11-01","2023-12-13",
    "2024-01-31","2024-03-20","2024-05-01","2024-06-12","2024-07-31","2024-09-18","2024-11-07","2024-12-18",
    "2025-01-29","2025-03-19","2025-05-07","2025-06-18","2025-07-30","2025-09-17","2025-10-29","2025-12-10",
    "2026-01-28","2026-03-18","2026-04-29","2026-06-17","2026-07-29","2026-09-16","2026-10-28"])


# The SEC asks automated clients to identify themselves: set SEC_USER_AGENT="Your Name your@email" in .env
SEC_HEADERS = {"User-Agent": os.environ.get("SEC_USER_AGENT", "expected-move-research research@example.com")}


def sec_earnings_releases(cik: int) -> tuple[str, pd.Series]:
    """Company name and US/Eastern acceptance times of its earnings 8-Ks (item 2.02), from SEC EDGAR."""
    import requests
    get = lambda url: requests.get(url, headers=SEC_HEADERS, timeout=30).json()
    js = get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
    frames = [pd.DataFrame(js["filings"]["recent"])]
    for extra in js["filings"].get("files", []):
        time.sleep(0.2)                                               # stay well under the SEC's rate limit
        frames.append(pd.DataFrame(get("https://data.sec.gov/submissions/" + extra["name"])))
    fl = pd.concat(frames, ignore_index=True)
    fl = fl[(fl["form"] == "8-K") & fl["items"].fillna("").str.contains("2.02")]
    # acceptanceDateTime is always UTC (JPM's 6:30am ET releases read 10:30Z, Apple's 4:30pm ET ones 20:30Z). An earlier
    # version converted only when the median hour was after 18:00, which left pre-market reporters in UTC.
    ts = pd.to_datetime(fl["acceptanceDateTime"].str[:19])
    ts = ts.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None)
    return js.get("name", ""), ts


def alpaca_daily_closes(symbols: list[str], start: str, end: str) -> pd.DataFrame:
    """Split- and dividend-adjusted daily closes from Alpaca (needs ALPACA_API_KEY / ALPACA_API_SECRET)."""
    import requests
    from dotenv import load_dotenv
    load_dotenv()
    headers = {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"], "APCA-API-SECRET-KEY": os.environ["ALPACA_API_SECRET"]}
    # Alpaca reads a bare date as the END of that day, and the free plan refuses SIP data from the last 15 minutes
    # (it answers 403 with no bars). So a bare date becomes midnight UTC, and any end is capped at 20 minutes ago.
    end_ts = pd.Timestamp(end, tz="UTC") if len(end) <= 10 else pd.Timestamp(end).tz_convert("UTC")
    end_ts = min(end_ts, pd.Timestamp.now(tz="UTC") - pd.Timedelta(minutes=20))
    params = {"symbols": ",".join(symbols), "timeframe": "1Day", "start": start,
              "end": end_ts.strftime("%Y-%m-%dT%H:%M:%SZ"), "adjustment": "all", "feed": "sip", "limit": 10000}
    bars = {s: [] for s in symbols}
    while True:
        r = requests.get("https://data.alpaca.markets/v2/stocks/bars", headers=headers, params=params, timeout=60)
        r.raise_for_status()  # an error used to come back as an empty table
        js = r.json()
        for s, b in js.get("bars", {}).items():
            bars[s] += b
        if not js.get("next_page_token"):
            break
        params["page_token"] = js["next_page_token"]
    day = lambda t: pd.Timestamp(t).tz_convert("America/New_York").normalize().tz_localize(None)
    return pd.DataFrame({s: pd.Series({day(x["t"]): x["c"] for x in b}) for s, b in bars.items()}).sort_index().dropna()
