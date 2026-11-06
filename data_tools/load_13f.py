"""Load the two newest SEC 13F quarterly data sets into Postgres (about 100 MB download each). Run once a quarter.

python -m data_tools.load_13f              # refresh the CUSIP map, download and load the newest two quarters
python -m data_tools.load_13f a.zip b.zip  # load zips already downloaded

Each quarter's filings are due 45 days after quarter end, and the SEC posts the data set a few weeks after that.
"""

import logging
import os
import sys
import tempfile

from backend import db
from backend.data_sources import holdings13f


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    db.init_schema()
    try:
        print("CUSIPs mapped:", holdings13f.refresh_cusips())
        if sys.argv[1:]:
            for path in sys.argv[1:]:
                print(holdings13f.load_zip(path))
            return
        with tempfile.TemporaryDirectory() as tmp:
            for url in holdings13f.latest_windows(2):
                path = os.path.join(tmp, url.rsplit("/", 1)[-1])
                print("downloading", url)
                holdings13f.download(url, path)
                print(holdings13f.load_zip(path))
                os.remove(path)
    finally:
        db.close_pool()


if __name__ == "__main__":
    main()
