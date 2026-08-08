# PII / 安全审计报告(推送 GitHub 前)

**审计时间:** 2026-08-08
**审计范围:** 只读扫描 `git ls-files` 已跟踪文件(53 个)+ 提交历史 + git 元数据 + 未跟踪敏感文件确认
**目标仓库:** 公开仓库 koupw/news_crawler
**审计基线 commit:** `ade9b63`(HEAD)

---

## VERDICT: ✅ PASS-WITH-ITEMS(可推送,含 1 项需告知项)

- **无高/中风险泄漏**:已跟踪文件与全部提交历史中**不存在**真实 SMTP 授权码、API key、私钥、完整真实邮箱。
- **1 项需告知项(不改动)**:git 作者邮箱 `2577***@qq.com` 含真实 QQ 号,提交历史公开后该 QQ 号公开(见 §D)。
- **2 项低风险可选优化**:文档中的 WSL 宿主内网 IP(§B)、`.pytest_cache`/`.ruff_cache` 未写入根 `.gitignore`(§C)。

---

## A. 凭据与密钥扫描(已跟踪文件)

| 文件:行 | 匹配内容(打码) | 风险 | 说明 |
|---|---|---|---|
| `.env.example:41/82/96/110` | `SMTP_PASSWORD=your-16-char-auth-code` 等 | 低(无害) | 占位符,非真实值 |
| `.env.example:39` | `a1b2c3d4e5f6g7h8` | 低(无害) | 文档示例,非真实授权码 |
| `README.md:73` | `abcdefghijklmnop` | 低(无害) | 授权码获取步骤示例 |
| `tests/test_mailer.py:177/201/265/344` | `SecretStr("XYZTOPSECRETPW")` / `"ABCSECRETXYZ"` / `"VERY-LONG-PASSWORD-123456"` / `"SUPER-SECRET-LEAK-CHECK"` | 低(无害) | 测试伪造值,用途即断言"异常 str/repr 不含密码",保留 |
| `qa/run_f3_smtp_e2e.py:204`、`qa/f3-e2e-summary.md:57` | `smtp_password=SecretStr("t")` | 低(无害) | 假 SMTP 场景测试值 |
| `uv.lock:382` | `...5a85e18195930354` | 低(无害) | **误报**:SHA256 哈希十六进制片段,非手机号/凭据 |

**结论:0 个真实凭据。** 全库无 `password=`/`secret=`/`Bearer ` 后跟真实值;无 PEM/SSH 私钥;无 API key/token。`git grep -E 'SMTP_PASSWORD\s*=\s*[a-z0-9]{16}'` → 0 命中。

## B. 个人身份信息扫描(已跟踪文件)

| 文件:行 | 匹配内容(打码) | 风险 | 说明 |
|---|---|---|---|
| `qa/todo12-real-email.md:63-64`、`qa/f3-e2e-summary.md:136` | `17***@qq.com` → `15***@163.com` | 低(无害) | 真实地址已打码为 `***`,完整地址未出现,符合审计口径 |
| `.env.example:81/83` | `123456789@qq.com` | 低(无害) | 示例占位 |
| `.env.example:95/97` | `yourname@163.com` | 低(无害) | 示例占位 |
| `config.py`/`tests/test_config.py` | `a@x.com` / `b@y.com` / `solo@x.com` | 低(无害) | 测试假地址 |
| `qa/evidence/f3-aiosmtpd-received.eml:4-5` | `From: a@example.com` / `To: b@example.com` | 低(无害) | aiosmtpd 假邮件,收件人/发件人均为假地址 |
| `qa/e2e-real-sources.md:78` | `172.26.128.1` | 低(可保留) | WSL 宿主 NAT 代理 IP:私网段、随重启变化、非公网可达;对公开仓库泄露面≈0。**建议**:可保留(历史审计记录),或打码为 `<WSL-host-ip>` 以彻底脱敏(可选,非必须) |
| 其余 | `127.0.0.1`(loopback) | 低(无害) | 本地假源/aiosmtpd,正常 |

**未命中**:11 位手机号(uv.lock 命中为哈希误报)、身份证、真实姓名、家庭/办公地址、公网 IP。

## C. 未跟踪敏感文件确认

| 路径 | 磁盘存在 | git 跟踪 | 状态 |
|---|---|---|---|
| `.env`(4.7KB,真实 SMTP 凭据) | ✅ | ❌ 未跟踪 | ✅ `.gitignore` 第 8 行 `.env` 忽略;`git status` 干净 |
| `.omo/` | ✅ | ❌ 未跟踪 | ✅ 已忽略 |
| `.codegraph/`(symlink → ~/.omo/codegraph) | ✅ | ❌ 未跟踪 | ✅ 已忽略 |
| `data/state.json` + `data/digest.html` | ✅ | ❌ 未跟踪 | ✅ 已忽略 |
| `.coverage` | ✅ | ❌ 未跟踪 | ✅ 已忽略 |
| `.pytest_cache/` | ✅ | ❌ 未跟踪 | ✅ 自身含 `.gitignore`(`*`)自忽略,`git status` 干净;**可选**:补入根 `.gitignore` 增强可读性 |
| `.ruff_cache/` | ✅ | ❌ 未跟踪 | ✅ 同上,可选补入 |

验证命令:`git ls-files | grep -E '\.env$|data/|\.omo/|\.codegraph'` → **空**;`git status --short` 仅显示两个 `AGENTS.md`(知识库文档,未含敏感内容,是否入库由编排者决定)。

## D. git 元数据(仅告知,不修改)

| 项目 | 值(打码) | 风险 | 说明 |
|---|---|---|---|
| 作者/提交者(10 个 commit) | `koupw <2577***@qq.com>` | **中(需告知)** | 提交历史公开后,该 QQ 号(2577***)将永久公开且无法通过删除文件移除(需 history rewrite,不建议)。当前本地 `git config user.email = kuper@news_crawler.local`(非 QQ 邮箱),**后续提交不会再携带 QQ 邮箱**,仅既有 10 个 commit 受影响 |
| 首个 commit 的 trailer | `Co-authored-by: Sisyphus <clio-agent@sisyphuslabs.ai>` | 低(无害) | AI 工具账号,非个人身份 |

**告知项**:若介意 QQ 号公开,推送前需决策(接受 / 重建仓库历史 / 新仓库空历史)。审计仅报告,不擅改。

## E. 提交历史扫描(`git log -p --all`)

| 检查项 | 结果 |
|---|---|
| `.env` 是否曾误提交 | ❌ 从未:全历史无 `+SMTP_PASSWORD=<真实值>` 行;仅出现测试值 `SecretStr("t")` 与打码值 |
| 真实授权码(16 位) | ❌ 0 命中;仅占位符与文档示例 |
| `1703069975` 标记串 | ❌ 0 命中 |
| `@qq.com`/`@163.com` 全量 | 仅:git 元数据行(author 邮箱,见 §D)+ 打码 `17***@qq.com`/`15***@163.com` + 占位 `123456789@qq.com`/`yourname@163.com` + `.env.example` 示例 diff |
| 其他真实邮箱 | `clio-agent@sisyphuslabs.ai`(commit trailer,见 §D);无其他 |
| `password`/`smtp_`/`授权码` 上下文 | 全部为文档说明、代码字段、测试代码,无真实值 |

---

## 处理建议汇总

1. **(必做)无** — 无高/中风险项需修复。
2. **(需告知)§D** QQ 作者邮箱将公开:推送前向仓库主确认接受;若不接受,需在推送前重建历史(不在本次审计范围内执行)。
3. **(可选)§B** `qa/e2e-real-sources.md:78` 的 `172.26.128.1` 可打码为 `<WSL-host-ip>`。
4. **(可选)§C** 根 `.gitignore` 追加 `.pytest_cache/` 与 `.ruff_cache/`(当前靠目录内自忽略,功能已等价)。

## 审计命令留档

```bash
git ls-files | grep -E '\.env$|data/|\.omo/|\.codegraph'        # → 空
git log --format='%an <%ae>' | sort -u                          # → §D
git log -p --all | grep -iE 'password|smtp_|授权码|your-16|1703069975|@qq\.com|@163\.com'
git ls-files -z | xargs -0 grep -nE '[A-Za-z0-9]{16}'           # → 仅占位符/示例/测试值
git ls-files -z | xargs -0 grep -noE '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'
git ls-files -z | xargs -0 grep -noE '\b([0-9]{1,3}\.){3}[0-9]{1,3}\b'   # → 127.0.0.1 + 172.26.128.1
git ls-files -z | xargs -0 grep -noE '(1[3-9][0-9])[0-9]{8}\b'  # → 仅 uv.lock 哈希误报
```
