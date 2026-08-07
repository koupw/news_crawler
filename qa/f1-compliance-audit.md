# F1 — 计划合规审计(Plan Compliance Audit)

- 计划:`.omo/plans/daily-news-digest.md`
- 审计时间:2026-08-08 · 审计人:F1(只读审计,未修改任何 src/ config/ tests/ 文件)
- 结论:**VERDICT: APPROVE**(证据齐备一致;无越界;Todo 12 正确处于「待用户配合」状态,不计缺失)

---

## 1. Todo 1-11 逐项核对

### Todo 1 — git init + uv 项目骨架 ✅

- 计划要求:git init(main)+ uv 包骨架 + `src/news_digest/` + `tests/` + pyproject 依赖 + .gitignore;验收:uv sync 成功、pytest 空跑退出 0、首个提交。Commit:`chore: init uv project skeleton`
- 实际产物/证据:
  - 提交 `6dddeae chore: init uv project skeleton`(git log 首个提交)✅
  - `.omo/notepads/daily-news-digest/learnings.md`「Todo 1 — Verification (all pass)」:`uv sync` EXIT 0、`uv run pytest` 2 passed EXIT 0、status clean ✅
  - `pyproject.toml` 依赖与计划逐条一致:httpx>=0.28.1 / feedparser>=6.0.13 / trafilatura>=2.2.0 / beautifulsoup4>=4.15 / pydantic-settings / apscheduler>=3.11.3,<4.0;dev:pytest / pytest-cov / ruff / respx / aiosmtpd ✅
  - `.gitignore` 含 `.env`、`.venv/`、`data/`、`__pycache__/` ✅

### Todo 2 — TDD config.py + sources.toml 解析 ✅

- 计划要求:先测后实现(RED→GREEN);Settings(SMTP_HOST/PORT/USER/PASSWORD(SecretStr)/MAIL_FROM/MAIL_TO(list)/SCHEDULE_TIME="08:00"/TZ="Asia/Shanghai"/LOG_LEVEL/SOURCES_FILE)、MAIL_TO 逗号分隔、非法端口/缺失字段报错;sources_config tomllib 三类结构校验。Commit:`feat: config and sources config with TDD`
- 实际产物/证据:
  - RED 提交 `bb3b942 test: config + sources_config tests (RED - 19 failing)` + GREEN 提交 `9fb01fa feat: config and sources config with TDD`(notepad 记录 RED 19 failing → GREEN 21 passing)✅
  - `src/news_digest/config.py`:字段与计划逐一对应(schedule_time="08:00"、tz="Asia/Shanghai"、sources_file="config/sources.toml"、SMTP_PASSWORD 为 SecretStr、MAIL_TO 逗号拆分)✅
  - `tests/test_config.py`(11 个)+ `tests/test_sources_config.py`(8 个)覆盖合法/非法/SecretStr 遮蔽/未知 kind/缺 url ✅
  - notepad「Todo 2」记录 MAIL_TO pydantic 列表解析坑与 SecretStr 掩码验证 ✅

### Todo 3 — TDD sources.py 采集器 ✅

- 计划要求:RSS(feedparser)+ HTML(BS4)解析归一化为 NewsItem;httpx 超时 10s 重试 1 次;单源失败不抛断整体;空源列表/非法 URL 记失败;时间多格式解析含 None;产出可复用 fixture `tests/fixtures/sample_rss.xml`。Commit:`feat: source fetchers with per-source isolation`
- 实际产物/证据:
  - 提交 `b7726fd feat: source fetchers with per-source isolation` ✅
  - `src/news_digest/sources.py`:`fetch_source`/`fetch_all`/`_fetch_with_retry`(timeout、follow_redirects=True、重试)、`_parse_rss`/`_parse_html`/`_parse_html_bs4`、逐源异常捕获 ✅
  - `tests/fixtures/sample_rss.xml` 已提交(并被 qa/fixtures 符号链接复用)✅
  - `tests/test_sources.py` 20 个测试(respx mock、超时→该源失败、时间解析)✅
  - notepad「Todo 3」记录 feedparser v6 API、时间解析坑、httpx+respx mock、BS4 兜底 ✅
  - ⚠️ 顺序说明:Todo 4 提交(1c7af3d, 23:34)先于 Todo 3(b7726fd, 23:36),与波次 2「按编号顺序」字面不符;属执行顺序偏差,交付物完整,无影响(记录备查)

### Todo 4 — 默认源清单 + 可达性实测 ✅

- 计划要求:三类源(RSS 优先);逐源 `curl -sI --max-time 30`(海外源走代理)实测;每类 ≥2 可用;不可达注释保留并记录原因;实测记录 `config/SOURCES-verification.md`;不足时补候选 ≤2 轮。Commit:`chore: default source list with reachability record`
- 实际产物/证据:
  - 提交 `1c7af3d chore: default source list with reachability record` ✅
  - `config/SOURCES-verification.md`:完整 curl 结果表——agent 6✅/3❌(机器之心 RSS 302→data-service、量子位 403、InfoQ 451)、stock 3✅(财联社 418→UA 后 200 的判定记录)、world 4✅/1❌(澎湃 403,补新华/中新);汇总三类均 ≥2,无需第二轮 ✅
  - 文件后半「Selector Refinement」:canonical selectors(article/title/summary/time)对 5 个 HTML 源实测,JS 渲染源(机器之心/财联社/环球网)注释保留并注明原因;附验证命令与预期输出 ✅
  - `config/sources.toml`:5 agent RSS + 2 stock HTML + 3 world HTML 启用,8 个候选源注释并附 reason ✅;可与 Todo 2 加载器互操作(selectors 契约经后续 `6fe63e3 fix: align html selector contract` 对齐)✅

### Todo 5 — TDD ranking.py Top-10 ✅

- 计划要求:跨源合并、URL 去重 + 标题归一化去重、按 published_at 倒序、取前 10、时间缺失回退源内顺序(稳定不崩)、<10 全量、空输入空;`normalize_title()`/`dedup()`/`select_top(items, category, limit=10)`。Commit:`feat: top-10 ranking with dedup (TDD)`
- 实际产物/证据:
  - 提交 `da1b4eb feat: top-10 ranking with dedup (TDD)` ✅
  - `src/news_digest/ranking.py`:`normalize_title`(NFKC→小写→标点/空白折叠)、`dedup`(URL→归一化标题)、`select_top(limit=10)`、索引化稳定排序回退时间缺失 ✅
  - `tests/test_ranking.py` 32 个测试全绿 ✅
  - notepad「Todo 5」记录归一化管线设计决策(NFKC 兼容等价、P*/Z* 折叠)✅

### Todo 6 — TDD digest.py 邮件渲染 ✅

- 计划要求:三节标题(「AI/Agent 十大新闻」「A股十大新闻」「世界十大新闻」)、每节 ≤10、条目含编号/链接/来源/时间;HTML 转义防注入;**空类渲染「本类暂无可用内容」占位**;纯文本版本;aware UTC 显式 `astimezone(ZoneInfo(TZ))`,禁 naive 混用。Commit:`feat: HTML+plain digest rendering (TDD)`
- 实际产物/证据:
  - 提交 `654fdce feat: HTML+plain digest rendering (TDD)` ✅
  - `src/news_digest/digest.py`:`CATEGORY_TITLES` 三节标题、占位文案「本类暂无可用内容」(HTML 165 行 / plain 221 行)、`astimezone(ZoneInfo(tz))` 格式化、naive 防御性归一化 ✅
  - `tests/test_digest.py` 32 个测试(转义注入、占位、off-by-one 截断、时区)✅
  - notepad「Todo 6」记录 Gmail/Outlook 兼容(表格+内联 CSS)、XSS 加固、时区陷阱与 off-by-one 修复 ✅

### Todo 7 — TDD mailer.py 发送 ✅

- 计划要求:mock smtplib;发送成功断言 from/to/subject、MIMEMultipart('alternative') 第 1 part text/plain、第 2 text/html、utf-8;认证失败→MailAuthError;连接失败→MailSendError;465→SMTP_SSL、587→STARTTLS;**MUST-NOT:日志/异常不输出密码**。Commit:`feat: SMTP mailer (TDD)`
- 实际产物/证据:
  - 提交 `a1961f3 feat: SMTP mailer (TDD)` ✅
  - `src/news_digest/mailer.py`:465→SMTP_SSL、587→SMTP+starttls、`get_secret_value()` 仅传入 smtplib;`MailAuthError`/`MailSendError` 仅含 host/port/reason(54/68 行构造,不含密码)✅
  - `tests/test_mailer.py` 12 个测试;notepad「SecretStr security invariant」记录:测试断言 `pwd not in str(exc)` 且 `pwd not in repr(exc)` ✅
  - grep 复核:mailer.py 无任何密码日志路径 ✅

### Todo 8 — scheduler.py + CLI ✅

- 计划要求:`run_once`/`run_dry`/`run_scheduled`(CronTrigger+ZoneInfo、coalesce=True、misfire_grace_time=3600);state.json {last_run_at,last_success_at,per_category_counts,failed_at};发送失败→等 60s 重试 1 次→仍失败记 failed_at 非零退出;`__main__.py` argparse --once/--dry-run/默认调度;验收:`--dry-run` 产出 data/digest.html。Commit:`feat: scheduler and CLI with state heartbeat`
- 实际产物/证据:
  - 提交 `5d45d30 feat: scheduler and CLI with state heartbeat` ✅
  - `src/news_digest/scheduler.py`(249 行):run_once 重试循环(range(2) + SEND_RETRY_WAIT=60)、state 写失败也落盘、run_dry 不写 state、run_scheduled CronTrigger/coalesce/misfire_grace_time=3600 全部实现 ✅
  - `src/news_digest/__main__.py`:--once/--dry-run 互斥、发送失败 exit 1 ✅
  - `tests/test_scheduler.py` 24 个测试 ✅
  - **F1 现场复核**(只读):`uv run python -m news_digest --dry-run` → exit 0,`data/digest.html` 写入(22537 字节,三节标题齐全),`data/state.json` 未写(dry-run 契约成立)✅
  - 后续修复提交 `6a9db23 fix: dry-run works without SMTP credentials (send-time enforcement)`:将 SMTP 凭据校验延后到发送环节,与计划「仅 --dry-run 可留空」一致,属合规修复,非越界 ✅

### Todo 9 — Dockerfile + docker-compose + 健康检查 ✅(验证按计划推迟)

- 计划要求:多阶段 Dockerfile(uv sync --frozen;非 root appuser;`ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 TZ=Asia/Shanghai`;`CMD ["uv","run","python","-m","news_digest"]`;HEALTHCHECK start_period=300s,state.json 存在且 <26h);compose(news-digest、env_file .env、./data:/app/data、restart:always、healthcheck)。验收:`docker compose build` 成功、`docker compose ps` healthy。Commit:`feat: docker packaging with healthcheck`
- 实际产物/证据:
  - 提交 `ecb078a feat: docker packaging with healthcheck` ✅
  - `Dockerfile`:builder(ghcr.io/astral-sh/uv:python3.13-bookworm-slim)+ runtime(python:3.13-slim)、useradd appuser + USER appuser、三 ENV 齐备、CMD 匹配、HEALTHCHECK --start-period=300s --interval=30s --timeout=10s --retries=3 ✅
  - `docker-compose.yml`:service news-digest、env_file: .env、volumes ./data:/app/data、restart: always、healthcheck 镜像 Dockerfile ✅
  - `healthcheck.py`:stdlib-only,state.json 存在且 <26h→0,缺失/超龄→1(notepad 记录本地演练:缺失→1、1h→0、25h→0、30h→1 全部正确;ruff clean)✅
  - ⚠️ 验收说明:**本机(WSL)无 docker 二进制,`docker compose build/up/ps` 无法本地执行**;learnings「Todo 9」明确「Do NOT claim a build succeeded」,改为静态校验(compose YAML 经 PyYAML 解析、healthcheck 本地演练)并**按计划 Verification strategy 将部署演练推迟到云服务器/F3**(计划明确部署演练为可选、需用户配合)。合规,非缺失 ✅

### Todo 10 — .env.example + README ✅

- 计划要求:.env.example 全字段注释(含 QQ/163/Gmail 三套示例);README:项目说明、本地运行、授权码获取步骤、云服务器部署、日志查看、故障排查表(含**容器 stuck-unhealthy 排查:超 26h 无 state.json 更新→查 data 卷权限/日志/重启**);验收:文档与代码字段一一对应。Commit:`docs: env example and deployment README`
- 实际产物/证据:
  - 提交 `4d0db4d docs: env example and deployment README` ✅
  - `.env.example`(116 行):10 个字段全部带注释;底部 QQ/163/Gmail 三套完整示例块;明确「授权码≠登录密码」「绝不要提交真实授权码」✅
  - `README.md`:授权码获取(QQ 16 位/163 客户端授权密码/Gmail App Password)、云服务器部署(chown 1000:1000 data、compose up -d、健康检查说明)、故障排查表含「容器状态 unhealthy / 超过 26 小时 state.json 无更新」行(权限→日志→重启→重建四步)✅
  - 字段比对:README 环境变量表 10 项与 config.py Settings 一一对应 ✅

### Todo 11 — 端到端 QA(本地假源 + 真实源冒烟)✅

- 计划要求:(a) 本地假源 HTTP server + `--dry-run`,断言三节各 10 条、去重生效、时间缺失处理;(b) 真实源冒烟(开发机代理),记录每类条数与失败源,**至少 2 类各 ≥3 条**;证据:渲染输出 + 冒烟记录。Commit:`test: e2e with local fake sources and real-source smoke`
- 实际产物/证据:
  - 提交 `299e92c test: e2e with local fake sources and real-source smoke` ✅
  - `qa/e2e-local.md`:17 条断言全 PASS(三节各 10、6 个重复标题去重、每节 undated 渲染「—」、exit 0、无 state.json 副作用);证据 `qa/evidence/fake-sources-digest.html` ✅
  - `qa/e2e-real-sources.md`:per-source 计数表(agent 47 / stock 91 / world 46,**3/3 类 ≥3**,达标超预期);仅 Hugging Face Blog 失败(ConnectError×2,已记录与代理真相核实:trust_env=False 导致 env 代理不生效——设计决策,记录留待后续,非越界)✅
  - `qa/evidence/real-sources-digest.html` 证据入库 ✅
  - **F1 现场复核**:两个 evidence HTML 均含三节标题、无「本类暂无可用内容」占位、行数一致;我重新执行 `--dry-run` 复现 exit 0 + 仅 HF 失败 ✅

### Todo 12 — 真实邮件 E2E(用户配合)— 待用户,不计缺失 ✅

- 计划要求:用户在 .env 填入真实 SMTP 授权码与收件人 → worker 跑 `--once` → 用户确认收件箱。Commit:`test: real email delivery confirmed`
- 实际状态:本地无 `.env`(gitignored,磁盘上不存在);计划 checkbox 未勾选;learnings 记录 Todo 12 等待用户。**标记为「待用户配合(填 .env 真实邮件)」,不做为缺失** ✅

---

## 2. Scope OUT(越界检查)— 逐条核对,全部通过 ✅

| Scope OUT 项 | 检查方式 | 结果 |
|---|---|---|
| 不做 Web UI | grep src/ tests/ config/ 无 flask/fastapi/django/streamlit/gradio 等 | ✅ 无 |
| 不做多用户 / 历史数据存储 | 无 sqlite/sqlalchemy/任何数据库;data/state.json 仅为计划规定的单心跳文件(非历史库) | ✅ 无 |
| 不做 LLM 摘要(含 Agent 中文简注裁撤) | src/ 无 llm/openai/anthropic 集成(grep 命中仅为 tests/sources_config 测试样本源名「OpenAI Blog/Anthropic News」,非集成);digest 标题保留原文,无简注逻辑 | ✅ 无 |
| 不引入 Selenium/Playwright | grep 无;JS 渲染源(机器之心/财联社/环球网)一律注释保留并注明「requires headless browser」,未扩浏览器方案 | ✅ 无 |
| 不使用 sudo | Dockerfile/compose/healthcheck.py/src 均无 sudo;容器 useradd + USER appuser 非 root;本任务亦未执行任何 sudo | ✅ 无 |
| 不修改全局配置(OMO/opencode/系统) | 仅项目内文件;.omo/ 为项目内 notepad,已在 .gitignore | ✅ 无 |
| 不硬编码密钥/源 URL | SMTP_PASSWORD 为 SecretStr 掩码;无 api key;源 URL 全部走 sources.toml;.env 未入库,.env.example 仅为占位 | ✅ 无 |

补充核验:`.env`/`data/`/`.venv/` 均未入库(git ls-files 与 .gitignore 一致)。

---

## 3. 提交记录核对(git log --oneline)

| 计划 Commit 行 | 实际提交 | 一致 |
|---|---|---|
| Todo 1 `chore: init uv project skeleton` | `6dddeae` | ✅ |
| Todo 2 `feat: config and sources config with TDD` | `9fb01fa`(+RED 前置 `bb3b942`) | ✅ |
| Todo 4 `chore: default source list with reachability record` | `1c7af3d` | ✅ |
| Todo 3 `feat: source fetchers with per-source isolation` | `b7726fd`(+契约修复 `6fe63e3`) | ✅ |
| Todo 5 `feat: top-10 ranking with dedup (TDD)` | `da1b4eb` | ✅ |
| Todo 7 `feat: SMTP mailer (TDD)` | `a1961f3` | ✅ |
| Todo 6 `feat: HTML+plain digest rendering (TDD)` | `654fdce` | ✅ |
| Todo 8 `feat: scheduler and CLI with state heartbeat` | `5d45d30`(+干跑凭据修复 `6a9db23`) | ✅ |
| Todo 9 `feat: docker packaging with healthcheck` | `ecb078a` | ✅ |
| Todo 10 `docs: env example and deployment README` | `4d0db4d` | ✅ |
| Todo 11 `test: e2e with local fake sources and real-source smoke` | `299e92c` | ✅ |
| Todo 12 `test: real email delivery confirmed` | 未提交(待用户) | ⏳ 符合预期 |

额外提交(均在计划纪律内):`2c43612 style: resolve ruff lint errors`(F2 质量门)、`e00c4db test: F2 code quality review report`(并行 F2,含 README 修正)。前缀约定 chore/feat/docs/test/fix/style 均符合计划「按 Todo 粒度提交」策略。

---

## 4. 已知待办 / 交接项(列出但不修,F2 处理)

1. **Todo 12 待用户**:填 `.env` 真实 SMTP 授权码+收件人后执行 `--once` 并确认收件。
2. **README 测试数漂移(139 vs 142)**:本审计开始时 README 写「139 个测试」;并行 F2 已在 `e00c4db` 中修正为 142,与当前 `uv run pytest`(142 passed)一致。**当前无漂移**,记录备查。
3. **ruff**:`src/` + `healthcheck.py` 干净;`tests/test_mailer.py:289` 1×C408(`dict()` → 字面量);`qa/run_e2e_local.py` 1×PLW1510(subprocess.run 缺 check)——已记录,属 F2 REJECT 范围。
4. **sources.py 306 行 > 250 上限**:notepad 已给出 timeparse.py 拆分方案,属 F2 范围。
5. **Todo 9 部署验证推迟**:本机无 docker,`docker compose build/up/ps` 未执行;静态校验通过,部署演练留待云服务器/F3(计划本身标注可选)。
6. **Hugging Face Blog 不可达**(仅存失败源)与 **trust_env=False 使 env 代理不生效**(海外源在 CN 大陆部署机的可达性需部署时复测)——记录在 SOURCES-verification.md 与 learnings,非越界。

---

## 5. QA 抽查(本次审计实际执行)

```bash
# pytest(全量,当前 142)
uv run pytest -q | tail -3
# → 142 passed in 1.74s

# dry-run 复跑(只读:渲染不发送不写状态)
uv run python -m news_digest --dry-run
# → exit 0;仅 HF 失败(逐源隔离);data/digest.html 写入;state.json 未写

# 证据内容抽查
grep 三节标题 qa/evidence/{fake,real}-sources-digest.html → 各 3 节,无占位
```

---

**VERDICT: APPROVE** — Todo 1-11 证据齐备且与计划一致;Scope OUT 全部遵守;提交记录与计划 Commit 行对应;Todo 12 处于正确的待用户状态。3 处 ⚠️(Todo 3/4 顺序、Todo 9 本地无法构建、README 漂移已由 F2 修正)均为无交付影响的记录性事项,不构成 REJECT 理由。
