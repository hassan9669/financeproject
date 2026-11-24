import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge

from backend.data_sources import filing_tone as ft


def test_clean_drops_cover_page_and_folds_digits():
    text = "UNITED STATES SECURITIES AND EXCHANGE COMMISSION Form 8-K\nItem 5.02 Departure of the CFO in 2026"
    assert ft.clean(text, "8-K") == "Item 0.00 Departure of the CFO in 0000"
    assert ft.clean("Revenue rose 12%\n\nto $3.4 billion", "ex99") == "Revenue rose 00% to $0.0 billion"


def test_topic_names_items_and_skips_exhibits():
    assert ft.topic("2.02,9.01") == "Earnings"
    assert ft.topic("5.02, 9.01") == "Executive or board change"
    assert ft.topic("9.01") == "Exhibits only"
    assert ft.topic("6.66") == "Item 6.66"


def test_lean_thresholds():
    assert ft.lean(None) is None
    assert ft.lean(0.9) == "Positive"
    assert ft.lean(-0.9) == "Negative"
    assert ft.lean(0.2) == "Neutral"


def test_score_uses_the_saved_model(monkeypatch):
    docs = ["record strong growth " * 30, "decline lower loss " * 30] * 5
    vec = TfidfVectorizer().fit(docs)
    model = Ridge(alpha=1.0).fit(vec.transform(docs), [0.02, -0.02] * 5)
    frozen = {"vec": vec, "keep": np.arange(len(vec.vocabulary_)), "model": model, "train_sd": 0.01}
    monkeypatch.setattr(ft, "model", lambda: frozen)
    assert ft.score("record strong growth " * 20, "ex99") > 0
    assert ft.score("decline lower loss " * 20, "ex99") < 0
    assert ft.score("too short", "ex99") is None


def test_no_model_means_unavailable(monkeypatch):
    monkeypatch.setattr(ft, "model", lambda: None)
    monkeypatch.setattr(ft.fundamentals, "lookup", lambda t: {"cik": 320193})
    out = ft.filing_tone("aapl")
    assert out["available"] is False and out["filings"] == [] and out["ticker"] == "AAPL"
