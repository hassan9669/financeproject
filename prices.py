from providers.base import DataProvider


def get_history(ticker: str, provider: DataProvider, days: int = 126) -> dict:
    df = provider.history(ticker)
    if len(df) < 30:
        raise ValueError(f"not enough price history for {ticker}")
    recent = df.tail(days)
    points = [{"date": str(d.date()), "close": round(float(c), 2)}
              for d, c in zip(recent.index, recent["Close"])]
    return {"ticker": ticker.upper(), "points": points}