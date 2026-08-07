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
import sys

from news_digest.mailer import MailAuthError, MailSendError
from news_digest.scheduler import run_dry, run_once, run_scheduled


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
