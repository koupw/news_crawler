"""Source fetchers with per-source isolation.

Fetches news items from RSS feeds and HTML pages. Each source is fetched
independently; failures in one source do not affect others.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING
from urllib.parse import urljoin

import feedparser
import httpx
from bs4 import BeautifulSoup

from news_digest.models import NewsItem
from news_digest.timeparse import (
    parse_feedparser_time as _parse_feedparser_time,
)
from news_digest.timeparse import (
    parse_time_string as _parse_time_string,
)

if TYPE_CHECKING:
    from news_digest.sources_config import SourceConfig

logger = logging.getLogger("news_digest.sources")

# Timeout for HTTP requests (seconds)
HTTP_TIMEOUT = 10.0
# Number of retry attempts on transient failures
MAX_RETRIES = 1


def fetch_source(cfg: SourceConfig, category: str) -> list[NewsItem]:
    """Fetch news items from a single source.

    Returns an empty list on any failure (network, parsing, etc.) and logs
    a warning. Never raises.
    """
    try:
        # Validate URL
        if not cfg.url or not cfg.url.startswith(("http://", "https://")):
            logger.warning("Invalid URL for source %r: %r", cfg.name, cfg.url)
            return []

        # Fetch content with retry
        content = _fetch_with_retry(cfg.url, cfg.name)
        if content is None:
            return []

        # Parse based on source kind
        if cfg.kind == "rss":
            return _parse_rss(content, cfg.name, category)
        elif cfg.kind == "html":
            return _parse_html(content, cfg, category)
        else:
            logger.warning("Unknown source kind %r for %r", cfg.kind, cfg.name)
            return []

    except Exception as exc:  # noqa: BLE001 — per-source isolation: never propagate
        logger.warning("Failed to fetch source %r: %s", cfg.name, exc)
        return []


def fetch_all(categories: dict[str, list[SourceConfig]]) -> dict[str, list[NewsItem]]:
    """Fetch all sources across categories with per-source isolation.

    Returns ``{category: [NewsItem, ...]}``. Failed sources contribute empty
    lists; other sources continue normally.
    """
    result: dict[str, list[NewsItem]] = {}
    for category, sources in categories.items():
        items: list[NewsItem] = []
        for source in sources:
            items.extend(fetch_source(source, category))
        result[category] = items
    return result


def _fetch_with_retry(url: str, source_name: str) -> str | None:
    """Fetch URL content with timeout and retry. Returns None on failure."""
    for attempt in range(MAX_RETRIES + 1):
        try:
            with httpx.Client(
                timeout=HTTP_TIMEOUT,
                follow_redirects=True,
                trust_env=False,
            ) as client:
                response = client.get(url)
                response.raise_for_status()
                return response.text
        except (httpx.HTTPError, httpx.TimeoutException) as exc:
            logger.debug(
                "Attempt %d failed for source %r (%s): %s",
                attempt + 1, source_name, url, exc,
            )
            if attempt < MAX_RETRIES:
                continue
            logger.warning(
                "All %d attempts failed for source %r (%s)",
                MAX_RETRIES + 1, source_name, url,
            )
            return None
    return None


def _parse_rss(content: str, source_name: str, category: str) -> list[NewsItem]:
    """Parse RSS/Atom feed content into NewsItems."""
    feed = feedparser.parse(content)
    items: list[NewsItem] = []

    for entry in feed.entries:
        # Title (feedparser auto-decodes HTML entities)
        title = entry.get("title", "").strip()
        if not title:
            logger.debug("Skipping entry with empty title from %r", source_name)
            continue

        # URL
        link = entry.get("link", "").strip()
        if not link:
            logger.debug("Skipping entry with empty link from %r", source_name)
            continue

        # Published time → aware UTC datetime or None
        published_at = _parse_feedparser_time(entry)

        # Summary / description
        summary = entry.get("summary") or entry.get("description")
        if summary:
            summary = summary.strip()

        items.append(
            NewsItem(
                title=title,
                url=link,
                source=source_name,
                category=category,
                published_at=published_at,
                summary=summary or None,
            )
        )

    return items


def _parse_html(content: str, cfg: SourceConfig, category: str) -> list[NewsItem]:
    """Parse HTML page into NewsItems using trafilatura primary + BS4 fallback."""
    # Try trafilatura first
    try:
        import trafilatura
        extracted = trafilatura.extract(content)
        if extracted:
            # trafilatura returns plain text, not structured items
            # For list pages, this won't give us structured data
            # So we always fall back to BS4 for structured extraction
            pass
    except Exception as exc:  # noqa: BLE001 — trafilatura may raise anything; BS4 fallback must run
        logger.debug("trafilatura extraction failed: %s", exc)

    # BS4 fallback (primary for list pages)
    return _parse_html_bs4(content, cfg, category)


def _parse_html_bs4(content: str, cfg: SourceConfig, category: str) -> list[NewsItem]:
    """Parse HTML using BeautifulSoup with selectors from config."""
    soup = BeautifulSoup(content, "html.parser")
    items: list[NewsItem] = []

    if not cfg.selectors:
        logger.warning("No selectors configured for HTML source %r", cfg.name)
        return []

    article_sel = cfg.selectors.get("article")
    title_sel = cfg.selectors.get("title")
    summary_sel = cfg.selectors.get("summary")
    time_sel = cfg.selectors.get("time")

    if not article_sel or not title_sel:
        logger.warning("Missing required selectors (article, title) for %r", cfg.name)
        return []

    articles = soup.select(article_sel)
    for article in articles:
        # Title (usually an <a> tag)
        title_elem = article.select_one(title_sel)
        if not title_elem:
            continue

        # Extract title text and link
        if title_elem.name == "a":
            title = title_elem.get_text(strip=True)
            link = title_elem.get("href", "")
        else:
            # Title element contains an <a>
            link_elem = title_elem.find("a")
            if link_elem:
                title = link_elem.get_text(strip=True)
                link = link_elem.get("href", "")
            else:
                title = title_elem.get_text(strip=True)
                link = ""

        if not title:
            continue

        # Resolve relative URLs
        if link and not link.startswith(("http://", "https://")):
            link = urljoin(cfg.url, link)

        # Summary
        summary = None
        if summary_sel:
            summary_elem = article.select_one(summary_sel)
            if summary_elem:
                summary = summary_elem.get_text(strip=True)

        # Published time
        published_at = None
        if time_sel:
            time_elem = article.select_one(time_sel)
            if time_elem:
                # Try datetime attribute first
                datetime_attr = time_elem.get("datetime")
                if datetime_attr:
                    published_at = _parse_time_string(datetime_attr)
                # Fallback: text content
                if published_at is None:
                    published_at = _parse_time_string(time_elem.get_text(strip=True))

        items.append(
            NewsItem(
                title=title,
                url=link,
                source=cfg.name,
                category=category,
                published_at=published_at,
                summary=summary,
            )
        )

    return items
