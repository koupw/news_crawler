# NEWS_DIGEST 包实现级契约

本文件仅记录模块级实现细节与陷阱。整体结构、命令、部署见父级 `AGENTS.md`。

## config.py

- `_CommaListEnvSource` / `_CommaListDotEnvSource`:覆写 `prepare_field_value`,仅拦截 `field_name == "mail_to"` 时按逗号拆分列表;其余字段走父类 JSON 解析
- `settings_customise_sources` 硬编码 `env_file=cls.model_config["env_file"]`,即 `".env"`;因此 `Settings(_env_file=None)` **无法**绕过 dotenv 读取,测试用 `_EmptyDotEnvSource` monkeypatch 替换整个 dotenv source 实现隔离
- SMTP 六字段全 Optional(默认 None),缺失在 **mailer 发送时** 校验,dry-run 不触碰

## sources_config.py

- `VALID_CATEGORIES = {agent, stock, world}` / `VALID_KINDS = {rss, html}`:校验失败一律 `raise ValueError`(`# noqa: TRY004` 模块契约,禁止改为自定义异常)
- `load_sources` 对空文件、非 dict 条目、缺 name/url/非法 kind 均 ValueError

## models.py

- `NewsItem`:frozen dataclass,6 字段;`published_at: datetime | None` 语义为 **aware UTC** 或 None;不可变(冻结),下游不得原地修改

## sources.py

- httpx `trust_env=False`:`HTTP_PROXY` / `HTTPS_PROXY` 环境变量对抓取**无效**,需代理时代码显式传 `proxy` 参数
- `HTTP_TIMEOUT = 10.0` / `MAX_RETRIES = 1`:每次请求含重试共 2 次尝试
- `fetch_source` 外层 `except Exception: # noqa: BLE001`:逐源隔离,永不抛出,失败返回 `[]`
- `_parse_html` 先调 trafilatura(旁路,结果仅 debug 日志),再走 BS4 `_parse_html_bs4`;trafilatura 异常同样 `# noqa: BLE001` 吞掉
- BS4 选择器:`article`(必)+ `title`(必),可选 `summary` / `time`;缺 article/title 返回 `[]`

## timeparse.py

- `parse_time_string`:按顺序尝试 5 种 ISO 格式 + RFC822(`parsedate_to_datetime`);循环内同时匹配 aware(`%z`)和 naive 格式(`# noqa: DTZ007`)
- naive 结果补 `timezone.utc`;有 timezone 先 `astimezone(UTC)` 再返回

## ranking.py

- 纯函数,无 I/O,无 logging,无副作用;import 仅 `unicodedata` + `NewsItem`
- `normalize_title`:NFKC→小写→Unicode category `P`/`Z` 字符替换为空格→连续空白折叠
- `dedup`:先 URL 精确去重,再归一化标题去重;保留首次出现,稳定排序
- `select_top`:None 时间项排末尾(按原始索引稳定回退);`category` 参数当前**不过滤**,仅 API 预留

## digest.py

- `SECTION_ORDER = ("agent", "stock", "world")` 固定节序;未知 category 追加到末尾
- `MAX_PER_SECTION = 10`:渲染层防御截断(双重保险,`select_top` 已截断一次)
- 渲染全文 `html.escape`:title / source / url / time 均转义,防 XSS 注入
- 空类占位文案「本类暂无可用内容」
- 时间格式化:`_normalize_dt` naive→UTC 兜底,`astimezone(ZoneInfo(tz))` 转时区,None→`"—"`(全角破折号)

## mailer.py

- 端口路由:465→`SMTP_SSL` / 587→`SMTP`+`starttls()` / 其他→`SMTP`(无 TLS)
- `MailAuthError` / `MailSendError` **绝不**含密码;仅暴露 host/port/reason;密码经 `get_secret_value()` 取出后不入任何 str/repr(有测试 `password not in str(exc)` 断言)
- multipart `alternative`:plain 先于 HTML 附着(RFC 2046 语义)
- `smtp.quit()` 在 `finally` 中执行,套 `try: # noqa: BLE001` 容错

## scheduler.py

- `run_once` 管线:load_sources→fetch_all→select_top(per cat)→render_html+plain→send_digest
- 发送失败:重试 1 次(间隔 `SEND_RETRY_WAIT=60s`),仍失败写 `failed_at` 到 state.json **后** re-raise
- `_write_state`:原子写 `.json.tmp` → `replace`;`--dry-run` **不写** state.json
- `run_scheduled`:CronTrigger(`hour/minute/ZoneInfo(tz)`),`coalesce=True` + `misfire_grace_time=3600`
- ⚠️ **249 行**,距上限仅 1 行;增改必须提取到新模块

## __main__.py

- `configure_logging`:按 `LOG_LEVEL`(默认 INFO)配置 `basicConfig` 到 stdout;若 root logger 已有 handler 则 no-op
- argparse 互斥组:`--once` / `--dry-run`;未指定则 `run_scheduled()`
- 失败退出码 1(仅 `MailAuthError` / `MailSendError` 触发)

## DO NOT

- 改 config 时破坏 `_CommaListEnvSource` / `_CommaListDotEnvSource` 的 `prepare_field_value` 契约
- 让任何异常字符串携带 SMTP 密码
- scheduler.py 增改导致超过 250 行(当前 249)
- sources.py 添加 `trust_env=True` 或依赖 `HTTPS_PROXY`(无效)
- digest.py 渲染混用 naive datetime 或跳过 `html.escape`
