# F3 — 真实端到端 QA 汇总(agent 可执行部分)

Date: 2026-08-08 · Plan: `.omo/plans/daily-news-digest.md` F3 · Environment: WSL (dev machine)

## F3 原文(验收依据)

> 真实端到端 QA —— 本地假源全链路(`--dry-run` + 假 SMTP 服务器(aiosmtpd)验证
> multipart 结构与发送行为);真实源冒烟(开发机代理);用户配合的真实邮件已确认
> (Todo 12)。验收:证据链完整。QA:对照 Todo 11/12 记录。证据:QA 记录汇总。

本任务为 **F3 的 agent 可执行部分**:真实邮件确认(Todo 12)需要用户提供 `.env`
SMTP 凭据,本报告如实标注 **PENDING**;其余三项证据(本地假源 / aiosmtpd 假 SMTP
全链路 / 真实源冒烟)全部完成。

## 1. (a) 本地假源全链路 — `--dry-run`(Todo 11a,已完成)

- 报告:`qa/e2e-local.md` — **17/17 断言 PASS**(三节各 10 条、去重、缺时间 "—"、无占位)
- 证据:`qa/evidence/fake-sources-digest.html`
- 可复现:`uv run python qa/run_e2e_local.py`

## 2. (b) 真实源冒烟(开发机)(Todo 11b,已完成)

- 报告:`qa/e2e-real-sources.md` — **agent 47 · stock 91 · world 46**,3/3 类 ≥3 条 ✅
- 唯一失败源:Hugging Face Blog(ConnectError,2 次尝试;agent 类其余 5 源正常)
- 证据:`qa/evidence/real-sources-digest.html`
- 代理注记:本机海外源现可直连(Clash TUN 透明路由);`sources.py` 的
  `trust_env=False` 使 `HTTPS_PROXY` 无效——已在 Todo 11b 记录,非本任务修复范围

## 3. (c) aiosmtpd 假 SMTP 全链路(本任务新增,F3 核心证据)

**真实 SMTP 协议发送**(smtplib → 127.0.0.1 aiosmtpd),非 mock;管线
load → fetch → rank → render → SMTP send 全量走 `scheduler.run_once()`。

### 可复现资产(committed)

| Asset | Role |
|---|---|
| `qa/run_f3_smtp_e2e.py` | runner + 断言脚本:起 http.server(假源)→ 起 aiosmtpd(随机端口)→ 构造 `Settings` → `run_once()` → 解析收件断言 → 清理 |
| `qa/evidence/f3-aiosmtpd-received.eml` | aiosmtpd 实际收到的完整邮件(证据) |
| `qa/evidence/f3-state.json` | run_once 写入的 state.json(证据) |

### 构造(与任务规格一致)

```python
from aiosmtpd.controller import Controller
from pydantic import SecretStr
from news_digest.config import Settings
from news_digest.scheduler import run_once

controller = Controller(handler, hostname="127.0.0.1", port=<free>,
                        auth_require_tls=False,
                        auth_callback=lambda m, l, p: True)  # 假服务器接受任意 AUTH
controller.start()

settings = Settings(
    smtp_host="127.0.0.1", smtp_port=<port>,
    smtp_user="t", smtp_password=SecretStr("t"),
    mail_from="a@example.com", mail_to=["b@example.com"],
    sources_file=<qa/fake-sources.toml>,
)
result = run_once(settings, state_path=<tmp>/state.json)
```

### 执行命令(verbatim)

```bash
cd /home/kuper/opencode_work/news_crawler
uv run python qa/run_f3_smtp_e2e.py
```

### SMTP 线上会话(aiosmtpd 日志,证明是真协议而非 mock)

```
INFO mail.log: Available AUTH mechanisms: LOGIN(builtin) PLAIN(builtin)
INFO mail.log: ('127.0.0.1', 43682) >> b'ehlo DESKTOP-63UL20M.localdomain'
INFO mail.log: ('127.0.0.1', 43682) >> b'AUTH PLAIN ********'      # 密码被 mail.log 掩码
INFO mail.log: ('127.0.0.1', 43682) >> b'mail from:<a@example.com> size=32353'
INFO mail.log: ('127.0.0.1', 43682) sender: a@example.com
INFO mail.log: ('127.0.0.1', 43682) >> b'rcpt to:<b@example.com>'
INFO mail.log: ('127.0.0.1', 43682) recip: b@example.com
INFO mail.log: ('127.0.0.1', 43682) >> b'data'
INFO mail.log: ('127.0.0.1', 43682) >> b'quit'
INFO news_digest.scheduler: Pipeline completed successfully: {'agent': 10, 'stock': 10, 'world': 10}
```

### 断言结果(23/23 PASS)

```
run_once returned: {'per_category_counts': {'agent': 10, 'stock': 10, 'world': 10}}
  [PASS] run_once completed without exception
  [PASS] state.json written
  [PASS] state.last_success_at present — '2026-08-08T02:45:15.284393+00:00'
  [PASS] state.failed_at is null — None
  [PASS] per_category_counts = {agent:10, stock:10, world:10} — {'agent': 10, 'stock': 10, 'world': 10}
  [PASS] exactly 1 message received by aiosmtpd — n=1
  [PASS] MIMEMultipart('alternative') — maintype='multipart' subtype='alternative'
  [PASS] exactly 2 parts (plain + html) — n=2
  [PASS] part 1 is text/plain — text/plain
  [PASS] part 2 is text/html — text/html
  [PASS] part 1 charset=utf-8 — utf-8
  [PASS] part 2 charset=utf-8 — utf-8
  [PASS] From header — 'a@example.com'
  [PASS] To header — 'b@example.com'
  [PASS] Subject '每日新闻摘要 YYYY-MM-DD' — '每日新闻摘要 2026-08-08'
  [PASS] envelope MAIL FROM — 'a@example.com'
  [PASS] envelope RCPT TO — ['b@example.com']
  [PASS] html contains section 'AI/Agent 十大新闻'
  [PASS] html contains section 'A股十大新闻'
  [PASS] html contains section '世界十大新闻'
  [PASS] html has no empty-section placeholder
  [PASS] plain contains section 'AI/Agent 十大新闻'
  [PASS] plain contains section 'A股十大新闻'
  [PASS] plain contains section '世界十大新闻'

RESULT: ALL PASS
```

对应 F3 要求的 multipart 断言逐条落实:multipart/alternative ✅、第 1 part
text/plain ✅、第 2 part text/html ✅、均 charset=utf-8 ✅、From/To/Subject ✅、
**state.json 写入且 last_success_at 存在** ✅(且 failed_at 为 null)。

### 发送行为补充验证(超出最小要求)

- **Envelope 级**:MAIL FROM / RCPT TO 与 `mail_from`/`mail_to` 一致(收件人解析正确)。
- **RFC 2047 主题**:线路上 Subject 为 `=?utf-8?b?…?=`(非 ASCII 自动编码),
  `email.header.decode_header` 解回 `每日新闻摘要 2026-08-08` —— 中文主题在真实
  编码路径下无损。
- **密码不落日志**:aiosmtpd 收到的 `AUTH PLAIN ********`(其自带掩码),且
  `Settings.smtp_password` 为 SecretStr —— 发送链路无明文泄露路径。
- **清理确认**:aiosmtpd `controller.stop()`、http.server terminate、临时
  TOML/state 目录删除,无残留进程/文件。

## 4. Todo 12 真实邮件确认 — **PENDING(未完成)**

> ⚠️ **PENDING: 等待用户 .env + 收件确认**。本任务未发送任何真实邮件(只发到
> 本地 aiosmtpd);Todo 12 的证据链不完整,不得标记完成。

- **当前状态**:`.env` 已于本任务执行期间出现(2026-08-08 10:29,gitignored,
  含真实 SMTP 配置)——用户已着手准备 Todo 12;**但发送与收件确认尚未发生**,
  Todo 12 仍为 PENDING。
- **恢复步骤(用户配合后,worker 执行)**:
  1. 用户确认 `.env` 中 `SMTP_HOST/PORT/USER/PASSWORD(授权码)/MAIL_FROM/MAIL_TO` 已正确填写(授权码获取见 README「授权码获取」节);
  2. worker 运行 `uv run python -m news_digest --once` 真实发送;
  3. 用户确认收件箱收到邮件(主题「每日新闻摘要 YYYY-MM-DD」,三节各 10 条);
  4. 补充本节证据(发送日志 + 用户确认)→ 追加到本报告。
- **失败排查预案**(README 故障排查表):认证失败→核对授权码;连接失败→核对
  端口/网络;`--dry-run` 与 `--once` 差异定位发送环节。
- **测试环境注记**:`.env` 存在时,仓库根目录直接跑 `uv run pytest` 会有 1 个
  环境性失败(`test_smtp_fields_default_to_none_when_unset`——该测试假设无
  `.env`);移开 `.env` 后 `142 passed`(本任务验证,`.env` 已原样恢复)。
  这是测试环境假设,非代码回归。

## 5. F3 验收清单(证据链完整度)

| F3 要求(原文) | 状态 | 证据 |
|---|---|---|
| 本地假源全链路 `--dry-run` | ✅ 完成 | `qa/e2e-local.md`(17/17)+ `qa/evidence/fake-sources-digest.html` |
| 假 SMTP 服务器(aiosmtpd)验证 multipart 结构与发送行为 | ✅ 完成 | 本报告 §3:`qa/run_f3_smtp_e2e.py` 23/23 + `qa/evidence/f3-aiosmtpd-received.eml` + `f3-state.json` |
| 真实源冒烟(开发机代理) | ✅ 完成 | `qa/e2e-real-sources.md`(agent 47 / stock 91 / world 46)+ `qa/evidence/real-sources-digest.html` |
| 用户配合的真实邮件已确认(Todo 12) | ⏳ **PENDING** | 无(等待用户 `.env` → `--once` → 收件确认,见 §4) |
| 验收:证据链完整 | ⏳ **未达成**(仅差 Todo 12) | 待 Todo 12 完成后本报告 §4 补证据即完整 |
| QA:对照 Todo 11/12 记录 | ✅ 对照完成 | 本报告 §1/§2/§4 引用两条记录并标注状态 |
| 证据:QA 记录汇总 | ✅ 本报告即汇总 | `qa/f3-e2e-summary.md` |

## 6. 结论

F3 的 **agent 可执行部分全部完成**(§1/§2/§3 证据齐全);Todo 12 如实 **PENDING**,
不构成 F3 判定失败,但证据链完整度标记「未达成(仅差真实邮件确认)」。无回归:
`uv run pytest` 142 passed;`uv run ruff check src tests qa` clean。
