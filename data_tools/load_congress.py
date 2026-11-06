"""Backfill House stock-trade disclosures (PTRs) into Postgres. Safe to rerun: filings already stored are skipped.

python -m data_tools.load_congress            # last year and this year
python -m data_tools.load_congress 2024 2025  # specific years

The backend also picks up new filings by itself once a day, so this is only needed for the first load or old years.
"""

import logging
import sys

from backend import db
from backend.data_sources import congress


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    years = [int(y) for y in sys.argv[1:]] or None
    db.init_schema()
    try:
        print(congress.refresh(years))
    finally:
        db.close_pool()


if __name__ == "__main__":
    main()
