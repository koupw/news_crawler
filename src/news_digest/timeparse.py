"""Time parsing helpers — from sources.py extracted (F2).

Pure time-string parsing used by the RSS/HTML source fetchers. This module
is a verbatim move of the parsing logic out of ``sources.py`` (to keep that
file under the 250-line limit); no parsing behavior was changed.
"""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import feedparser

logger = logging.getLogger("news_digest.timeparse")


def parse_feedparser_time(entry: feedparser.FeedParserDict) -> datetime | None:
    """Extract published time from feedparser entry → aware UTC datetime or None.

    feedparser provides ``published_parsed`` as a ``time.struct_time`` in UTC.
    """
    # Prefer published_parsed (struct_time in UTC)
    if hasattr(entry, "published_parsed") and entry.published_parsed is not None:
        return struct_time_to_utc(entry.published_parsed)

    # Fallback: published (string) — try parsing
    if hasattr(entry, "published") and entry.published:
        return parse_time_string(entry.published)

    return None


def struct_time_to_utc(tm: time.struct_time) -> datetime:
    """Convert time.struct_time to aware UTC datetime."""
    # feedparser's struct_time is already in UTC
    return datetime(*tm[:6], tzinfo=UTC)


def parse_time_string(time_str: str) -> datetime | None:
    """Parse various time string formats → aware UTC datetime or None."""
    time_str = time_str.strip()
    if not time_str:
        return None

    # Try ISO8601 formats
    for fmt in (
        "%Y-%m-%dT%H:%M:%S%z",  # 2025-07-10T09:15:00+00:00
        "%Y-%m-%dT%H:%M:%SZ",   # 2025-07-10T09:15:00Z
        "%Y-%m-%d %H:%M:%S%z",  # 2025-07-10 09:15:00+00:00
        "%Y-%m-%d %H:%M:%S",    # 2025-07-10 09:15:00 (assume UTC)
        "%Y-%m-%d",              # 2025-07-10 (date only)
    ):
        try:
            dt = datetime.strptime(  # noqa: DTZ007 — loop matches both aware (%z) and naive formats
                time_str, fmt
            )
            # Ensure timezone-aware
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            else:
                # Convert to UTC
                dt = dt.astimezone(UTC)
            return dt
        except ValueError:
            continue

    # Try RFC822 (common in RSS)
    try:
        from email.utils import parsedate_to_datetime
        dt = parsedate_to_datetime(time_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        else:
            dt = dt.astimezone(UTC)
        return dt
    except (ValueError, TypeError):
        pass

    logger.debug("Could not parse time string: %r", time_str)
    return None
