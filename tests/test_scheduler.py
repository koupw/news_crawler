"""Tests for news_digest.scheduler and news_digest.__main__ (TDD - RED phase).

Covers:
- run_once: pipeline order, return value, state.json (success + failure paths)
- run_once: retry on send failure (sleep 60s), raises after 2nd failure
- run_dry: renders HTML to file, no send, no state.json
- run_scheduled: CronTrigger parsed from "HH:MM", tz from settings, coalesce + misfire
- __main__: CLI --once / --dry-run / default (scheduled)
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from pydantic import SecretStr

from news_digest.config import Settings
from news_digest.mailer import MailAuthError, MailSendError
from news_digest.models import NewsItem

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _settings(**overrides: object) -> Settings:
    """Build a Settings with dummy SMTP values for testing."""
    base = {
        "smtp_host": "smtp.example.com",
        "smtp_port": 465,
        "smtp_user": "user@example.com",
        "smtp_password": SecretStr("test-password"),
        "mail_from": "from@example.com",
        "mail_to": ["to@example.com"],
        "schedule_time": "08:00",
        "tz": "Asia/Shanghai",
        "sources_file": "config/sources.toml",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _make_news_item(
    title: str = "Test",
    url: str = "https://example.com/1",
    source: str = "Src",
    category: str = "agent",
    published_at: datetime | None = None,
) -> NewsItem:
    if published_at is None:
        published_at = datetime(2026, 8, 8, 10, 0, tzinfo=UTC)
    return NewsItem(
        title=title,
        url=url,
        source=source,
        category=category,
        published_at=published_at,
    )


# Sample categories config (what load_sources returns)
SAMPLE_CATEGORIES_CFG = {
    "agent": [MagicMock(name="src_agent_1")],
    "stock": [MagicMock(name="src_stock_1")],
    "world": [MagicMock(name="src_world_1")],
}

# Sample fetched items (what fetch_all returns)
SAMPLE_FETCHED = {
    "agent": [_make_news_item("AI News 1", category="agent")],
    "stock": [_make_news_item("Stock News 1", category="stock")],
    "world": [_make_news_item("World News 1", category="world")],
}

# Sample ranked items (what select_top returns per category)
SAMPLE_RANKED = {
    "agent": [_make_news_item("AI News 1", category="agent")],
    "stock": [_make_news_item("Stock News 1", category="stock")],
    "world": [_make_news_item("World News 1", category="world")],
}


def _patch_pipeline(
    *,
    load_return=None,
    fetch_return=None,
    select_top_return=None,
    render_html_return="<html>digest</html>",
    render_plain_return="plain digest",
    send_side_effect=None,
):
    """Return a dict of context managers that patch all pipeline modules."""
    if load_return is None:
        load_return = SAMPLE_CATEGORIES_CFG
    if fetch_return is None:
        fetch_return = SAMPLE_FETCHED
    if select_top_return is None:
        # select_top is called per category; return items for that category
        def _select_top_side_effect(items, category, limit=10):
            return SAMPLE_RANKED.get(category, items[:limit])
        select_top_side_effect = _select_top_side_effect
    else:
        select_top_side_effect = select_top_return

    patches = {
        "load_sources": patch(
            "news_digest.scheduler.load_sources", return_value=load_return
        ),
        "fetch_all": patch(
            "news_digest.scheduler.fetch_all", return_value=fetch_return
        ),
        "select_top": patch(
            "news_digest.scheduler.select_top", side_effect=select_top_side_effect
        ),
        "render_html": patch(
            "news_digest.scheduler.render_html", return_value=render_html_return
        ),
        "render_plain": patch(
            "news_digest.scheduler.render_plain", return_value=render_plain_return
        ),
        "send_digest": patch(
            "news_digest.scheduler.send_digest",
            side_effect=send_side_effect,
        ),
        "sleep": patch("news_digest.scheduler.time.sleep"),
    }
    return patches


# ===========================================================================
# run_once tests
# ===========================================================================


class TestRunOncePipelineOrder:
    """Verify run_once calls pipeline stages in strict order."""

    def test_run_once_calls_pipeline_in_order(self, tmp_path: Path) -> None:
        """load_sources -> fetch_all -> select_top(per cat) -> render_html -> render_plain -> send_digest."""
        from news_digest.scheduler import run_once

        settings = _settings()
        call_order: list[str] = []

        def _track(name: str, return_value):
            def side_effect(*args, **kwargs):
                call_order.append(name)
                return return_value
            return side_effect

        def _select_top_track(items, category, limit=10):
            call_order.append(f"select_top:{category}")
            return SAMPLE_RANKED.get(category, items[:limit])

        with (
            patch("news_digest.scheduler.load_sources", side_effect=_track("load_sources", SAMPLE_CATEGORIES_CFG)),
            patch("news_digest.scheduler.fetch_all", side_effect=_track("fetch_all", SAMPLE_FETCHED)),
            patch("news_digest.scheduler.select_top", side_effect=_select_top_track),
            patch("news_digest.scheduler.render_html", side_effect=_track("render_html", "<html>")),
            patch("news_digest.scheduler.render_plain", side_effect=_track("render_plain", "plain")),
            patch("news_digest.scheduler.send_digest", side_effect=_track("send_digest", None)),
            patch("news_digest.scheduler.time.sleep"),
        ):
            run_once(settings, state_path=tmp_path / "state.json")

        # Verify ordering: load_sources first, fetch_all second, then select_top for each cat,
        # then render_html, render_plain, send_digest
        assert call_order[0] == "load_sources"
        assert call_order[1] == "fetch_all"
        # select_top called for each category (3 times)
        select_top_calls = [c for c in call_order if c.startswith("select_top:")]
        assert len(select_top_calls) == 3
        assert set(select_top_calls) == {"select_top:agent", "select_top:stock", "select_top:world"}
        # render_html, render_plain, send_digest are last three (in order)
        assert call_order[-3] == "render_html"
        assert call_order[-2] == "render_plain"
        assert call_order[-1] == "send_digest"

    def test_run_once_passes_correct_args(self, tmp_path: Path) -> None:
        """Verify arguments passed to each pipeline stage."""
        from news_digest.scheduler import run_once

        settings = _settings()
        state_path = tmp_path / "state.json"

        mock_load = MagicMock(return_value=SAMPLE_CATEGORIES_CFG)
        mock_fetch = MagicMock(return_value=SAMPLE_FETCHED)
        mock_select = MagicMock(side_effect=lambda items, cat, limit=10: SAMPLE_RANKED.get(cat, items[:limit]))
        mock_render_html = MagicMock(return_value="<html>")
        mock_render_plain = MagicMock(return_value="plain")
        mock_send = MagicMock()

        with (
            patch("news_digest.scheduler.load_sources", mock_load),
            patch("news_digest.scheduler.fetch_all", mock_fetch),
            patch("news_digest.scheduler.select_top", mock_select),
            patch("news_digest.scheduler.render_html", mock_render_html),
            patch("news_digest.scheduler.render_plain", mock_render_plain),
            patch("news_digest.scheduler.send_digest", mock_send),
            patch("news_digest.scheduler.time.sleep"),
        ):
            run_once(settings, state_path=state_path)

        mock_load.assert_called_once_with("config/sources.toml")
        mock_fetch.assert_called_once_with(SAMPLE_CATEGORIES_CFG)
        # select_top called once per category
        assert mock_select.call_count == 3
        # render_html/render_plain called with ranked dict and tz
        mock_render_html.assert_called_once()
        assert mock_render_html.call_args.kwargs.get("tz") == "Asia/Shanghai"
        mock_render_plain.assert_called_once()
        assert mock_render_plain.call_args.kwargs.get("tz") == "Asia/Shanghai"
        # send_digest called with settings, html, plain
        mock_send.assert_called_once_with(settings, "<html>", "plain")


class TestRunOnceReturnValue:
    """run_once returns a summary dict with per_category_counts."""

    def test_run_once_returns_per_category_counts(self, tmp_path: Path) -> None:
        from news_digest.scheduler import run_once

        settings = _settings()
        ranked = {
            "agent": [_make_news_item(category="agent")] * 5,
            "stock": [_make_news_item(category="stock")] * 3,
            "world": [_make_news_item(category="world")] * 7,
        }

        with (
            patch("news_digest.scheduler.load_sources", return_value=SAMPLE_CATEGORIES_CFG),
            patch("news_digest.scheduler.fetch_all", return_value=SAMPLE_FETCHED),
            patch("news_digest.scheduler.select_top", side_effect=lambda items, cat, limit=10: ranked.get(cat, [])),
            patch("news_digest.scheduler.render_html", return_value="<html>"),
            patch("news_digest.scheduler.render_plain", return_value="plain"),
            patch("news_digest.scheduler.send_digest"),
            patch("news_digest.scheduler.time.sleep"),
        ):
            result = run_once(settings, state_path=tmp_path / "state.json")

        assert result == {"per_category_counts": {"agent": 5, "stock": 3, "world": 7}}


class TestRunOnceStateJson:
    """run_once writes data/state.json with correct content."""

    def test_state_json_on_success(self, tmp_path: Path) -> None:
        from news_digest.scheduler import run_once

        settings = _settings()
        state_path = tmp_path / "state.json"

        with (
            patch("news_digest.scheduler.load_sources", return_value=SAMPLE_CATEGORIES_CFG),
            patch("news_digest.scheduler.fetch_all", return_value=SAMPLE_FETCHED),
            patch("news_digest.scheduler.select_top", side_effect=lambda items, cat, limit=10: SAMPLE_RANKED.get(cat, [])),
            patch("news_digest.scheduler.render_html", return_value="<html>"),
            patch("news_digest.scheduler.render_plain", return_value="plain"),
            patch("news_digest.scheduler.send_digest"),
            patch("news_digest.scheduler.time.sleep"),
        ):
            run_once(settings, state_path=state_path)

        assert state_path.exists()
        state = json.loads(state_path.read_text(encoding="utf-8"))

        # Required keys
        assert "last_run_at" in state
        assert "last_success_at" in state
        assert "per_category_counts" in state
        assert "failed_at" in state

        # On success: last_success_at == last_run_at, failed_at is None
        assert state["last_success_at"] == state["last_run_at"]
        assert state["failed_at"] is None
        assert state["per_category_counts"] == {"agent": 1, "stock": 1, "world": 1}

        # Timestamps should be parseable ISO strings
        datetime.fromisoformat(state["last_run_at"])
        datetime.fromisoformat(state["last_success_at"])

    def test_state_json_creates_data_directory(self, tmp_path: Path) -> None:
        """state_path parent dir is auto-created if missing."""
        from news_digest.scheduler import run_once

        settings = _settings()
        state_path = tmp_path / "deep" / "nested" / "state.json"

        with (
            patch("news_digest.scheduler.load_sources", return_value=SAMPLE_CATEGORIES_CFG),
            patch("news_digest.scheduler.fetch_all", return_value=SAMPLE_FETCHED),
            patch("news_digest.scheduler.select_top", side_effect=lambda items, cat, limit=10: SAMPLE_RANKED.get(cat, [])),
            patch("news_digest.scheduler.render_html", return_value="<html>"),
            patch("news_digest.scheduler.render_plain", return_value="plain"),
            patch("news_digest.scheduler.send_digest"),
            patch("news_digest.scheduler.time.sleep"),
        ):
            run_once(settings, state_path=state_path)

        assert state_path.exists()

    def test_state_json_preserves_previous_success_on_failure(self, tmp_path: Path) -> None:
        """When send fails after retry, last_success_at keeps the previous value."""
        from news_digest.scheduler import run_once

        settings = _settings()
        state_path = tmp_path / "state.json"

        # Write a previous successful state
        prev_state = {
            "last_run_at": "2026-08-07T00:00:00+00:00",
            "last_success_at": "2026-08-07T00:00:00+00:00",
            "per_category_counts": {"agent": 1, "stock": 1, "world": 1},
            "failed_at": None,
        }
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(prev_state), encoding="utf-8")

        # Both send attempts fail
        with (
            patch("news_digest.scheduler.load_sources", return_value=SAMPLE_CATEGORIES_CFG),
            patch("news_digest.scheduler.fetch_all", return_value=SAMPLE_FETCHED),
            patch("news_digest.scheduler.select_top", side_effect=lambda items, cat, limit=10: SAMPLE_RANKED.get(cat, [])),
            patch("news_digest.scheduler.render_html", return_value="<html>"),
            patch("news_digest.scheduler.render_plain", return_value="plain"),
            patch("news_digest.scheduler.send_digest", side_effect=MailSendError("smtp.example.com", 465, "fail")),
            patch("news_digest.scheduler.time.sleep"),
            pytest.raises(MailSendError),
        ):
            run_once(settings, state_path=state_path)

        state = json.loads(state_path.read_text(encoding="utf-8"))
        # last_success_at preserved from previous run
        assert state["last_success_at"] == "2026-08-07T00:00:00+00:00"
        # failed_at is set
        assert state["failed_at"] is not None
        datetime.fromisoformat(state["failed_at"])


class TestRunOnceRetry:
    """run_once retries send once after failure."""

    def test_send_failure_retries_once_then_succeeds(self, tmp_path: Path) -> None:
        """First send raises MailSendError, second succeeds."""
        from news_digest.scheduler import run_once

        settings = _settings()
        call_count = 0

        def _send_side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise MailSendError("smtp.example.com", 465, "transient")

        mock_sleep = MagicMock()

        with (
            patch("news_digest.scheduler.load_sources", return_value=SAMPLE_CATEGORIES_CFG),
            patch("news_digest.scheduler.fetch_all", return_value=SAMPLE_FETCHED),
            patch("news_digest.scheduler.select_top", side_effect=lambda items, cat, limit=10: SAMPLE_RANKED.get(cat, [])),
            patch("news_digest.scheduler.render_html", return_value="<html>"),
            patch("news_digest.scheduler.render_plain", return_value="plain"),
            patch("news_digest.scheduler.send_digest", side_effect=_send_side_effect),
            patch("news_digest.scheduler.time.sleep", mock_sleep),
        ):
            result = run_once(settings, state_path=tmp_path / "state.json")

        # send_digest called twice
        assert call_count == 2
        # sleep called once with 60 seconds
        mock_sleep.assert_called_once_with(60)
        # state.json shows success
        state = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
        assert state["failed_at"] is None
        assert state["last_success_at"] is not None
        assert "per_category_counts" in result

    def test_send_failure_retries_once_then_fails(self, tmp_path: Path) -> None:
        """Both send attempts fail -> raises, state.json has failed_at."""
        from news_digest.scheduler import run_once

        settings = _settings()
        call_count = 0

        def _send_side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            raise MailSendError("smtp.example.com", 465, "persistent failure")

        mock_sleep = MagicMock()

        with (
            patch("news_digest.scheduler.load_sources", return_value=SAMPLE_CATEGORIES_CFG),
            patch("news_digest.scheduler.fetch_all", return_value=SAMPLE_FETCHED),
            patch("news_digest.scheduler.select_top", side_effect=lambda items, cat, limit=10: SAMPLE_RANKED.get(cat, [])),
            patch("news_digest.scheduler.render_html", return_value="<html>"),
            patch("news_digest.scheduler.render_plain", return_value="plain"),
            patch("news_digest.scheduler.send_digest", side_effect=_send_side_effect),
            patch("news_digest.scheduler.time.sleep", mock_sleep),
            pytest.raises(MailSendError, match="persistent failure"),
        ):
            run_once(settings, state_path=tmp_path / "state.json")

        # send_digest called exactly twice (original + 1 retry)
        assert call_count == 2
        # sleep called once between attempts
        mock_sleep.assert_called_once_with(60)
        # state.json shows failure
        state = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
        assert state["failed_at"] is not None
        # last_success_at is None (no previous state)
        assert state["last_success_at"] is None

    def test_retry_on_mail_auth_error(self, tmp_path: Path) -> None:
        """MailAuthError also triggers retry (per spec)."""
        from news_digest.scheduler import run_once

        settings = _settings()
        call_count = 0

        def _send_side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            raise MailAuthError("smtp.example.com", 465, "bad creds")

        with (
            patch("news_digest.scheduler.load_sources", return_value=SAMPLE_CATEGORIES_CFG),
            patch("news_digest.scheduler.fetch_all", return_value=SAMPLE_FETCHED),
            patch("news_digest.scheduler.select_top", side_effect=lambda items, cat, limit=10: SAMPLE_RANKED.get(cat, [])),
            patch("news_digest.scheduler.render_html", return_value="<html>"),
            patch("news_digest.scheduler.render_plain", return_value="plain"),
            patch("news_digest.scheduler.send_digest", side_effect=_send_side_effect),
            patch("news_digest.scheduler.time.sleep"),
            pytest.raises(MailAuthError),
        ):
            run_once(settings, state_path=tmp_path / "state.json")

        assert call_count == 2


# ===========================================================================
# run_dry tests
# ===========================================================================


class TestRunDry:
    """run_dry renders HTML to file without sending."""

    def test_run_dry_renders_html_to_file(self, tmp_path: Path) -> None:
        from news_digest.scheduler import run_dry

        settings = _settings()
        output_path = tmp_path / "digest.html"

        mock_render_html = MagicMock(return_value="<html>dry run digest</html>")

        with (
            patch("news_digest.scheduler.load_sources", return_value=SAMPLE_CATEGORIES_CFG),
            patch("news_digest.scheduler.fetch_all", return_value=SAMPLE_FETCHED),
            patch("news_digest.scheduler.select_top", side_effect=lambda items, cat, limit=10: SAMPLE_RANKED.get(cat, [])),
            patch("news_digest.scheduler.render_html", mock_render_html),
            patch("news_digest.scheduler.render_plain"),
            patch("news_digest.scheduler.send_digest") as mock_send,
        ):
            result_path = run_dry(settings, output_path=output_path)

        assert result_path == output_path
        assert output_path.exists()
        assert output_path.read_text(encoding="utf-8") == "<html>dry run digest</html>"
        # send_digest NOT called
        mock_send.assert_not_called()

    def test_run_dry_does_not_write_state_json(self, tmp_path: Path) -> None:
        """run_dry does NOT produce state.json."""
        from news_digest.scheduler import run_dry

        settings = _settings()
        output_path = tmp_path / "digest.html"
        state_path = tmp_path / "state.json"

        with (
            patch("news_digest.scheduler.load_sources", return_value=SAMPLE_CATEGORIES_CFG),
            patch("news_digest.scheduler.fetch_all", return_value=SAMPLE_FETCHED),
            patch("news_digest.scheduler.select_top", side_effect=lambda items, cat, limit=10: SAMPLE_RANKED.get(cat, [])),
            patch("news_digest.scheduler.render_html", return_value="<html>"),
            patch("news_digest.scheduler.render_plain", return_value="plain"),
            patch("news_digest.scheduler.send_digest"),
        ):
            run_dry(settings, output_path=output_path)

        # Only digest.html exists, not state.json
        assert output_path.exists()
        assert not state_path.exists()

    def test_run_dry_creates_output_directory(self, tmp_path: Path) -> None:
        """Output parent dir auto-created."""
        from news_digest.scheduler import run_dry

        settings = _settings()
        output_path = tmp_path / "deep" / "nested" / "digest.html"

        with (
            patch("news_digest.scheduler.load_sources", return_value=SAMPLE_CATEGORIES_CFG),
            patch("news_digest.scheduler.fetch_all", return_value=SAMPLE_FETCHED),
            patch("news_digest.scheduler.select_top", side_effect=lambda items, cat, limit=10: SAMPLE_RANKED.get(cat, [])),
            patch("news_digest.scheduler.render_html", return_value="<html>"),
            patch("news_digest.scheduler.render_plain", return_value="plain"),
            patch("news_digest.scheduler.send_digest"),
        ):
            run_dry(settings, output_path=output_path)

        assert output_path.exists()

    def test_run_dry_uses_settings_tz(self, tmp_path: Path) -> None:
        """render_html called with settings.tz."""
        from news_digest.scheduler import run_dry

        settings = _settings(tz="America/New_York")
        output_path = tmp_path / "digest.html"

        mock_render_html = MagicMock(return_value="<html>")

        with (
            patch("news_digest.scheduler.load_sources", return_value=SAMPLE_CATEGORIES_CFG),
            patch("news_digest.scheduler.fetch_all", return_value=SAMPLE_FETCHED),
            patch("news_digest.scheduler.select_top", side_effect=lambda items, cat, limit=10: SAMPLE_RANKED.get(cat, [])),
            patch("news_digest.scheduler.render_html", mock_render_html),
            patch("news_digest.scheduler.render_plain", return_value="plain"),
            patch("news_digest.scheduler.send_digest"),
        ):
            run_dry(settings, output_path=output_path)

        mock_render_html.assert_called_once()
        assert mock_render_html.call_args.kwargs.get("tz") == "America/New_York"


# ===========================================================================
# run_scheduled tests
# ===========================================================================


class TestRunScheduled:
    """run_scheduled configures BlockingScheduler with CronTrigger."""

    def test_parses_schedule_time_hh_mm(self) -> None:
        """'08:00' -> CronTrigger(hour=8, minute=0)."""
        from news_digest.scheduler import run_scheduled

        settings = _settings(schedule_time="08:00", tz="Asia/Shanghai")

        mock_scheduler_instance = MagicMock()

        with (
            patch("news_digest.scheduler.BlockingScheduler", return_value=mock_scheduler_instance),
            patch("news_digest.scheduler.CronTrigger") as mock_trigger_cls,
        ):
            run_scheduled(settings)

        mock_trigger_cls.assert_called_once()
        call_kwargs = mock_trigger_cls.call_args.kwargs
        assert call_kwargs["hour"] == 8
        assert call_kwargs["minute"] == 0

    def test_cron_trigger_timezone_from_settings(self) -> None:
        """timezone=ZoneInfo(settings.tz)."""
        from zoneinfo import ZoneInfo

        from news_digest.scheduler import run_scheduled

        settings = _settings(schedule_time="09:30", tz="America/Los_Angeles")

        mock_scheduler_instance = MagicMock()

        with (
            patch("news_digest.scheduler.BlockingScheduler", return_value=mock_scheduler_instance),
            patch("news_digest.scheduler.CronTrigger") as mock_trigger_cls,
        ):
            run_scheduled(settings)

        call_kwargs = mock_trigger_cls.call_args.kwargs
        assert call_kwargs["hour"] == 9
        assert call_kwargs["minute"] == 30
        tz_arg = call_kwargs["timezone"]
        assert isinstance(tz_arg, ZoneInfo)
        assert str(tz_arg) == "America/Los_Angeles"

    def test_coalesce_and_misfire_grace_time(self) -> None:
        """add_job must have coalesce=True, misfire_grace_time=3600."""
        from news_digest.scheduler import run_scheduled

        settings = _settings()
        mock_scheduler_instance = MagicMock()

        with (
            patch("news_digest.scheduler.BlockingScheduler", return_value=mock_scheduler_instance),
            patch("news_digest.scheduler.CronTrigger"),
        ):
            run_scheduled(settings)

        mock_scheduler_instance.add_job.assert_called_once()
        add_kwargs = mock_scheduler_instance.add_job.call_args.kwargs
        assert add_kwargs["coalesce"] is True
        assert add_kwargs["misfire_grace_time"] == 3600

    def test_scheduler_start_called(self) -> None:
        """BlockingScheduler.start() is called to enter the blocking loop."""
        from news_digest.scheduler import run_scheduled

        settings = _settings()
        mock_scheduler_instance = MagicMock()

        with (
            patch("news_digest.scheduler.BlockingScheduler", return_value=mock_scheduler_instance),
            patch("news_digest.scheduler.CronTrigger"),
        ):
            run_scheduled(settings)

        mock_scheduler_instance.start.assert_called_once()

    def test_add_job_callable_is_run_once(self) -> None:
        """The job callable should be run_once."""
        from news_digest.scheduler import run_once, run_scheduled

        settings = _settings()
        mock_scheduler_instance = MagicMock()

        with (
            patch("news_digest.scheduler.BlockingScheduler", return_value=mock_scheduler_instance),
            patch("news_digest.scheduler.CronTrigger"),
        ):
            run_scheduled(settings)

        add_args = mock_scheduler_instance.add_job.call_args
        # First positional arg is the callable
        assert add_args.args[0] is run_once


# ===========================================================================
# CLI tests (__main__)
# ===========================================================================


class TestCLI:
    """Test __main__.py argparse behavior."""

    def test_cli_once_flag(self) -> None:
        """--once calls run_once."""
        from news_digest.__main__ import main

        with (
            patch("news_digest.__main__.run_once") as mock_once,
            patch("news_digest.__main__.run_dry") as mock_dry,
            patch("news_digest.__main__.run_scheduled") as mock_sched,
        ):
            exit_code = main(["--once"])

        mock_once.assert_called_once()
        mock_dry.assert_not_called()
        mock_sched.assert_not_called()
        assert exit_code == 0

    def test_cli_dry_run_flag(self) -> None:
        """--dry-run calls run_dry."""
        from news_digest.__main__ import main

        with (
            patch("news_digest.__main__.run_once") as mock_once,
            patch("news_digest.__main__.run_dry") as mock_dry,
            patch("news_digest.__main__.run_scheduled") as mock_sched,
        ):
            exit_code = main(["--dry-run"])

        mock_dry.assert_called_once()
        mock_once.assert_not_called()
        mock_sched.assert_not_called()
        assert exit_code == 0

    def test_cli_default_is_scheduled(self) -> None:
        """No args -> run_scheduled."""
        from news_digest.__main__ import main

        with (
            patch("news_digest.__main__.run_once") as mock_once,
            patch("news_digest.__main__.run_dry") as mock_dry,
            patch("news_digest.__main__.run_scheduled") as mock_sched,
        ):
            exit_code = main([])

        mock_sched.assert_called_once()
        mock_once.assert_not_called()
        mock_dry.assert_not_called()
        assert exit_code == 0

    def test_cli_once_returns_1_on_send_failure(self) -> None:
        """--once: if send fails after retry, exit code is 1."""
        from news_digest.__main__ import main

        with (
            patch("news_digest.__main__.run_once", side_effect=MailSendError("host", 465, "fail")),
            patch("news_digest.__main__.run_dry"),
            patch("news_digest.__main__.run_scheduled"),
        ):
            exit_code = main(["--once"])

        assert exit_code == 1

    def test_cli_once_returns_1_on_auth_failure(self) -> None:
        """--once: if auth fails after retry, exit code is 1."""
        from news_digest.__main__ import main

        with (
            patch("news_digest.__main__.run_once", side_effect=MailAuthError("host", 465, "bad creds")),
            patch("news_digest.__main__.run_dry"),
            patch("news_digest.__main__.run_scheduled"),
        ):
            exit_code = main(["--once"])

        assert exit_code == 1

    def test_cli_mutually_exclusive_flags(self) -> None:
        """--once and --dry-run cannot be combined."""
        from news_digest.__main__ import main

        with (
            patch("news_digest.__main__.run_once"),
            patch("news_digest.__main__.run_dry"),
            patch("news_digest.__main__.run_scheduled"),pytest.raises(SystemExit)
        ):
            main(["--once", "--dry-run"])
