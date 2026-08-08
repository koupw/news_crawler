"""CLI entry point for news_digest.

Usage::

    # Run once: full pipeline (load → fetch → rank → render → send)
    python -m news_digest --once

    # Dry run: render to data/digest.html without sending
    python -m news_digest --dry-run

    # Scheduled mode (default): blocking cron loop
    python -m news_digest

Exit codes
----------
- 0: success
- 1: send failed after retry (only applicable to ``--once``)
"""

from __future__ import annotations

import argparse
import logging
import sys

from news_digest.config import Settings
from news_digest.mailer import MailAuthError, MailSendError
from news_digest.scheduler import run_dry, run_once, run_scheduled

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def configure_logging(settings: Settings | None = None) -> None:
    """Configure the root logger from ``settings.log_level``, writing to stdout.

    Without this, the root logger has no handlers and Python's ``lastResort``
    handler only emits WARNING+ with a bare format — INFO logs (e.g.
    "Pipeline completed successfully", "Dry run: wrote ...") are silently
    dropped, so ``LOG_LEVEL`` from the environment / ``.env`` had no effect.

    ``logging.basicConfig`` is a no-op when the root logger already has
    handlers, so embedding callers that configured logging themselves keep
    their own setup. stdout is used so Docker (which collects stdout/stderr)
    captures the digest logs.
    """
    settings = settings or Settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logging.basicConfig(level=level, format=LOG_FORMAT, stream=sys.stdout)


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments and dispatch to the appropriate runner.

    Parameters
    ----------
    argv:
        Command-line arguments (excluding the program name). If ``None``,
        reads from ``sys.argv[1:]``.

    Returns
    -------
    int
        Exit code: 0 on success, 1 on send failure after retry.
    """
    parser = argparse.ArgumentParser(
        prog="news_digest",
        description="Daily news digest: fetch, rank, render, and email.",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--once",
        action="store_true",
        help="Run the pipeline once (load → fetch → rank → render → send).",
    )
    group.add_argument(
        "--dry-run",
        action="store_true",
        help="Render the digest to data/digest.html without sending.",
    )
    args = parser.parse_args(argv)

    configure_logging()

    try:
        if args.dry_run:
            run_dry()
        elif args.once:
            run_once()
        else:
            run_scheduled()
    except (MailAuthError, MailSendError) as exc:
        print(f"Send failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
