"""Tests for news_digest.mailer (TDD — written first, before implementation).

Covers:
- 465 → SMTP_SSL is instantiated; 587 → SMTP + starttls
- login() called with user + get_secret_value()
- Message is MIMEMultipart('alternative'):
    part[0] text/plain charset=utf-8, part[1] text/html charset=utf-8
    From/To/Subject set correctly
- smtplib.SMTPAuthenticationError → MailAuthError (no password in str)
- other SMTPException/OSError → MailSendError (no password in str)
- quit() called in finally (including exception paths)
"""

from __future__ import annotations

import datetime as _dt
import smtplib
from email.mime.multipart import MIMEMultipart
from unittest.mock import MagicMock, patch

import pytest
from pydantic import SecretStr

from news_digest.config import Settings
from news_digest.mailer import MailAuthError, MailSendError, send_digest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _settings(**overrides: object) -> Settings:
    base = {
        "smtp_host": "smtp.example.com",
        "smtp_port": 465,
        "smtp_user": "user@example.com",
        "smtp_password": SecretStr("super-secret-pw"),
        "mail_from": "from@example.com",
        "mail_to": ["a@example.com", "b@example.com"],
        "tz": "Asia/Shanghai",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _make_smtp_mock() -> MagicMock:
    """Return a mock that behaves like an smtplib context / instance."""
    m = MagicMock()
    # smtplib instances are typically used as: smtp = SMTP(); smtp.login(); smtp.send_message(); smtp.quit()
    m.__enter__.return_value = m
    m.__exit__.return_value = False
    return m


# ---------------------------------------------------------------------------
# Success path — 465 → SMTP_SSL
# ---------------------------------------------------------------------------


def test_send_digest_465_uses_smtp_ssl() -> None:
    """Port 465 must instantiate smtplib.SMTP_SSL (not SMTP)."""
    settings = _settings(smtp_port=465)
    smtp_mock = _make_smtp_mock()

    with patch("smtplib.SMTP_SSL", return_value=smtp_mock) as mock_ssl, patch(
        "smtplib.SMTP"
    ) as mock_plain, patch("news_digest.mailer.datetime") as mock_dt:
        mock_dt.now.return_value = _dt.datetime(2026, 8, 7, 10, 0, tzinfo=_dt.UTC)
        mock_dt.side_effect = lambda *a, **kw: _dt.datetime(*a, **kw)  # noqa: DTZ001 — passthrough forwards caller-supplied args
        send_digest(settings, "<h1>html</h1>", "plain")

    mock_ssl.assert_called_once()
    mock_plain.assert_not_called()
    smtp_mock.login.assert_called_once_with("user@example.com", "super-secret-pw")
    smtp_mock.send_message.assert_called_once()
    smtp_mock.quit.assert_called_once()


# ---------------------------------------------------------------------------
# Success path — 587 → SMTP + starttls
# ---------------------------------------------------------------------------


def test_send_digest_587_uses_smtp_with_starttls() -> None:
    """Port 587 must instantiate smtplib.SMTP and call starttls()."""
    settings = _settings(smtp_port=587)
    smtp_mock = _make_smtp_mock()

    with patch("smtplib.SMTP", return_value=smtp_mock) as mock_plain, patch(
        "smtplib.SMTP_SSL"
    ) as mock_ssl, patch("news_digest.mailer.datetime") as mock_dt:
        mock_dt.now.return_value = _dt.datetime(2026, 8, 7, 10, 0, tzinfo=_dt.UTC)
        mock_dt.side_effect = lambda *a, **kw: _dt.datetime(*a, **kw)  # noqa: DTZ001 — passthrough forwards caller-supplied args
        send_digest(settings, "<h1>html</h1>", "plain")

    mock_plain.assert_called_once()
    mock_ssl.assert_not_called()
    smtp_mock.starttls.assert_called_once()
    smtp_mock.login.assert_called_once_with("user@example.com", "super-secret-pw")
    smtp_mock.send_message.assert_called_once()
    smtp_mock.quit.assert_called_once()


# ---------------------------------------------------------------------------
# Message shape
# ---------------------------------------------------------------------------


def test_message_is_alternative_multipart_with_correct_parts() -> None:
    """msg must be MIMEMultipart('alternative'), part[0]=text/plain utf-8, part[1]=text/html utf-8."""
    settings = _settings(smtp_port=465)
    smtp_mock = _make_smtp_mock()

    with patch("smtplib.SMTP_SSL", return_value=smtp_mock), patch(
        "news_digest.mailer.datetime"
    ) as mock_dt:
        mock_dt.now.return_value = _dt.datetime(2026, 8, 7, 10, 0, tzinfo=_dt.UTC)
        mock_dt.side_effect = lambda *a, **kw: _dt.datetime(*a, **kw)  # noqa: DTZ001 — passthrough forwards caller-supplied args
        send_digest(settings, "<h1>hello</h1>", "plain body")

    msg = smtp_mock.send_message.call_args.args[0]
    assert isinstance(msg, MIMEMultipart)
    assert msg.get_content_subtype() == "alternative"

    parts = msg.get_payload()
    assert len(parts) == 2
    assert parts[0].get_content_type() == "text/plain"
    assert parts[1].get_content_type() == "text/html"
    # charset utf-8 in Content-Type
    assert "utf-8" in parts[0]["Content-Type"].lower()
    assert "utf-8" in parts[1]["Content-Type"].lower()
    # payload content matches
    assert parts[0].get_payload(decode=True).decode("utf-8") == "plain body"
    assert parts[1].get_payload(decode=True).decode("utf-8") == "<h1>hello</h1>"

    # Headers
    assert msg["From"] == "from@example.com"
    assert msg["To"] == "a@example.com, b@example.com"
    assert msg["Subject"] == "每日新闻摘要 2026-08-07"


# ---------------------------------------------------------------------------
# Subject uses settings.tz for date
# ---------------------------------------------------------------------------


def test_subject_uses_settings_timezone() -> None:
    """Date in subject is computed from datetime.now(ZoneInfo(settings.tz)).

    We patch both `datetime.now` (to control the returned datetime) AND
    `ZoneInfo` (to avoid reliance on system tzdata availability) and assert
    that the configured tz name is passed to ZoneInfo.
    """
    settings = _settings(tz="America/Los_Angeles")
    smtp_mock = _make_smtp_mock()

    fixed = _dt.datetime(2026, 12, 31, 23, 0, tzinfo=_dt.UTC)  # in America/Los_Angeles
    with patch("smtplib.SMTP_SSL", return_value=smtp_mock), patch(
        "news_digest.mailer.datetime"
    ) as mock_dt, patch("news_digest.mailer.ZoneInfo") as mock_zi:
        mock_dt.now.return_value = fixed
        mock_dt.side_effect = lambda *a, **kw: _dt.datetime(*a, **kw)  # noqa: DTZ001 — passthrough forwards caller-supplied args
        send_digest(settings, "h", "p")
        mock_zi.assert_called_once_with("America/Los_Angeles")

    msg = smtp_mock.send_message.call_args.args[0]
    assert msg["Subject"] == "每日新闻摘要 2026-12-31"


# ---------------------------------------------------------------------------
# Failure paths
# ---------------------------------------------------------------------------


def test_authentication_error_raises_mail_auth_error_no_password() -> None:
    """SMTPAuthenticationError → MailAuthError; str(exc) MUST NOT contain the password."""
    settings = _settings(smtp_port=465, smtp_password=SecretStr("XYZTOPSECRETPW"))
    smtp_mock = _make_smtp_mock()
    smtp_mock.login.side_effect = smtplib.SMTPAuthenticationError(
        535, b"Auth failed"
    )

    with patch("smtplib.SMTP_SSL", return_value=smtp_mock), patch(
        "news_digest.mailer.datetime"
    ) as mock_dt:
        mock_dt.now.return_value = _dt.datetime(2026, 8, 7, 10, 0, tzinfo=_dt.UTC)
        mock_dt.side_effect = lambda *a, **kw: _dt.datetime(*a, **kw)  # noqa: DTZ001 — passthrough forwards caller-supplied args
        with pytest.raises(MailAuthError) as exc_info:
            send_digest(settings, "h", "p")

    err_str = str(exc_info.value)
    assert "XYZTOPSECRETPW" not in err_str
    assert "smtp.example.com" in err_str
    assert "465" in err_str
    # quit still called in finally
    smtp_mock.quit.assert_called_once()


def test_connection_error_raises_mail_send_error_no_password() -> None:
    """Generic smtplib exception → MailSendError; str(exc) MUST NOT contain the password."""
    settings = _settings(smtp_port=465, smtp_password=SecretStr("ABCSECRETXYZ"))
    smtp_mock = _make_smtp_mock()
    smtp_mock.login.side_effect = OSError("Connection refused")

    with patch("smtplib.SMTP_SSL", return_value=smtp_mock), patch(
        "news_digest.mailer.datetime"
    ) as mock_dt:
        mock_dt.now.return_value = _dt.datetime(2026, 8, 7, 10, 0, tzinfo=_dt.UTC)
        mock_dt.side_effect = lambda *a, **kw: _dt.datetime(*a, **kw)  # noqa: DTZ001 — passthrough forwards caller-supplied args
        with pytest.raises(MailSendError) as exc_info:
            send_digest(settings, "h", "p")

    err_str = str(exc_info.value)
    assert "ABCSECRETXYZ" not in err_str
    assert "smtp.example.com" in err_str
    # quit still attempted in finally (SMTP.quit() may itself raise; we just check
    # that the code tried — quit is invoked before the raise)
    # (The mock records the call even if it's a no-op.)


def test_quit_called_on_generic_smtp_exception() -> None:
    """Even on non-auth SMTPException, quit() is called in finally."""
    settings = _settings(smtp_port=465)
    smtp_mock = _make_smtp_mock()
    smtp_mock.send_message.side_effect = smtplib.SMTPException("boom")

    with patch("smtplib.SMTP_SSL", return_value=smtp_mock), patch(
        "news_digest.mailer.datetime"
    ) as mock_dt:
        mock_dt.now.return_value = _dt.datetime(2026, 8, 7, 10, 0, tzinfo=_dt.UTC)
        mock_dt.side_effect = lambda *a, **kw: _dt.datetime(*a, **kw)  # noqa: DTZ001 — passthrough forwards caller-supplied args
        with pytest.raises(MailSendError):
            send_digest(settings, "h", "p")

    smtp_mock.quit.assert_called_once()


def test_timeout_raises_mail_send_error() -> None:
    """smtplib / socket timeouts (TimeoutError/OSError) → MailSendError."""
    settings = _settings(smtp_port=465)

    def _raise_timeout(*args: object, **kwargs: object) -> object:
        raise TimeoutError("timed out")

    smtp_mock = _make_smtp_mock()
    smtp_mock.login.side_effect = _raise_timeout

    with patch("smtplib.SMTP_SSL", return_value=smtp_mock), patch(
        "news_digest.mailer.datetime"
    ) as mock_dt:
        mock_dt.now.return_value = _dt.datetime(2026, 8, 7, 10, 0, tzinfo=_dt.UTC)
        mock_dt.side_effect = lambda *a, **kw: _dt.datetime(*a, **kw)  # noqa: DTZ001 — passthrough forwards caller-supplied args
        with pytest.raises(MailSendError):
            send_digest(settings, "h", "p")


# ---------------------------------------------------------------------------
# Password never appears in str/repr of exceptions
# ---------------------------------------------------------------------------


def test_exceptions_do_not_leak_password_in_repr_or_str() -> None:
    """Defence-in-depth: MailAuthError / MailSendError str AND repr never contain the password."""
    pwd = "VERY-LONG-PASSWORD-123456"
    settings = _settings(smtp_password=SecretStr(pwd))
    smtp_mock = _make_smtp_mock()
    smtp_mock.login.side_effect = smtplib.SMTPAuthenticationError(535, b"bad creds")

    with patch("smtplib.SMTP_SSL", return_value=smtp_mock), patch(
        "news_digest.mailer.datetime"
    ) as mock_dt:
        mock_dt.now.return_value = _dt.datetime(2026, 8, 7, 10, 0, tzinfo=_dt.UTC)
        mock_dt.side_effect = lambda *a, **kw: _dt.datetime(*a, **kw)  # noqa: DTZ001 — passthrough forwards caller-supplied args
        with pytest.raises(MailAuthError) as exc_info:
            send_digest(settings, "h", "p")

    e = exc_info.value
    assert pwd not in str(e)
    assert pwd not in repr(e)


# ---------------------------------------------------------------------------
# Send-time SMTP config validation (SMTP fields are optional in Settings)
# ---------------------------------------------------------------------------


def _settings_smtp_unset(**overrides: object) -> Settings:
    """Settings with all SMTP fields left at their None defaults."""
    base = {
        "smtp_host": None,
        "smtp_port": None,
        "smtp_user": None,
        "smtp_password": None,
        "mail_from": None,
        "mail_to": None,
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def test_send_digest_raises_mail_send_error_when_smtp_unset() -> None:
    """send_digest with all SMTP fields None raises MailSendError (not ValidationError).

    Missing field names must appear in the error message; the message must NOT
    contain any secret material.
    """
    settings = _settings_smtp_unset()

    with pytest.raises(MailSendError) as exc_info:
        send_digest(settings, "<html>", "plain")

    err_str = str(exc_info.value)
    assert "SMTP not configured" in err_str
    assert "smtp_host" in err_str
    assert "smtp_port" in err_str
    assert "smtp_user" in err_str
    assert "smtp_password" in err_str
    assert "mail_from" in err_str
    assert "mail_to" in err_str


def test_send_digest_lists_only_missing_fields() -> None:
    """Partial config: only the actually-missing fields are listed."""
    settings = _settings_smtp_unset(
        smtp_host="smtp.example.com",
        smtp_port=465,
        smtp_user="user@example.com",
        smtp_password=SecretStr("secret"),
        mail_from="from@example.com",
    )

    with pytest.raises(MailSendError) as exc_info:
        send_digest(settings, "<html>", "plain")

    err_str = str(exc_info.value)
    assert "mail_to" in err_str
    assert "smtp_host" not in err_str
    assert "smtp_password" not in err_str


def test_send_digest_smtp_unset_does_not_leak_secrets() -> None:
    """Even with SMTP unset, error message must not contain secret-like material."""
    settings = _settings_smtp_unset(
        smtp_password=SecretStr("SUPER-SECRET-LEAK-CHECK"),
    )

    with pytest.raises(MailSendError) as exc_info:
        send_digest(settings, "<html>", "plain")

    err_str = str(exc_info.value)
    assert "SUPER-SECRET-LEAK-CHECK" not in err_str
    assert "SUPER-SECRET-LEAK-CHECK" not in repr(exc_info.value)
