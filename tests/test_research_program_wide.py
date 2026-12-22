"""T9 to T31 and TV1 to TV4 on made-up data: timing, planted effects versus noise, and the two-family BH rule."""

import numpy as np
import pandas as pd
import pytest

from research.common import tstat
from research.program import etfs, ledger, stocks, vol_forecast


def made_up(n=400, k=120, seed=0):
    rng = np.random.default_rng(seed)
    r = rng.standard_normal((n, k)) * 0.02
    c = 50 * np.exp(np.cumsum(r, 0))
    o = np.vstack([c[:1], c[:-1]]) * np.exp(rng.standard_normal((n, k)) * 0.002)
    dv = np.exp(rng.standard_normal((n, k)) * 0.5 + 16)
    return {"o": o, "c": c, "dv": dv, "dv252": np.full((n, k), 1e7) * np.arange(1, k + 1)}


@pytest.mark.parametrize(("bump", "found"), [(0.003, True), (0.0, False)])
def test_portfolio_finds_only_planted_drift(bump, found):
    P = made_up()
    sig = np.random.default_rng(1).choice([-1, 0, 1], p=[0.05, 0.9, 0.05], size=P["c"].shape)
    for t, k in zip(*np.nonzero(sig), strict=True):  # drift over the 5 sessions after the entry open
        for h in range(1, 6):
            if t + h < len(sig):
                P["c"][t + h :, k] *= np.exp(bump * sig[t, k])
                P["o"][t + h + 1 :, k] *= np.exp(bump * sig[t, k])
    q = stocks.prepare(P)
    g, x = stocks.portfolio(sig, np.isfinite(q["vol"]), q, 5, 5)
    assert np.isfinite(g).sum() > 300
    for s in (g, x):
        assert (tstat(s) > 5) if found else (abs(tstat(s)) < 3)


def test_entry_is_the_next_open_and_exit_is_on_time():
    P = made_up()
    q, sig = stocks.prepare(P), np.zeros((400, 120), int)
    sig[100, :5], sig[100, 5:10] = 1, -1
    g, _ = stocks.portfolio(sig, np.isfinite(q["vol"]), q, 3, 3)
    assert list(np.where(np.isfinite(g))[0]) == [101, 102, 103]
    want = (P["o"][102, :5] / P["o"][101, :5]).mean() - (P["o"][102, 5:10] / P["o"][101, 5:10]).mean()
    assert np.isclose(g[101], want * 1e4)


def test_stock_signals_ignore_later_prices():
    P, Q, d = made_up(k=700), made_up(k=700), 200
    for v in Q.values():
        v[d + 1 :] *= 1.5
    p, q = stocks.prepare(P), stocks.prepare(Q)
    for fn in (stocks.volume_shock, stocks.lottery, stocks.news_jump):
        assert (fn(P, p)[0][: d + 1] == fn(Q, q)[0][: d + 1]).all()
    assert (stocks.weekly_reversal(P, p, 1, 700)[0][: d + 1] == stocks.weekly_reversal(Q, q, 1, 700)[0][: d + 1]).all()


def test_filing_enters_at_the_first_open_after_it():
    days = pd.DatetimeIndex(["2024-03-07", "2024-03-08", "2024-03-11", "2024-03-12"])
    at = ["2024-03-08 09:00", "2024-03-08 11:00", "2024-03-08 17:45", "2024-03-10 12:00", "2024-03-11 09:29"]
    # the entry open is one row after the signal row
    assert list(stocks.signal_row(pd.to_datetime(at), days) + 1) == [1, 2, 2, 2, 2]


def test_lockup_shorts_five_sessions_before_day_180():
    days, P = pd.bdate_range("2016-01-04", periods=500), made_up(500, 60)
    P["c"][:200, 0] = np.nan
    sig, _ = stocks.lockup(P, stocks.prepare(P), days)
    t = np.nonzero(sig[:, 0])[0]
    assert len(t) == 1 and (sig[:, 1:] == 0).all()
    assert days[t[0] + 1 + 5] >= days[200] + pd.Timedelta(days=180) > days[t[0] + 5]


def test_rebalance_signal_rises_with_stocks():
    i = pd.bdate_range("2020-01-01", periods=5)
    s = etfs.rebalance_signal(pd.Series([100, 100, 104, 104, 104.0], i), pd.Series(100.0, i))
    assert s.iloc[1] == 0 and s.iloc[2] > 0.005 and 0 < s.iloc[4] < s.iloc[2]


@pytest.mark.parametrize(("size", "found"), [(1.0, True), (0.0, False)])
def test_extra_inputs_help_only_when_they_matter(size, found):
    rng, n, k = np.random.default_rng(0), 1500, 40
    days = pd.bdate_range("2016-01-04", periods=n)
    z = np.repeat((rng.random(n) < 0.2).astype(float)[:, None], k, 1)  # known at t, moves the variance of t + 1
    lg = -8 + rng.standard_normal((n, k)) + size * np.vstack([np.zeros((1, k)), z[:-1]])
    X, use = vol_forecast.har_inputs(lg), np.ones((n, k), bool)
    g, _ = vol_forecast.gain(days, vol_forecast.har(days, lg, X), lg, X, z[..., None], use)
    assert (tstat(g) > 5) if found else (tstat(g) < 2)


def test_forecast_wins_do_not_loosen_the_bar_for_trades():
    ps = {**{f"TV{i}": 1e-9 for i in range(8)}, "T1": 0.08, "T2": 0.5}
    assert ledger.bh(ps)["T1"] and not ledger.survivors(ps)["T1"]
    assert ledger.survivors(ps)["TV0"]
