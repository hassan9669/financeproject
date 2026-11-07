"""Merging news feeds: the same story often comes through two feeds with small headline differences."""

import re

LIMIT = 80


def key(headline: str) -> str:
    """Lowercase letters and digits only, first 60 characters: enough to match a syndicated copy of a headline."""
    return re.sub(r"[^a-z0-9]", "", headline.lower())[:60]


def merge(*feeds: list[dict], limit: int = LIMIT) -> list[dict]:
    """All items newest first, keeping the first copy of each headline (feeds are passed in priority order)."""
    seen, out = set(), []
    for item in sorted((i for feed in feeds for i in feed), key=lambda i: i["time"], reverse=True):
        k = key(item["headline"])
        if not k or k in seen:
            continue
        seen.add(k)
        out.append(item)
    return out[:limit]
