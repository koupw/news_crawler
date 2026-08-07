# news-digest 每日新闻摘要

一个每日新闻爬虫:从多个 RSS / HTML 源抓取新闻,去重排序后选出**三类各 Top-10**(AI 前沿 / 财经股市 / 国际时事),渲染为 HTML + 纯文本双格式邮件,定时发送到你的邮箱。

- 技术栈:Python 3.13+ / uv / httpx / feedparser / BeautifulSoup / trafilatura / pydantic-settings / APScheduler
- 部署:本地 `uv run` 或云服务器 Docker Compose
- 邮件:任何支持 SMTP 授权码的邮箱(QQ / 163 / Gmail 已验证配置)

## 功能

- **三类 Top-10 摘要**:agent(AI/科技前沿)、stock(财经股市)、world(国际时事),每类取最新 10 条,标题去重(URL + 归一化标题双去重)
- **HTML + 纯文本双格式邮件**:HTML 经表格布局 + 内联样式渲染,兼容 Gmail / Outlook;正文全部 `html.escape` 防注入
- **定时调度**:每日 `SCHEDULE_TIME`(默认 08:00,`TZ` 时区)自动发送;APScheduler `coalesce + misfire_grace_time` 防止补发风暴
- **失败重试**:发送失败自动重试 1 次(间隔 60s),并把结果写入心跳文件 `data/state.json`
- **单源故障隔离**:某个源挂了只跳过该源,不影响其余源
- **三种运行模式**:定时(`python -m news_digest`)/ 跑一次(`--once`)/ 试渲染不发信(`--dry-run`)

## 架构

| 模块 | 职责 |
|---|---|
| `src/news_digest/config.py` | `Settings`(pydantic-settings)读取环境变量 / `.env`,`MAIL_TO` 支持逗号分隔,`SMTP_PASSWORD` 为 `SecretStr`(日志中掩码) |
| `src/news_digest/sources_config.py` | 解析 `config/sources.toml` 源清单,校验 selectors 契约 |
| `src/news_digest/sources.py` | 抓取与解析:RSS(feedparser)+ HTML(BeautifulSoup),超时/重试/单源隔离 |
| `src/news_digest/ranking.py` | 标题归一化(NFKC→小写→标点折叠)→ URL/标题去重 → 每类 Top-10 |
| `src/news_digest/digest.py` | 渲染 HTML 邮件(表格布局 + 内联样式)与纯文本版本 |
| `src/news_digest/mailer.py` | smtplib 发送:465→SMTP_SSL,587→STARTTLS;`MailAuthError`/`MailSendError`(不泄漏密码) |
| `src/news_digest/scheduler.py` | 调度(APScheduler CronTrigger)、`--once`/`--dry-run`、心跳 `data/state.json` |
| `src/news_digest/__main__.py` | CLI 入口(`--once` / `--dry-run` / 默认定时) |
| `config/sources.toml` | 源清单(见下文「源清单」) |

## 快速开始(本地)

前置:已安装 [uv](https://docs.astral.sh/uv/)。

```bash
# 1. 安装依赖
uv sync

# 2. 生成环境变量模板并填写
cp .env.example .env
#   编辑 .env:填入 SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASSWORD(授权码)/ MAIL_FROM / MAIL_TO
#   ⚠️ SMTP_PASSWORD 填「授权码」,不是邮箱登录密码(获取方法见下节)
#   💡 只想先试 --dry-run?SMTP_* / MAIL_* 可留空或填占位值(发送环节才校验)

# 3. 试渲染(抓取 + 渲染到 data/digest.html,不发送邮件、不写状态)
uv run python -m news_digest --dry-run

# 4. 正式发送一次(成功后 data/state.json 记录 last_success_at)
uv run python -m news_digest --once

# 5. 定时模式(默认,前台阻塞,按 SCHEDULE_TIME 每日发送)
uv run python -m news_digest
```

帮助文本:

```bash
uv run python -m news_digest --help
```

> 提示:国内网络下海外 RSS 源(如 `venturebeat.com`)可能被墙,源抓取失败会记 warning 并跳过,不影响其余源;可自行调整 `config/sources.toml`(见「故障排查 — 源不可达」)。

## 授权码获取(SMTP 密码是授权码,不是登录密码)

以下步骤均需在邮箱网页版「设置」中完成,生成后填到 `.env` 的 `SMTP_PASSWORD`。

### QQ 邮箱(smtp.qq.com:465 / 587,16 位授权码)

1. 登录 QQ 邮箱网页版 → **设置 → 账户**
2. 找到 **POP3/IMAP/SMTP/Exchange/CardDAV/CalDAV 服务** 区域
3. 开启 **IMAP/SMTP 服务**(或 POP3/SMTP 服务)
4. 按提示用手机发送短信验证,页面会生成一个 **16 位授权码**(如 `abcdefghijklmnop`)
5. 填到 `.env`:`SMTP_HOST=smtp.qq.com`、`SMTP_PORT=465`、`SMTP_PASSWORD=<16位授权码>`

### 163 邮箱(smtp.163.com:465 / 587,客户端授权密码)

1. 登录 163 邮箱网页版 → **设置 → POP3/SMTP/IMAP**
2. 开启 **IMAP/SMTP 服务**(或 POP3/SMTP 服务)
3. 按提示用手机发送短信验证,设置并确认 **客户端授权密码**
4. 填到 `.env`:`SMTP_HOST=smtp.163.com`、`SMTP_PORT=465`、`SMTP_PASSWORD=<授权密码>`

### Gmail(smtp.gmail.com:587,16 位 App Password)

> Gmail 要求先开启两步验证(2-Step Verification),App Password 才可用。

1. 开启两步验证:Google 账户 → **安全性 → 两步验证**
2. 生成应用专用密码:Google 账户 → **安全性 → 应用专用密码**(App passwords)→ 新建,得到一个 16 位密码(每 4 位一组)
3. 填到 `.env`:`SMTP_HOST=smtp.gmail.com`、`SMTP_PORT=587`、`SMTP_PASSWORD=<16位App密码>`

### 常见问题

- **555 5.7.3 / 535 Authentication failed**:授权码错误、未开启对应 SMTP 服务、或用了登录密码——重新核对(见「故障排查」)
- QQ/163 有「发信频率限制」,每日一封的摘要频率完全在限制内
- 各邮箱的完整示例配置块见 `.env.example` 底部(QQ / 163 / Gmail 三套)

## 云服务器部署(Docker Compose)

> 前提:服务器已安装 Docker Engine + Docker Compose v2。

```bash
# 1. 将项目文件上传到服务器(或 git clone),进入项目目录
cd news_crawler

# 2. 生成环境变量并填写(见上节授权码)
cp .env.example .env
#   编辑 .env 填好 SMTP_* / MAIL_* 等字段

# 3. 准备 data 目录(容器内以非 root 用户 uid 1000 运行,bind mount 需宿主目录可写)
mkdir -p data && chown 1000:1000 data

# 4. 构建并启动(服务名 news-digest)
docker compose up -d

# 5. 查看日志(确认首次调度启动正常)
docker compose logs -f news-digest
#   Ctrl+C 退出日志跟随,容器继续后台运行

# 6. 健康检查:查看心跳文件是否更新
cat data/state.json        # last_run_at / last_success_at
docker compose ps          # 状态:启动后约 5 分钟(start_period=300s)开始健康检查
#   健康检查命令:python /app/healthcheck.py,每 30s 一次,3 次失败判 unhealthy

# 7. 更新部署(拉新代码 / 改 .env 后重新构建)
docker compose build && docker compose up -d

# 其他常用命令
docker compose logs --tail=50 news-digest   # 只看最近 50 行
docker compose down                         # 停止并移除容器(data 目录保留)
docker compose down -v                      # 停止并连同 data 卷一起删除(慎用)
```

### 容器内文件布局

- 工作目录 `/app`,代码打包进镜像,以**非 root 用户(uid 1000)**运行
- **`data/` 目录 bind mount 到宿主 `./data`**(compose 中 `./data:/app/data`),持久化 `state.json`、`digest.html`,不会因容器重建丢失;宿主目录需 `chown 1000:1000 data` 使 uid 1000 可写
- 环境变量来自 `.env`(compose `env_file: .env`);如需自定义源清单,挂载覆盖到 `/app/config/sources.toml` 或改 `SOURCES_FILE` 指向卷内路径
- 容器时区由 `TZ` 环境变量控制(默认 `Asia/Shanghai`),与宿主无关
- 容器 `restart: always`,配合 healthcheck(300s 启动宽限,30s 间隔,3 次重试)自动恢复/标记异常

## 故障排查

| 症状 | 可能原因 | 处理 |
|---|---|---|
| `MailAuthError` / 535 / 5.7.3 Authentication failed | 授权码错误;未开启 SMTP 服务;把登录密码当成了授权码;Gmail 未开启两步验证 | 核对 `SMTP_USER` 与授权码;按「授权码获取」重新生成;用 `--dry-run` 先验证渲染,再用 `--once` 验证发送 |
| 发送超时 / 连接被拒 | SMTP 端口不对(465 vs 587)、服务器防火墙拦了 25/465/587 出站 | 核对 `SMTP_PORT` 与邮箱服务商端口;云服务器检查安全组出站规则 |
| 某类或某源无内容,日志 `warning ... failed for source` | 源不可达(海外源被墙、反爬 403/418、站点改版) | 查看 `config/sources.toml` 中该源 URL;用 `curl -sI <url>` 验证可达性;换源或改 selectors(注释掉的候选源见 `config/SOURCES-verification.md`) |
| 发送时间不对(比如应在 08:00 却 00:00) | 时区未配置 | `.env` 中设置 `TZ=Asia/Shanghai`(默认已是),重启进程/容器生效 |
| 容器状态 `unhealthy` / 超过 26 小时 `data/state.json` 无更新 | 容器内 `data` 目录权限问题(写入失败,需 uid 1000 可写);进程崩溃;调度异常 | 按顺序排查:① `docker compose exec news-digest ls -la data/` 查权限(属主应为 1000);宿主侧执行 `mkdir -p data && chown 1000:1000 data` 修复;② `docker compose logs news-digest` 看错误;③ `docker compose restart news-digest` 重启容器;④ 仍异常则 `docker compose down && docker compose up -d` 重建 |
| 日志乱码 / 中文显示异常 | 终端编码 | 日志为 UTF-8;Linux 下正常,Windows 终端用 UTF-8 模式或 `chcp 65001` |
| `--dry-run` 成功但 `--once` 失败 | 发送环节问题(SMTP/授权码) | 走 `MailAuthError` 排查行;`data/digest.html` 已生成可先人工查看 |

> 心跳说明:每次运行(成功或失败)都会写 `data/state.json`(`last_run_at` / `last_success_at` / `failed_at` / `per_category_counts`)。因此 **超过 26 小时该文件无更新 = 容器或调度确实卡死**,再配合日志与卷权限排查。

## 源清单(config/sources.toml)

源清单是 TOML 文件,`[[类别]]` 数组定义源,每个源必须含 `name` / `url` / `kind`:

```toml
[[agent]]                       # 类别: agent(前沿)/ stock(财经)/ world(国际)
name = "TechCrunch AI"          # 显示名
url = "https://techcrunch.com/category/artificial-intelligence/feed/"  # 抓取地址
kind = "rss"                    # rss 或 html
# 仅 kind = "html" 需要 selectors(契约键):
#   article(必填): 文章容器的 CSS 选择器
#   title(必填):   标题元素选择器
#   summary(可选): 摘要选择器
#   time(可选):    时间选择器
selectors = { article = ".news-item", title = "h2 a" }
```

- 默认 10 个可用源(agent 5 / stock 2 / world 3);曾有源因反爬、JS 渲染、地区封锁被注释保留,原因见文件内注释与 `config/SOURCES-verification.md`
- 每类至少需要 2 个可用源,否则该类别为空并在邮件中显示占位文案「本类暂无可用内容」
- 部署到海外服务器时,海外 RSS 源可直连;部署到中国大陆服务器时若某源不可达,按「故障排查 — 源不可达」调整

## 环境变量一览

| 变量 | 必填 | 默认 | 说明 |
|---|---|---|---|
| `SMTP_HOST` | 发送时* | — | SMTP 服务器(smtp.qq.com / smtp.163.com / smtp.gmail.com) |
| `SMTP_PORT` | 发送时* | — | 465(SSL)或 587(STARTTLS) |
| `SMTP_USER` | 发送时* | — | 发信邮箱地址(= 登录用户名) |
| `SMTP_PASSWORD` | 发送时* | — | 授权码(SecretStr,绝不提交到 git) |
| `MAIL_FROM` | 发送时* | — | 发件人地址 |
| `MAIL_TO` | 发送时* | — | 收件人,逗号分隔多地址 |
| `SCHEDULE_TIME` | — | `08:00` | 每日发送时间 HH:MM |
| `TZ` | — | `Asia/Shanghai` | 调度时区(IANA 名) |
| `LOG_LEVEL` | — | `INFO` | DEBUG / INFO / WARNING / ERROR |
| `SOURCES_FILE` | — | `config/sources.toml` | 源清单路径 |

\* `--once` 与定时模式发送邮件时需要,缺失在发送环节报错;仅 `--dry-run` 可留空/占位。

完整注释模板见 `.env.example`(含 QQ / 163 / Gmail 三套示例配置块)。

## 开发

```bash
uv sync --group dev
uv run pytest          # 当前 142 个测试,会随新增测试增长
uv run ruff check src tests
```

## 许可证

内部项目,无开源许可证。
