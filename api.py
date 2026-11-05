from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import db
from providers.yahoo import YahooProvider
from providers.cached import CachedProvider
from vol.service import get_bands
from prices import get_history

db.init_schema()

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET"],
    allow_headers=["*"],
)
provider = CachedProvider(YahooProvider())      # the ONE place that names the data source


@app.get("/bands/{ticker}")
def bands(ticker: str):
    try:
        return get_bands(ticker, provider)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/history/{ticker}")
def history(ticker: str, days: int = 126):
    try:
        return get_history(ticker, provider, days)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))