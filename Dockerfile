# syntax=docker/dockerfile:1
#
# news-digest — daily news digest crawler.
#
# Strategy (uv's official docker pattern, multi-stage):
#   builder : ghcr.io/astral-sh/uv:python3.13-bookworm-slim — this image
#             already ships Python 3.13, so `uv sync --frozen` never needs to
#             download an interpreter (no github.com dependency at build time;
#             important for CN deployments). UV_PYTHON_DOWNLOADS=never makes
#             that guarantee explicit.
#   runtime : python:3.13-slim, non-root `appuser`, code + .venv copied in.
#
# FALLBACK if ghcr.io is unreachable at build time (镜像拉取受阻):
#   Replace the builder stage with `FROM python:3.13-slim` and install via pip:
#       RUN pip install --no-cache-dir . && rm -rf ~/.cache/pip
#   (drop the UV_* env vars; keep the runtime stage as-is). The package is
#   pip-installable via the configured hatchling backend. Record which route
#   was actually used in .omo/notepads/daily-news-digest/learnings.md.

# ---------------------------------------------------------------------------
# Stage 1: resolve + install locked dependencies with uv
# ---------------------------------------------------------------------------
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Install locked deps first (layer is cached until pyproject/uv.lock change).
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Then the project itself.
COPY src ./src
COPY config ./config
RUN uv sync --frozen --no-dev

# ---------------------------------------------------------------------------
# Stage 2: minimal runtime image, non-root user
# ---------------------------------------------------------------------------
FROM python:3.13-slim

# ca-certificates: TLS for httpx fetches. tzdata: ZoneInfo("Asia/Shanghai")
# + TZ env (bookworm ships it, but pin explicitly for future base images).
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m appuser

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Asia/Shanghai \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# uv binary + venv + project files from the builder stage.
COPY --from=builder /usr/local/bin/uv /usr/local/bin/uv
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/src /app/src
COPY --from=builder /app/config /app/config

# pyproject.toml + uv.lock so `uv run` recognises a project and reuses the
# prebuilt /app/.venv without ever touching the network at container start.
COPY pyproject.toml uv.lock ./

# Healthcheck script (standalone, stdlib-only).
COPY healthcheck.py ./

# data/ holds state.json + digest.html. Pre-create with correct ownership for
# the non-bind-mount case. With a bind mount (./data), the HOST directory must
# be writable by uid 1000 on native Linux (appuser's uid) — see README.
RUN mkdir -p /app/data && chown -R appuser:appuser /app

USER appuser

# Default: scheduled mode (blocking cron loop, fires 08:00 Asia/Shanghai).
# Override with e.g. `docker compose run news-digest python -m news_digest --dry-run`.
CMD ["uv", "run", "python", "-m", "news_digest"]

# state.json is written after every scheduled run. A missing/stale file is
# unhealthy — expected before the first 08:00 run (see healthcheck.py).
HEALTHCHECK --start-period=300s --interval=30s --timeout=10s --retries=3 \
    CMD ["python", "/app/healthcheck.py"]
