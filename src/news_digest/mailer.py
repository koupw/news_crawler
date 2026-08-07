"""SMTP mailer for sending the daily news digest.

Public API
----------
- ``send_digest(settings, html, plain) -> None``
- ``MailAuthError`` — raised on ``SMTPAuthenticationError`` (bad user/password).
- ``MailSendError`` — raised on any other SMTP / transport failure, or when
  required SMTP fields are not configured (None / empty).

Port handling
-------------
- ``465`` → ``smtplib.SMTP_SSL`` (implicit TLS).
- ``587`` → ``smtplib.SMTP`` + ``starttls()``.
- Other ports → ``smtplib.SMTP`` (caller's responsibility to pick right port).

Security invariant
------------------
Neither ``MailAuthError`` nor ``MailSendError`` ever include the SMTP password
in their ``str`` / ``repr``. Only ``host``/``port``/error-type are exposed.
The raw ``SMTP_PASSWORD`` is passed to ``smtplib`` via
``settings.smtp_password.get_secret_value()`` and never logged.
"""

from __future__ import annotations

import logging
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from zoneinfo import ZoneInfo

from news_digest.config import Settings

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class MailAuthError(Exception):
    """SMTP authentication failed (bad user/password or authorization code).

    Security: the SMTP password is NEVER included in ``str`` / ``repr``.
    Only host/port/reason are exposed.
    """

    def __init__(self, host: str, port: int, reason: str) -> None:
        self.host = host
        self.port = port
        self.reason = reason
        super().__init__(f"SMTP auth failed for {host}:{port} — {reason}")


class MailSendError(Exception):
    """SMTP send/connect failure (anything other than auth).

    Security: the SMTP password is NEVER included in ``str`` / ``repr``.
    Only host/port/reason are exposed.
    """

    def __init__(self, host: str, port: int, reason: str) -> None:
        self.host = host
        self.port = port
        self.reason = reason
        super().__init__(f"SMTP send failed for {host}:{port} — {reason}")


# ---------------------------------------------------------------------------
# send_digest
# ---------------------------------------------------------------------------


def send_digest(settings: Settings, html: str, plain: str) -> None:
    """Send the daily digest email to all recipients.

    Subject is ``每日新闻摘要 YYYY-MM-DD`` where the date is computed from
    ``datetime.now(ZoneInfo(settings.tz))`` so the digest date matches the
    scheduler's configured timezone.

    Raises
    ------
    MailAuthError
        If the SMTP server rejects the credentials.
    MailSendError
        For any other SMTP / transport failure (connection, timeout, …),
        **or** if required SMTP fields are not configured (None / empty).
    """
    # Precondition: SMTP fields must be set. Validate before touching the network.
    missing: list[str] = []
    if not settings.smtp_host:
        missing.append("smtp_host")
    if settings.smtp_port is None:
        missing.append("smtp_port")
    if not settings.smtp_user:
        missing.append("smtp_user")
    if settings.smtp_password is None:
        missing.append("smtp_password")
    if not settings.mail_from:
        missing.append("mail_from")
    if not settings.mail_to:
        missing.append("mail_to")
    if missing:
        raise MailSendError(
            settings.smtp_host or "unset",
            settings.smtp_port or 0,
            f"SMTP not configured: missing {', '.join(missing)}",
        )

    host = settings.smtp_host
    port = settings.smtp_port
    today = datetime.now(ZoneInfo(settings.tz)).strftime("%Y-%m-%d")
    subject = f"每日新闻摘要 {today}"

    # Build message
    msg = MIMEMultipart("alternative")
    msg["From"] = settings.mail_from
    msg["To"] = ", ".join(settings.mail_to)
    msg["Subject"] = subject

    plain_part = MIMEText(plain, "plain", "utf-8")
    html_part = MIMEText(html, "html", "utf-8")
    # RFC 2046: multipart/alternative — last part is "preferred", so html goes last.
    msg.attach(plain_part)
    msg.attach(html_part)

    # Connect per port
    smtp: smtplib.SMTP | smtplib.SMTP_SSL
    if port == 465:
        smtp = smtplib.SMTP_SSL(host, port, timeout=30)
    else:
        smtp = smtplib.SMTP(host, port, timeout=30)
        if port == 587:
            smtp.starttls()

    password = settings.smtp_password.get_secret_value()
    try:
        try:
            smtp.login(settings.smtp_user, password)
        except smtplib.SMTPAuthenticationError as e:
            # Map to our typed exception; include error code + message, but NOT password.
            code = getattr(e, "smtp_code", None)
            msg_text = getattr(e, "smtp_error", b"") or b""
            reason = f"code={code} {msg_text.decode('utf-8', 'replace')}".strip()
            log.warning("SMTP auth failed for %s:%s (%s)", host, port, reason)
            raise MailAuthError(host, port, reason) from e
        except (smtplib.SMTPException, OSError, TimeoutError) as e:
            reason = f"{type(e).__name__}: {e}"
            log.warning("SMTP connect/login failed for %s:%s (%s)", host, port, reason)
            raise MailSendError(host, port, reason) from e

        smtp.send_message(msg)
    except MailAuthError:
        raise
    except MailSendError:
        raise
    except smtplib.SMTPAuthenticationError as e:
        # Belt-and-braces: map any SMTP auth that slipped past the inner try.
        code = getattr(e, "smtp_code", None)
        reason = f"code={code}"
        log.warning("SMTP auth failed for %s:%s (%s)", host, port, reason)
        raise MailAuthError(host, port, reason) from e
    except (smtplib.SMTPException, OSError, TimeoutError) as e:
        reason = f"{type(e).__name__}: {e}"
        log.warning("SMTP send failed for %s:%s (%s)", host, port, reason)
        raise MailSendError(host, port, reason) from e
    finally:
        try:
            smtp.quit()
        except Exception as exc:  # noqa: BLE001 — best-effort cleanup
            log.debug("SMTP quit failed for %s:%s (%s)", host, port, exc)
