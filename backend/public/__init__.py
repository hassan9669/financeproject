"""The public edition: a separate app that serves only data that is free to republish.

Sources: SEC (filings, XBRL, Forms 4, 13F and N-PORT, and the closing prices in its fails-to-deliver files), the US
Treasury, the House Clerk, govinfo and congress.gov, the European Commission, and GDELT for news links. Nothing here
uses Alpaca, Finnhub, Yahoo or FINRA; tests/test_public.py checks that.

    uvicorn backend.public.app:app --port 8100
"""
