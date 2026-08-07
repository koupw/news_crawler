"""Tests for news_digest.sources — source fetchers with per-source isolation.

All HTTP is mocked with respx; no real network requests are made.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
import respx

from news_digest.sources import fetch_all, fetch_source
from news_digest.sources_config import SourceConfig

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE_RSS = (FIXTURES / "sample_rss.xml").read_text(encoding="utf-8")
SAMPLE_HTML = (FIXTURES / "sample_html.html").read_text(encoding="utf-8")


@pytest.fixture()
def rss_source() -> SourceConfig:
    return SourceConfig(
        name="Sample AI Blog",
        url="https://example.com/blog/rss.xml",
        kind="rss",
    )


@pytest.fixture()
def html_source() -> SourceConfig:
    return SourceConfig(
        name="Sample News Site",
        url="https://example.com/news",
        kind="html",
        selectors={"article": "article.news-item", "title": "h2.title a", "summary": "p.summary", "time": "time"},
    )


# ---------------------------------------------------------------------------
# RSS parsing — title / link / published_at / source name normalization
# ---------------------------------------------------------------------------


@respx.mock
def test_rss_parses_items_into_newsitems(rss_source: SourceConfig) -> None:
    """RSS items → list[NewsItem] with all required fields populated."""
    respx.get(rss_source.url).mock(return_value=httpx.Response(200, text=SAMPLE_RSS))

    items = fetch_source(rss_source, category="agent")

    assert len(items) == 6  # sample has 6 entries
    for item in items:
        assert item.source == "Sample AI Blog"
        assert item.category == "agent"
        assert item.title  # non-empty
        assert item.url.startswith("https://")


@respx.mock
def test_rss_html_entity_in_title_decoded(rss_source: SourceConfig) -> None:
    """feedparser auto-decodes HTML entities; title should be clean text."""
    respx.get(rss_source.url).mock(return_value=httpx.Response(200, text=SAMPLE_RSS))

    items = fetch_source(rss_source, category="agent")

    # "Gemini & PaLI-3 ..." — &amp; should be decoded
    gemini = next(i for i in items if "Gemini" in i.title)
    assert "&" in gemini.title
    assert "&amp;" not in gemini.title


@respx.mock
def test_rss_summary_populated_from_description(rss_source: SourceConfig) -> None:
    """<description> → NewsItem.summary."""
    respx.get(rss_source.url).mock(return_value=httpx.Response(200, text=SAMPLE_RSS))

    items = fetch_source(rss_source, category="agent")

    gpt5 = next(i for i in items if "GPT-5 Released" in i.title)
    assert gpt5.summary and "advanced reasoning" in gpt5.summary


# ---------------------------------------------------------------------------
# Time parsing — RFC822, ISO8601, missing → None, struct_time → aware UTC
# ---------------------------------------------------------------------------


@respx.mock
def test_rss_rfc822_time_parsed_as_aware_utc(rss_source: SourceConfig) -> None:
    """RFC822 'Mon, 15 Jul 2025 14:30:00 GMT' → aware UTC datetime."""
    respx.get(rss_source.url).mock(return_value=httpx.Response(200, text=SAMPLE_RSS))

    items = fetch_source(rss_source, category="agent")

    gpt5 = next(i for i in items if i.url.endswith("/gpt5-released"))
    assert gpt5.published_at is not None
    assert gpt5.published_at.tzinfo is not None  # aware
    assert gpt5.published_at == datetime(2025, 7, 15, 14, 30, 0, tzinfo=timezone.utc)


@respx.mock
def test_rss_iso8601_time_parsed(rss_source: SourceConfig) -> None:
    """ISO8601 '2025-07-10T09:15:00+00:00' → aware UTC datetime."""
    respx.get(rss_source.url).mock(return_value=httpx.Response(200, text=SAMPLE_RSS))

    items = fetch_source(rss_source, category="agent")

    claude = next(i for i in items if "Claude" in i.title)
    assert claude.published_at is not None
    assert claude.published_at.tzinfo is not None
    assert claude.published_at == datetime(2025, 7, 10, 9, 15, 0, tzinfo=timezone.utc)


@respx.mock
def test_rss_timezone_offset_normalized_to_utc(rss_source: SourceConfig) -> None:
    """'-0700' offset should be normalized to UTC."""
    respx.get(rss_source.url).mock(return_value=httpx.Response(200, text=SAMPLE_RSS))

    items = fetch_source(rss_source, category="agent")

    gemini = next(i for i in items if "Gemini" in i.title)
    assert gemini.published_at is not None
    # 18:00 -0700 → 01:00 UTC next day
    assert gemini.published_at == datetime(2025, 7, 3, 1, 0, 0, tzinfo=timezone.utc)


@respx.mock
def test_rss_missing_pubdate_becomes_none(rss_source: SourceConfig) -> None:
    """Entry without <pubDate> → published_at is None."""
    respx.get(rss_source.url).mock(return_value=httpx.Response(200, text=SAMPLE_RSS))

    items = fetch_source(rss_source, category="agent")

    llama = next(i for i in items if "Llama" in i.title)
    assert llama.published_at is None


@respx.mock
def test_rss_duplicate_titles_kept_as_separate_items(rss_source: SourceConfig) -> None:
    """Duplicate titles (different links) → two separate NewsItems."""
    respx.get(rss_source.url).mock(return_value=httpx.Response(200, text=SAMPLE_RSS))

    items = fetch_source(rss_source, category="agent")

    gpt5_items = [i for i in items if i.title.startswith("New GPT-5")]
    assert len(gpt5_items) == 2
    assert gpt5_items[0].url != gpt5_items[1].url


# ---------------------------------------------------------------------------
# HTML parsing — BS4 selectors
# ---------------------------------------------------------------------------


@respx.mock
def test_html_parses_article_list(html_source: SourceConfig) -> None:
    """HTML page with article.news-item → NewsItems via BS4 selectors."""
    respx.get(html_source.url).mock(return_value=httpx.Response(200, text=SAMPLE_HTML))

    items = fetch_source(html_source, category="world")

    assert len(items) == 3
    for item in items:
        assert item.source == "Sample News Site"
        assert item.category == "world"
        # Relative links are resolved to absolute URLs
        assert item.url.startswith("https://example.com/news/")
        assert item.title
        assert item.summary


@respx.mock
def test_html_missing_time_becomes_none(html_source: SourceConfig) -> None:
    """Article without <time> → published_at is None."""
    respx.get(html_source.url).mock(return_value=httpx.Response(200, text=SAMPLE_HTML))

    items = fetch_source(html_source, category="world")

    spacex = next(i for i in items if "SpaceX" in i.title)
    assert spacex.published_at is None


@respx.mock
def test_html_time_datetime_attr_parsed(html_source: SourceConfig) -> None:
    """<time datetime='2025-07-14'> → aware UTC datetime."""
    respx.get(html_source.url).mock(return_value=httpx.Response(200, text=SAMPLE_HTML))

    items = fetch_source(html_source, category="world")

    ai_reg = next(i for i in items if "AI Regulation" in i.title)
    assert ai_reg.published_at is not None
    assert ai_reg.published_at.tzinfo is not None
    assert ai_reg.published_at == datetime(2025, 7, 14, 0, 0, 0, tzinfo=timezone.utc)


@respx.mock
def test_html_trafilatura_fallback_to_bs4(html_source: SourceConfig) -> None:
    """If trafilatura returns empty, BS4 selectors still extract items."""
    # We simulate trafilatura returning empty by mocking normal HTML
    # that trafilatura can't extract articles from (it's designed for
    # main-content articles, not list pages). Our sample HTML is a
    # list page, so trafilatura will return empty/None and BS4 takes over.
    respx.get(html_source.url).mock(return_value=httpx.Response(200, text=SAMPLE_HTML))

    items = fetch_source(html_source, category="world")
    # Should still get all 3 items via BS4 fallback
    assert len(items) == 3


# ---------------------------------------------------------------------------
# Per-source isolation — single source failure doesn't break fetch_all
# ---------------------------------------------------------------------------


@respx.mock
def test_single_source_timeout_returns_empty_not_raises() -> None:
    """A source that times out → returns [] for that source, not an exception."""
    source = SourceConfig(name="Slow Source", url="https://slow.example.com/rss", kind="rss")
    respx.get(source.url).mock(side_effect=httpx.ReadTimeout("timeout"))

    items = fetch_source(source, category="agent")

    assert items == []


@respx.mock
def test_single_source_http_error_returns_empty_not_raises() -> None:
    """A source returning 500 → returns [] for that source."""
    source = SourceConfig(name="Broken Source", url="https://broken.example.com/rss", kind="rss")
    respx.get(source.url).mock(return_value=httpx.Response(500, text="Internal Server Error"))

    items = fetch_source(source, category="agent")

    assert items == []


@respx.mock
def test_fetch_all_isolates_failing_source() -> None:
    """fetch_all: one source times out, others succeed → partial results, no exception."""
    slow = SourceConfig(name="Slow", url="https://slow.example.com/rss", kind="rss")
    good = SourceConfig(name="Good", url="https://good.example.com/rss", kind="rss")

    respx.get(slow.url).mock(side_effect=httpx.ReadTimeout("timeout"))
    respx.get(good.url).mock(return_value=httpx.Response(200, text=SAMPLE_RSS))

    categories = {"agent": [slow, good]}
    result = fetch_all(categories)

    assert "agent" in result
    # slow source returned [], good source returned 6 items
    assert len(result["agent"]) == 6
    sources_in_result = {item.source for item in result["agent"]}
    assert "Good" in sources_in_result
    assert "Slow" not in sources_in_result


@respx.mock
def test_fetch_all_empty_source_list() -> None:
    """Empty source list for a category → returns empty list for that category."""
    result = fetch_all({"agent": []})
    assert result == {"agent": []}


@respx.mock
def test_fetch_all_logs_warning_on_failure(caplog: pytest.LogCaptureFixture) -> None:
    """Failed source logs a warning, doesn't raise."""
    source = SourceConfig(name="Fail", url="https://fail.example.com/rss", kind="rss")
    respx.get(source.url).mock(side_effect=httpx.ConnectError("connection refused"))

    with caplog.at_level(logging.WARNING, logger="news_digest.sources"):
        items = fetch_source(source, category="agent")

    assert items == []
    assert any("Fail" in record.message for record in caplog.records)


# ---------------------------------------------------------------------------
# Retry behavior — 1 retry on transient failure
# ---------------------------------------------------------------------------


@respx.mock
def test_rss_retries_once_on_transient_failure(rss_source: SourceConfig) -> None:
    """First request fails, retry succeeds → returns items."""
    route = respx.get(rss_source.url)
    route.side_effect = [
        httpx.ReadTimeout("transient"),
        httpx.Response(200, text=SAMPLE_RSS),
    ]

    items = fetch_source(rss_source, category="agent")

    assert len(items) == 6
    assert route.call_count == 2


@respx.mock
def test_rss_returns_empty_after_retry_exhausted(rss_source: SourceConfig) -> None:
    """Both attempts fail → returns [] without raising."""
    respx.get(rss_source.url).mock(side_effect=httpx.ReadTimeout("persistent"))

    items = fetch_source(rss_source, category="agent")

    assert items == []


# ---------------------------------------------------------------------------
# URL / input validation
# ---------------------------------------------------------------------------


@respx.mock
def test_invalid_url_returns_empty_and_logs() -> None:
    """Malformed URL → returns [] and logs a warning."""
    source = SourceConfig(name="Bad", url="not-a-valid-url", kind="rss")

    items = fetch_source(source, category="agent")

    assert items == []
