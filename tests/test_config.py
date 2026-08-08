"""Tests for news_digest.config.Settings (pydantic-settings).

Covers:
- Valid env parsing (all fields)
- SecretStr masking for SMTP_PASSWORD
- MAIL_TO comma-separated list parsing
- Defaults for SCHEDULE_TIME, TZ, LOG_LEVEL, SOURCES_FILE
- Invalid SMTP_PORT (non-numeric) → ValidationError
- SMTP fields default to None when env vars unset (dry-run without SMTP)
"""

from __future__ import annotations

import pytest
from pydantic import SecretStr, ValidationError
from pydantic_settings import DotEnvSettingsSource


class _EmptyDotEnvSource(DotEnvSettingsSource):
    """DotEnv source that yields nothing — isolates tests from the real `.env`.

    `Settings(_env_file=None)` alone cannot disable dotenv here:
    `Settings.settings_customise_sources` rebuilds the dotenv source with the
    class-level `env_file=".env"` hardcoded, ignoring the per-instance
    override. Substituting an empty source guarantees that values from the
    developer's real `.env` (SMTP credentials, MAIL_TO, ...) never leak into
    test assertions, with or without a `.env` present.
    """

    def __call__(self) -> dict[str, str | None]:
        return {}


# Minimal valid env fixture; tests override specific fields as needed.
MINIMAL_ENV = {
    "SMTP_HOST": "smtp.example.com",
    "SMTP_PORT": "587",
    "SMTP_USER": "user@example.com",
    "SMTP_PASSWORD": "secret123",
    "MAIL_FROM": "from@example.com",
    "MAIL_TO": "a@x.com,b@y.com",
}


def _apply_env(monkeypatch: pytest.MonkeyPatch, env: dict[str, str]) -> None:
    """Clear SMTP*/MAIL* env vars, set the given ones, disable dotenv.

    Dotenv is replaced with an empty source so the real `.env` (deployment
    state) cannot influence assertions: env vars + class defaults are the only
    sources of truth, with or without a `.env` file present.
    """
    for key in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD",
                "MAIL_FROM", "MAIL_TO", "SCHEDULE_TIME", "TZ",
                "LOG_LEVEL", "SOURCES_FILE"):
        monkeypatch.delenv(key, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    # Patch the class the module-global lookup in Settings.settings_customise_sources
    # resolves at instantiation time (monkeypatch auto-reverts after each test).
    monkeypatch.setattr(
        "news_digest.config._CommaListDotEnvSource", _EmptyDotEnvSource
    )


def test_valid_env_all_fields(monkeypatch: pytest.MonkeyPatch):
    """All required env vars parse into the expected Settings."""
    _apply_env(monkeypatch, MINIMAL_ENV)
    from news_digest.config import Settings

    s = Settings()
    assert s.smtp_host == "smtp.example.com"
    assert s.smtp_port == 587
    assert s.smtp_user == "user@example.com"
    assert s.mail_from == "from@example.com"
    assert s.mail_to == ["a@x.com", "b@y.com"]
    # Defaults
    assert s.schedule_time == "08:00"
    assert s.tz == "Asia/Shanghai"
    assert s.sources_file == "config/sources.toml"


def test_smtp_password_is_secretstr_and_masked(monkeypatch: pytest.MonkeyPatch):
    """SMTP_PASSWORD must be SecretStr; str() must NOT reveal the plaintext."""
    _apply_env(monkeypatch, MINIMAL_ENV)
    from news_digest.config import Settings

    s = Settings()
    assert isinstance(s.smtp_password, SecretStr)
    # Masking: repr/str should NOT contain the plaintext
    assert "secret123" not in str(s.smtp_password)
    assert "secret123" not in repr(s.smtp_password)
    # But the real value is accessible via get_secret_value()
    assert s.smtp_password.get_secret_value() == "secret123"


def test_mail_to_comma_separated_list(monkeypatch: pytest.MonkeyPatch):
    """MAIL_TO='a@x.com,b@y.com' parses to a 2-element list."""
    _apply_env(monkeypatch, {**MINIMAL_ENV, "MAIL_TO": "a@x.com,b@y.com"})
    from news_digest.config import Settings

    s = Settings()
    assert s.mail_to == ["a@x.com", "b@y.com"]
    assert len(s.mail_to) == 2


def test_mail_to_single_entry(monkeypatch: pytest.MonkeyPatch):
    """MAIL_TO='solo@x.com' parses to a 1-element list (no spurious empties)."""
    _apply_env(monkeypatch, {**MINIMAL_ENV, "MAIL_TO": "solo@x.com"})
    from news_digest.config import Settings

    s = Settings()
    assert s.mail_to == ["solo@x.com"]


def test_mail_to_strips_whitespace(monkeypatch: pytest.MonkeyPatch):
    """MAIL_TO=' a@x.com , b@y.com ' should strip whitespace from each entry."""
    _apply_env(monkeypatch, {**MINIMAL_ENV, "MAIL_TO": " a@x.com , b@y.com "})
    from news_digest.config import Settings

    s = Settings()
    assert s.mail_to == ["a@x.com", "b@y.com"]


def test_invalid_smtp_port_raises(monkeypatch: pytest.MonkeyPatch):
    """SMTP_PORT='abc' must raise a ValidationError."""
    _apply_env(monkeypatch, {**MINIMAL_ENV, "SMTP_PORT": "abc"})
    from news_digest.config import Settings

    with pytest.raises(ValidationError):
        Settings()


def test_smtp_fields_default_to_none_when_unset(monkeypatch: pytest.MonkeyPatch):
    """SMTP fields default to None when env vars are not set.

    dry-run / preview must work without SMTP credentials configured.
    """
    _apply_env(monkeypatch, {})
    from news_digest.config import Settings

    s = Settings()
    assert s.smtp_host is None
    assert s.smtp_port is None
    assert s.smtp_user is None
    assert s.smtp_password is None
    assert s.mail_from is None
    assert s.mail_to is None
    assert s.schedule_time == "08:00"
    assert s.tz == "Asia/Shanghai"


def test_schedule_time_override(monkeypatch: pytest.MonkeyPatch):
    """SCHEDULE_TIME env var overrides the default '08:00'."""
    _apply_env(monkeypatch, {**MINIMAL_ENV, "SCHEDULE_TIME": "19:30"})
    from news_digest.config import Settings

    s = Settings()
    assert s.schedule_time == "19:30"


def test_log_level_default(monkeypatch: pytest.MonkeyPatch):
    """LOG_LEVEL defaults to a sensible value when not set."""
    _apply_env(monkeypatch, MINIMAL_ENV)
    from news_digest.config import Settings

    s = Settings()
    # Default log level (we choose INFO as the conventional default)
    assert s.log_level == "INFO"


def test_log_level_override(monkeypatch: pytest.MonkeyPatch):
    """LOG_LEVEL env var overrides the default."""
    _apply_env(monkeypatch, {**MINIMAL_ENV, "LOG_LEVEL": "DEBUG"})
    from news_digest.config import Settings

    s = Settings()
    assert s.log_level == "DEBUG"


def test_extra_env_ignored(monkeypatch: pytest.MonkeyPatch):
    """Unknown env vars (extra='ignore') don't raise."""
    _apply_env(monkeypatch, {**MINIMAL_ENV, "RANDOM_GARBAGE": "whatever"})
    from news_digest.config import Settings

    s = Settings()  # should not raise
    assert s.smtp_host == "smtp.example.com"
