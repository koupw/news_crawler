# E2E QA — (b) Real-source smoke (Todo 11b)

Date: 2026-08-08 · Environment: WSL (dev machine) · Config: `config/sources.toml` (real)

## Purpose

Smoke-test the real pipeline against the **real source manifest**: run
`uv run python -m news_digest --dry-run`, record per-source fetched counts and
failed sources. Acceptance: **at least 2 categories with ≥3 items each**.

## Commands executed

```bash
# 1. Full CLI dry-run (real sources)
cd /home/kuper/opencode_work/news_crawler
uv run python -m news_digest --dry-run
# → exit 0; writes data/digest.html (evidence copy: qa/evidence/real-sources-digest.html)

# 2. Per-source/per-category counts (public API instrumentation, no src changes)
uv run python -c "
from pathlib import Path
from news_digest.sources_config import load_sources
from news_digest.sources import fetch_source
from collections import Counter
cfg = load_sources(Path('config/sources.toml'))
per_source, per_cat = {}, Counter()
for cat, sources in cfg.items():
    for s in sources:
        per_source[f'{cat}::{s.name}'] = len(fetch_source(s, cat))
        per_cat[cat] += per_source[f'{cat}::{s.name}']
print(per_source); print(dict(per_cat))
"
```

## Results

### CLI output (verbatim)

```
All 2 attempts failed for source 'Hugging Face Blog' (https://huggingface.co/blog/feed.xml)
```
Exit code: **0**. Only one failed source (Hugging Face Blog).

### Per-source fetched counts (raw, before dedup/top-10)

| Category | Source | kind | Fetched | Status |
|---|---|---|---|---|
| agent | VentureBeat AI | rss | 7 | OK (direct) |
| agent | TechCrunch AI | rss | 20 | OK (direct) |
| agent | The Verge AI | rss | 10 | OK (direct) |
| agent | MIT Technology Review AI | rss | 10 | OK (direct) |
| agent | Hugging Face Blog | rss | **0** | **FAIL — ConnectError (direct, both attempts)** |
| stock | 新浪财经 7x24 | html | 50 | OK (direct) |
| stock | 东方财富快讯 | html | 41 | OK (direct) |
| world | 新浪国际 | html | 22 | OK (direct) |
| world | 新华网国际 | html | 12 | OK (direct) |
| world | 中新网国际 | html | 12 | OK (direct) |

**Per-category totals: agent 47 · stock 91 · world 46 — all ≥ 3 ✅ (9/10 sources OK)**

### Final rendered digest (data/digest.html → qa/evidence/real-sources-digest.html)

| Section | Items | Contributing sources (top-10 after rank/dedup) |
|---|---|---|
| AI/Agent 十大新闻 | 10 | TechCrunch AI (7), The Verge AI (3) |
| A股十大新闻 | 10 | 新浪财经 7x24 (10) |
| 世界十大新闻 | 10 | 新浪国际 (10) |

Top-10 selection is time-descending, so the freshest sources dominate each
section — older but valid sources (VentureBeat, MIT, 东方财富, 新华/中新) get
ranked out but are still healthy (see raw counts above).

## Failed sources & proxy notes

- **Hugging Face Blog** (`https://huggingface.co/blog/feed.xml`) — the only
  failure. `ConnectError` after 10s × 2 attempts (direct). Confirmed blocked
  even at 45s timeout in a standalone httpx check.
- **Proxy reality check**: the plan assumed `HTTPS_PROXY=http://172.26.128.1:7897`
  would route overseas fetches. **It does not**: `sources.py` builds
  `httpx.Client(..., trust_env=False)` (deliberate design, see
  `.omo/notepads/daily-news-digest/learnings.md` Todo 3 — avoids the broken
  socks5 `all_proxy` in this WSL env), so **env proxy vars are ignored**.
  Documented finding, not a bug to fix here (src/ changes out of scope for
  Todo 11). Workaround for a future Todo: make the proxy explicit in code or
  wrap the process with a transparent proxy (e.g. proxychains).
- **Direct connectivity improved since Todo 4** (2026-08-07): VentureBeat /
  TechCrunch / The Verge / MIT now answer **directly** (0.7–3.3s), no proxy
  needed — the WSL host now transparently routes them (Clash TUN / routing
  change). Only huggingface.co remains blocked direct. The smoke therefore ran
  in **direct-connect mode**; a proxy environment was not required and would
  not have changed the outcome (see note above).

## Acceptance verdict

- Requirement: **at least 2 categories with ≥3 items each**.
- Actual: **3/3 categories** ≥3 (agent 47, stock 91, world 46).
- **(b) PASS** — no source-list adjustment needed (Todo 4 sources sufficient).
- Known risk note: the inherited risk about 东方财富 (~1 valid item) did not
  materialize — 41 items fetched this run (page structure now yields more
  parseable rows).

## Evidence

- `qa/evidence/real-sources-digest.html` — rendered output of the CLI run
  (22840 bytes, 10/10/10 items per section).
