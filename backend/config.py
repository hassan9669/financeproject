"""Runtime settings from the environment (and a local .env file in development)."""

import os

from dotenv import load_dotenv

load_dotenv()

DEFAULT_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set (see .env.example)")
    return url


def alpaca_keys() -> tuple[str, str]:
    key, secret = os.environ.get("ALPACA_API_KEY"), os.environ.get("ALPACA_API_SECRET")
    if not key or not secret:
        raise RuntimeError("ALPACA_API_KEY and ALPACA_API_SECRET must be set (see .env.example)")
    return key, secret


def cors_origins() -> list[str]:
    return [o.strip() for o in os.environ.get("CORS_ORIGINS", DEFAULT_ORIGINS).split(",") if o.strip()]


def self_correcting_bands() -> bool:
    """Serve the self-corrected expected move (data_tools/daily_update.py) for established stocks too. On since
    research/volatility/universe_model.py passed 2022-2026 validation (QLIKE t = -3.9 vs the old model); set
    EXPECTED_MOVE_SELF_CORRECT=0 to fall back. New listings, which the old model cannot serve, always get it."""
    return os.environ.get("EXPECTED_MOVE_SELF_CORRECT", "1") == "1"
