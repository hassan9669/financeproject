"""Holdout lock, ledger guards and T1 leg arithmetic, on made-up data only."""

import numpy as np
import pandas as pd
import pytest

from research.common import Minutes
from research.program import data, ledger, t1_fomc_split, t2_periodicity


@pytest.fixture(autouse=True)
def locked(monkeypatch):
    """The holdout was opened on 2026-12-22; the lock itself must still work if it is ever closed again."""
    monkeypatch.setattr(data, "HOLDOUT_OPEN", False)


def test_holdout_request_raises():
    data.check_end("2025-06-30")
    with pytest.raises(data.HoldoutLocked):
        data.check_end("2025-07-01")


@pytest.mark.parametrize("kind", ["string", "date", "timestamp", "tz"])
def test_holdout_rows_never_load(tmp_path, kind):
    t = pd.date_range("2025-06-27 10:00", "2025-07-03 10:00", freq="D")
    col = {"string": t.strftime("%Y-%m-%d"), "date": t.date, "timestamp": t, "tz": t.tz_localize("America/New_York")}
    pd.DataFrame({"d": col[kind], "x": range(len(t))}).to_parquet(tmp_path / "a.parquet")
    got = data.read_parquet([tmp_path / "a.parquet"], "d")
    assert got["x"].tolist() == [0, 1, 2, 3]  # 27 to 30 June, the last day included


def test_bh():
    assert ledger.bh({"a": 0.01, "b": 0.06, "c": 0.5}) == {"a": True, "b": True, "c": False}
    assert not any(ledger.bh({"a": 0.2, "b": 0.3}).values())


def test_ledger_guards(tmp_path, monkeypatch):
    p = tmp_path / "L.md"
    p.write_text("| T9 | h | r | s | d | rule | crit | 2026-12-21 |  |  |  |  |  |\n", encoding="utf-8")
    monkeypatch.setattr(ledger, "PATH", p)
    with pytest.raises(RuntimeError):
        ledger.require(["T9"])
    ledger.stamp()
    ledger.require(["T9"])
    p.write_text(p.read_text(encoding="utf-8").replace("rule", "other rule"), encoding="utf-8")
    with pytest.raises(RuntimeError):
        ledger.require(["T9"])
    p.write_text(p.read_text(encoding="utf-8").replace("other rule", "rule"), encoding="utf-8")
    ledger.record({"T9": (0.001, True, "ok")})
    assert ledger.read()[1]["T9"][1]["verdict"] == "PASS"
    with pytest.raises(RuntimeError):
        ledger.require(["T9"])


def test_t1_legs_and_vix_timing():
    dates = pd.DatetimeIndex(["2024-01-29", "2024-01-30", "2024-01-31"])
    o, c = np.full((3, 390), 100.0), np.full((3, 390), 100.0)
    c[1, 389], o[2, 0], o[2, 269] = 101.0, 102.0, 103.0
    m = Minutes(dates, o, o, o, c, o, o, np.array([False, True, True]))
    r = t1_fomc_split.legs(m).loc["2024-01-31"]
    assert r["T1a"] == pytest.approx(100)
    assert r["T1b"] == pytest.approx(1e4 * (102 / 101 - 1))
    assert r["T1c"] == pytest.approx(1e4 * (103 / 102 - 1))
    assert r["full"] == pytest.approx(300)
    days = pd.bdate_range("2022-01-03", "2024-01-31")
    vix = pd.Series(np.arange(len(days), dtype=float), index=days)
    assert t1_fomc_split.vix_at_entry(["2024-01-31"], vix)["vix"].iloc[0] == vix["2024-01-29"]


@pytest.mark.parametrize("planted", [True, False])
def test_t2_finds_only_a_planted_slot_pattern(planted):
    rng = np.random.default_rng(0)
    r = rng.standard_normal((120, 120, 13)) * 0.003
    if planted:
        r += rng.standard_normal((1, 120, 13)) * 0.001  # each stock's own persistent slot effect
    g, _, c = t2_periodicity.analyse(r)
    t = t2_periodicity.tstat(np.nanmean((g - c)[5:], axis=1))
    assert (t > 10) if planted else (abs(t) < 3)


def test_t2_signal_uses_only_past_days():
    r = np.random.default_rng(1).standard_normal((12, 3, 13))
    before = t2_periodicity.lag_mean(r)[8].copy()
    r[8:] = 99.0
    assert np.array_equal(before, t2_periodicity.lag_mean(r)[8])
