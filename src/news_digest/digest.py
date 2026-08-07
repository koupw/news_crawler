"""Digest rendering — HTML email and plain-text versions.

Renders a ``categories`` mapping (category key -> list of ``NewsItem``) into a
complete HTML email document (table layout, inline CSS) and a plain-text
counterpart. Both are pure functions with no I/O; multipart assembly is done
separately by the mailer.

Timezone handling
-----------------
- ``NewsItem.published_at`` is either an aware UTC datetime or ``None``.
- Naive datetimes (defensive) are treated as UTC.
- Formatting uses ``dt.astimezone(ZoneInfo(tz))`` explicitly; never naive mixing.
"""

from __future__ import annotations

import html
from datetime import datetime, timezone
from typing import Iterable
from zoneinfo import ZoneInfo

from news_digest.models import NewsItem

#: Fixed order for the three primary sections. Unknown category keys (if any)
#: are appended after these in their natural dict-insertion order.
SECTION_ORDER: tuple[str, ...] = ("agent", "stock", "world")

#: Chinese display titles for the primary sections.
CATEGORY_TITLES: dict[str, str] = {
    "agent": "AI/Agent 十大新闻",
    "stock": "A股十大新闻",
    "world": "世界十大新闻",
}

#: Defensive upper bound per section (email convention: "top 10").
MAX_PER_SECTION: int = 10


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _section_title(key: str) -> str:
    """Return display title for a category key.

    Known keys resolve through ``CATEGORY_TITLES``; unknown keys are returned
    as-is (raw key).
    """
    return CATEGORY_TITLES.get(key, key)


def _ordered_sections(categories: dict[str, list[NewsItem]]) -> list[str]:
    """Return category keys in deterministic order.

    Fixed primaries first (``SECTION_ORDER``), then any extras in insertion
    order, skipping primaries that are absent from the input.
    """
    keys: list[str] = []
    for k in SECTION_ORDER:
        if k in categories:
            keys.append(k)
    for k in categories.keys():
        if k not in keys:
            keys.append(k)
    return keys


def _normalize_dt(dt: datetime | None) -> datetime | None:
    """Ensure ``dt`` is aware UTC or None.

    - ``None`` -> ``None``
    - Naive datetime -> attach ``timezone.utc`` (defensive; contract says
      sources always return aware UTC).
    - Aware datetime -> returned as-is (caller converts to target TZ).
    """
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _format_dt(dt: datetime | None, tz: str) -> str:
    """Format ``dt`` in the target timezone.

    ``None`` -> ``"—"`` (em-dash placeholder).
    """
    if dt is None:
        return "—"
    normalized = _normalize_dt(dt)
    assert normalized is not None  # for type-checker
    local = normalized.astimezone(ZoneInfo(tz))
    return local.strftime("%Y-%m-%d %H:%M")


def _iter_items(items: Iterable[NewsItem]) -> list[NewsItem]:
    """Truncate to ``MAX_PER_SECTION`` defensively."""
    out: list[NewsItem] = []
    for it in items:
        if len(out) >= MAX_PER_SECTION:
            break
        out.append(it)
    return out


# ---------------------------------------------------------------------------
# HTML rendering
# ---------------------------------------------------------------------------

def render_html(
    categories: dict[str, list[NewsItem]],
    tz: str = "Asia/Shanghai",
) -> str:
    """Render a complete HTML email document.

    - Uses a ``<table>`` layout (Gmail-safe).
    - All styling is inline (``style=...`` attributes) — no ``<link>`` or
      ``<style>`` dependencies, so Gmail's ``<style>``-tag stripping is
      harmless.
    - Sections are emitted in fixed order: agent -> stock -> world, plus any
      extra category keys at the end.
    - Each section: header row (title) + one row per item (number / title-link
      / source / time). Empty section renders a single placeholder row.
    """
    parts: list[str] = []
    parts.append("<!DOCTYPE html>")
    parts.append('<html lang="zh-CN">')
    parts.append("<head>")
    parts.append('<meta charset="UTF-8">')
    parts.append('<meta http-equiv="Content-Type" content="text/html; charset=UTF-8">')
    parts.append("<title>每日新闻摘要</title>")
    parts.append("</head>")
    parts.append(
        '<body style="margin:0; padding:0; '
        'background-color:#f4f4f4; font-family:Helvetica, Arial, sans-serif;">'
    )
    parts.append(
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="background-color:#f4f4f4;">'
    )
    parts.append("<tr><td align=\"center\" style=\"padding:20px 0;\">")
    parts.append(
        '<table role="presentation" width="640" cellpadding="0" cellspacing="0" '
        'style="background-color:#ffffff; border-collapse:collapse;">'
    )

    for section_key in _ordered_sections(categories):
        items = _iter_items(categories.get(section_key, []))
        title = _section_title(section_key)

        # Section header row
        parts.append(
            '<tr><td colspan="4" '
            'style="padding:16px 16px 8px 16px; '
            'background-color:#1a73e8; color:#ffffff; '
            'font-size:18px; font-weight:bold;">'
            f"{html.escape(title)}"
            "</td></tr>"
        )

        if not items:
            parts.append(
                '<tr><td colspan="4" '
                'style="padding:16px; color:#666666; font-style:italic;">'
                "本类暂无可用内容"
                "</td></tr>"
            )
            continue

        for idx, item in enumerate(items, start=1):
            time_str = _format_dt(item.published_at, tz)
            safe_title = html.escape(item.title)
            safe_source = html.escape(item.source)
            safe_url = html.escape(item.url, quote=True)
            parts.append(
                '<tr style="border-bottom:1px solid #eeeeee;">'
                f'<td style="padding:10px 6px 10px 16px; width:30px; '
                f'color:#1a73e8; font-weight:bold; vertical-align:top;">{idx}.</td>'
                f'<td style="padding:10px 6px; vertical-align:top;">'
                f'<a href="{safe_url}" '
                f'style="color:#1a1a1a; text-decoration:none;">{safe_title}</a>'
                "</td>"
                f'<td style="padding:10px 6px; width:100px; color:#666666; '
                f'vertical-align:top;">{safe_source}</td>'
                f'<td style="padding:10px 16px 10px 6px; width:130px; '
                f'color:#888888; text-align:right; vertical-align:top; '
                f'white-space:nowrap;">{html.escape(time_str)}</td>'
                "</tr>"
            )

    parts.append("</table>")
    parts.append("</td></tr>")
    parts.append("</table>")
    parts.append("</body>")
    parts.append("</html>")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Plain-text rendering
# ---------------------------------------------------------------------------

def render_plain(
    categories: dict[str, list[NewsItem]],
    tz: str = "Asia/Shanghai",
) -> str:
    """Render a plain-text counterpart of the digest.

    One block per section: title, numbered items with title/URL/source/time,
    or the empty-category placeholder. Sections separated by a blank line.
    """
    blocks: list[str] = []
    for section_key in _ordered_sections(categories):
        items = _iter_items(categories.get(section_key, []))
        title = _section_title(section_key)
        lines: list[str] = []
        lines.append(title)
        lines.append("=" * len(title.encode("utf-8")))

        if not items:
            lines.append("本类暂无可用内容")
        else:
            for idx, item in enumerate(items, start=1):
                time_str = _format_dt(item.published_at, tz)
                lines.append(f"{idx}. {item.title}")
                lines.append(f"   {item.url}")
                lines.append(f"   来源: {item.source}  时间: {time_str}")

        blocks.append("\n".join(lines))

    return "\n\n".join(blocks) + "\n"


__all__ = ["CATEGORY_TITLES", "render_html", "render_plain"]
