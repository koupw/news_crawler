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

## 4. Todo 12 真实邮件确认 — ✅ **CONFIRMED(2026-08-08)**

- **发送硬证据**:`data/state.json`:`last_success_at=2026-08-08T03:24:58+00:00`(11:24:58 +08)、`failed_at=null`、`per_category_counts` {agent:10, stock:10, world:10} — `--once` 首次尝试即成功,无 60s 重试
- **发送详情**:`17***@qq.com`(smtp.qq.com:465 SSL)→ `15***@163.com`,主题「每日新闻摘要 2026-08-08」,三节各 10 条
- **用户确认**:用户于 2026-08-08 明确回复「已收到」
- **证据文件**:`qa/todo12-real-email.md`(commit 6e77b6a,含命令/exit code/日志摘要,零密钥泄漏)
- **后续修复**(Todo 12 之后发现并已修复,不影响 F3 判定):LOG_LEVEL 未生效 → `1995a72`;测试对真实 .env 的隔离 → `09520e6`(下方"测试环境注记"已失效,现全绿)

## 5. F3 验收清单(证据链完整度)

| F3 要求(原文) | 状态 | 证据 |
|---|---|---|
| 本地假源全链路 `--dry-run` | ✅ 完成 | `qa/e2e-local.md`(17/17)+ `qa/evidence/fake-sources-digest.html` |
| 假 SMTP 服务器(aiosmtpd)验证 multipart 结构与发送行为 | ✅ 完成 | 本报告 §3:`qa/run_f3_smtp_e2e.py` 23/23 + `qa/evidence/f3-aiosmtpd-received.eml` + `f3-state.json` |
| 真实源冒烟(开发机代理) | ✅ 完成 | `qa/e2e-real-sources.md`(agent 47 / stock 91 / world 46)+ `qa/evidence/real-sources-digest.html` |
| 用户配合的真实邮件已确认(Todo 12) | ✅ **CONFIRMED** | `data/state.json`(last_success_at)+ `qa/todo12-real-email.md`(6e77b6a)+ 用户「已收到」确认(2026-08-08) |
| 验收:证据链完整 | ✅ **达成** | §1/§2/§3/§4 全部证据齐备,见 §6 结论 |
| QA:对照 Todo 11/12 记录 | ✅ 对照完成 | 本报告 §1/§2/§4 引用两条记录并标注状态 |
| 证据:QA 记录汇总 | ✅ 本报告即汇总 | `qa/f3-e2e-summary.md` |

## 6. 结论

F3 全部四项证据齐备:本地假源全链路(17/17)、aiosmtpd 假 SMTP 全链路(23/23
multipart 断言)、真实源冒烟(agent 47/stock 91/world 46)、**真实邮件发送 + 用户
确认收到(2026-08-08)**。**证据链完整,F3 达成。** 无回归:`uv run pytest` 142
passed;`uv run ruff check src tests qa` clean(修复 LOG_LEVEL 1995a72 与测试隔离
09520e6 后仍全绿)。

## 7. F3 最终审查

> Date: 2026-08-08 · Reviewer: final-review(F3 复审,证据链完整后给出终审裁定)
> 范围:只读复审;未修改 src/、tests/、config/ 任何代码;未发送真实邮件。

### VERDICT: APPROVE

F3 四项验收证据链完整,且本次复审对全部证据做了**独立复核**(非仅转述记录),无缺口。

### 证据核对表(本次逐项复核)

| # | F3 原文验收 | 状态 | 独立复核证据(本复审实际执行) |
|---|---|---|---|
| 1 | 本地假源全链路 `--dry-run` | ✅ | `qa/e2e-local.md` 存在(17/17);`qa/evidence/fake-sources-digest.html` 复核:三节标题齐全、无「本类暂无可用内容」占位、30 条链接全部指向 `example.com`(假源特征成立) |
| 2 | 假 SMTP(aiosmtpd)验证 multipart 结构与发送行为 | ✅ | `qa/evidence/f3-aiosmtpd-received.eml` 程序化解析:multipart/alternative、恰好 2 个 part(text/plain + text/html,均 charset=utf-8)、两 part 均含三节标题且无占位、Subject RFC2047 解码 = 「每日新闻摘要 2026-08-08」;`qa/evidence/f3-state.json`:last_success_at=2026-08-08T02:45:15+00:00、failed_at=null、{agent:10, stock:10, world:10};runner `qa/run_f3_smtp_e2e.py` 已提交可复现 |
| 3 | 真实源冒烟(开发机代理) | ✅ | `qa/e2e-real-sources.md` 存在(agent 47 / stock 91 / world 46);`qa/evidence/real-sources-digest.html` 复核:三节齐全、30 条链接、零 `example.com` 假源链接(techcrunch.com 等真实源),与假源产物可区分 |
| 4 | 用户配合的真实邮件已确认(Todo 12) | ✅ CONFIRMED | `data/state.json` 实时复核:last_success_at=2026-08-08T03:24:58+00:00(= last_run_at,单次成功无重试)、failed_at=null、{agent:10, stock:10, world:10};`qa/todo12-real-email.md` 与 commit 6e77b6a 在 git 历史中确认;用户「已收到」确认由 commit b2e7572(本报告 §4 更新)落档 |
| 5 | 质量门:测试全绿 | ✅ | 本次实际运行 `uv run pytest -q` → **142 passed in 1.49s** |
| 6 | 质量门:lint 干净 | ✅ | 本次实际运行 `uv run ruff check src tests qa` → **All checks passed!** |

### 附带核验

- git:HEAD = `b2e7572`(test: F3 evidence complete - real email confirmed by user),工作树干净;`6e77b6a`(Todo 12)、`1995a72`(LOG_LEVEL)、`09520e6`(测试 .env 隔离)均在历史中,顺序与报告一致。
- 无回归确认:142 绿是在含真实 `.env` 的工作区下实测(09520e6 隔离生效)。
- 安全:全部证据文件与记录无 SMTP 凭据泄漏(邮箱地址均已打码);aiosmtpd 会话日志中 `AUTH PLAIN ********` 掩码。
- 已知非阻塞项(不影响 APPROVE):Hugging Face Blog 源在真实冒烟中不可达(ConnectError),agent 类其余 5 源正常,属单源故障隔离的正常表现,已在 §2 记录。

### 结论

F3 四项验收 + 证据链完整 + 质量门双绿,且本次终审对每项证据做了独立复核而非背书转述。
**VERDICT: APPROVE** — F3 达成,Final Wave 闭合。
