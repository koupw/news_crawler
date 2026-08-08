# news-digest

每日新闻摘要系统。从多个 RSS / HTML 源抓取新闻,去重排序后选出**三类各 Top-10**(AI 前沿 / A股财经 / 国际时事),渲染 HTML + 纯文本双格式邮件,定时 SMTP 发送。

[![Python 3.13](https://img.shields.io/badge/python-3.13-blue)](https://www.python.org/downloads/)
[![uv](https://img.shields.io/badge/uv-package%20manager-232136?logo=uv)](https://docs.astral.sh/uv/)
[![pytest 142 passed](https://img.shields.io/badge/pytest-142%20passed-0A9EDC)](#开发)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker)](#云服务器部署docker-compose)
[![License](https://img.shields.io/badge/license-proprietary-lightgrey)](#许可证)

## 功能特性

- **三类 Top-10 摘要** — agent(AI/科技前沿)、stock(财经股市)、world(国际时事),每类最新 10 条;URL + 归一化标题双去重
- **HTML + 纯文本双格式邮件** — 表格布局 + 内联样式,兼容 Gmail / Outlook;全文 `html.escape` 防注入
- **定时调度** — 每日按 `SCHEDULE_TIME`(默认 08:00)自动发送;APScheduler `coalesce + misfire_grace_time` 防补发风暴
- **失败重试** — 发送失败自动重试 1 次(间隔 60s),结果写入心跳文件 `data/state.json`
- **单源故障隔离** — 某个源挂了只跳过该源,不影响其余源
- **三种运行模式** — 定时调度 / `--once` 单次执行 / `--dry-run` 试渲染不发信

## 技术栈

| 组件 | 用途 |
|---|---|
| Python 3.13 + uv | 运行时 + 包管理(hatchling 构建) |
| httpx | HTTP 客户端(RSS/HTML 抓取) |
| feedparser | RSS/Atom 解析 |
| trafilatura + BeautifulSoup4 | HTML 内容提取 + 选择器解析 |
| pydantic-settings | 环境变量配置校验(`SecretStr` 掩码) |
| APScheduler | CronTrigger 定时调度 |
| Docker | 多阶段构建,非 root 运行 |

## 架构

| 模块 | 职责 |
|---|---|
| `config.py` | `Settings`(pydantic-settings)读取环境变量 / `.env`,`MAIL_TO` 逗号分隔,`SMTP_PASSWORD` 为 `SecretStr` |
| `sources_config.py` | 解析 `config/sources.toml` 源清单,校验 selectors 契约 |
| `sources.py` | 抓取与解析:RSS(feedparser) + HTML(BS4),超时/重试/单源隔离 |
| `ranking.py` | 标题归一化(NFKC→小写→标点折叠)→ URL/标题去重 → 每类 Top-10 |
| `digest.py` | 渲染 HTML 邮件(表格布局 + 内联样式)与纯文本版本 |
| `mailer.py` | smtplib 发送:465→SMTP_SSL,587→STARTTLS;`MailAuthError`/`MailSendError`(不泄漏密码) |
| `scheduler.py` | 调度(APScheduler CronTrigger)、`--once`/`--dry-run`、心跳 `data/state.json` |
| `__main__.py` | CLI 入口(`--once` / `--dry-run` / 默认定时) |
| `config/sources.toml` | 源清单(见下文「源清单说明」) |

依赖链:config → sources_config → sources/timeparse → ranking → digest → mailer → scheduler → \_\_main\_\_

## 快速开始(本地)

前置:已安装 [uv](https://docs.astral.sh/uv/)。

```bash
# 1. 安装依赖
uv sync

# 2. 生成环境变量模板并填写
cp .env.example .env
# 编辑 .env:填入 SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASSWORD(授权码) / MAIL_FROM / MAIL_TO
# ⚠️ SMTP_PASSWORD 填「授权码」,不是邮箱登录密码(获取方法见下节)
# 💡 只想先试 --dry-run?SMTP_* / MAIL_* 可留空或填占位值

# 3. 试渲染(抓取 + 渲染到 data/digest.html,不发送邮件)
uv run python -m news_digest --dry-run

# 4. 正式发送一次(成功后 data/state.json 记录 last_success_at)
uv run python -m news_digest --once

# 5. 定时模式(默认,前台阻塞,按 SCHEDULE_TIME 每日发送)
uv run python -m news_digest
```

帮助文本:

```bash
uv run python -m news_digest --help
# usage: news_digest [-h] [--once | --dry-run]
#
# Daily news digest: fetch, rank, render, and email.
#
# options:
#   -h, --help  show this help message and exit
#   --once      Run the pipeline once (load → fetch → rank → render → send).
#   --dry-run   Render the digest to data/digest.html without sending.
```

> 国内网络下海外 RSS 源可能被墙,抓取失败记 warning 并跳过,不影响其余源。可自行调整 `config/sources.toml`(见「故障排查」)。

## SMTP 授权码获取

> SMTP 密码是**授权码**,不是邮箱登录密码。以下步骤均在邮箱网页版「设置」中完成。

### QQ 邮箱(smtp.qq.com:465 / 587,16 位授权码)

1. 登录 QQ 邮箱网页版 → **设置 → 账户**
2. 找到 **POP3/IMAP/SMTP/Exchange/CardDAV/CalDAV 服务** 区域
3. 开启 **IMAP/SMTP 服务**(或 POP3/SMTP 服务)
4. 按提示用手机发送短信验证,页面生成 **16 位授权码**
5. 填到 `.env`:`SMTP_HOST=smtp.qq.com`、`SMTP_PORT=465`、`SMTP_PASSWORD=<16位授权码>`

### 163 邮箱(smtp.163.com:465 / 587,客户端授权密码)

1. 登录 163 邮箱网页版 → **设置 → POP3/SMTP/IMAP**
2. 开启 **IMAP/SMTP 服务**(或 POP3/SMTP 服务)
3. 按提示用手机发送短信验证,设置并确认 **客户端授权密码**
4. 填到 `.env`:`SMTP_HOST=smtp.163.com`、`SMTP_PORT=465`、`SMTP_PASSWORD=<授权密码>`

### Gmail(smtp.gmail.com:587,16 位 App Password)

> Gmail 要求先开启两步验证(2-Step Verification),App Password 才可用。

1. 开启两步验证:Google 账户 → **安全性 → 两步验证**
2. 生成应用专用密码:Google 账户 → **安全性 → 应用专用密码** → 新建,得到 16 位密码(每 4 位一组)
3. 填到 `.env`:`SMTP_HOST=smtp.gmail.com`、`SMTP_PORT=587`、`SMTP_PASSWORD=<16位App密码>`

### 常见问题

- **555 5.7.3 / 535 Authentication failed** — 授权码错误、未开启 SMTP 服务、或用了登录密码;按「授权码获取」重新生成
- QQ/163 有发信频率限制,每日一封的摘要频率完全在限制内
- 各邮箱完整配置示例见 `.env.example` 底部(QQ / 163 / Gmail 三套)

## 云服务器部署(Docker Compose)

> 前提:服务器已安装 Docker Engine + Docker Compose v2。

```bash
# 1. 上传项目到服务器(或 git clone),进入目录
cd news_crawler

# 2. 生成环境变量并填写
cp .env.example .env
# 编辑 .env 填好 SMTP_* / MAIL_* 等字段

# 3. 准备 data 目录(容器以非 root uid 1000 运行,bind mount 需宿主目录可写)
mkdir -p data && chown 1000:1000 data

# 4. 构建并启动
docker compose up -d

# 5. 查看日志
docker compose logs -f news-digest

# 6. 健康检查
cat data/state.json        # 查看 last_run_at / last_success_at
docker compose ps          # 启动后约 5 分钟(start_period=300s)开始健康检查

# 7. 更新部署
docker compose build && docker compose up -d

# 其他常用命令
docker compose logs --tail=50 news-digest
docker compose down                         # 停止并移除容器(data 保留)
docker compose down -v                      # 停止并删除 data 卷(慎用)
```

### 容器内文件布局

- 工作目录 `/app`,代码打包进镜像,以 **非 root 用户(uid 1000)** 运行
- `data/` bind mount 到宿主 `./data`,持久化 `state.json` + `digest.html`;宿主目录需 `chown 1000:1000 data`
- 环境变量来自 `.env`(compose `env_file`);自定义源清单可挂载覆盖 `/app/config/sources.toml` 或改 `SOURCES_FILE`
- 容器时区由 `TZ` 环境变量控制(默认 `Asia/Shanghai`),与宿主无关
- 健康检查: `python /app/healthcheck.py` 每 30s 一次, `data/state.json` 超过 26 小时无更新判 unhealthy

## 配置一览

| 变量 | 必填 | 默认 | 说明 |
|---|---|---|---|
| `SMTP_HOST` | 发送时* | — | SMTP 服务器(smtp.qq.com / smtp.163.com / smtp.gmail.com) |
| `SMTP_PORT` | 发送时* | — | 465(SSL) 或 587(STARTTLS) |
| `SMTP_USER` | 发送时* | — | 发信邮箱地址(= 登录用户名) |
| `SMTP_PASSWORD` | 发送时* | — | 授权码(SecretStr,绝不提交到 git) |
| `MAIL_FROM` | 发送时* | — | 发件人地址 |
| `MAIL_TO` | 发送时* | — | 收件人,逗号分隔多地址 |
| `SCHEDULE_TIME` | — | `08:00` | 每日发送时间 HH:MM |
| `TZ` | — | `Asia/Shanghai` | 调度时区(IANA 名) |
| `LOG_LEVEL` | — | `INFO` | DEBUG / INFO / WARNING / ERROR |
| `SOURCES_FILE` | — | `config/sources.toml` | 源清单路径 |

\* `--once` 与定时模式发送邮件时需要,缺失在发送环节报错;仅 `--dry-run` 可留空。

完整注释模板见 `.env.example`(含 QQ / 163 / Gmail 三套示例配置块)。

## 源清单(config/sources.toml)

源清单为 TOML 数组表,`[[类别]]` 定义源,每个源须含 `name` / `url` / `kind`:

```toml
[[agent]]                       # 类别: agent(前沿) / stock(财经) / world(国际)
name = "TechCrunch AI"          # 显示名
url = "https://techcrunch.com/category/artificial-intelligence/feed/"
kind = "rss"                    # rss 或 html

# 仅 kind = "html" 需要 selectors:
#   article(必填): 文章容器 CSS 选择器
#   title(必填):   标题元素选择器
#   summary(可选): 摘要选择器
#   time(可选):    时间选择器
# selectors = { article = ".news-item", title = "h2 a" }
```

当前 10 个可用源:agent 5 / stock 2 / world 3。注释掉的候选源及不可达原因见 `config/SOURCES-verification.md`。

每类至少 2 个可用源,否则该类别为空,邮件中显示「本类暂无可用内容」。

## 故障排查

| 症状 | 可能原因 | 处理 |
|---|---|---|
| `MailAuthError` / 535 / 5.7.3 | 授权码错误;未开启 SMTP 服务;用了登录密码;Gmail 未开两步验证 | 核对 `SMTP_USER` 与授权码;用 `--dry-run` 验证渲染,`--once` 验证发送 |
| 发送超时 / 连接被拒 | SMTP 端口不对(465 vs 587);防火墙拦了 25/465/587 出站 | 核对 `SMTP_PORT`;云服务器检查安全组出站规则 |
| 某源无内容,日志 `warning ... failed for source` | 源不可达(被墙、反爬 403/418、站点改版) | `curl -sI <url>` 验证;换源或改 selectors;候选源见 `config/SOURCES-verification.md` |
| 发送时间不对(08:00 却 00:00) | 时区未配置 | `.env` 设置 `TZ=Asia/Shanghai`(默认已有),重启生效 |
| 容器 `unhealthy`/state.json 超 26h 无更新 | data 目录权限(uid 1000 不可写);进程崩溃;调度异常 | ① `docker compose exec news-digest ls -la data/` 查权限;② `docker compose logs news-digest` 看错误;③ `docker compose restart news-digest`;④ `docker compose down && up -d` 重建 |
| `--dry-run` 成功但 `--once` 失败 | SMTP/授权码问题 | 走 `MailAuthError` 排查行;`data/digest.html` 已生成可人工查看 |

> 心跳说明:每次运行(成功或失败)都写 `data/state.json`(`last_run_at` / `last_success_at` / `failed_at`)。超过 26 小时无更新 = 调度卡死。

## 开发

```bash
uv sync --group dev          # 安装(含 pytest / ruff / respx / aiosmtpd)
uv run pytest                # 142 个测试
uv run pytest --cov          # 覆盖率(核心模块 ≥80%)
uv run ruff check src tests  # 代码风格
uv run ruff format --check src tests  # 格式检查
```

## 许可证

内部项目,无开源许可证。发布前请与维护者确认许可证选择。
