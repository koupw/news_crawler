# F2 代码质量审查报告 — daily-news-digest

- 日期:2026-08-08
- 审查范围:`src/news_digest/*.py` + `tests/`,计划 F2 三项验收
- 执行命令:`uv run pytest --cov=news_digest --cov-report=term-missing` / `uv run ruff check src tests` / `wc -l src/news_digest/*.py`

## VERDICT: **REJECT**

三项验收 1 过 2 挂:测试与覆盖率 **PASS**,ruff 与结构检查 **FAIL**(详见下)。

---

## 1. pytest + 覆盖率 — ✅ PASS

```
collected 142 items
============ 142 passed in 2.77s ============

Name                                Stmts   Miss  Cover   Missing
-----------------------------------------------------------------
src/news_digest/__init__.py             3      0   100%
src/news_digest/__main__.py            23      1    96%   74
src/news_digest/config.py              29      1    97%   48
src/news_digest/digest.py              90      1    99%   77
src/news_digest/mailer.py              86      6    93%   161-164, 172-173
src/news_digest/models.py              11      0   100%
src/news_digest/ranking.py             39      0   100%
src/news_digest/scheduler.py           88      0   100%
src/news_digest/sources.py            158     39    75%   55-60, 102, 114-115, 120-121, 156, 171, 190, 196-208, 222-223, 235-236, 244-245, 252, 260-266, 268-269, 293
src/news_digest/sources_config.py      46      4    91%   92, 99, 122, 138
TOTAL                                 573     52    91%
```

### 核心模块行覆盖率(验收门槛 ≥80%)— 全部达标

| 模块 | 覆盖率 | 状态 |
|---|---|---|
| config.py | 97%(Miss: L48 一处) | ✅ ≥80% |
| ranking.py | 100% | ✅ ≥80% |
| digest.py | 99%(Miss: L77 一处) | ✅ ≥80% |
| mailer.py | 93%(Miss: L161-164, 172-173) | ✅ ≥80% |

- config.py L48:单处边界(非核心逻辑),无风险
- digest.py L77:单个边界分支,无风险
- mailer.py L161-164 / 172-173:SMTP 连接异常分支(连接失败/超时的部分路径),属真实网络环境分支,可补 1 个连接异常用例覆盖,非阻塞

### 非核心模块观察(不构成 REJECT 理由)

- **sources.py 75% < 80%**(非核心四模块之一):缺失行全部为边界/错误分支:
  - L55-60:未知 kind、`fetch_source` 外层兜底异常分支
  - L102/156/171/190/196-208:重试耗尽返回、`published` 字符串回退、空时间串、aware 时间转换、RFC822 解析
  - L114-121:空标题/空链接跳过
  - L222-223/235-236/244-245/252/260-266/268-269/293:trafilatura 异常、缺 selectors、缺必需 selector、缺标题元素、`<a>` 嵌套分支、空标题、时间文本回退
  - **建议**:补 1 组针对空标题/缺 selectors/时间文本回退的用例即可过 80%,属低风险边界;由编排者决定是否补
- sources_config.py 91%、scheduler.py 100%,均无问题

---

## 2. ruff — ❌ FAIL(1 error)

`uv run ruff check src tests`:

```
C408 Unnecessary `dict()` call (rewrite as a literal)
   --> tests/test_mailer.py:289:12
    |
287 |   def _settings_smtp_unset(**overrides: object) -> Settings:
288 |       """Settings with all SMTP fields left at their None defaults."""
289 |       base = dict(
    |  ____________^
290 | |         smtp_host=None,
291 | |         smtp_port=None,
292 | |         smtp_user=None,
293 | |         smtp_password=None,
294 | |         mail_from=None,
295 | |         mail_to=None,
296 | |     )
    | |_____^
297 |       base.update(overrides)
298 |       return Settings(**base)  # type: ignore[arg-type]
    |
help: Rewrite as a literal

Found 1 error.
No fixes available (1 hidden fix can be enabled with the `--unsafe-fixes` option).
```

- **位置**:`tests/test_mailer.py:289`(测试辅助函数 `_settings_smtp_unset`,C408 风格类)
- **注意**:`uv run ruff check src` 单独运行 **All checks passed!** — 源码零问题,唯一错误在测试文件
- **处理建议**:将 `dict(...)` 改写为字面量 `{...}`(一行级改动,`--fix` 即可);本审查不代改测试,由编排者分派修复

---

## 3. 结构检查 — ❌ FAIL(1 文件超限)

```
     6 src/news_digest/__init__.py
    74 src/news_digest/__main__.py
   110 src/news_digest/config.py
   234 src/news_digest/digest.py
   173 src/news_digest/mailer.py
    36 src/news_digest/models.py
   133 src/news_digest/ranking.py
   249 src/news_digest/scheduler.py
   306 src/news_digest/sources.py   ← 超限(>250)
   140 src/news_digest/sources_config.py
```

- **sources.py = 306 行 > 250 上限** → FAIL
- **模块职责**:9 个模块均单一职责、命名清晰,无明显混杂(如 scheduler 未混渲染、mailer 未混解析);sources.py 虽超限但职责仍内聚(采集编排 + RSS/HTML 解析 + 时间解析),问题在**体积**而非职责混杂
- **超限根因**:sources.py 内含 3 组逻辑 — 抓取编排(`fetch_source`/`fetch_all`/`_fetch_with_retry`,约 70 行)、RSS 解析(`_parse_rss`/`_parse_feedparser_time`/`_struct_time_to_utc`/`_parse_time_string`,约 105 行)、HTML 解析(`_parse_html`/`_parse_html_bs4`,约 95 行)
- **处理建议**:将时间解析 4 函数(约 90 行)提取为 `src/news_digest/timeparse.py`(或 parsers.py),sources.py 即可降至 ~216 行;该提取为纯移动、无行为变更,可安全执行
- **边缘警示**:scheduler.py 249 行已贴近上限,后续增改注意保持 ≤250

---

## 4. 文档数字修正(最小修正,已执行)

- README.md L199:`139 个测试` → `142 个测试`(实测 `142 passed`)
- 其余数字核对无误:README「默认 10 个可用源(agent 5 / stock 2 / world 3)」与 `config/sources.toml` 实际(agent 5 / stock 2 / world 3 = 10)一致,未改

---

## 5. 结论与修复清单(供编排者)

| 项 | 状态 | 修复动作 |
|---|---|---|
| pytest 142 全绿 | ✅ | — |
| 核心四模块覆盖率 ≥80% | ✅(97/100/99/93) | — |
| ruff(测试文件 C408 ×1) | ❌ | `tests/test_mailer.py:289` `dict()` → 字面量(`ruff --fix` 可自动) |
| 结构 ≤250 行 | ❌ | 提取 sources.py 时间解析到独立模块(约 -90 行) |
| sources.py 覆盖率 75%(非核心) | ⚠️ 观察 | 补空标题/缺 selectors/时间文本回退用例即可 ≥80%,不阻塞 |

> REJECT 理由仅 2 项:① ruff 1 个 C408(测试文件,风格级);② sources.py 306 行超限。二者均为小改动可修复,无设计级问题;核心逻辑(142 测试 + 91% 总覆盖率 + 四核心模块全部 ≥80%)质量良好。

---

## F2 Re-verification(2026-08-08,重构后)

### 复验命令输出

```
$ wc -l src/news_digest/sources.py
244 src/news_digest/sources.py   ← 306 → 244(≤250 ✓)

$ uv run pytest -q | tail -3
142 passed in 1.34s

$ uv run ruff check src tests qa
All checks passed!
```

### 修复摘要

| 原 REJECT 项 | 修复动作 | 复验结果 |
|---|---|---|
| ① ruff C408 `tests/test_mailer.py:289` | 已由前序提交 `06c9d14` 修复(`dict()` → 字面量) | ✅ clean |
| ② sources.py 306 行 > 250 | 时间解析 3 函数(`parse_feedparser_time` / `struct_time_to_utc` / `parse_time_string`)提取至 `src/news_digest/timeparse.py`(84 行);sources.py 以别名导入保持调用点不变 | ✅ 244 行 ≤250 |
| ③(F1 提示)qa/run_e2e_local.py PLW1510 | `subprocess.run` 显式 `check=False`(脚本手动断言 `proc.returncode == 0`,非异常式) | ✅ clean |

### 行为验证

- 142 测试全绿(零测试改动);timeparse 函数逻辑逐字保留(含 `# noqa: DTZ007`、RFC822 内联 import、logger.debug 未解析时间串)
- sources.py 调用点不变:`_parse_feedparser_time(entry)` / `_parse_time_string(...)` 仍为私有别名
- 全部模块 ≤250 行(scheduler.py 249 行贴近上限,后续增改注意)

## VERDICT: **APPROVE**

F2 三项验收全部通过:pytest 142 全绿 + ruff 全 clean + 结构 ≤250 行。核心逻辑质量良好,无设计级问题。
