import pandas as pd
import pytest
from providers.base import DataProvider
from providers.yahoo import YahooProvider


class FakeProvider(DataProvider):
    """A pretend data source: the site's code should work with this as well."""

    def history(self, ticker, start="2015-01-01"):
        idx = pd.date_range("2024-01-01", periods=5, freq="B")
        return pd.DataFrame({"Open": 1.0, "High": 2.0, "Low": 0.5, "Close": 1.5, "Volume": 100}, index=idx)


def test_the_contract_cannot_be_used_directly():
    with pytest.raises(TypeError):
        DataProvider()


def test_a_fake_provider_keeps_the_contract():
    df = FakeProvider().history("ANY")
    assert list(df.columns) == ["Open", "High", "Low", "Close", "Volume"]


def test_yahoo_keeps_the_contract():          # needs internet
    df = YahooProvider().history("SPY", start="2024-01-01")
    assert list(df.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert not df.isna().any().any()
    assert df.index.is_monotonic_increasing
    assert df.index.tz is None
    now = pd.Timestamp.now(tz="America/New_York")
    assert not (df.index[-1].date() == now.date() and now.hour < 16)     # no unfinished bar
    assert len(df) > 200