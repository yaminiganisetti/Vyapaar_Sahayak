"""
Real-Time Web Search module for Vyapaar Sahayak.
Decides when current web information is needed, queries the configured
search provider (Tavily, Brave, or SerpAPI), prioritizes official Indian
government domains, filters duplicates, and degrades gracefully if unavailable.
"""

import logging
import re
from urllib.parse import urlparse

import httpx2 as httpx
from django.conf import settings

logger = logging.getLogger(__name__)

OFFICIAL_GOV_DOMAINS = (
    "msme.gov.in",
    "udyamregistration.gov.in",
    "gst.gov.in",
    "fssai.gov.in",
    "foscos.fssai.gov.in",
    "startupindia.gov.in",
    "rbi.org.in",
    "sidbi.in",
    "india.gov.in",
    "indiacode.nic.in",
    "egazette.gov.in",
    "incometax.gov.in",
    "dgft.gov.in",
    "mca.gov.in",
    "epfindia.gov.in",
    "esic.gov.in",
    "kviconline.gov.in",
    "udyamimitra.in",
    "mudra.org.in",
    "cgtmse.in",
    "pib.gov.in",
)

RECENCY_TERMS = (
    "latest",
    "recent",
    "recently",
    "new ",
    "newest",
    "current",
    "currently",
    "today",
    "this year",
    "2025",
    "2026",
    "2027",
    "update",
    "updated",
    "updates",
    "changed",
    "change",
    "changes",
    "amendment",
    "notification",
    "notifications",
    "circular",
    "announcement",
    "announcements",
    "news",
    "trend",
    "trends",
    "market trend",
    "policy",
    "policies",
    "budget",
    "deadline",
    "extended",
    "revised",
    # Hindi & Telugu recency cues
    "नया",
    "नई",
    "ताज़ा",
    "ताजा",
    "हाल",
    "బడ్జెట్",
    "కొత్త",
    "తాజా",
    "ఇటీవల",
    "మార్పు",
)

DEFINITIONAL_EXCLUSION_PATTERNS = (
    re.compile(r"^what is (?:msme|udyam|gst|fssai|llp|proprietorship|partnership)\b", re.IGNORECASE),
    re.compile(r"^how (?:to|do i) calculate (?:profit|margin|break[- ]?even)\b", re.IGNORECASE),
)


def is_official_gov_domain(url):
    """Return True if URL belongs to an official Indian government or priority domain."""
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return False
    if not host:
        return False
    if host.endswith(".gov.in") or host.endswith(".nic.in"):
        return True
    return any(host == d or host.endswith(f".{d}") for d in OFFICIAL_GOV_DOMAINS)


def should_search_web(message, intent_result=None):
    """
    Intelligently decide whether real-time web search is needed.
    Avoids searching for greetings, off-topic queries, or timeless conceptual questions.
    """
    if not message or not isinstance(message, str):
        return False

    if intent_result:
        if not intent_result.get("is_business_related", True):
            return False
        if intent_result.get("intent") == "greeting":
            return False

    cleaned = " ".join(message.strip().split())
    lower = cleaned.lower()

    if any(pat.search(lower) for pat in DEFINITIONAL_EXCLUSION_PATTERNS):
        return False

    return any(term in lower for term in RECENCY_TERMS)


def build_search_query(message, profile=None):
    """Construct a clean, India-focused search query."""
    cleaned = " ".join((message or "").strip().split())
    lower = cleaned.lower()
    suffix_parts = []

    if "india" not in lower and "indian" not in lower:
        suffix_parts.append("India")

    if (
        profile is not None
        and getattr(profile, "state", "")
        and profile.state.lower() not in lower
        and any(w in lower for w in ("state", "shop", "labour", "labor", "trade license", "subsidy", "policy"))
    ):
        suffix_parts.append(profile.state)

    query = f"{cleaned} {' '.join(suffix_parts)}".strip()
    return query[:300]


def _normalize_url(url):
    try:
        parsed = urlparse(url.strip())
        return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{parsed.path.rstrip('/')}"
    except Exception:
        return (url or "").strip().lower()


def process_search_results(raw_results, max_results=5):
    """Deduplicate, filter irrelevant/empty items, and prioritize official .gov.in sites."""
    seen_urls = set()
    cleaned = []

    for item in raw_results or []:
        url = (item.get("url") or "").strip()
        title = " ".join((item.get("title") or "").strip().split())
        snippet = " ".join((item.get("snippet") or "").strip().split())
        published_date = (item.get("published_date") or "").strip()

        if not url or not title or not snippet:
            continue

        norm = _normalize_url(url)
        if norm in seen_urls:
            continue
        seen_urls.add(norm)

        host = (urlparse(url).hostname or "").lower()
        official = is_official_gov_domain(url)
        cleaned.append(
            {
                "title": title[:200],
                "url": url,
                "domain": host,
                "snippet": snippet[:500],
                "published_date": published_date[:40],
                "is_official": official,
            }
        )

    # Sort official government sources first while preserving provider relevance order
    cleaned.sort(key=lambda r: (0 if r["is_official"] else 1))
    return cleaned[:max_results]


def _search_tavily(query, api_key, timeout, max_results):
    resp = httpx.post(
        "https://api.tavily.com/search",
        json={
            "api_key": api_key,
            "query": query,
            "search_depth": "basic",
            "max_results": max_results + 2,
            "include_answer": False,
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    return [
        {
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "snippet": r.get("content", ""),
            "published_date": r.get("published_date", ""),
        }
        for r in data.get("results", [])
    ]


def _search_brave(query, api_key, timeout, max_results):
    resp = httpx.get(
        "https://api.search.brave.com/res/v1/web/search",
        params={"q": query, "count": max_results + 2, "country": "IN"},
        headers={"X-Subscription-Token": api_key, "Accept": "application/json"},
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    web_results = data.get("web", {}).get("results", [])
    return [
        {
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "snippet": r.get("description", ""),
            "published_date": r.get("age", "") or r.get("page_age", ""),
        }
        for r in web_results
    ]


def _search_serpapi(query, api_key, timeout, max_results):
    resp = httpx.get(
        "https://serpapi.com/search.json",
        params={
            "q": query,
            "api_key": api_key,
            "gl": "in",
            "hl": "en",
            "num": max_results + 2,
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    return [
        {
            "title": r.get("title", ""),
            "url": r.get("link", ""),
            "snippet": r.get("snippet", ""),
            "published_date": r.get("date", ""),
        }
        for r in data.get("organic_results", [])
    ]


PROVIDERS = {
    "tavily": _search_tavily,
    "brave": _search_brave,
    "serpapi": _search_serpapi,
}


def perform_web_search(message, profile=None):
    """
    Execute web search via configured provider.
    Returns dict: {"used": bool, "provider": str, "query": str, "results": list, "error": str|None}
    Never raises — degrades gracefully so Groq still responds.
    """
    provider = getattr(settings, "WEB_SEARCH_PROVIDER", "tavily").strip().lower()
    api_key = getattr(settings, "WEB_SEARCH_API_KEY", "").strip()
    timeout = getattr(settings, "WEB_SEARCH_TIMEOUT_SECONDS", 12.0)
    max_results = getattr(settings, "WEB_SEARCH_MAX_RESULTS", 5)

    if provider == "none" or not api_key:
        return {
            "used": False,
            "provider": provider,
            "query": "",
            "results": [],
            "error": "web_search_not_configured",
        }

    adapter = PROVIDERS.get(provider)
    if adapter is None:
        logger.warning("Unsupported WEB_SEARCH_PROVIDER configured: %s", provider)
        return {
            "used": False,
            "provider": provider,
            "query": "",
            "results": [],
            "error": "unsupported_provider",
        }

    query = build_search_query(message, profile=profile)
    try:
        raw = adapter(query, api_key, timeout, max_results)
        results = process_search_results(raw, max_results=max_results)
        return {
            "used": len(results) > 0,
            "provider": provider,
            "query": query,
            "results": results,
            "error": None if results else "no_relevant_results",
        }
    except httpx.TimeoutException:
        logger.warning("Web search (%s) timed out for query=%s", provider, query)
        return {
            "used": False,
            "provider": provider,
            "query": query,
            "results": [],
            "error": "timeout",
        }
    except Exception:
        logger.exception("Web search (%s) failed.", provider)
        return {
            "used": False,
            "provider": provider,
            "query": query,
            "results": [],
            "error": "provider_error",
        }
