#!/usr/bin/env python3
"""F3 end-to-end SMTP delivery QA via aiosmtpd (local fake SMTP server).

Runs the FULL pipeline with a REAL SMTP transaction — no mocks:

1. Starts ``http.server`` on 127.0.0.1 serving ``qa/fixtures/`` (the 3 fake
   RSS feeds from qa/fake-sources.toml).
2. Starts an aiosmtpd ``Controller`` on 127.0.0.1:<random free port> that
   accepts any AUTH (``auth_callback``) and records every delivered message.
3. Builds ``Settings(smtp_host="127.0.0.1", smtp_port=<port>, ...)`` with
   ``sources_file`` pointing at the fake manifest, then calls
   ``scheduler.run_once(settings, state_path=<tmp>/state.json)`` — the real
   load → fetch → rank → render → SMTP-send pipeline.
4. Asserts on the message the fake SMTP server actually received over the
   wire: multipart/alternative with text/plain FIRST then text/html, both
   charset=utf-8, From/To/Subject correct, 3 sections rendered.
5. Asserts state.json was written with ``last_success_at`` present and
   ``failed_at`` null.

No real email is sent anywhere; the only SMTP peer is localhost aiosmtpd.

Usage (from repo root)::

    uv run python qa/run_f3_smtp_e2e.py

Exit code 0 = all assertions pass; 1 = any assertion failed.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from email import message_from_bytes
from email.header import decode_header
from email.message import Message
from pathlib import Path

from aiosmtpd.controller import Controller
from aiosmtpd.smtp import Envelope, Session
from pydantic import SecretStr

from news_digest.config import Settings
from news_digest.scheduler import run_once

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "qa" / "fixtures"
COMMITTED_TOML = ROOT / "qa" / "fake-sources.toml"
DEFAULT_PORT = 8765
EVIDENCE = ROOT / "qa" / "evidence"

SECTION_TITLES = ["AI/Agent 十大新闻", "A股十大新闻", "世界十大新闻"]
SUBJECT_RE = re.compile(r"^每日新闻摘要 \d{4}-\d{2}-\d{2}$")

FAILURES: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    status = "PASS" if cond else "FAIL"
    print(f"  [{status}] {name}" + (f" — {detail}" if detail else ""))
    if not cond:
        FAILURES.append(name)


class RecordingHandler:
    """aiosmtpd handler: captures every delivered message + envelope."""

    def __init__(self) -> None:
        self.messages: list[Message] = []
        self.envelopes: list[tuple[str, list[str]]] = []

    async def handle_DATA(self, server: object, session: Session, envelope: Envelope) -> str:
        # decode_data=False (default) → envelope.content is bytes
        self.messages.append(message_from_bytes(envelope.content))
        self.envelopes.append((envelope.mail_from, envelope.rcpt_tos))
        return "250 OK"


def is_port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for_port(port: int, timeout: float = 10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.2)
    return False


def assert_email_shape(msg: Message) -> None:
    """Assert multipart/alternative structure + headers of the received mail."""
    maintype = msg.get_content_maintype()
    subtype = msg.get_content_subtype()
    check(
        "MIMEMultipart('alternative')",
        maintype == "multipart" and subtype == "alternative",
        f"maintype={maintype!r} subtype={subtype!r}",
    )

    parts = msg.get_payload() if isinstance(msg.get_payload(), list) else []
    check("exactly 2 parts (plain + html)", len(parts) == 2, f"n={len(parts)}")

    if len(parts) == 2:
        p0, p1 = parts
        check("part 1 is text/plain", p0.get_content_type() == "text/plain", p0.get_content_type())
        check("part 2 is text/html", p1.get_content_type() == "text/html", p1.get_content_type())
        check("part 1 charset=utf-8", p0.get_content_charset() == "utf-8", str(p0.get_content_charset()))
        check("part 2 charset=utf-8", p1.get_content_charset() == "utf-8", str(p1.get_content_charset()))

    check("From header", msg["From"] == "a@example.com", repr(msg["From"]))
    check("To header", msg["To"] == "b@example.com", repr(msg["To"]))
    # Subject is RFC-2047-encoded on the wire (non-ASCII); decode before matching.
    raw_subject = msg["Subject"] or ""
    decoded_subject = "".join(
        part.decode(charset or "utf-8") if isinstance(part, bytes) else part
        for part, charset in decode_header(raw_subject)
    )
    check(
        "Subject '每日新闻摘要 YYYY-MM-DD'",
        SUBJECT_RE.match(decoded_subject) is not None,
        repr(decoded_subject),
    )


def main() -> int:
    print(f"repo root: {ROOT}")

    # ---- 1. fake-source HTTP server (reuses Todo 11a pattern) ----
    if is_port_free(DEFAULT_PORT):
        feed_port = DEFAULT_PORT
        toml_path = COMMITTED_TOML
        print(f"port {DEFAULT_PORT} free → using committed {COMMITTED_TOML.name}")
    else:
        feed_port = pick_free_port()
        toml_path = Path(tempfile.gettempdir()) / f"fake-sources-{feed_port}.toml"
        toml_path.write_text(
            COMMITTED_TOML.read_text(encoding="utf-8").replace(str(DEFAULT_PORT), str(feed_port)),
            encoding="utf-8",
        )
        print(f"port {DEFAULT_PORT} busy → temp toml {toml_path} on port {feed_port}")

    http_server = subprocess.Popen(
        [
            sys.executable, "-m", "http.server", str(feed_port),
            "--bind", "127.0.0.1", "-d", str(FIXTURES),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    print(f"http.server pid={http_server.pid} port={feed_port} dir={FIXTURES}")
    if not wait_for_port(feed_port):
        print("ERROR: http server did not come up")
        http_server.kill()
        return 1

    # ---- 2. fake SMTP server (aiosmtpd) on a free port ----
    # NOTE: pass an explicit free port, not 0 — aiosmtpd's startup probe
    # (_trigger_server) connects to self.port, which is invalid when 0.
    smtp_port = pick_free_port()
    handler = RecordingHandler()
    controller: Controller | None = None

    tmpdir = Path(tempfile.mkdtemp(prefix="f3-e2e-"))
    state_path = tmpdir / "state.json"

    try:
        controller = Controller(
            handler,
            hostname="127.0.0.1",
            port=smtp_port,
            auth_require_tls=False,  # no TLS on the fake server; plain SMTP accepted
            auth_callback=lambda mechanism, login, password: True,  # accept any AUTH
        )
        controller.start()
        print(f"aiosmtpd pid=thread port={smtp_port} host=127.0.0.1")

        # ---- 3. full pipeline with REAL SMTP send to aiosmtpd ----
        settings = Settings(
            smtp_host="127.0.0.1",
            smtp_port=smtp_port,
            smtp_user="t",
            smtp_password=SecretStr("t"),
            mail_from="a@example.com",
            mail_to=["b@example.com"],
            sources_file=str(toml_path),
        )

        # Logging config so pipeline warnings/errors are visible.
        logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

        try:
            result = run_once(settings, state_path=state_path)
            run_exit = 0
            print(f"run_once returned: {result}")
        except Exception as exc:  # noqa: BLE001 — report pipeline failure verbatim
            run_exit = 1
            print(f"run_once raised: {type(exc).__name__}: {exc}")

        # ---- 4. assertions ----
        check("run_once completed without exception", run_exit == 0)
        check(
            "state.json written",
            state_path.exists(),
            str(state_path) if not state_path.exists() else "",
        )

        state: dict = {}
        if state_path.exists():
            state = json.loads(state_path.read_text(encoding="utf-8"))
            last_success = state.get("last_success_at")
            check(
                "state.last_success_at present",
                isinstance(last_success, str) and len(last_success) > 0,
                repr(last_success),
            )
            check("state.failed_at is null", state.get("failed_at") is None, repr(state.get("failed_at")))
            counts = state.get("per_category_counts")
            check(
                "per_category_counts = {agent:10, stock:10, world:10}",
                counts == {"agent": 10, "stock": 10, "world": 10},
                repr(counts),
            )

        check("exactly 1 message received by aiosmtpd", len(handler.messages) == 1, f"n={len(handler.messages)}")

        if handler.messages:
            msg = handler.messages[0]
            assert_email_shape(msg)

            # Envelope-level SMTP transaction check.
            mail_from, rcpt_tos = handler.envelopes[0]
            check("envelope MAIL FROM", mail_from == "a@example.com", repr(mail_from))
            check("envelope RCPT TO", rcpt_tos == ["b@example.com"], repr(rcpt_tos))

            # Content-level checks on the html part (preferred part).
            parts = msg.get_payload() if isinstance(msg.get_payload(), list) else []
            if len(parts) == 2:
                html = parts[1].get_payload(decode=True).decode("utf-8")  # type: ignore[union-attr]
                plain = parts[0].get_payload(decode=True).decode("utf-8")  # type: ignore[union-attr]
                for title in SECTION_TITLES:
                    check(f"html contains section '{title}'", title in html)
                check("html has no empty-section placeholder", "本类暂无可用内容" not in html)
                for title in SECTION_TITLES:
                    check(f"plain contains section '{title}'", title in plain)

            # Evidence copies (same dir as Todo 11 evidence).
            EVIDENCE.mkdir(parents=True, exist_ok=True)
            eml = EVIDENCE / "f3-aiosmtpd-received.eml"
            eml.write_bytes(msg.as_bytes())
            print(f"evidence saved: {eml}")
            if state_path.exists():
                ev_state = EVIDENCE / "f3-state.json"
                shutil.copy2(state_path, ev_state)
                print(f"evidence saved: {ev_state}")

        print(f"\nRESULT: {'ALL PASS' if not FAILURES else f'{len(FAILURES)} FAILURE(S): {FAILURES}'}")
        return 0 if not FAILURES else 1
    finally:
        # ---- 5. cleanup: stop SMTP, stop http, remove temp files ----
        if controller is not None:
            controller.stop()
            print("aiosmtpd stopped")
        http_server.terminate()
        try:
            http_server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            http_server.kill()
        if toml_path != COMMITTED_TOML and toml_path.exists():
            toml_path.unlink()
        shutil.rmtree(tmpdir, ignore_errors=True)
        print(f"http server stopped (pid {http_server.pid}); temp files cleaned")


if __name__ == "__main__":
    sys.exit(main())
