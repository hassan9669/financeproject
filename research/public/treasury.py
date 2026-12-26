"""Daily 10-year Treasury yields from the US Treasury (public domain), cached in research/.cache/public/."""

import io

import httpx
import pandas as pd

from research.public import xbrl

URL = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all"
OUT = xbrl.CACHE / "treasury10.parquet"


def ten_year() -> pd.Series:
    if OUT.exists():
        return pd.read_parquet(OUT)["y10"]
    parts = []
    for y in range(2016, 2027):
        query = {"type": "daily_treasury_yield_curve", "field_tdr_date_value": y, "_format": "csv"}
        r = httpx.get(URL.format(y=y), params=query, timeout=60, follow_redirects=True,
                      headers={"User-Agent": "Mozilla/5.0"})  # fmt: skip
        r.raise_for_status()
        parts.append(pd.read_csv(io.StringIO(r.text), usecols=["Date", "10 Yr"]))
    df = pd.concat(parts)
    s = pd.Series(df["10 Yr"].to_numpy(float), index=pd.to_datetime(df["Date"]), name="y10").sort_index().dropna()
    s.to_frame().to_parquet(OUT)
    return s


if __name__ == "__main__":
    y = ten_year()
    print(f"{len(y):,} days, {y.index[0].date()} to {y.index[-1].date()}")
