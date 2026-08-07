"""Scheduler and pipeline orchestrator for the daily news digest.

Public API
----------
- ``run_once(settings=None, *, state_path=...) -> dict``
    Full pipeline: load → fetch → rank → render → send.
    Returns ``{"per_category_counts": {...}}``.
    On send failure: sleep 60 s, retry once. If retry also fails, write
    ``state.json`` with ``failed_at`` and re-raise the exception.
    Always writes ``state.json`` (success or failure).

- ``run_dry(settings=None, *, output_path=...) -> Path``
    Same pipeline up to render; writes HTML to *output_path* (default
    ``data/digest.html``). No send, no state file.

- ``run_scheduled(settings=None) -> None``
    Blocking APScheduler loop. Parses ``settings.schedule_time`` (``"HH:MM"``)
    into a ``CronTrigger`` with ``coalesce=True`` and
    ``misfire_grace_time=3600``.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from news_digest.config import Settings
from news_digest.digest import render_html, render_plain
from news_digest.mailer import MailAuthError, MailSendError, send_digest
from news_digest.ranking import select_top
from news_digest.sources import fetch_all
from news_digest.sources_config import load_sources

log = logging.getLogger(__name__)

#: Default path for the heartbeat state file (relative to CWD).
DEFAULT_STATE_PATH = Path("data/state.json")
#: Default output path for ``--dry-run`` (relative to CWD).
DEFAULT_DRY_RUN_OUTPUT = Path("data/digest.html")
#: Seconds to wait between send attempts on failure.
SEND_RETRY_WAIT: int = 60


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------


def run_once(
    settings: Settings | None = None,
    *,
    state_path: Path = DEFAULT_STATE_PATH,
) -> dict[str, Any]:
    """Run the full pipeline once: load → fetch → rank → render → send.

    Parameters
    ----------
    settings:
        Application settings. If ``None``, constructed from environment / .env.
    state_path:
        Where to write the heartbeat state JSON. Parent directories are
        created automatically.

    Returns
    -------
    dict
        ``{"per_category_counts": {category: int, ...}}``

    Raises
    ------
    MailAuthError | MailSendError
        If the email send fails after one retry (60 s wait). The state file
        is written *before* the exception is raised so that ``failed_at`` is
        persisted even though the caller sees an error.
    """
    settings = settings or Settings()

    # 1. Load source config
    categories_cfg = load_sources(settings.sources_file)

    # 2. Fetch all sources (per-source isolation — failures don't propagate)
    fetched = fetch_all(categories_cfg)

    # 3. Per-category top-N ranking
    ranked: dict[str, list] = {}
    for cat, items in fetched.items():
        ranked[cat] = select_top(items, cat, limit=10)

    # 4. Render HTML + plain text
    html = render_html(ranked, tz=settings.tz)
    plain = render_plain(ranked, tz=settings.tz)

    # 5. Send with one retry on failure
    success = False
    last_exc: Exception | None = None
    for attempt in range(2):
        try:
            send_digest(settings, html, plain)
            success = True
            break
        except (MailAuthError, MailSendError) as exc:
            last_exc = exc
            if attempt == 0:
                log.warning(
                    "Send attempt 1 failed (%s); retrying in %ds …",
                    exc,
                    SEND_RETRY_WAIT,
                )
                time.sleep(SEND_RETRY_WAIT)
            else:
                log.error("Send attempt 2 failed: %s", exc)

    # 6. Compute per-category counts
    per_category_counts = {cat: len(items) for cat, items in ranked.items()}

    # 7. Write state.json (always — success or failure)
    now_utc = datetime.now(UTC)
    prev_state = _read_state(state_path)
    prev_success = prev_state.get("last_success_at") if prev_state else None

    state: dict[str, Any] = {
        "last_run_at": now_utc.isoformat(),
        "last_success_at": now_utc.isoformat() if success else prev_success,
        "per_category_counts": per_category_counts,
        "failed_at": None if success else now_utc.isoformat(),
    }
    _write_state(state, state_path)

    if not success:
        raise last_exc  # type: ignore[misc]

    log.info(
        "Pipeline completed successfully: %s",
        per_category_counts,
    )
    return {"per_category_counts": per_category_counts}


def run_dry(
    settings: Settings | None = None,
    *,
    output_path: Path = DEFAULT_DRY_RUN_OUTPUT,
) -> Path:
    """Run the pipeline up to render; write HTML to *output_path*.

    No email is sent and no state file is written. Useful for previewing the
    digest locally before going live.

    Returns the path that was written.
    """
    settings = settings or Settings()

    categories_cfg = load_sources(settings.sources_file)
    fetched = fetch_all(categories_cfg)

    ranked: dict[str, list] = {}
    for cat, items in fetched.items():
        ranked[cat] = select_top(items, cat, limit=10)

    html = render_html(ranked, tz=settings.tz)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")

    log.info("Dry run: wrote %s (%d bytes)", output_path, len(html))
    return output_path


# ---------------------------------------------------------------------------
# Scheduled loop
# ---------------------------------------------------------------------------


def run_scheduled(settings: Settings | None = None) -> None:
    """Run the pipeline on a cron schedule (blocking).

    ``settings.schedule_time`` is parsed as ``"HH:MM"`` and mapped to a
    :class:`CronTrigger` in ``settings.tz`` timezone.

    APScheduler options:

    - ``coalesce=True`` — if multiple runs were missed (e.g. process was
      down), fire only once instead of catching up.
    - ``misfire_grace_time=3600`` — tolerate up to 1 hour of delay before
      skipping a misfired run entirely.
    """
    settings = settings or Settings()

    # Parse "HH:MM"
    hour_str, minute_str = settings.schedule_time.split(":")
    hour = int(hour_str)
    minute = int(minute_str)

    trigger = CronTrigger(
        hour=hour,
        minute=minute,
        timezone=ZoneInfo(settings.tz),
    )

    scheduler = BlockingScheduler()
    scheduler.add_job(
        run_once,
        trigger=trigger,
        args=[settings],
        coalesce=True,
        misfire_grace_time=3600,
        id="daily_digest",
        name="Daily news digest",
    )

    log.info(
        "Scheduler started: cron=%s tz=%s (coalesce=True, misfire_grace_time=3600)",
        settings.schedule_time,
        settings.tz,
    )
    scheduler.start()


# ---------------------------------------------------------------------------
# State helpers
# ---------------------------------------------------------------------------


def _read_state(path: Path) -> dict[str, Any] | None:
    """Read existing state.json, returning ``None`` on missing/invalid file."""
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def _write_state(state: dict[str, Any], path: Path) -> None:
    """Atomically(ish) write state.json, creating parent directories."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".json.tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
    tmp_path.replace(path)
