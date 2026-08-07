"""Load and validate the news sources manifest (TOML).

File layout::

    [[agent]]
    name = "OpenAI Blog"
    url = "https://openai.com/blog/rss.xml"
    kind = "rss"

    [[agent]]
    name = "Anthropic News"
    url = "https://www.anthropic.com/news"
    kind = "html"
    selectors = { article = "article.news-item", title = "h2.title a" }

    [[stock]]
    ...

    [[world]]
    ...

Top-level keys are *category* names (only ``agent``, ``stock``, ``world`` are
allowed). Each category is an array of sources. Each source must have at least
``name``, ``url``, and ``kind`` (one of ``rss`` or ``html``).

``selectors`` (optional, for ``kind="html"`` only) is a table with canonical keys:

- ``article`` (required): CSS selector for the repeating article container
  (e.g. ``"article.news-item"``, ``"li.item"``, ``".list-item"``).
- ``title`` (required): CSS selector for the title element within each article
  (e.g. ``"h2.title a"``, ``".headline"``, ``"a"``).
- ``summary`` (optional): CSS selector for the summary/description element.
- ``time`` (optional): CSS selector for the timestamp element (should have a
  ``datetime`` attribute or parseable text content).

Example::

    selectors = { article = "article.news-item", title = "h2.title a", summary = "p.desc", time = "time" }
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

VALID_KINDS: frozenset[str] = frozenset({"rss", "html"})
VALID_CATEGORIES: frozenset[str] = frozenset({"agent", "stock", "world"})


@dataclass(frozen=True)
class SourceConfig:
    """One news source entry.
    
    For ``kind="html"``, ``selectors`` is a dict with canonical keys:
    ``article`` (required), ``title`` (required), ``summary`` (optional),
    ``time`` (optional). See module docstring for details.
    """

    name: str
    url: str
    kind: Literal["rss", "html"]
    selectors: dict[str, str] | None = None


def load_sources(path: str | Path) -> dict[str, list[SourceConfig]]:
    """Load *path* (TOML), validate, and return ``{category: [SourceConfig, ...]}``.

    Raises ``ValueError`` with a descriptive message on any validation failure:
    - unknown top-level category
    - unknown ``kind``
    - missing ``name`` or ``url``
    - empty file (no sources)
    """
    path = Path(path)
    with path.open("rb") as f:
        data = tomllib.load(f)

    if not data:
        raise ValueError(f"sources file is empty: {path}")

    result: dict[str, list[SourceConfig]] = {}

    for category, entries in data.items():
        if category not in VALID_CATEGORIES:
            raise ValueError(
                f"unknown category {category!r} in {path}; "
                f"expected one of {sorted(VALID_CATEGORIES)}"
            )
        if not isinstance(entries, list):
            raise ValueError(  # noqa: TRY004 — module contract: all validation failures raise ValueError
                f"category {category!r} must be a list of sources in {path}"
            )

        sources: list[SourceConfig] = []
        for i, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise ValueError(  # noqa: TRY004 — module contract: all validation failures raise ValueError
                    f"category {category!r}[{i}] must be a table in {path}"
                )

            name = entry.get("name")
            url = entry.get("url")
            kind = entry.get("kind")
            selectors = entry.get("selectors")

            if not name:
                raise ValueError(
                    f"category {category!r}[{i}] missing required field 'name' in {path}"
                )
            if not url:
                raise ValueError(
                    f"category {category!r}[{i}] missing required field 'url' in {path}"
                )
            if kind not in VALID_KINDS:
                raise ValueError(
                    f"category {category!r}[{i}] has unknown kind {kind!r}; "
                    f"expected one of {sorted(VALID_KINDS)} in {path}"
                )
            if selectors is not None and not isinstance(selectors, dict):
                raise ValueError(
                    f"category {category!r}[{i}] 'selectors' must be a table in {path}"
                )

            sources.append(
                SourceConfig(
                    name=name,
                    url=url,
                    kind=kind,
                    selectors=dict(selectors) if selectors else None,
                )
            )

        result[category] = sources

    if not result:
        raise ValueError(f"no sources found in {path}")

    return result
