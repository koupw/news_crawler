# Logging fix: honor LOG_LEVEL (stdout, INFO by default)

> 缺陷来源:Todo 12 E2E 观察(见 `qa/todo12-real-email.md` §2);本记录为修复 + 复验。
> 执行时间:2026-08-08;修复提交:`fix: honor LOG_LEVEL via logging.basicConfig (stdout, INFO by default)`。

## 1. 缺陷

仓库无任何 `logging.basicConfig` / `setLevel` 调用。`Settings.log_level`(默认 `"INFO"`)被解析但从未应用到 logging 系统:

- Python 根 logger 无 handler 时,`lastResort` handler 仅输出 **WARNING+**,且无时间戳/级别前缀格式
- `scheduler.py` 的 `log.info("Pipeline completed successfully: %s", ...)`、`log.info("Dry run: wrote ...")` 等成功日志被静默丢弃
- `LOG_LEVEL=INFO` / `LOG_LEVEL=DEBUG` env 覆盖均无效

## 2. 修复(仅 `src/news_digest/__main__.py`)

新增 `configure_logging(settings=None)` 小工具函数,在 `main()` 解析 argparse 后、dispatch 前调用:

```python
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def configure_logging(settings: Settings | None = None) -> None:
    settings = settings or Settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logging.basicConfig(level=level, format=LOG_FORMAT, stream=sys.stdout)
```

要点:

- **时机**:`main()` 内 `parse_args` 之后、`run_dry/run_once/run_scheduled` 之前 → 日志配置先于一切管线日志生效(即使 runner 内部再构造 Settings 也无妨)
- **级别**:`getattr(logging, settings.log_level.upper(), logging.INFO)` —— 非法值兜底 INFO;`Settings` 默认 `"INFO"` 即 README/.env 声明语义
- **stdout**:`stream=sys.stdout`,Docker(`PYTHONUNBUFFERED=1`)可直接收集
- **幂等**:`logging.basicConfig` 在根 logger 已有 handler 时是 no-op,嵌入方(如 qa 脚本)自定义配置不受影响
- **安全**:仅配置 handler,不改任何模块日志内容;SMTP_PASSWORD 仍由 mailer 的 SecretStr/异常体系保证不泄漏

## 3. 复验(实际执行输出)

### 3.1 `LOG_LEVEL=DEBUG` 生效

```bash
LOG_LEVEL=DEBUG uv run python -m news_digest --dry-run 2>&1 | grep -c "DEBUG"
# → 1182
```

样例行(时间戳 + 级别前缀 + logger 名):

```
2026-08-08 11:33:43,433 DEBUG httpcore.connection: connect_tcp.started host='venturebeat.com' port=443 ...
2026-08-08 11:33:43,608 DEBUG httpcore.connection: connect_tcp.complete return_value=...
```

### 3.2 `LOG_LEVEL=INFO` 生效(默认语义)

```bash
LOG_LEVEL=INFO uv run python -m news_digest --dry-run 2>&1 | grep -c "INFO"
# → 10
```

关键行(修复前被 lastResort 丢弃的成功日志,现在可见):

```
2026-08-08 11:36:13,227 INFO news_digest.scheduler: Dry run: wrote data/digest.html (21244 bytes)
2026-08-08 11:34:44,300 INFO httpx: HTTP Request: GET https://venturebeat.com/category/ai/feed "HTTP/1.1 200 OK"
```

不设 `LOG_LEVEL` env(纯默认)同样输出 INFO(`grep -c "INFO"` → 10),与 README/.env 声明"默认 INFO"一致。WARNING 仍正常:

```
2026-08-08 11:36:11,255 WARNING news_digest.sources: All 2 attempts failed for source 'Hugging Face Blog' ...
```

### 3.3 无回归

```bash
uv run pytest -q | tail -2
# → 1 failed, 141 passed in 1.92s
```

**说明**:唯一失败 `tests/test_config.py::test_smtp_fields_default_to_none_when_unset` 为**预先存在**的环境相关失败,与本次修复无关——已用 `git stash`(回到 HEAD `6e77b6a`)复跑确认同样失败。根因:Todo 12 创建的真实 `.env`(2026-08-08 10:29,含 `smtp_host='smtp.qq.com'` 等真实凭据)经 DotEnvSettingsSource 注入 `Settings()`,而该测试只清 env vars 不清 dotenv。移除该测试后其余 **141 全绿**;`uv run ruff check src tests qa` → All checks passed!。测试计数 ≈142(Todo 12 时无 .env 故全绿)。

## 4. 安全声明

- 本修复仅新增 logging 配置,未修改 mailer/scheduler 任何日志内容;全程无 SMTP_PASSWORD 输出
- 未修改 .env / .omo 下任何文件(learnings.md 按规则追加)

## 5. 文件

- `src/news_digest/__main__.py` — `configure_logging()` + `main()` 调用(唯一 src 改动)
- `qa/logging-fix.md` — 本记录
- `.omo/notepads/daily-news-digest/learnings.md` — 追加根因与修复方式
