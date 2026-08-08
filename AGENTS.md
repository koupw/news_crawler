# PROJECT KNOWLEDGE BASE

**Generated:** 2026-08-08T07:00Z
**Commit:** ade9b63
**Branch:** main

## OVERVIEW
news-digest: 每日新闻摘要系统(Python 3.13 + uv,标准 src-layout + hatchling)。每日爬取三类
Top-10 新闻(agent=AI 前沿英文源 / stock=A股中文源 / world=国际中文源),URL+归一化标题去重、
按发布时间倒序,渲染 HTML(表格+内联 CSS)+ 纯文本双格式邮件,SMTP 定时发送。Docker 部署于
国内云服务器(非 root uid 1000,健康检查靠 `data/state.json` 心跳)。

## STRUCTURE
```
news_crawler/
├── src/news_digest/       # 应用本体(11 模块,依赖链见 CODE MAP)→ 另有 src/news_digest/AGENTS.md
├── tests/                 # 142 个 pytest(含 fixture)
├── config/                # sources.toml 源清单 + SOURCES-verification.md 可达性审计
├── qa/                    # 独立 E2E 套件与审计报告(run_e2e_local.py / run_f3_smtp_e2e.py / f1-f4 报告 / evidence/)
├── data/                  # 运行时产物:state.json 心跳 + digest.html(gitignored,compose bind-mount)
├── Dockerfile             # 多阶段:uv builder(ghcr.io/astral-sh/uv:python3.13-bookworm-slim)→ python:3.13-slim
├── docker-compose.yml     # 单服务 news-digest,restart:always,健康检查
├── healthcheck.py         # stdlib-only:state.json 年龄 <26h = healthy
├── .env.example           # 10 字段模板 + QQ/163/Gmail 示例(真实 .env gitignored)
└── pyproject.toml         # 6 运行依赖 + dev 组(pytest/pytest-cov/ruff/respx/aiosmtpd)
```

## WHERE TO LOOK
| Task | Location | Notes |
|------|----------|-------|
| 改配置字段/SMTP 行为 | `src/news_digest/config.py` + `mailer.py` | SMTP 字段 Optional,发送时校验 |
| 加新闻源/改选择器 | `config/sources.toml` | HTML 源需 canonical 键 article/title(见模块 AGENTS.md) |
| 改去重/排序 | `src/news_digest/ranking.py` | 纯函数,严禁 I/O |
| 改邮件渲染 | `src/news_digest/digest.py` | MAX_PER_SECTION=10,固定节序 |
| 改调度/CLI/心跳 | `src/news_digest/scheduler.py` + `__main__.py` | state.json 每次运行必写 |
| 跑 E2E | `qa/run_e2e_local.py`(假源)/ `qa/run_f3_smtp_e2e.py`(aiosmtpd) | 不进 pytest,手动跑 |
| 部署/排查 | `README.md`(授权码获取/故障排查表) | 含 stuck-unhealthy 排查 |

## CODE MAP
依赖链:config → sources_config/models → sources/timeparse → ranking → digest → mailer → scheduler → __main__

| Symbol | 模块 | 角色 |
|--------|------|------|
| `Settings` | config.py | pydantic-settings;SecretStr 密码;MAIL_TO 逗号解析 |
| `SourceConfig` / `load_sources` | sources_config.py | TOML 源清单校验(仅 agent/stock/world;rss/html) |
| `NewsItem` | models.py | frozen dataclass(6 字段) |
| `fetch_source` / `fetch_all` | sources.py | RSS/HTML 采集;逐源隔离"永不抛出" |
| `parse_time_string` 等 | timeparse.py | ISO/RFC822 → aware UTC |
| `normalize_title` / `dedup` / `select_top` | ranking.py | Top-10 核心逻辑 |
| `render_html` / `render_plain` | digest.py | 邮件渲染(html.escape 防注入) |
| `send_digest` / `MailAuthError` / `MailSendError` | mailer.py | 465 SSL / 587 STARTTLS;密码绝不出现在 str/repr |
| `run_once` / `run_dry` / `run_scheduled` | scheduler.py | 管线编排;发送失败 60s 重试 1 次;心跳 |
| `main` / `configure_logging` | __main__.py | CLI:--once / --dry-run / 默认调度 |

## CONVENTIONS
- **TDD RED→GREEN**:核心模块先写测试(红)再实现(绿),RED 与 GREEN 分开提交
- **250 行模块上限**:`src/news_digest/*.py` ≤250 行(F2 质量门强制;scheduler.py 249 行最贴近,增改需提取)
- **selectors canonical 键**:html 源必须 `article`(必)+ `title`(必),可选 `summary`/`time`;由 `tests/test_real_config.py` 守卫
- **NewsItem 契约**:`published_at` 为 aware UTC 或 None;digest 渲染显式 `astimezone(ZoneInfo(tz))`,禁止 naive 混用
- **multipart plain-first**:alternative 第 1 part text/plain、第 2 部分 text/html(RFC 2046 语义,测试强制)
- **逐源隔离**:`fetch_source` 捕获一切异常记日志返回 `[]`,永不抛出(`# noqa: BLE001` 有理由)
- **心跳**:每次运行(成功或失败)都写 `data/state.json`;dry-run 不写
- **配置**:真实 `.env` gitignored;`.env.example` 为模板;`SMTP_PASSWORD` 填授权码(非登录密码)
- **日志**:`__main__.configure_logging` 按 `LOG_LEVEL` 配置到 stdout(Docker 收集)

## ANTI-PATTERNS (THIS PROJECT)
- ❌ SMTP 密码出现在任何日志/异常/文档:绝对禁止(有测试断言 `password not in str(exc)`)
- ❌ digest 渲染混用 naive datetime
- ❌ 单模块 >250 行不提取
- ❌ 源采集抛断整体(fetch_source 必须返回 [])
- ❌ 硬编码密钥/源 URL(全部走 .env / sources.toml)
- ❌ 引入 LLM/Web UI/DB/Selenium(Scope OUT,历史审计约束)
- noqa 抑制仅允许带 inline 理由(TRY004 模块契约 / BLE001 隔离 / DTZ007 时间循环 / DTZ001 测试 passthrough)

## UNIQUE STYLES
- 邮件中文文案:节标题「AI/Agent 十大新闻」「A股十大新闻」「世界十大新闻」,空类占位「本类暂无可用内容」
- `qa/` 是证据驱动审计:每项 E2E 产出 markdown 报告 + evidence 工件(eml/state.json/html),F1-F4 终审报告入库
- 健康检查 = 心跳文件年龄 <26h(日跑 + 2h 余量)

## COMMANDS
```bash
uv sync --group dev          # 安装(含 dev 组)
uv run pytest                # 142 tests
uv run pytest --cov          # 覆盖率(核心模块 ≥80% 门槛)
uv run ruff check src tests qa
uv run python -m news_digest --dry-run   # 渲染 data/digest.html 不发信
uv run python -m news_digest --once      # 立即执行一次(真实发送)
uv run python -m news_digest             # 调度模式(默认,阻塞)
docker compose up -d --build             # 部署(服务器)
```

## NOTES
- 部署坑:宿主机需 `mkdir -p data && chown 1000:1000 data`(容器非 root uid 1000);国内服务器海外 RSS 可能被墙→agent 类为空(邮件占位),对策见 README
- `sources.py` 用 `httpx trust_env=False` → `HTTPS_PROXY` 对抓取无效;需代理时要在代码显式传 proxy
- Dockerfile 含 pip fallback(ghcr.io 不可达时 `FROM python:3.13-slim` + `pip install .`)
- Docker 构建本机未验证(环境无 docker),部署验证在云服务器进行(F3 记录)
