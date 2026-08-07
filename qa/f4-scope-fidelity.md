# F4 — 范围保真审计(Scope Fidelity Audit)

- 计划:`.omo/plans/daily-news-digest.md`(Scope IN 15-28 行 / OUT 30-37 行)
- 审计时间:2026-08-08 · 审计人:F4(只读审计,未修改任何 src/ config/ tests/ 文件;临时 toml 验证后已删除;未执行真实邮件发送)
- 结论:**VERDICT: APPROVE** —— Scope OUT 七条全部遵守,无越界项;输出形状(每节 ≤10、共 3 节)与可配置性(SOURCES_FILE / SCHEDULE_TIME / TZ)均以代码 + 实际运行双重验证。

---

## 1. Scope OUT 逐条核对(计划 30-37 行)

### OUT-1:不做 Web UI / 不做多用户 / 不做历史数据存储(仅当日榜单,无数据库)✅

- 依赖清单 `pyproject.toml:6-13` 仅 6 个运行依赖:httpx / feedparser / trafilatura / beautifulsoup4 / pydantic-settings / apscheduler——无任何 Web 框架(flask/fastapi/django)或数据库驱动
- `grep -rn "数据库\|sqlite\|postgres\|mysql\|redis\|webui\|flask\|fastapi\|django" src/` → **0 命中**(仅 __pycache__ 字节码,非源码)
- 产物仅 `data/state.json`(心跳,非数据库)与 `data/digest.html`(当日预览渲染);`git ls-files` 无 db/sqlite 文件;仓库内无 `.db`/`.sqlite*` 文件

### OUT-2:不做 LLM 摘要(仅标题+来源+时间+链接)✅

- `grep -rn "selenium\|playwright\|openai\|anthropic\|llm\|LLM" src/` 仅 2 处**docstring 示例 URL**(`sources_config.py:7` 的 `openai.com/blog/rss.xml`、`:12` 的 `anthropic.com/news`——是 TOML 文件布局文档示例,非 API 调用),其余全部命中在 `__pycache__/*.pyc` 陈旧字节码
- 源码无任何 HTTP/API 调用指向 LLM 服务:采集仅走 `httpx`(sources.py:82-88),解析仅 feedparser/BS4/trafilatura
- `digest.py` 渲染字段仅为 编号/标题链接/来源/时间(digest.py:170-189),无摘要字段;NewsItem.summary 采集自源站描述,非生成式内容

### OUT-3:「Agent 新闻中文简注」裁撤——标题保留英文原文 ✅

- 计划 33 行明示裁撤说明(因 OUT-2 禁止 LLM/翻译依赖,简注裁撤,标题保留原文+来源名;日后需中文简注另立增强计划)——**计划文档本身已含裁撤说明** ✅
- 代码面:digest.py:29-33 `CATEGORY_TITLES` 仅三节标题(「AI/Agent 十大新闻」「A股十大新闻」「世界十大新闻」);条目标题为 `item.title` 原文(来自源站,无翻译/改写管线)
- 实测证据:`qa/evidence/real-sources-digest.html` 条目标题均为英文原文(如 VentureBeat/TechCrunch 新闻标题),未出现任何中文改写或「简注」段落

### OUT-4:不引入 Selenium/Playwright(纯 HTTP 采集)✅

- 上述 grep 无 selenium/playwright 命中(源码)
- 依赖清单无 selenium/playwright;`sources.py` 全链路为 httpx GET(follow_redirects=True,超时 10s,重试 1 次)
- JS 渲染源的处理符合计划预期:不可解析源在 `config/sources.toml` 中被注释保留并注明 `# reason: no SSR content - page is fully JS-rendered`(如 45-47 行机器之心、75 行财联社、97 行环球网),而非扩展浏览器方案

### OUT-5:不使用 sudo(容器内非 root)✅

- 全仓库 grep `sudo` → **0 命中**(src/ config/ Dockerfile docker-compose.yml healthcheck.py)
- `Dockerfile:50` `useradd -m appuser`;`Dockerfile:76` `chown -R appuser:appuser /app`;`Dockerfile:78` `USER appuser`;`Dockerfile:86` HEALTHCHECK 用 `python /app/healthcheck.py`(纯 stdlib 检查,无需特权)
- docker-compose.yml 无 privileged/cap_add/root 配置

### OUT-6:不修改 opencode/OMO/系统全局配置 ✅

- `git ls-files` 顶层仅项目文件(.dockerignore .env.example .gitignore Dockerfile README.md config/ docker-compose.yml healthcheck.py pyproject.toml qa/ src/ tests/ uv.lock);`.omo` 跟踪数 = **0**(`.gitignore:31` 明确排除 `.omo/`)
- 提交历史 16 个提交(git log)全部限于仓库内文件;无 opencode.json / ~/.config / AGENTS.md 等全局文件进入仓库
- 本地未发现 `.env`(ls 不存在)且 `.env` 已被 `.gitignore` 排除

### OUT-7:不硬编码任何密钥或源 URL(全部走 .env / sources.toml)✅

- 密钥:`grep -rn "SMTP_PASSWORD\s*=\s*[a-z0-9]\{16\}"`(py/toml/json)→ **0 命中**;`.env.example` 中 SMTP_PASSWORD 均为占位符(`your-16-char-auth-code` / `your-auth-code` / `your-16-char-app-password`);无 `.env` 文件存在,磁盘与 git 均无真实凭据
- `config.py:77` `smtp_password: SecretStr | None`(repr/str 掩码);`mailer.py:18-19` 明确「错误信息仅含 host/port/错误类型,密码绝不出现在 str/repr」,`mailer.py:99-100` 发送时校验缺失项,`mailer.py:138/141` 仅用 `get_secret_value()` 登录
- 源 URL:全部在 `config/sources.toml`(agent 5 可用 + 4 注释候选 / stock 2 可用 + 1 注释 / world 3 可用 + 1 注释);源码中无任何业务 URL 字面量(仅 docstring 示例)

---

## 2. 输出形状验证:每节 ≤10 条、共 3 节

### 渲染层(digest.py)

- `MAX_PER_SECTION: int = 10`(digest.py:36)+ `_iter_items()` 防御性截断(digest.py:96-103,超 10 即 break)——「每类 ≤10 条」由代码强制
- `SECTION_ORDER: tuple[str, ...] = ("agent", "stock", "world")`(digest.py:26)+ `_ordered_sections()`(digest.py:52-65)固定三节顺序——「共 3 节」且顺序固定
- 空类兜底:「本类暂无可用内容」占位行(digest.py:161-167)——「不足时全量」语义由 ranking `select_top(limit=10)` 保证(不足 10 全量返回,空输入返回空)

### 实际渲染证据(qa/evidence/*.html,逐行数 `<tr>`)

| 文件 | 节标题出现次数 | 条目行(编号格 `<td>N.</td>`) | 结论 |
|---|---|---|---|
| `qa/evidence/fake-sources-digest.html` | AI/Agent×1、A股×1、世界×1 | 30(=3 节 × 10) | ✅ 3 节、每节恰 10 条 |
| `qa/evidence/real-sources-digest.html` | AI/Agent×1、A股×1、世界×1 | 30(=3 节 × 10) | ✅ 3 节、每节恰 10 条 |
| `data/digest.html`(本次审计复跑) | AI/Agent×1、A股×1、世界×1 | 15(=3 节 × 5,不足时全量) | ✅ 3 节、每节 ≤10 |

- 复跑命令(本次审计现场执行):`SOURCES_FILE=qa/fake-sources.toml uv run python -m news_digest --dry-run` → exit 0;grep 计数见上表第三行
- 真实源渲染证据中英文标题原文保留(OUT-3 佐证),无中文简注/改写

---

## 3. 可配置性验证(改 toml 重启生效)

### 代码路径

- `config.py:89` `sources_file: str = "config/sources.toml"`(env `SOURCES_FILE` 可覆盖)
- `scheduler.py:87`(run_once)与 `scheduler.py:161`(run_dry)均 `load_sources(settings.sources_file)`——每次运行(含 CLI 每次启动)重新加载,改 toml 后重启即生效
- `sources_config.py:67` `load_sources(path)` 接受任意路径,tomllib 加载 + 三类结构校验
- 运行模式可配置:`config.py:84-85` `schedule_time="08:00"` / `tz="Asia/Shanghai"`(env 可覆盖),`scheduler.py:199-207` CronTrigger 使用 `settings.schedule_time` + `ZoneInfo(settings.tz)`

### 实际运行验证(临时副本,未改真实 config/)

**① load_sources 经 SOURCES_FILE 指向任意路径(基线 vs 注释一源):**

```
$ SOURCES_FILE=config/sources.toml uv run python -c "..."   # 基线
SOURCES_FILE resolved by Settings: config/sources.toml
counts (baseline): {'agent': 5, 'stock': 2, 'world': 3}

$ SOURCES_FILE=/tmp/f4-sources-modified.toml uv run python -c "..."  # 临时副本:注释掉 The Verge AI
counts (modified, agent source commented out): {'agent': 4, 'stock': 2, 'world': 3}
agent names now: ['VentureBeat AI', 'TechCrunch AI', 'MIT Technology Review AI', 'Hugging Face Blog']
```

→ agent 5→4,SOURCES_FILE 指向 /tmp 任意路径被正确读取 ✅

**② 全链路 --dry-run 输出变化(本地假源,免真实网络):**

- 基线(`qa/fake-sources.toml`,3 源):3 节标题各 1 次、条目行 30、exit 0
- 临时副本(注释掉 `[[world]]` 源):**世界十大新闻 节标题消失、条目行 30→20** → 输出随 toml 变化 ✅(类别键整体移除时该节不渲染;类别键存在但全源失败时渲染「本类暂无可用内容」占位——两种语义均符合设计)
- 验证后已删除 `/tmp/f4-sources-modified.toml`、`/tmp/f4-fake-sources-world-off.toml`,并终止临时 http.server(端口 8765);`config/sources.toml` 未改动(git status 仅显示本审计报告)

**③ SCHEDULE_TIME / TZ env 覆盖:**

```
SCHEDULE_TIME=07:30 TZ=Asia/Tokyo → Settings 解析为 schedule_time='07:30' tz='Asia/Tokyo'
```

---

## 4. 结论

| Scope OUT 项 | 结论 |
|---|---|
| OUT-1 无 Web UI/多用户/历史数据库 | ✅ 依赖与源码双重确认,无 Web 框架/DB 驱动/数据文件 |
| OUT-2 无 LLM 摘要 | ✅ 无 LLM SDK/API 调用;grep 仅 docstring 示例 URL 与陈旧 .pyc |
| OUT-3 「Agent 中文简注」裁撤 | ✅ 计划 33 行有裁撤说明;标题保留英文原文(渲染证据) |
| OUT-4 无 Selenium/Playwright | ✅ 纯 httpx 采集;JS 渲染源注释保留并注明原因 |
| OUT-5 无 sudo | ✅ 全仓库 0 命中;Dockerfile `USER appuser`(uid 1000) |
| OUT-6 无全局配置修改 | ✅ .omo 未入库;16 个提交全部限于仓库内文件 |
| OUT-7 无硬编码密钥/URL | ✅ SMTP_PASSWORD 无真实凭据;源 URL 全部在 sources.toml |

输出形状:每节 ≤10(MAX_PER_SECTION=10 代码强制 + 两份证据 HTML 各 30 条实测)、共 3 节固定顺序 agent/stock/world、不足时全量(复跑 5 条/节)。可配置性:SOURCES_FILE 指向任意路径 + 注释源后 --dry-run 输出变化 + SCHEDULE_TIME/TZ env 覆盖,均实际运行验证。

**VERDICT: APPROVE**(无越界项)
