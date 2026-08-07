"""Tests for ranking module: dedup, normalize_title, select_top."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from news_digest.models import NewsItem


def _item(
    title: str,
    url: str,
    source: str = "src",
    category: str = "agent",
    published_at: datetime | None = None,
    summary: str | None = None,
) -> NewsItem:
    return NewsItem(
        title=title,
        url=url,
        source=source,
        category=category,
        published_at=published_at,
        summary=summary,
    )


def _dt(minutes_ago: int) -> datetime:
    """Return an aware UTC datetime ``minutes_ago`` minutes before a fixed reference."""
    ref = datetime(2025, 8, 7, 12, 0, tzinfo=timezone.utc)
    from datetime import timedelta

    return ref - timedelta(minutes=minutes_ago)


# ---------------------------------------------------------------------------
# normalize_title
# ---------------------------------------------------------------------------


class TestNormalizeTitle:
    def test_lowercase(self) -> None:
        from news_digest.ranking import normalize_title

        assert normalize_title("Foo Bar") == normalize_title("foo bar")

    def test_punctuation_removed(self) -> None:
        from news_digest.ranking import normalize_title

        assert normalize_title("Foo, Bar!") == normalize_title("Foo Bar")

    def test_hyphen_treated_as_separator(self) -> None:
        from news_digest.ranking import normalize_title

        # 'foo-bar' should normalize same as 'foo bar'
        assert normalize_title("foo-bar") == normalize_title("foo bar")

    def test_whitespace_collapsed(self) -> None:
        from news_digest.ranking import normalize_title

        assert normalize_title("foo   bar") == normalize_title("foo bar")

    def test_fullwidth_characters(self) -> None:
        from news_digest.ranking import normalize_title

        # Fullwidth 'ＡＢＣ' (U+FF21 U+FF22 U+FF23) should normalize same as 'abc'
        assert normalize_title("ＡＢＣ") == normalize_title("abc")

    def test_unicode_whitespace(self) -> None:
        from news_digest.ranking import normalize_title

        # Various unicode whitespace should collapse
        assert normalize_title("foo\u3000bar") == normalize_title("foo bar")  # ideographic space
        assert normalize_title("foo\u00a0bar") == normalize_title("foo bar")  # non-breaking space

    def test_empty_string(self) -> None:
        from news_digest.ranking import normalize_title

        assert normalize_title("") == ""

    def test_only_punctuation_and_whitespace(self) -> None:
        from news_digest.ranking import normalize_title

        # P*/Z* chars (punctuation + whitespace) collapse to empty.
        assert normalize_title("!,  ... ;; ——") == ""
        assert normalize_title("   \t\n  \u3000  ") == ""

    def test_symbols_survive_normalization(self) -> None:
        # Currency (Sc), modifier (Sk), math (Sm) symbols are content, not separators
        from news_digest.ranking import normalize_title

        assert "$" in normalize_title("$100")
        assert "^" in normalize_title("a^b")

    def test_cjk_characters_preserved(self) -> None:
        from news_digest.ranking import normalize_title

        # CJK characters are not punctuation - they should be preserved
        result = normalize_title("人工智能 AI")
        assert "人工智能" in result
        assert "ai" in result


# ---------------------------------------------------------------------------
# dedup
# ---------------------------------------------------------------------------


class TestDedup:
    def test_empty_input(self) -> None:
        from news_digest.ranking import dedup

        assert dedup([]) == []

    def test_no_duplicates(self) -> None:
        from news_digest.ranking import dedup

        items = [
            _item("A", "http://a.com/1"),
            _item("B", "http://b.com/2"),
        ]
        result = dedup(items)
        assert len(result) == 2
        assert result == items

    def test_exact_url_dedup_keeps_first(self) -> None:
        from news_digest.ranking import dedup

        items = [
            _item("Title A", "http://a.com/1"),
            _item("Title B", "http://a.com/1"),  # same URL, different title
        ]
        result = dedup(items)
        assert len(result) == 1
        assert result[0].title == "Title A"

    def test_normalized_title_dedup_keeps_first(self) -> None:
        from news_digest.ranking import dedup

        items = [
            _item("Foo Bar", "http://a.com/1"),
            _item("foo-bar", "http://b.com/2"),  # different URL, same normalized title
        ]
        result = dedup(items)
        assert len(result) == 1
        assert result[0].title == "Foo Bar"
        assert result[0].url == "http://a.com/1"

    def test_title_dedup_with_punctuation(self) -> None:
        from news_digest.ranking import dedup

        items = [
            _item("Breaking: Big News!", "http://a.com/1"),
            _item("breaking big news", "http://b.com/2"),
        ]
        result = dedup(items)
        assert len(result) == 1
        assert result[0].title == "Breaking: Big News!"

    def test_url_dedup_takes_priority_over_title(self) -> None:
        from news_digest.ranking import dedup

        # Same URL, different titles -> URL dedup keeps first
        # The second item with a different URL but same title as first -> already gone via URL
        items = [
            _item("Title A", "http://a.com/1"),
            _item("Title B", "http://a.com/1"),  # dup by URL
            _item("Title A", "http://c.com/3"),  # dup by normalized title
        ]
        result = dedup(items)
        assert len(result) == 1
        assert result[0].title == "Title A"
        assert result[0].url == "http://a.com/1"

    def test_same_title_different_url_kept(self) -> None:
        from news_digest.ranking import dedup

        items = [
            _item("Foo Bar", "http://a.com/1"),
            _item("Foo Bar", "http://b.com/2"),  # same title, different URL -> dup by title
        ]
        result = dedup(items)
        assert len(result) == 1

    def test_case_insensitive_title_dedup(self) -> None:
        from news_digest.ranking import dedup

        items = [
            _item("FOO BAR", "http://a.com/1"),
            _item("foo bar", "http://b.com/2"),
            _item("Foo Bar", "http://c.com/3"),
        ]
        result = dedup(items)
        assert len(result) == 1
        assert result[0].title == "FOO BAR"

    def test_dedup_preserves_order(self) -> None:
        from news_digest.ranking import dedup

        items = [
            _item("C", "http://c.com/3"),
            _item("A", "http://a.com/1"),
            _item("B", "http://b.com/2"),
        ]
        result = dedup(items)
        assert [i.title for i in result] == ["C", "A", "B"]


# ---------------------------------------------------------------------------
# select_top
# ---------------------------------------------------------------------------


class TestSelectTop:
    def test_empty_input_returns_empty(self) -> None:
        from news_digest.ranking import select_top

        assert select_top([], "agent") == []

    def test_fewer_than_limit_returns_all(self) -> None:
        from news_digest.ranking import select_top

        items = [
            _item("A", "http://a.com/1", published_at=_dt(10)),
            _item("B", "http://b.com/2", published_at=_dt(5)),
        ]
        result = select_top(items, "agent", limit=10)
        assert len(result) == 2

    def test_default_limit_is_10(self) -> None:
        from news_digest.ranking import select_top

        items = [_item(f"T{i}", f"http://a.com/{i}", published_at=_dt(i)) for i in range(15)]
        result = select_top(items, "agent")
        assert len(result) == 10

    def test_explicit_limit_truncates(self) -> None:
        from news_digest.ranking import select_top

        items = [_item(f"T{i}", f"http://a.com/{i}", published_at=_dt(i)) for i in range(15)]
        result = select_top(items, "agent", limit=5)
        assert len(result) == 5

    def test_sorted_by_published_at_descending(self) -> None:
        from news_digest.ranking import select_top

        items = [
            _item("old", "http://a.com/1", published_at=_dt(100)),
            _item("new", "http://a.com/2", published_at=_dt(1)),
            _item("mid", "http://a.com/3", published_at=_dt(50)),
        ]
        result = select_top(items, "agent")
        assert [i.title for i in result] == ["new", "mid", "old"]

    def test_none_published_at_at_end(self) -> None:
        from news_digest.ranking import select_top

        items = [
            _item("no-time-1", "http://a.com/1", published_at=None),
            _item("has-time", "http://a.com/2", published_at=_dt(10)),
            _item("no-time-2", "http://a.com/3", published_at=None),
        ]
        result = select_top(items, "agent")
        # Items with time come first, sorted by time descending; None items at end, in original order
        assert result[0].title == "has-time"
        assert result[1].title == "no-time-1"
        assert result[2].title == "no-time-2"

    def test_none_published_at_preserves_relative_order(self) -> None:
        from news_digest.ranking import select_top

        items = [
            _item("no-time-A", "http://a.com/1", published_at=None),
            _item("no-time-B", "http://a.com/2", published_at=None),
            _item("no-time-C", "http://a.com/3", published_at=None),
        ]
        result = select_top(items, "agent")
        assert [i.title for i in result] == ["no-time-A", "no-time-B", "no-time-C"]

    def test_dedup_applied_before_sort(self) -> None:
        from news_digest.ranking import select_top

        items = [
            _item("A", "http://a.com/1", published_at=_dt(10)),
            _item("A", "http://a.com/1", published_at=_dt(5)),  # same URL, earlier time
        ]
        result = select_top(items, "agent")
        assert len(result) == 1
        # Keeps first occurrence (original published_at=_dt(10))
        assert result[0].published_at == _dt(10)

    def test_title_dedup_applied(self) -> None:
        from news_digest.ranking import select_top

        items = [
            _item("Foo Bar", "http://a.com/1", published_at=_dt(10)),
            _item("foo-bar", "http://b.com/2", published_at=_dt(5)),
        ]
        result = select_top(items, "agent")
        assert len(result) == 1
        assert result[0].title == "Foo Bar"

    def test_mixed_scenarios(self) -> None:
        from news_digest.ranking import select_top

        # _dt(minutes_ago): larger = older. ref = 12:00.
        # A t=10:20, B t=11:10, a t=10:40 (dup title with A), D None,
        # E t=11:50 (dup URL with A), F t=11:40
        items = [
            _item("A", "http://a.com/1", published_at=_dt(100)),
            _item("B", "http://b.com/1", published_at=_dt(50)),
            _item("a", "http://c.com/3", published_at=_dt(80)),  # dup title w/ A (norm)
            _item("D", "http://d.com/4", published_at=None),
            _item("E", "http://a.com/1", published_at=_dt(10)),  # dup URL w/ A
            _item("F", "http://f.com/6", published_at=_dt(20)),
        ]
        result = select_top(items, "agent")
        # After dedup: A(10:20), B(11:10), D(None), F(11:40)
        # Descending: F(11:40), B(11:10), A(10:20), D(None)
        assert len(result) == 4
        assert [i.title for i in result] == ["F", "B", "A", "D"]

    def test_truncation_with_limit(self) -> None:
        from news_digest.ranking import select_top

        items = [_item(f"T{i}", f"http://a.com/{i}", published_at=_dt(i)) for i in range(20)]
        result = select_top(items, "agent", limit=3)
        assert len(result) == 3
        # Most recent first
        assert [i.title for i in result] == ["T0", "T1", "T2"]

    def test_category_parameter_accepted(self) -> None:
        from news_digest.ranking import select_top

        # category param is accepted and does not crash
        items = [_item("A", "http://a.com/1", category="stock", published_at=_dt(10))]
        result = select_top(items, "stock")
        assert len(result) == 1

    def test_stable_sort_with_equal_times(self) -> None:
        from news_digest.ranking import select_top

        same_time = _dt(10)
        items = [
            _item("first", "http://a.com/1", published_at=same_time),
            _item("second", "http://a.com/2", published_at=same_time),
            _item("third", "http://a.com/3", published_at=same_time),
        ]
        result = select_top(items, "agent")
        # Stable sort: original order preserved for equal keys
        assert [i.title for i in result] == ["first", "second", "third"]
