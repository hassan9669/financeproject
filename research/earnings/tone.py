"""Tone of the company's previous earnings release as a feature family (PREREG_earnings.md, family 2).

Text: research/earnings/release_text.py (EX-99.1 press release, else the 8-K body), cleaned like the website's
filing-tone model (first 8,000 characters, digits folded to 0). Model: the 8-K sentiment model's recipe (TF-IDF words
and pairs into ridge, alpha 3, reactions clipped at +-20%), refit for every year Y on releases before Y only, then
used to score the PREVIOUS release of every event in year Y. That text was public a quarter before the event.
  tone_own   trained on each release's own market-adjusted reaction (how the market read that kind of language)
  tone_next  trained on the NEXT release's reaction (whether that language predicts the following quarter)
No LLM: any current model has read what happened to these companies afterwards.

    python -m research.earnings.tone
"""

import numpy as np

from backend.data_sources.filing_tone import clean
from research.earnings import features as F
from research.earnings import release_text
from research.sentiment.eightk_model import fit, score

ALPHA = 3.0
FIRST_TEST = 2018


def main():
    ev = F.load_events()
    ev["x_ret"] = ev["ret"] - ev["spy"]
    txt = release_text.load()
    ev = ev.merge(txt[["accession", "text"]], on="accession", how="left")
    ev["text"] = ev["text"].map(lambda t: clean(t, "ex99") if isinstance(t, str) else np.nan)
    print(f"{len(ev):,} events, release text for {ev['text'].notna().mean():.0%}", flush=True)

    ev = ev.sort_values(["instrument", "react_date"]).reset_index(drop=True)
    g = ev.groupby("instrument")
    ev["prev_text"] = g["text"].shift(1)
    ev["next_x_ret"] = g["x_ret"].shift(-1)
    ev["next_year"] = g["react_date"].shift(-1).dt.year
    ev["year"] = ev["react_date"].dt.year
    ev["tone_own"] = np.nan
    ev["tone_next"] = np.nan
    for y in range(FIRST_TEST, ev["year"].max() + 1):
        test = ev.index[(ev["year"] == y) & ev["prev_text"].notna()]
        own = ev[(ev["year"] < y) & ev["text"].notna()]
        nxt = ev[(ev["next_year"] < y) & ev["text"].notna() & ev["next_x_ret"].notna()]
        m_own = fit(own.assign(x_ret=own["x_ret"]), ALPHA, 1.0)
        m_nxt = fit(nxt.assign(x_ret=nxt["next_x_ret"]), ALPHA, 1.0)
        ev.loc[test, "tone_own"] = score(m_own, ev.loc[test, "prev_text"])
        ev.loc[test, "tone_next"] = score(m_nxt, ev.loc[test, "prev_text"])
        print(f"  {y}: trained on {len(own):,} / {len(nxt):,} releases, scored {len(test):,} events", flush=True)
    out = ev[["instrument", "accession", "react_date", "tone_own", "tone_next"]]
    out.to_parquet(F.out_path("tone"), index=False)
    print(f"saved {F.out_path('tone')}")


if __name__ == "__main__":
    main()
