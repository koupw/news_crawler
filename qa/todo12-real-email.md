# Todo 12: 真实邮件 E2E 记录(awaiting user confirmation)

> 状态:**发送成功(待用户收件确认)** — 未冒充"用户已确认收到"。
> 执行时间:2026-08-08 11:24(+08:00);执行人:Todo 12 worker。

## 1. 执行命令与退出码

```bash
# 工作目录:/home/kuper/opencode_work/news_crawler/
uv run python -m news_digest --once
# EXIT_CODE=0 ✅
```

- 前置确认:`.env` 存在(未读取内容,尤其未读取/打印 SMTP_PASSWORD;仅经程序化 Settings 读取非敏感字段 host/port/mail_from/mail_to 打码值)。
- 真实管线全链路:load_sources(10 源:agent 5 / stock 2 / world 3)→ fetch_all → select_top(每类 10)→ render → send_digest(QQ smtp.qq.com:465 SSL)。

## 2. 关键日志(截断,无任何敏感信息)

`--once` 完整 stdout+stderr 日志仅 1 行(WARNING,源失败属正常):

```
All 2 attempts failed for source 'Hugging Face Blog' (https://huggingface.co/blog/feed.xml)
```

- 无 "Send attempt 1 failed ... retrying" 日志 → 发送**首次尝试即成功**(未触发 60s 重试)。
- 无 MailAuthError / MailSendError,无 535/连接错误 → 不涉及 README 故障排查表任一失败行。

> 观察(非失败):`scheduler.py:140` 有 `log.info("Pipeline completed successfully: %s", per_category_counts)` 成功日志,但本次未出现在输出中。原因:仓库代码无任何 `logging.basicConfig`/`setLevel` 调用,`Settings.log_level` 被解析但从未应用到 logging 系统;Python 默认 lastResort handler 仅输出 WARNING+。已验证:即使 `LOG_LEVEL=INFO` env 覆盖再跑 `--dry-run`,INFO 行仍不出现。属独立小缺陷(建议后续修复,本次按约束不改 src)。

## 3. state.json 摘要(真实发送成功的硬证据)

`data/state.json`(2026-08-08 11:24 写入):

```json
{
  "last_run_at": "2026-08-08T03:24:58.000398+00:00",
  "last_success_at": "2026-08-08T03:24:58.000398+00:00",
  "per_category_counts": {"agent": 10, "stock": 10, "world": 10},
  "failed_at": null
}
```

- `last_success_at` 非空 = 发送成功硬证据(仅 `send_digest` 无异常返回才会置成功时间戳);`failed_at: null`。
- `last_success_at == last_run_at` → 单次尝试成功,无重试。
- per_category_counts:agent 10 / stock 10 / world 10。

## 4. data/digest.html 验证

- `--once` 按代码设计**不写** digest.html(仅 `--dry-run` 写,`scheduler.py:147 run_dry`);运行前该文件是昨日 00:28 旧产物。
- 为满足"digest.html 生成"验证项且**不重复发信**,已补跑一次渲染(不发信、不写 state):
  ```bash
  LOG_LEVEL=INFO uv run python -m news_digest --dry-run   # EXIT_CODE=0
  ```
- 现 `data/digest.html`(25362 B,2026-08-08 11:27 重新生成)内容验证:
  - 标题:`每日新闻摘要`;三节标题:`AI/Agent 十大新闻` / `A股十大新闻` / `世界十大新闻`
  - 链接共 30 个 = 三节各 10 条;无「本类暂无可用内容」占位符
  - 与邮件内容同管线同刻生成(仅相差 ~2 分钟抓取时刻),结构一致

## 5. 待用户收件确认清单

| 项 | 值 |
|---|---|
| 收件人 | `15***@163.com`(打码;完整地址用户自知) |
| 发件人 | `17***@qq.com`(打码)via smtp.qq.com:465(SSL) |
| 主题 | `每日新闻摘要 2026-08-08`(mailer.py 按 TZ=Asia/Shanghai 生成) |
| 三节条数 | AI/Agent 10 条、A股 10 条、世界 10 条(共 30 条) |
| 发送时间 | 2026-08-08 11:24:58(Asia/Shanghai)= 03:24:58 UTC |
| 重试 | 无(首次成功) |

请用户核对收件箱:**主题、三节各 10 条、链接可用**。确认后 F3 补真实邮件证据 → Final Wave 收尾。

## 6. 失败分类(本次未触发,预案备查)

- `MailAuthError`(535/5.7.3)→ 核对授权码(README 故障排查表首行)
- `MailSendError`(连接/超时)→ 核对 SMTP_PORT(465 vs 587)与网络(README 表第二行)

## 7. 安全声明

- 本记录、命令输出、日志均不含 SMTP_PASSWORD 或任何 .env 敏感内容;日志/异常体系(mailer.py 安全不变量)未泄漏凭据。
