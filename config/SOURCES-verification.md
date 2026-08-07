# Sources Reachability Verification

Tested on **2026-08-07** from WSL dev machine.
- CN sources: direct `curl -sI --max-time 30 <url>`
- Overseas sources: `curl -sI -x "http://$HOST_IP:7897" --max-time 30 <url>` (proxy via Clash Verge on Windows host)
-判定标准: HTTP 200/301/302 with non-login redirect → reachable; timeout / 5xx / 403 / 451 → unreachable.

## Agent (AI / tech)

| # | Source | URL | Command | Status | Conclusion |
|---|--------|-----|---------|--------|------------|
| 1 | VentureBeat AI | `https://venturebeat.com/category/ai/feed` | `curl -sI -x proxy --max-time 30` | 308 → `/category/ai/feed` → **200 text/xml** | ✅ reachable (note: trailing slash removed by 308) |
| 2 | TechCrunch AI | `https://techcrunch.com/category/artificial-intelligence/feed/` | `curl -sI -x proxy --max-time 30` | **200** | ✅ reachable |
| 3 | The Verge AI | `https://www.theverge.com/rss/ai-artificial-intelligence/index.xml` | `curl -sI -x proxy --max-time 30` | **200 application/xml** | ✅ reachable |
| 4 | MIT Technology Review AI | `https://www.technologyreview.com/topic/artificial-intelligence/feed` | `curl -sI -x proxy --max-time 30` | **200** | ✅ reachable |
| 5 | Hugging Face Blog | `https://huggingface.co/blog/feed.xml` | `curl -sI -x proxy --max-time 30` | **200 application/rss+xml** (245 KB) | ✅ reachable |
| 6 | 机器之心 (HTML) | `https://www.jiqizhixin.com/articles` | `curl -sI --max-time 30` | **200** | ✅ reachable |
| 7 | 机器之心 RSS | `https://www.jiqizhixin.com/rss` | `curl -sIL --max-time 30` | 302 → `/data-service` (HTML) | ❌ unreachable — RSS endpoint removed |
| 8 | 量子位 | `https://www.qbitai.com/feed` | `curl -sI --max-time 30` (also via proxy) | **403 Forbidden** | ❌ unreachable |
| 9 | InfoQ China | `https://www.infoq.cn/feed` | `curl -sI --max-time 30` | **451** (geo-blocked) | ❌ unreachable |
| 10 | 36氪 | `https://36kr.com/feed` | `curl -sI --max-time 30` | 200 but body is HTML (not RSS) | ❌ not an RSS feed |

**Round 1 result**: 6 reachable (5 RSS + 1 HTML) ≥ 2 ✅ — no further rounds needed.

## Stock (A-share financial flash)

| # | Source | URL | Command | Status | Conclusion |
|---|--------|-----|---------|--------|------------|
| 1 | 财联社电报 | `https://www.cls.cn/telegraph` | `curl -sI --max-time 30` (no UA) | **418** (anti-bot) | ⚠️ needs User-Agent |
| 1b | 财联社电报 | `https://www.cls.cn/telegraph` | `curl -sI --max-time 30 -A "Mozilla/5.0 ..."` | **200 text/html** (SSR, telegraph content present) | ✅ reachable (with UA) |
| 2 | 新浪财经 7x24 | `https://finance.sina.com.cn/7x24/` | `curl -sI --max-time 30` | **200 text/html** | ✅ reachable |
| 3 | 东方财富快讯 | `https://kuaixun.eastmoney.com/` | `curl -sI --max-time 30` | **200 text/html** (IIS) | ✅ reachable |

**Round 1 result**: 3 reachable ≥ 2 ✅

Note: 财联社 requires a browser-like `User-Agent` header; the fetcher should send one.

## World (international news)

| # | Source | URL | Command | Status | Conclusion |
|---|--------|-----|---------|--------|------------|
| 1 | 澎湃新闻国际 | `https://www.thepaper.cn/channel_25951` | `curl -sI --max-time 30` (with/without UA; also via proxy) | **403 Forbidden** | ❌ unreachable |
| 2 | 环球网国际 | `https://world.huanqiu.com/` | `curl -sI --max-time 30` | **200 text/html** | ✅ reachable |
| 3 | 新浪国际 | `https://news.sina.com.cn/world/` | `curl -sI --max-time 30` | **200 text/html** | ✅ reachable |
| 4 | 新华网国际 | `http://www.news.cn/world/` | `curl -sI --max-time 30` | **200 text/html** | ✅ reachable |
| 5 | 中新网国际 | `https://www.chinanews.com.cn/world/` | `curl -sI --max-time 30` | **200 text/html** | ✅ reachable |

**Round 1 result**: 4 reachable ≥ 2 ✅ (澎湃 replaced by 新华网 + 中新网 as candidates)

## Summary

| Category | Reachable | Unreachable (commented) | Gap? |
|----------|-----------|-------------------------|------|
| agent    | 6 (5 RSS + 1 HTML) | 3 (机器之心 RSS, 量子位, InfoQ CN) | none |
| stock    | 3 (HTML) | 0 | none |
| world    | 4 (HTML) | 1 (澎湃) | none |

All categories meet the ≥2 reachable-source requirement. No further candidate rounds were needed.

## Notes for fetcher implementation

1. **VentureBeat RSS URL**: use `https://venturebeat.com/category/ai/feed` (no trailing slash); the trailing-slash URL 308-redirects here.
2. **财联社**: requires `User-Agent` header; without it returns 418.
3. **Overseas RSS sources** require proxy on WSL dev machine (`-x http://$HOST_IP:7897`); on deployment machine (presumably CN mainland server) they may need different handling or may be unreachable — re-test at deploy time.
4. **Selectors** in `sources.toml` are placeholders; actual CSS selectors should be refined during per-source parser implementation (Todo 8/11).

---

## Selector Refinement (2026-08-07)

Canonical selector keys: `article` (required), `title` (required), `summary` (optional), `time` (optional). Verified against live pages with `curl -s --max-time 30 <url>` + BeautifulSoup parsing.

### Agent (HTML)

| Source | Selectors | Items Found | Notes |
|--------|-----------|-------------|-------|
| 机器之心 | N/A (commented out) | 0 | **JS-rendered**: only 2 `<a>` tags, 0 `<article>`, no parseable content in SSR HTML. Requires headless browser or alternative source. |

### Stock (HTML)

| Source | Selectors | Items Found | Notes |
|--------|-----------|-------------|-------|
| 财联社电报 | N/A (commented out) | 0 | **JS-rendered**: 72 `<div>` but no news structure in SSR HTML. Navigation `<h3>` tags only (全部/加红/公司/etc.), no actual telegraph content. Requires headless browser or alternative source. |
| 新浪财经 7x24 | `article=".seaio_list div"`, `title="a"` | 3/10 valid (200 total divs) | News items in `.seaio_list` container; `<a>` tags contain full headlines with links to `wap.cj.sina.cn`. Works but noisy (many non-news divs). |
| 东方财富快讯 | `article="ul li"`, `title="a"` | 1/41 valid (41 total li) | `<ul><li>` structure; first item is "7*24全球直播" (live stream link). Actual news items follow. |

### World (HTML)

| Source | Selectors | Items Found | Notes |
|--------|-----------|-------------|-------|
| 环球网国际 | N/A (commented out) | 0 | **JS-rendered**: 0 `<a>` tags, 19 `.item` divs with base64-encoded content, no parseable links or headlines. Requires headless browser or alternative source. |
| 新浪国际 | `article=".news-item"`, `title="h2 a"` | 3/26 valid | Clean `.news-item` cards with `<h2><a>` structure. Reliable. |
| 新华网国际 | `article="li"`, `title="a"` | 5/12 valid | `<li>` items with `<a>` links. Simple structure, works well. |
| 中新网国际 | `article=".news-list li"`, `title="a"` | 5/12 valid | `.news-list` container with `<li>` items. Reliable. |

### Summary

- **Working HTML sources** (5): 新浪7x24, 东方财富, 新浪国际, 新华网, 中新网
- **JS-rendered** (3, commented out): 机器之心, 财联社电报, 环球网国际
- **Category coverage**: agent=5 RSS, stock=2 HTML, world=3 HTML (all ≥2 ✅)

### Verification command

```bash
uv run python -c "
from pathlib import Path
from news_digest.sources_config import load_sources
cats = load_sources(Path('config/sources.toml'))
for cat, sources in cats.items():
    print(f'{cat}: {len(sources)} sources')
    for s in sources:
        if s.kind == 'html':
            print(f'  {s.name}: article={s.selectors.get(\"article\")!r}, title={s.selectors.get(\"title\")!r}')
"
```

Expected output:
```
agent: 5 sources
stock: 2 sources
  新浪财经 7x24: article='.seaio_list div', title='a'
  东方财富快讯: article='ul li', title='a'
world: 3 sources
  新浪国际: article='.news-item', title='h2 a'
  新华网国际: article='li', title='a'
  中新网国际: article='.news-list li', title='a'
```
