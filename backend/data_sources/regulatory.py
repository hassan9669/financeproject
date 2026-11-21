"""Regulatory and political attention on a company, every item linked to its source.

Enforcement (no key needed):
  SEC enforcement           litigation releases and administrative proceedings, respondent search on sec.gov
  European Commission       Press Corner search, title match (competition, DMA and DSA decisions land here)
Congress (CONGRESS_API_KEY, an api.data.gov key that also works for govinfo):
  Bills                     govinfo search on bill titles; status and sponsor from the congress.gov API
  Hearings                  published hearing transcripts with the company in the title (full-text matches are
                            mostly passing mentions: nearly every large company appears in dozens a year)

Matching is by company name, so a name that is also an ordinary word can pick up stray items; ALIASES covers the
companies best known by another name. Not included: the FTC (ftc.gov rejects automated requests) and the DOJ (its
press release API returns cached results that ignore the search, and the site search sits behind a bot check).
"""

import logging
import os
import re
from datetime import date, timedelta
from urllib.parse import urljoin

import httpx
from lxml import html

from backend import config, db, fundamentals, sec  # noqa: F401  (config loads .env)
from backend.providers.alpaca import UpstreamError

log = logging.getLogger(__name__)

TTL = 12 * 3600
RETRY_TTL = 15 * 60  # when a source failed, try again sooner
YEARS = 5
UA = {"User-Agent": "ExpectedMove stock app"}
# civil suits in court, and settled or contested orders (where most large-company cases end up)
SEC_LISTINGS = {
    "Litigation release": "https://www.sec.gov/enforcement-litigation/litigation-releases",
    "Administrative proceeding": "https://www.sec.gov/enforcement-litigation/administrative-proceedings",
}
EU_API = "https://ec.europa.eu/commission/presscorner/api/search"
EU_DOC = "https://ec.europa.eu/commission/presscorner/detail/en/{ref}"
EU_TYPES = {"IP", "MEMO", "STATEMENT", "QANDA"}  # press releases, memos, statements, Q&As; not speeches
GOVINFO = "https://api.govinfo.gov/search"
GOVINFO_PAGE = "https://www.govinfo.gov/app/details/{pkg}"
CONGRESS_API = "https://api.congress.gov/v3/bill/{congress}/{type}/{number}"
BILL_PAGE = "https://www.congress.gov/bill/{congress}th-congress/{slug}/{number}"
BILL_SLUGS = {
    "hr": "house-bill",
    "s": "senate-bill",
    "hres": "house-resolution",
    "sres": "senate-resolution",
    "hjres": "house-joint-resolution",
    "sjres": "senate-joint-resolution",
    "hconres": "house-concurrent-resolution",
    "sconres": "senate-concurrent-resolution",
}
BILL_ID = re.compile(r"^BILLS-(\d+)([a-z]+?)(\d+)([a-z]+)$")
MAX_BILL_DETAILS = 10  # congress.gov lookups per company (status and sponsor)

# tickers whose SEC name is not the name in headlines
ALIASES = {
    "GOOGL": ["Alphabet", "Google"],
    "GOOG": ["Alphabet", "Google"],
    "META": ["Meta Platforms", "Meta", "Facebook"],
    "BRK-A": ["Berkshire Hathaway"],
    "BRK-B": ["Berkshire Hathaway"],
    "XOM": ["Exxon"],
    "JPM": ["JPMorgan", "J.P. Morgan"],
    "TGT": ["Target Corporation"],
}
SUFFIX = re.compile(
    r"[,\s]+(inc|incorporated|com|corp|corporation|co|company|ltd|limited|plc|holdings?|group|n\.?v|s\.?a|ag|se|lp|llc"
    r"|& co|& company|the)\.?$",
    re.I,
)

_client: httpx.Client | None = None


def _http() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(headers=UA, timeout=30, follow_redirects=True)
    return _client


def _key() -> str | None:
    return os.environ.get("CONGRESS_API_KEY")


def short_name(name: str) -> str:
    """'Exxon Mobil Corp' -> 'Exxon Mobil'; 'WELLS FARGO & COMPANY/MN' -> 'WELLS FARGO'."""
    name = re.sub(r"\s*/[A-Z]{2}/?$", "", name.strip(), flags=re.I)  # state of incorporation: "/MN", "/DE/"
    prev = None
    while prev != name:
        prev, name = name, SUFFIX.sub("", name.strip())
    return name.strip(" ,.")


def terms_for(ticker: str, name: str) -> list[str]:
    """Names to search for: the aliases when the company has them, otherwise its SEC name without the suffix."""
    return ALIASES.get(ticker.upper().replace(".", "-")) or [short_name(name)]


def mentions(text: str, terms: list[str]) -> bool:
    return any(re.search(rf"(?<![\w-]){re.escape(t)}(?![\w-])", text, re.I) for t in terms)


# ---- enforcement -----------------------------------------------------------------------------------------


def sec_releases(term: str, since: date) -> list[dict]:
    out = []
    for label, listing in SEC_LISTINGS.items():
        r = sec.fetch(f"{listing}?{httpx.QueryParams({'populate': term})}")
        if r is not None:
            out += parse_sec_listing(r.content, label, since)
    return out


def parse_sec_listing(page_html: bytes, label: str, since: date) -> list[dict]:
    """Rows of an SEC enforcement listing page (newest first): date, respondents, release number, link."""
    page = html.fromstring(page_html)
    out = []
    for row in page.xpath("//tr[contains(@class,'pr-list-page-row')]"):
        when = row.xpath(".//time/@datetime")
        link = row.xpath(".//div[contains(@class,'release-view__respondents')]/a")
        if not when or not link:
            continue
        day = date.fromisoformat(when[0][:10])
        if day < since:
            continue
        number = row.xpath(".//div[contains(@class,'release_number')]/span[contains(@class,'value')]/text()")
        out.append(
            {
                "date": day.isoformat(),
                "source": "SEC",
                "kind": "enforcement",
                "title": re.sub(r"\s+", " ", link[0].text_content()).strip(),
                "detail": f"{label} {number[0].strip()}" if number else label,
                "url": urljoin("https://www.sec.gov/", link[0].get("href")),
            }
        )
    return out


def eu_releases(term: str, since: date) -> list[dict]:
    try:
        r = _http().get(EU_API, params={"language": "en", "pagesize": 100, "title": term})
        r.raise_for_status()
        docs = r.json().get("docuLanguageListResources") or []
    except (httpx.HTTPError, ValueError) as e:
        raise UpstreamError(f"European Commission unavailable: {e}") from e
    out = []
    for d in docs:
        kind = (d.get("docutype") or {}).get("code")
        day = d.get("eventDate")
        if kind not in EU_TYPES or not day or date.fromisoformat(day[:10]) < since:
            continue
        ref = d.get("refCode") or ""
        kind_name = (d.get("docutype") or {}).get("description", "")
        out.append(
            {
                "date": day[:10],
                "source": "EU",
                "kind": "enforcement",
                "title": (d.get("title") or "").strip(),
                "detail": f"European Commission {kind_name.lower()} {ref}".strip(),
                "url": EU_DOC.format(ref=ref.replace("/", "_").lower()),
            }
        )
    return out


# ---- Congress --------------------------------------------------------------------------------------------


def _govinfo(query: str, size: int) -> list[dict]:
    body = {
        "query": query,
        "pageSize": size,
        "offsetMark": "*",
        "sorts": [{"field": "publishdate", "sortOrder": "DESC"}],
    }
    try:
        r = _http().post(GOVINFO, params={"api_key": _key()}, json=body)
        r.raise_for_status()
        return r.json().get("results") or []
    except (httpx.HTTPError, ValueError) as e:
        raise UpstreamError(f"govinfo unavailable: {e}") from e


def bill_id(package: str) -> tuple[int, str, int] | None:
    m = BILL_ID.match(package or "")
    return (int(m[1]), m[2], int(m[3])) if m and m[2] in BILL_SLUGS else None


def bill_details(congress: int, kind: str, number: int) -> dict:
    """Latest action, sponsor and policy area from the congress.gov API (cached a day)."""

    def build():
        try:
            r = _http().get(
                CONGRESS_API.format(congress=congress, type=kind, number=number),
                params={"api_key": _key(), "format": "json"},
            )
            r.raise_for_status()
            b = r.json().get("bill") or {}
        except (httpx.HTTPError, ValueError) as e:
            log.warning("congress.gov %s %s %s: %s", congress, kind, number, e)
            return {}
        sponsor = (b.get("sponsors") or [{}])[0]
        return {
            "latest_action": (b.get("latestAction") or {}).get("text"),
            "latest_action_date": (b.get("latestAction") or {}).get("actionDate"),
            "sponsor": sponsor.get("fullName"),
            "policy_area": (b.get("policyArea") or {}).get("name"),
        }

    return sec.cached(f"congress:bill:{congress}:{kind}:{number}", 24 * 3600, build)


def bills(terms: list[str], since: date) -> list[dict]:
    titles = " OR ".join(f'"{t}"' for t in terms)
    seen, out = set(), []
    for x in _govinfo(f"collection:BILLS AND title:({titles})", 100):
        ident = bill_id(x.get("packageId"))
        day = x.get("dateIssued")
        if not ident or ident in seen or not day or date.fromisoformat(day) < since:
            continue
        if not mentions(x.get("title") or "", terms):
            continue
        seen.add(ident)
        congress, kind, number = ident
        out.append(
            {
                "date": day,
                "source": "Bill",
                "kind": "congress",
                "title": (x.get("title") or "").strip(),
                "detail": f"{kind.upper()} {number}, {congress}th Congress",
                "url": BILL_PAGE.format(congress=congress, slug=BILL_SLUGS[kind], number=number),
                "bill": ident,
            }
        )
    for item in out[:MAX_BILL_DETAILS]:
        info = bill_details(*item["bill"])
        if info.get("latest_action"):
            item["status"] = f"{info['latest_action']} ({info['latest_action_date']})"
        if info.get("sponsor"):
            item["detail"] = f"{item['detail']}. Sponsor: {info['sponsor']}"
    for item in out:
        item.pop("bill", None)
    return out


def hearings(terms: list[str], since: date) -> list[dict]:
    phrase = " OR ".join(f'"{t}"' for t in terms)
    out = []
    for x in _govinfo(f"collection:CHRG AND title:({phrase})", 40):
        day = x.get("dateIssued")
        if not day or date.fromisoformat(day) < since or not mentions(x.get("title") or "", terms):
            continue
        out.append(
            {
                "date": day,
                "source": "Hearing",
                "kind": "congress",
                "title": (x.get("title") or "").strip(),
                "detail": "Congressional hearing",
                "url": GOVINFO_PAGE.format(pkg=x.get("packageId")),
            }
        )
    return out


# ---- the page --------------------------------------------------------------------------------------------


def quarters(items: list[dict], since: date, today: date) -> list[dict]:
    """Item counts per calendar quarter, split into enforcement and Congress, oldest first."""
    start = date(since.year, 3 * ((since.month - 1) // 3) + 1, 1)
    keys = []
    y, q = start.year, (start.month - 1) // 3 + 1
    while (y, q) <= (today.year, (today.month - 1) // 3 + 1):
        keys.append((y, q))
        y, q = (y + 1, 1) if q == 4 else (y, q + 1)
    counts = {k: {"enforcement": 0, "congress": 0} for k in keys}
    for it in items:
        d = date.fromisoformat(it["date"])
        k = (d.year, (d.month - 1) // 3 + 1)
        if k in counts:
            counts[k][it["kind"]] += 1
    return [{"quarter": f"{y} Q{q}", **counts[(y, q)]} for y, q in keys]


def _collect(name: str, fn, *args) -> tuple[list[dict], str | None]:
    try:
        return fn(*args), None
    except UpstreamError as e:
        return [], str(e)
    except Exception as e:  # noqa: BLE001  (one broken source must not blank the card)
        log.warning("regulatory source %s failed: %s", name, e)
        return [], f"{name} failed"


def regulatory(ticker: str, today: date | None = None) -> dict:
    co = fundamentals.lookup(ticker)
    terms = terms_for(co["ticker"], co["name"])
    today = today or date.today()
    since = today - timedelta(days=round(365.25 * YEARS))

    def build():
        items, status = [], {}
        sources = [
            ("SEC", lambda: [i for t in terms for i in sec_releases(t, since) if mentions(i["title"], terms)]),
            ("EU", lambda: [i for t in terms for i in eu_releases(t, since) if mentions(i["title"], terms)]),
        ]
        if _key():
            sources += [("Bills", lambda: bills(terms, since)), ("Hearings", lambda: hearings(terms, since))]
        else:
            status["Bills"] = status["Hearings"] = "CONGRESS_API_KEY is not set"
        for name, fn in sources:
            got, err = _collect(name, fn)
            status[name] = err or "ok"
            items += got
        seen, unique = set(), []
        for it in sorted(items, key=lambda i: i["date"], reverse=True):
            if it["url"] not in seen:
                seen.add(it["url"])
                unique.append(it)
        return {
            "ticker": ticker.upper(),
            "terms": terms,
            "since": since.isoformat(),
            "items": unique,
            "counts": {
                "enforcement": sum(i["kind"] == "enforcement" for i in unique),
                "congress": sum(i["kind"] == "congress" for i in unique),
            },
            "by_quarter": quarters(unique, since, today),
            "sources": status,
        }

    key = f"regulatory:v2:{co['ticker']}"
    hit = db.cache_get(key)
    if hit is not None:
        return hit
    out = build()
    db.cache_put(key, out, TTL if all(v == "ok" for v in out["sources"].values()) else RETRY_TTL)
    return out
