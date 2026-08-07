"""Tests for news_digest.sources_config.load_sources (tomllib loader).

Covers:
- Valid 3-category TOML (agent/stock/world)
- Source with optional selectors dict
- Source with kind='html' (second valid kind)
- Unknown kind → ValueError
- Missing 'url' field → ValueError
- Missing 'name' field → ValueError
- Unknown top-level category → ValueError
- Empty TOML file (no sources) → ValueError
"""

from __future__ import annotations

import pathlib

import pytest

VALID_TOML = """\
[[agent]]
name = "OpenAI Blog"
url = "https://openai.com/blog/rss.xml"
kind = "rss"

[[agent]]
name = "Anthropic"
url = "https://www.anthropic.com/news"
kind = "html"
selectors = { title = "h1", body = "article" }

[[stock]]
name = "Yahoo Finance"
url = "https://finance.yahoo.com/rss/topstories"
kind = "rss"

[[world]]
name = "BBC World"
url = "https://feeds.bbci.co.uk/news/world/rss.xml"
kind = "rss"
"""


def _write(tmp_path, filename: str, content: str) -> pathlib.Path:
    p = tmp_path / filename
    p.write_text(content, encoding="utf-8")
    return p


def test_valid_three_category_parse(tmp_path):
    """load_sources returns a dict keyed by category with correct SourceConfigs."""
    from news_digest.sources_config import SourceConfig, load_sources

    path = _write(tmp_path, "sources.toml", VALID_TOML)
    result = load_sources(path)

    # Top-level keys must be exactly the three valid categories
    assert set(result.keys()) == {"agent", "stock", "world"}

    # agent: 2 entries, order preserved
    assert len(result["agent"]) == 2
    a0 = result["agent"][0]
    assert isinstance(a0, SourceConfig)
    assert a0.name == "OpenAI Blog"
    assert a0.url == "https://openai.com/blog/rss.xml"
    assert a0.kind == "rss"
    assert a0.selectors is None

    a1 = result["agent"][1]
    assert a1.kind == "html"
    assert a1.selectors == {"title": "h1", "body": "article"}

    # stock: 1 entry
    assert len(result["stock"]) == 1
    assert result["stock"][0].name == "Yahoo Finance"

    # world: 1 entry
    assert len(result["world"]) == 1
    assert result["world"][0].name == "BBC World"


def test_unknown_kind_raises(tmp_path):
    """A source with kind='video' (not rss/html) must raise ValueError."""
    from news_digest.sources_config import load_sources

    toml = """\
[[agent]]
name = "Weird"
url = "https://x"
kind = "video"
"""
    path = _write(tmp_path, "sources.toml", toml)
    with pytest.raises(ValueError, match="(?i)kind|video"):
        load_sources(path)


def test_missing_url_raises(tmp_path):
    """A source missing 'url' must raise ValueError."""
    from news_digest.sources_config import load_sources

    toml = """\
[[agent]]
name = "NoUrl"
kind = "rss"
"""
    path = _write(tmp_path, "sources.toml", toml)
    with pytest.raises(ValueError, match="(?i)url|missing"):
        load_sources(path)


def test_missing_name_raises(tmp_path):
    """A source missing 'name' must raise ValueError."""
    from news_digest.sources_config import load_sources

    toml = """\
[[agent]]
url = "https://x"
kind = "rss"
"""
    path = _write(tmp_path, "sources.toml", toml)
    with pytest.raises(ValueError, match="(?i)name|missing"):
        load_sources(path)


def test_unknown_category_raises(tmp_path):
    """Top-level category other than agent/stock/world must raise ValueError."""
    from news_digest.sources_config import load_sources

    toml = """\
[[sports]]
name = "ESPN"
url = "https://espn.com/rss"
kind = "rss"
"""
    path = _write(tmp_path, "sources.toml", toml)
    with pytest.raises(ValueError, match="(?i)sports|category|unknown"):
        load_sources(path)


def test_empty_file_raises(tmp_path):
    """An empty TOML file (no sources) must raise ValueError."""
    from news_digest.sources_config import load_sources

    path = _write(tmp_path, "sources.toml", "")
    with pytest.raises(ValueError, match="(?i)no sources|empty"):
        load_sources(path)


def test_html_kind_valid(tmp_path):
    """kind='html' is accepted alongside 'rss'."""
    from news_digest.sources_config import load_sources

    toml = """\
[[world]]
name = "NewsSite"
url = "https://example.com/news"
kind = "html"
"""
    path = _write(tmp_path, "sources.toml", toml)
    result = load_sources(path)
    assert result["world"][0].kind == "html"


def test_category_subset_ok(tmp_path):
    """A file with only some categories (e.g. just 'agent') is fine."""
    from news_digest.sources_config import load_sources

    toml = """\
[[agent]]
name = "Only Agent"
url = "https://x"
kind = "rss"
"""
    path = _write(tmp_path, "sources.toml", toml)
    result = load_sources(path)
    assert set(result.keys()) == {"agent"}
    assert len(result["agent"]) == 1
