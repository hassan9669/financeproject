from datetime import date

import pandas as pd
import pytest

from backend.providers.base import PRICE_COLUMNS, DataProvider
from backend.providers.calendar import last_finished_session
from tests.conftest import FakeProvider


def test_the_contract_cannot_be_used_directly():
    with pytest.raises(TypeError):
        DataProvider()


def test_a_fake_provider_keeps_the_contract():
    assert list(FakeProvider().daily("ANY", date(2024, 1, 1), date(2024, 12, 31)).columns) == PRICE_COLUMNS


def test_last_finished_session_respects_the_closing_bell():
    before_close = pd.Timestamp("2024-07-03 12:00", tz="America/New_York")  # early-close day, 13:00 bell
    after_close = pd.Timestamp("2024-07-03 13:30", tz="America/New_York")
    assert str(last_finished_session(before_close)) == "2024-07-02"
    assert str(last_finished_session(after_close)) == "2024-07-03"


@pytest.mark.network
def test_alpaca_keeps_the_contract():
    from datetime import date

    from backend.providers.alpaca import AlpacaProvider

    p = AlpacaProvider()
    df = p.daily("BRK-B", date(2024, 1, 1), last_finished_session())
    assert list(df.columns) == PRICE_COLUMNS
    assert not df.isna().any().any()
    assert df.index.is_monotonic_increasing and df.index.tz is None
    assert len(df) > 200
    assert p.daily("ZZZZZZ", date(2024, 1, 1), date(2024, 2, 1)).empty
    assert p.snapshot("AAPL")["price"] > 0
