"""Contract guard test: verify real config/sources.toml selector keys.

Ensures all HTML sources have the canonical selector keys (article, title)
required by the parser. Prevents runtime failures from selector key mismatches.
"""

from pathlib import Path

from news_digest.sources_config import load_sources


def test_real_config_html_selectors_have_canonical_keys() -> None:
    """Real config/sources.toml: all html sources have article+title selectors."""
    config_path = Path(__file__).parent.parent / "config" / "sources.toml"
    if not config_path.exists():
        # Config not yet created (early Todo stages) — skip
        return

    categories = load_sources(config_path)

    for category, sources in categories.items():
        for source in sources:
            if source.kind == "html":
                assert source.selectors is not None, (
                    f"{category}/{source.name}: html source must have selectors"
                )
                assert "article" in source.selectors, (
                    f"{category}/{source.name}: html source missing 'article' selector key"
                )
                assert "title" in source.selectors, (
                    f"{category}/{source.name}: html source missing 'title' selector key"
                )
            elif source.kind == "rss":
                # RSS sources don't require selectors
                pass
