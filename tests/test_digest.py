"""Tests for HTML + plain-text digest rendering (Todo 6)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

from news_digest.models import NewsItem

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _item(
    title: str,
    *,
    url: str = "https://example.com/a",
    source: str = "ExSrc",
    category: str = "agent",
    published_at: datetime | None = None,
) -> NewsItem:
    return NewsItem(
        title=title,
        url=url,
        source=source,
        category=category,
        published_at=published_at,
    )


def _three_categories() -> dict[str, list[NewsItem]]:
    """One item per category, easy to assert on."""
    t = datetime(2026, 8, 7, 0, 30, tzinfo=UTC)  # -> 08:30 Shanghai (+08:00)
    return {
        "agent": [_item("Agent News 1", url="https://a.example/1", source="VB", category="agent", published_at=t)],
        "stock": [_item("Stock News 1", url="https://b.example/1", source="CLS", category="stock", published_at=t)],
        "world": [_item("World News 1", url="https://c.example/1", source="HQ", category="world", published_at=t)],
    }


# ---------------------------------------------------------------------------
# CATEGORY_TITLES mapping
# ---------------------------------------------------------------------------

class TestCategoryTitles:
    def test_known_chinese_titles(self) -> None:
        from news_digest.digest import CATEGORY_TITLES

        assert CATEGORY_TITLES["agent"] == "AI/Agent 十大新闻"
        assert CATEGORY_TITLES["stock"] == "A股十大新闻"
        assert CATEGORY_TITLES["world"] == "世界十大新闻"

    def test_all_three_keys_present(self) -> None:
        from news_digest.digest import CATEGORY_TITLES

        assert set(CATEGORY_TITLES.keys()) == {"agent", "stock", "world"}


# ---------------------------------------------------------------------------
# HTML rendering — structure
# ---------------------------------------------------------------------------

class TestRenderHtmlStructure:
    def test_returns_html_document(self) -> None:
        from news_digest.digest import render_html

        html = render_html(_three_categories())
        assert html.lstrip().lower().startswith("<!doctype html")
        assert "<html" in html.lower()
        assert "<head" in html.lower()
        assert "<body" in html.lower()

    def test_three_sections_exist(self) -> None:
        from news_digest.digest import render_html

        html = render_html(_three_categories())
        assert "AI/Agent 十大新闻" in html
        assert "A股十大新闻" in html
        assert "世界十大新闻" in html

    def test_sections_in_fixed_order_agent_stock_world(self) -> None:
        from news_digest.digest import render_html

        html = render_html(_three_categories())
        i_agent = html.index("AI/Agent 十大新闻")
        i_stock = html.index("A股十大新闻")
        i_world = html.index("世界十大新闻")
        assert i_agent < i_stock < i_world

    def test_item_has_number_link_source_time(self) -> None:
        from news_digest.digest import render_html

        html = render_html(_three_categories())
        # agent item: number "1.", link to URL, source "VB", time "08:30"
        assert 'href="https://a.example/1"' in html
        assert "Agent News 1" in html
        assert "VB" in html
        assert "08:30" in html
        # stock source
        assert "CLS" in html
        assert 'href="https://b.example/1"' in html
        # world source
        assert "HQ" in html
        assert 'href="https://c.example/1"' in html

    def test_table_layout_inline_css(self) -> None:
        from news_digest.digest import render_html

        html = render_html(_three_categories())
        assert "<table" in html
        # Inline CSS: style attribute present
        assert "style=" in html
        # No <link rel=stylesheet> and no <style> tag content relied upon
        assert "<link" not in html
        # Style tag allowed for base reset but not required for layout
        # (we just assert no external stylesheet dependency)


# ---------------------------------------------------------------------------
# HTML rendering — datetime
# ---------------------------------------------------------------------------

class TestRenderHtmlDatetime:
    def test_aware_utc_to_shanghai(self) -> None:
        """2026-08-07T00:30:00+00:00 -> 2026-08-07 08:30 Shanghai."""
        from news_digest.digest import render_html

        dt = datetime(2026, 8, 7, 0, 30, tzinfo=UTC)
        cats = {"agent": [_item("T", published_at=dt)], "stock": [], "world": []}
        html = render_html(cats)
        assert "2026-08-07 08:30" in html

    def test_aware_utc_with_offset_normalized(self) -> None:
        """A non-UTC aware datetime is converted to Shanghai correctly."""
        from news_digest.digest import render_html

        # +03:00 at 10:00 -> UTC 07:00 -> Shanghai 15:00
        tz_plus3 = timezone(timedelta(hours=3))
        dt = datetime(2026, 8, 7, 10, 0, tzinfo=tz_plus3)
        cats = {"agent": [_item("T", published_at=dt)], "stock": [], "world": []}
        html = render_html(cats)
        assert "2026-08-07 15:00" in html

    def test_naive_datetime_treated_as_utc(self) -> None:
        """Naive datetime (no tzinfo) is treated as UTC and converted."""
        from news_digest.digest import render_html

        dt = datetime(2026, 8, 7, 0, 30)  # noqa: DTZ001 — intentionally naive; this test exercises the naive-input branch
        cats = {"agent": [_item("T", published_at=dt)], "stock": [], "world": []}
        html = render_html(cats)
        assert "2026-08-07 08:30" in html

    def test_none_published_at_shows_dash(self) -> None:
        from news_digest.digest import render_html

        cats = {"agent": [_item("T", published_at=None)], "stock": [], "world": []}
        html = render_html(cats)
        # The placeholder for missing time should be "—" (em-dash)
        assert "—" in html

    def test_date_also_shown_in_shanghai(self) -> None:
        """UTC late-night (23:00) -> Shanghai next day (07:00 next day)."""
        from news_digest.digest import render_html

        dt = datetime(2026, 8, 6, 23, 0, tzinfo=UTC)  # -> 2026-08-07 07:00 Shanghai
        cats = {"agent": [_item("T", published_at=dt)], "stock": [], "world": []}
        html = render_html(cats)
        assert "2026-08-07 07:00" in html


# ---------------------------------------------------------------------------
# HTML rendering — escaping / XSS
# ---------------------------------------------------------------------------

class TestRenderHtmlEscaping:
    def test_script_injection_escaped(self) -> None:
        from news_digest.digest import render_html

        evil_title = "<script>alert(1)</script>"
        cats = {"agent": [_item(evil_title)], "stock": [], "world": []}
        html = render_html(cats)
        # The raw '<script>' tag must not appear literally in the HTML output.
        assert "<script>" not in html
        # The escaped form should appear.
        assert "&lt;script&gt;" in html

    def test_img_onerror_escaped(self) -> None:
        from news_digest.digest import render_html

        evil_title = '<img src=x onerror="alert(1)">'
        cats = {"agent": [_item(evil_title)], "stock": [], "world": []}
        html = render_html(cats)
        # No raw unquoted <img ...> tag inside the item text area (the whole
        # title must be escaped, so the literal '<img' must not appear).
        assert "<img" not in html
        assert "&lt;img" in html

    def test_ampersand_and_quotes_escaped(self) -> None:
        from news_digest.digest import render_html

        title = 'A & B "quoted" <tag>'
        cats = {"agent": [_item(title)], "stock": [], "world": []}
        html = render_html(cats)
        assert "&amp;" in html
        assert "&lt;" in html
        assert "&gt;" in html
        # The raw title should not be present unescaped
        assert 'A & B "quoted" <tag>' not in html


# ---------------------------------------------------------------------------
# HTML rendering — empty category placeholder
# ---------------------------------------------------------------------------

class TestRenderHtmlEmpty:
    def test_empty_category_placeholder(self) -> None:
        from news_digest.digest import render_html

        cats = {"agent": [], "stock": [], "world": []}
        html = render_html(cats)
        # All three categories empty -> placeholder appears (3 times)
        assert html.count("本类暂无可用内容") == 3

    def test_only_one_category_empty(self) -> None:
        from news_digest.digest import render_html

        cats: dict[str, list[NewsItem]] = {
            "agent": [_item("T")],
            "stock": [],
            "world": [_item("T", category="world")],
        }
        html = render_html(cats)
        assert html.count("本类暂无可用内容") == 1


# ---------------------------------------------------------------------------
# HTML rendering — truncation to 10
# ---------------------------------------------------------------------------

class TestRenderHtmlTruncation:
    def test_more_than_10_items_truncated(self) -> None:
        from news_digest.digest import render_html

        items = [_item(f"T{i}", url=f"https://e.com/{i}") for i in range(15)]
        cats = {"agent": items, "stock": [], "world": []}
        html = render_html(cats)
        assert "T9" in html
        assert "T10" not in html
        assert "T14" not in html

    def test_exactly_10_items_all_rendered(self) -> None:
        from news_digest.digest import render_html

        items = [_item(f"T{i}", url=f"https://e.com/{i}") for i in range(10)]
        cats = {"agent": items, "stock": [], "world": []}
        html = render_html(cats)
        for i in range(10):
            assert f"T{i}" in html


# ---------------------------------------------------------------------------
# HTML rendering — unknown category
# ---------------------------------------------------------------------------

class TestRenderHtmlUnknownCategory:
    def test_unknown_key_rendered_as_raw_key(self) -> None:
        """A category key not in CATEGORY_TITLES still gets a section with its raw key as title."""
        from news_digest.digest import render_html

        cats = {"agent": [], "stock": [], "world": [], "sports": [_item("S")]}
        html = render_html(cats)
        # The raw key should appear somewhere as a section title
        assert "sports" in html


# ---------------------------------------------------------------------------
# HTML rendering — UTF-8 Chinese
# ---------------------------------------------------------------------------

class TestRenderHtmlUtf8:
    def test_chinese_content_preserved(self) -> None:
        from news_digest.digest import render_html

        cats = {
            "agent": [_item("AI大模型最新进展")],
            "stock": [_item("A股早盘行情")],
            "world": [_item("中东局势")],
        }
        html = render_html(cats)
        assert "AI大模型最新进展" in html
        assert "A股早盘行情" in html
        assert "中东局势" in html


# ---------------------------------------------------------------------------
# Plain text rendering
# ---------------------------------------------------------------------------

class TestRenderPlain:
    def test_contains_section_titles(self) -> None:
        from news_digest.digest import render_plain

        text = render_plain(_three_categories())
        assert "AI/Agent 十大新闻" in text
        assert "A股十大新闻" in text
        assert "世界十大新闻" in text

    def test_contains_number_title_url(self) -> None:
        from news_digest.digest import render_plain

        text = render_plain(_three_categories())
        # Agent item URL must appear
        assert "https://a.example/1" in text
        assert "Agent News 1" in text
        assert "https://b.example/1" in text
        assert "https://c.example/1" in text

    def test_contains_source_and_time(self) -> None:
        from news_digest.digest import render_plain

        text = render_plain(_three_categories())
        assert "VB" in text
        assert "08:30" in text

    def test_empty_category_placeholder(self) -> None:
        from news_digest.digest import render_plain

        cats = {"agent": [], "stock": [], "world": []}
        text = render_plain(cats)
        assert text.count("本类暂无可用内容") == 3

    def test_none_time_dash(self) -> None:
        from news_digest.digest import render_plain

        cats = {"agent": [_item("T", published_at=None)], "stock": [], "world": []}
        text = render_plain(cats)
        assert "—" in text

    def test_more_than_10_truncated(self) -> None:
        from news_digest.digest import render_plain

        items = [_item(f"T{i}", url=f"https://e.com/{i}") for i in range(15)]
        cats = {"agent": items, "stock": [], "world": []}
        text = render_plain(cats)
        assert "T9" in text
        assert "T10" not in text

    def test_sections_in_order(self) -> None:
        from news_digest.digest import render_plain

        text = render_plain(_three_categories())
        i_agent = text.index("AI/Agent 十大新闻")
        i_stock = text.index("A股十大新闻")
        i_world = text.index("世界十大新闻")
        assert i_agent < i_stock < i_world


# ---------------------------------------------------------------------------
# Non-empty output
# ---------------------------------------------------------------------------

class TestOutputNonEmpty:
    def test_render_html_non_empty(self) -> None:
        from news_digest.digest import render_html

        html = render_html(_three_categories())
        assert html and html.strip()

    def test_render_plain_non_empty(self) -> None:
        from news_digest.digest import render_plain

        text = render_plain(_three_categories())
        assert text and text.strip()

    def test_render_html_non_empty_when_all_empty(self) -> None:
        from news_digest.digest import render_html

        html = render_html({"agent": [], "stock": [], "world": []})
        # Still non-empty because of placeholders + structure
        assert html and html.strip()


# ---------------------------------------------------------------------------
# Timezone parameter
# ---------------------------------------------------------------------------

class TestTimezoneParam:
    def test_custom_timezone(self) -> None:
        """Passing tz='UTC' renders the time in UTC, not Shanghai."""
        from news_digest.digest import render_html

        dt = datetime(2026, 8, 7, 0, 30, tzinfo=UTC)
        cats = {"agent": [_item("T", published_at=dt)], "stock": [], "world": []}
        html = render_html(cats, tz="UTC")
        assert "2026-08-07 00:30" in html
        # Shanghai time (08:30) should NOT appear
        assert "2026-08-07 08:30" not in html
