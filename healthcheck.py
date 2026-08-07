"""Container healthcheck: ``data/state.json`` must exist and be fresh (< 26h old).

Exit codes
----------
- 0: healthy — ``state.json`` exists and was modified within the last 26 hours.
- 1: unhealthy — ``state.json`` missing or older than 26 hours.

Notes
-----
- A missing ``state.json`` is *expected* before the first scheduled run
  (08:00 Asia/Shanghai), so a freshly started container reports unhealthy
  until its first run. This is by design — see the deployment README.
- Runs from WORKDIR (``/app``) in the container; the default path is the
  same relative path the app uses (``data/state.json``), so no config is
  needed. Override with the ``STATE_FILE`` env var if ever required.
- Stdlib-only on purpose: the healthcheck must work even if the project's
  virtualenv is broken.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

DEFAULT_STATE_PATH = Path("data/state.json")
# 26h: daily 08:00 run + 2h slack. Covers Asia/Shanghai scheduling jitter.
MAX_AGE_SECONDS = 26 * 3600


def _state_path() -> Path:
    return Path(os.environ.get("STATE_FILE", str(DEFAULT_STATE_PATH)))


def main() -> int:
    path = _state_path()
    try:
        mtime = path.stat().st_mtime
    except OSError:
        # Missing / unreadable state file -> unhealthy (pre-first-run state).
        print(f"unhealthy: {path} missing or unreadable", file=sys.stderr)
        return 1
    age = time.time() - mtime
    if age < MAX_AGE_SECONDS:
        print(f"healthy: {path} updated {age:.0f}s ago")
        return 0
    hours = age / 3600
    print(
        f"unhealthy: {path} is {hours:.1f}h old (max {MAX_AGE_SECONDS / 3600:.0f}h)",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
