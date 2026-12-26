"""Scoring shared by the public-edition tests (research/PREREG_public.md)."""

import argparse
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from research.common import T_CRIT, hac_tstat

DISC = (pd.Timestamp("2017-01-01"), pd.Timestamp("2021-12-31"))
VAL = (pd.Timestamp("2022-01-01"), pd.Timestamp("2025-06-30"))
TRIALS = Path("research/public_trials.csv")


def validate_flag() -> bool:
    ap = argparse.ArgumentParser()
    ap.add_argument("--validate", action="store_true", help="score the frozen choice once on validation")
    return ap.parse_known_args()[0].validate


def paired(base: np.ndarray, model: np.ndarray, when: pd.Series, freq: str = "W", lags: int = 4) -> dict:
    """Loss saved by the model against the baseline (positive is better), averaged by period, HAC t."""
    d = pd.Series(np.asarray(base) - np.asarray(model)).groupby(pd.DatetimeIndex(when).to_period(freq)).mean()
    return {"n": len(base), "periods": len(d), "base": float(np.mean(base)), "model": float(np.mean(model)),
            "gain": float(d.mean()), "t": hac_tstat(d.to_numpy(), lags)}  # fmt: skip


def log_trial(test: str, variant: str, period: str, s: dict) -> None:
    row = pd.DataFrame([{"date": date.today().isoformat(), "test": test, "variant": variant, "period": period,
                         **{k: round(v, 5) if isinstance(v, float) else v for k, v in s.items()}}])  # fmt: skip
    cols = ["date", "test", "variant", "period", "n", "periods", "base", "model", "gain", "t"]
    row.reindex(columns=cols).to_csv(TRIALS, mode="a", header=not TRIALS.exists(), index=False)


def passed(t: float) -> str:
    return "PASS" if t > T_CRIT else "FAIL"
