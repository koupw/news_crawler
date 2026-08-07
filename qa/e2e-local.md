# E2E QA — (a) Local fake sources (Todo 11a)

Date: 2026-08-08 · Environment: WSL (dev machine)

## Purpose

Verify the full pipeline (load → fetch → rank → dedup → render) end-to-end
against **local fake sources**, without network: 3 fake RSS feeds (agent /
stock / world), each containing duplicate titles and a missing-pubDate item.
Assertions on the rendered `data/digest.html`: all 3 sections, exactly 10
items per section, dedup effective, missing time renders "—".

## Reproducible assets (committed)

| Asset | Role |
|---|---|
| `qa/fake-sources.toml` | 3 fake sources pointing at `http://127.0.0.1:8765/fake_{agent,stock,world}.xml` (port 8765 default; runner falls back to a free port + temp TOML if busy) |
| `qa/fixtures/fake_agent.xml` | 12 items: 9 dated unique + 1 undated unique + 2 duplicate titles (1 dated dup, 1 undated dup) → 10 unique |
| `qa/fixtures/fake_stock.xml` | same 12-item structure (Chinese stock headlines) |
| `qa/fixtures/fake_world.xml` | same 12-item structure (Chinese world headlines) |
| `qa/fixtures/sample_rss.xml` | symlink → `tests/fixtures/sample_rss.xml` (fake_agent.xml embeds its 6 entries verbatim) |
| `qa/run_e2e_local.py` | runner + assertion script (starts `http.server`, runs CLI `--dry-run`, asserts via BeautifulSoup) |
| `qa/evidence/fake-sources-digest.html` | rendered output of this run (evidence) |

Each feed: 9 dated + 1 undated unique + 2 dup titles → after dedup **10 unique**
→ top-10 renders all 10, including the undated one (proves "—" path survives
selection) and proves both dup types (dated & undated) are removed.

## Command executed

```bash
cd /home/kuper/opencode_work/news_crawler
uv run python qa/run_e2e_local.py
```

## Output (verbatim)

```
repo root: /home/kuper/opencode_work/news_crawler
port 8765 busy → temp toml /tmp/fake-sources-49507.toml on port 49507
http.server pid=76732 port=49507 dir=/home/kuper/opencode_work/news_crawler/qa/fixtures
--- CLI output ---
(no output)
--- end CLI output ---
  [PASS] CLI dry-run exit code 0 — exit=0
  [PASS] digest.html written
  [PASS] no empty-section placeholder
  [PASS] all 3 sections rendered — found: ['AI/Agent 十大新闻', 'A股十大新闻', '世界十大新闻']
  [PASS] section 'AI/Agent 十大新闻' has exactly 10 items — count=10
  [PASS] section 'A股十大新闻' has exactly 10 items — count=10
  [PASS] section '世界十大新闻' has exactly 10 items — count=10
  [PASS] dedup: 'New GPT-5 Released with Multimodal Reasoning' appears exactly once — count=1
  [PASS] dedup: '沪指午后翻红收复3300点' appears exactly once — count=1
  [PASS] dedup: '联合国安理会通过新一轮停火决议' appears exactly once — count=1
  [PASS] dedup: 'Rumored Open-Source Reasoning Model Leaks' appears exactly once — count=1
  [PASS] dedup: '某头部券商拟发行300亿元公司债' appears exactly once — count=1
  [PASS] dedup: '多国科学家联合启动深海探测计划' appears exactly once — count=1
  [PASS] section 'AI/Agent 十大新闻' renders undated item as '—' — count=1
  [PASS] section 'A股十大新闻' renders undated item as '—' — count=1
  [PASS] section '世界十大新闻' renders undated item as '—' — count=1
evidence saved: /home/kuper/opencode_work/news_crawler/qa/evidence/fake-sources-digest.html
http server stopped (pid 76732)

RESULT: ALL PASS
RUNNER_EXIT=0
```

## Assertion summary

| # | Assertion | Result |
|---|---|---|
| 1 | CLI `--dry-run` exit code 0 | PASS |
| 2 | `data/digest.html` written | PASS |
| 3 | No "本类暂无可用内容" placeholder | PASS |
| 4 | All 3 sections rendered (agent/stock/world) | PASS |
| 5 | Each section has exactly 10 items | PASS (10/10/10) |
| 6 | Dedup: each duplicated title appears exactly once (6 dup titles × 2 types) | PASS (all 6) |
| 7 | Undated item renders "—" in every section (exactly once per section) | PASS (3/3) |

Also verified manually: `grep -c '—'` = 3 (one per section); each dup title
`grep -c` = 1 in the final HTML; undated row ends with `white-space:nowrap;">—</td>`.

## Side-effect check

`--dry-run` wrote **no** `data/state.json` (only `data/digest.html` present
after the run) — consistent with scheduler contract (dry-run = no send, no state).

## Verdict

**(a) PASS** — all 17 assertions green, evidence saved to `qa/evidence/fake-sources-digest.html`.
