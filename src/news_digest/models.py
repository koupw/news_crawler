"""Domain models for the news digest pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class NewsItem:
    """A single news item fetched from a source.

    Fields
    ------
    title:
        Headline text (HTML entities already decoded by the parser).
    url:
        Canonical link to the article. May be relative for HTML-sourced items;
        downstream code is expected to resolve against the source base URL.
    source:
        Human-readable source name (mirrors ``SourceConfig.name``).
    category:
        The category this item belongs to (``agent``, ``stock``, ``world``).
    published_at:
        Aware UTC datetime when the article was published, or ``None`` if the
        source did not provide a parseable timestamp.
    summary:
        Optional short description / lead paragraph.
    """

    title: str
    url: str
    source: str
    category: str
    published_at: datetime | None
    summary: str | None = None
