"""Top-10 ranking with dedup and title normalization.

Pure functions — no I/O, no logging, no side effects. Operates solely on
``NewsItem`` instances.
"""

from __future__ import annotations

import unicodedata

from news_digest.models import NewsItem


def normalize_title(title: str) -> str:
    """Return a canonical form of *title* suitable for dedup comparison.

    Pipeline:

    1. **NFKC normalization** — maps fullwidth ASCII (e.g. ``Ａ``, ``１``),
       compatibility ligatures, etc. to their standard equivalents. This lets
       "ＡＢＣ" compare equal to "ABC".
    2. **Lowercase** — case-insensitive comparison.
    3. **Replace** every Unicode character whose general category starts with
       ``P`` (punctuation) or ``Z`` (separator / whitespace) with a single
       ASCII space. Hyphens (``Pd``), ideographic spaces (``Zs``), non-breaking
       spaces (``Zs``), commas, exclamation marks, etc. all collapse.
    4. **Collapse** consecutive whitespace to a single space and strip the
       edges. Result is either empty or a single-space-joined lowercase token
       string.

    The original ``NewsItem.title`` is never mutated — this function returns a
    fresh string for comparison only.
    """
    s = unicodedata.normalize("NFKC", title)
    s = s.lower()
    out: list[str] = []
    for ch in s:
        cat = unicodedata.category(ch)
        if cat[0] in ("P", "Z"):
            out.append(" ")
        else:
            out.append(ch)
    return " ".join("".join(out).split())


def dedup(items: list[NewsItem]) -> list[NewsItem]:
    """De-duplicate *items* preserving first occurrence.

    Two passes in a single loop:

    1. **Exact URL match** — items sharing the identical ``url`` string are
       considered the same story; the first one wins.
    2. **Normalized-title match** — items whose titles compare equal under
       :func:`normalize_title` are considered the same story; the first one
       wins.

    URL check runs first so that a syndicated story appearing under different
    headlines but the same URL is collapsed to a single entry (the original).
    Title check then catches rewrites across sources.

    Stability: iteration order is preserved, so the output order mirrors the
    input order minus the dropped duplicates.
    """
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    result: list[NewsItem] = []
    for item in items:
        if item.url in seen_urls:
            continue
        norm = normalize_title(item.title)
        if norm in seen_titles:
            continue
        seen_urls.add(item.url)
        seen_titles.add(norm)
        result.append(item)
    return result


def select_top(
    items: list[NewsItem],
    category: str,
    limit: int = 10,
) -> list[NewsItem]:
    """Return the top *limit* items for *category* after de-duplication.

    Pipeline:

    1. :func:`dedup` by URL then by normalized title.
    2. Sort by ``published_at`` **descending** (most recent first).
       Items with ``published_at is None`` fall to the **end** in their
       original relative order — stable fallback to the input sequence.
    3. Truncate to *limit*.

    Parameters
    ----------
    items:
        Candidate news items. May include items of any category; the
        ``category`` parameter is accepted for API symmetry / future
        filtering (currently not used to filter — items are ranked by their
        own ``NewsItem.category``). Downstream callers should pre-filter if
        they need a category-only slice.
    category:
        Logical category tag for this ranking run. Reserved for future use
        (e.g. per-category ranking rules, audit logging).
    limit:
        Maximum number of items to return. Defaults to 10.

    Returns
    -------
    list[NewsItem]
        The ranked slice. Empty input yields empty output regardless of
        *limit*.
    """
    if not items:
        return []
    deduped = dedup(items)

    # Index each item by its position in the deduped list so that items with
    # ``published_at is None`` can be sorted by original order as a tiebreaker
    # at the end.
    indexed: list[tuple[int, NewsItem]] = list(enumerate(deduped))

    def _sort_key(pair: tuple[int, NewsItem]) -> tuple[int, float]:
        idx, item = pair
        if item.published_at is not None:
            # Negate timestamp → descending. Items with identical timestamps
            # share a key; Python's stable sort preserves their input order.
            return (0, -item.published_at.timestamp())
        # None goes after all dated items; among themselves, preserve index.
        return (1, float(idx))

    indexed.sort(key=_sort_key)
    return [item for _, item in indexed[:limit]]
