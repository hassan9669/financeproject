"""Headlines about index companies from the GDELT Project's 15-minute files (free for any use with a citation and link).

GDELT's search API refuses most requests, so the daily job reads its raw files instead and keeps a story when the
headline names a company and GDELT also tagged that company in the text. Only the headline, outlet and link are kept.
"""

import html
import io
import re
import zipfile

import httpx
import pandas as pd

URL = "https://data.gdeltproject.org/gdeltv2/{stamp}.gkg.csv.zip"
KEEP_DAYS = 30
PER_STOCK = 40
TITLE = re.compile(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>", re.S)
# the headline must read like business news: a company name alone also finds TV listings, sport and shopping tips
BUSINESS = re.compile(
    r"\b(stocks?|shares|share price|shareholders?|earnings|profits?|revenues?|sales|invest\w*|analysts?|CEO|CFO|"
    r"quarter(ly)?|dividends?|merger|acquir\w+|acquisitions?|takeover|deals?|contracts?|lawsuits?|sues?|sued|court|antitrust|"
    r"regulators?|fined?|charges|tariffs?|layoffs?|job cuts|recalls?|FDA|SEC|FTC|Wall Street|Nasdaq|NYSE|"
    r"(m|b|tr)illions?|"
    r"upgrades?|downgrades?|price target|buyback|partner\w*|plant|factory|chief executive|chips?|market cap|IPO|bonds?|"
    r"forecast|guidance|outlook|valuation|supply|demand|data cent(er|re)s?)\b",
    re.I,
)
SOLICITATION = re.compile(
    r"\bLLP\b|\bLaw (Firm|Offices)\b|Korsinsky|Pomerantz|Rosen\b|Kaplan Fox|Shareholder Alert|Investor Alert|"
    r"(Encourages|Reminds|Alerts|Urges|Notifies).*(Investors|Shareholders)|class action|lead plaintiff",
    re.I,
)
NOT_NAMES = {"News", "Southern"}  # what is left of "News Corp" and "Southern Co" once the ending is cut
VISAS = re.compile(r"\b(visas|visa[- ](free|fees?|rules?|holders?|applica\w+|bans?|waivers?|interviews?|on arrival)|"
                   r"(H-?1B|US|U\.S\.|student|work|travel|tourist|golden|entry) visa)\b", re.I)  # fmt: skip


def stamps(end: pd.Timestamp, hours: int) -> list[str]:
    """The 15-minute file names covering the last `hours` before `end` (UTC)."""
    last = end.floor("15min")
    return [(last - pd.Timedelta(minutes=15 * i)).strftime("%Y%m%d%H%M%S") for i in range(hours * 4)]


def fetch(client: httpx.Client, stamp: str) -> bytes | None:
    r = client.get(URL.format(stamp=stamp))
    return r.content if r.status_code == 200 else None


def matcher(names: dict[str, list[str]]) -> tuple[re.Pattern, dict[str, str]]:
    """(one pattern for every company name, name -> symbol). Longer names win over the shorter ones inside them."""
    owner = {}
    for symbol, terms in names.items():
        for t in terms:
            if len(t) >= 3 and t not in NOT_NAMES:
                owner.setdefault(t, symbol)
    longest = sorted(owner, key=len, reverse=True)
    return re.compile(r"(?<![\w-])(" + "|".join(map(re.escape, longest)) + r")(?![\w-])"), owner


def clean_title(raw: str) -> str:
    """Decoded, one line, without the outlet's name after the last dash or bar, and without spaces before commas."""
    t = re.sub(r"\s+", " ", html.unescape(html.unescape(raw))).strip()
    t = re.sub(r"\s+([,.:;?!%])", r"\1", t).replace("\ufffd", "-")
    parts = re.split(r"\s+[|\u2013\u2014-]\s+", t)
    return t if len(parts) == 1 or len(parts[0]) < 25 else parts[0]


def is_business(name: str, title: str) -> bool:
    rest = title.replace(name, " ", 1)  # the name itself must not count: "Quarter", "Chip"
    return (
        bool(BUSINESS.search(rest)) and not SOLICITATION.search(title) and not (name == "Visa" and VISAS.search(title))
    )


def stories(content: bytes, pattern: re.Pattern, owner: dict[str, str]) -> list[tuple]:
    """(url, symbol, title, outlet, seen) for every story in one file whose headline names a company."""
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        text = z.read(z.namelist()[0]).decode("utf-8", "replace")
    out = []
    for line in text.split("\n"):
        f = line.split("\t")
        if len(f) < 27 or not f[4].startswith("http"):
            continue
        m = TITLE.search(f[26])
        if not m:
            continue
        title = clean_title(m[1])
        hit = pattern.search(title)
        if not hit or not 20 <= len(title) <= 220:
            continue
        name = hit[1]
        if name.lower() not in f[14].lower() or not is_business(name, title):
            continue
        out.append((f[4], owner[name], title, f[3], pd.to_datetime(f[1], format="%Y%m%d%H%M%S", utc=True)))
    return out


def distinct(rows: list[dict]) -> list[dict]:
    """One row per headline: the same wire story runs on dozens of local sites."""
    seen, out = set(), []
    for r in rows:
        k = re.sub(r"[^a-z0-9]", "", r["title"].lower())[:60]
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out
