"""Optional source-backed research snippets (BYOD / search APIs)."""
from __future__ import annotations

import logging
from typing import List

import requests

from .config import cfg

logger = logging.getLogger(__name__)


def fetch_research_context(query: str, max_snippets: int = 5) -> str:
    """Return bullet-point snippets from configured providers, or empty string."""
    if not query or not query.strip():
        return ""

    snippets: List[str] = []

    if cfg.brave_search_api_key:
        try:
            r = requests.get(
                "https://api.search.brave.com/res/v1/web/search",
                headers={"Accept": "application/json", "X-Subscription-Token": cfg.brave_search_api_key},
                params={"q": query, "count": max_snippets},
                timeout=15,
            )
            r.raise_for_status()
            data = r.json()
            for item in (data.get("web", {}) or {}).get("results", [])[:max_snippets]:
                title = item.get("title") or ""
                desc = item.get("description") or ""
                if title or desc:
                    snippets.append(f"- {title}: {desc}")
        except Exception as e:
            logger.warning("Brave search failed: %s", e)

    if cfg.serpapi_key:
        try:
            r = requests.get(
                "https://serpapi.com/search.json",
                params={"q": query, "api_key": cfg.serpapi_key, "engine": "google", "num": max_snippets},
                timeout=15,
            )
            r.raise_for_status()
            data = r.json()
            for item in (data.get("organic_results") or [])[:max_snippets]:
                title = item.get("title") or ""
                snippet = item.get("snippet") or ""
                if title or snippet:
                    snippets.append(f"- {title}: {snippet}")
        except Exception as e:
            logger.warning("SerpAPI failed: %s", e)

    if not snippets:
        return ""

    return "Use only the following sources when answering; do not invent citations beyond them.\n" + "\n".join(snippets)
