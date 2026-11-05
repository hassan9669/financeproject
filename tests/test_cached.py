import pandas as pd
import pytest

from backend.providers import cached
from backend.providers.cached import CachedProvider
from backend.providers.calendar import last_finished_session
from tests.conftest import FakeProvider, MemoryDB

SYM = "ZZTEST"


@pytest.fixture
def mem(monkeypatch):
    m = MemoryDB()
    for name in ("load_history", "save_history", "replace_history"):
        monkeypatch.setattr(cached.db, name, getattr(m, name))
    return m


def target():
    return last_finished_session(settle=cached.SETTLE)


def test_new_ticker_is_seeded_once_with_only_the_seed_window(mem):
    inner = FakeProvider(end=target())
    p = CachedProvider(inner)
    first, second = p.daily(SYM), p.daily(SYM)
    assert len(inner.calls) == 1
    start, end = inner.calls[0]
    assert end == target()
    assert start >= (pd.Timestamp(target()) - pd.DateOffset(years=cached.SEED_YEARS)).date()
    assert first.equals(second)


def test_stale_data_fetches_only_the_missing_sessions(mem):
    inner = FakeProvider(end=target())
    full = inner.prices
    mem.replace_history(SYM, full.iloc[:-5])  # stored data ends 5 sessions early
    out = CachedProvider(inner).daily(SYM)
    assert inner.calls == [(full.index[-6].date(), target())]  # from the last stored day, not from scratch
    assert out.index[-1].date() == target()
    assert len(mem.data[SYM]) == len(full)


def test_a_split_triggers_a_full_reseed(mem):
    inner = FakeProvider(end=target())
    mem.replace_history(SYM, inner.prices.iloc[:-5])
    inner.scale = 0.25  # 4-for-1 split: the provider now reports every old price divided by 4
    out = CachedProvider(inner).daily(SYM)
    assert len(inner.calls) == 2  # the incremental probe, then the reseed
    assert out.index[-1].date() == target()
    assert out["Close"].iloc[-1] == pytest.approx(inner.prices["Close"].iloc[-1] * 0.25)
    assert mem.data[SYM]["Close"].iloc[0] == pytest.approx(out["Close"].iloc[0])


def test_unknown_ticker_is_empty_and_stores_nothing(mem):
    out = CachedProvider(FakeProvider(known=False)).daily("NOPE")
    assert out.empty and "NOPE" not in mem.data


def test_snapshot_is_cached_briefly():
    class Counting(FakeProvider):
        n = 0

        def snapshot(self, ticker):
            self.n += 1
            return super().snapshot(ticker)

    inner = Counting()
    p = CachedProvider(inner)
    p.snapshot("AAPL"), p.snapshot("aapl")
    assert inner.n == 1
