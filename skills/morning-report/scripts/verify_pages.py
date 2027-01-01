#!/usr/bin/env python3
"""morning-report 原文核验与终稿自检（替代旧 verify-*.mjs / morning-news-verify.sh / tab-guard.mjs）。

两个子命令：

1) check-urls —— 用隔离的无头 Chrome（Playwright channel=chrome，独立 context，finally 关闭）
   并发打开候选原文页，提取：
     HTTP 状态、最终 URL、<title>/og:title、JSON-LD datePublished、meta 发布时间、<time>、
     V2EX 发布者与帖子时间、正文文本摘录（最多 3500 字）、发布时间距现在小时数、跨天 URL 命中。
   输出结构化证据包 JSON（供 LLM 只依据已见正文写摘要）+ 终端紧凑摘要表。
   验证通过的条目写入缓存（默认 6h 有效），后续 verify-md --check-links 直接复用真实核验结果。

   注意：本脚本绝不连接用户的共享浏览器 CDP 端口，绝不关闭任何非本次创建的页面，无需 tab-guard。

2) verify-md —— 对生成的 Markdown 早报做确定性检查（不依赖模型自觉）：
     frontmatter 字段与值域、完整 date 时间戳不晚于当前时刻、slug/series/文件名一致、
     恰好两个「第X部分」H2、无 H1、条目三要素（来源/原文/摘要）、V2EX 必有发布者、
     隐私禁词（合并 hugo-writer §7 与部署门禁）、无裸 URL、无内部 # 锚点（保护公众号跨发）、
     摘要长度与零加粗堆砌、AI 套话黑名单、各部分条数与来源多样性、单域名占比上限、
     标题事件近似去重、主体实体集中度上限、跨文件（当日两份早报之间）URL 不重复、
     历史早报跨天 URL 不重复；加 --check-links 时复核所有原文链接可达且时间/标题匹配。

退出码：0 = 全部通过（warning 不阻断）；1 = 存在 fatal 错误。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    TZ_CN, build_history_url_index, curl_get, domain_of, extract_item_urls,
    fmt_bj_min, iso_cn, norm_url, now_cn, parse_datetime, parse_frontmatter_dict,
    quote_yaml, repo_root, runtime_dir, slug_key, split_frontmatter,
)

CN_DOMAINS = {
    "qbitai.com", "ithome.com", "36kr.com", "jiqizhixin.com", "v2ex.com",
    "blocktempo.com", "panewslab.com", "wallstreetcn.com", "eastmoney.com",
    "ftchinese.com", "sina.com.cn", "huxiu.com", "ifanr.com", "sohu.com",
    "163.com", "qq.com", "cls.cn", "yicai.com", "thepaper.cn", "caixin.com",
    "chaincatcher.com", "odaily.news",
}

# 隐私与抓取痕迹禁词（大小写敏感的单独处理；默认大小写不敏感精确子串）
PRIVACY_BANS = [
    "/Volumes/mini_matrix", "/Users/matrix", "/Users/damon", "/Volumes/damon",
    "/tmp/", ".workbuddy", ".openclaw", "openclaw",
    "CDP", "Chrome DevTools", "Puppeteer", "Playwright", "Headless Chrome", "Selenium", "WebDriver",
    "9222", "9224", "remote-debugging", "PID ", "HTTP HEAD",
    "api.coingecko.com", "coingecko.com/api", "simple/price", "CoinGecko API",
    "API 接口", "接口返回", "原始 JSON", "原始JSON", "原始响应", "原始 body",
    "og:description", "datePublished", "lastmod", "sitemap",
    "备用数据", "双源比对", "缓存延迟", "限流", "反爬", "绕过验证", "绕过 Cloudflare",
    "抓取", "采集脚本", "爬虫",
    "已逐条", "链接核查清单", "链接核验清单", "核查清单", "核验清单", "已丢弃", "已保留条目",
    "候选池", "已核验", "手写版", "手写兜底",
    "verify.sh", "morning-news-verify", "git push", "飞书", "师父",
    "**数据来源**", "数据来源段", "行情来源：", "*行情来源", "原文链接（",
    "cron", "定时任务 ID", "源冷场",
]

# 输出结构/风格禁词
FORBIDDEN_STRUCTURE = [
    "🦞", "数据来源：", "数据来源: ", "**原文链接", "example.com", "$00,000", "TODO", "待补充",
]

AI_CLICHES = [
    "未来可期", "重大利好", "或将引领", "新纪元", "这句话的分量", "这句话的分量", "值得玩味",
    "最锋利的地方", "本质上是在卖", "护城河", "时代已经到来", "颠覆一切", "里程碑式的一步",
    "注入了新的活力", "按下加速键",
]

BAD_TAGS = {"新闻", "早报", "快讯", "资讯", "行业动态", "每日", "日报", "晚报", "财经", "市场"}

EXPECTED_SLUGS = {
    "ai": ("ai-morning-news", "AI 新闻早报"),
    "finance": ("financial-morning-news", "财经新闻早报"),
}

JS_EXTRACT = r"""
() => {
  const meta = (sel, attr='content') => {
    const el = document.querySelector(sel);
    return el ? (el.getAttribute(attr) || '').trim() : '';
  };
  const metaAll = (names) => {
    const vals = [];
    for (const n of names) {
      const v = meta(`meta[property="${n}"], meta[name="${n}"]`);
      if (v) vals.push({key: n, val: v});
    }
    return vals;
  };
  // JSON-LD 递归找 datePublished / headline / dateModified
  const jsonldPubs = [];
  const jsonldMods = [];
  const jsonldHeads = [];
  const walkLd = (obj) => {
    if (!obj || typeof obj !== 'object') return;
    if (Array.isArray(obj)) { obj.forEach(walkLd); return; }
    if (obj.datePublished && typeof obj.datePublished === 'string') jsonldPubs.push(obj.datePublished);
    if (obj.dateModified && typeof obj.dateModified === 'string') jsonldMods.push(obj.dateModified);
    if (obj.headline && typeof obj.headline === 'string' && jsonldHeads.length < 3) jsonldHeads.push(obj.headline);
    if (obj['@graph']) walkLd(obj['@graph']);
    if (obj.mainEntity) walkLd(obj.mainEntity);
    if (obj.mainEntityOfPage && typeof obj.mainEntityOfPage === 'object') walkLd(obj.mainEntityOfPage);
  };
  document.querySelectorAll('script[type="application/ld+json"]').forEach(s => {
    try { walkLd(JSON.parse(s.textContent)); } catch (e) {}
  });

  // V2EX 专属：作者与 span[title] 精确时间
  const v2exAuthors = [...document.querySelectorAll('.topic_info a[href^="/member/"], .header a[href^="/member/"]')]
    .map(a => (a.textContent || '').trim()).filter(Boolean);
  const v2exTimes = [...document.querySelectorAll('.topic_info span[title], .topic_info [title]')]
    .map(s => s.getAttribute('title') || '').filter(Boolean);

  const timeEls = [...document.querySelectorAll('time[datetime], relative-time[datetime]')]
    .slice(0, 5).map(t => t.getAttribute('datetime') || '');

  // HN 时间（span.age 的 title 属性形如 2026-12-29T07:17:37 或带 epoch）
  const ageTitles = [...document.querySelectorAll('span.age[title], span[title]')]
    .map(s => s.getAttribute('title') || '')
    .filter(v => /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(v)).slice(0, 4);

  // HN 首帖作者与标题链接
  const hnUsers = [...document.querySelectorAll('.fatitem a[href^="user?id="], a[href^="user?id="]')]
    .map(a => (a.textContent || '').trim()).filter(Boolean).slice(0, 3);
  const titleLinkEl = document.querySelector('.fatitem .titleline > a, .titleline > a, .storylink');
  const hnStoryTitle = titleLinkEl ? (titleLinkEl.textContent || '').trim() : '';
  const hnStoryHref = titleLinkEl ? (titleLinkEl.getAttribute('href') || '') : '';

  // 正文提取：优先 article / 常见正文容器 / 站点正文容器 / HN 首楼
  const selectors = [
    '.article-body', '.story-body', '.article__body', '[class*="article-body"]', '.prose',
    'article', '.article-content', '.post-content', '.entry-content', '.article__content',
    '.post_content', '#post_content', '#paragraph', '.content-text', '.article-text',
    '.topic_content', '.markdown-body', '.toptext', '#article_content', 'main', 'body'
  ];
  let container = null;
  for (const sel of selectors) {
    const els = [...document.querySelectorAll(sel)];
    if (els.length) {
      els.sort((a, b) => (b.innerText || '').length - (a.innerText || '').length);
      if (((els[0].innerText || '').length) > 200) { container = els[0]; break; }
    }
  }
  if (!container) container = document.body;
  const junkRe = /^(Copyright|版权所有|免责声明|Cookie|订阅|关注我们|推荐阅读|相关阅读|责任编辑)|PREDICT|Markets via Jupiter|Loading this article|Never miss a beat|By signing-up/i;
  const ps = [...container.querySelectorAll('p')]
    .map(p => (p.innerText || '').trim())
    .filter(t => t.length >= 25 && !junkRe.test(t));
  const allInner = (container.innerText || '').split('\n').filter(l => !junkRe.test(l)).join('\n');
  let bodyText = ps.join('\n');
  if (container && bodyText.length < (container.innerText || '').length * 0.55) {
    bodyText = allInner.trim();
  }
  if (bodyText.length < 200 && container) bodyText = allInner.trim();
  bodyText = bodyText.replace(/\n{3,}/g, '\n\n').slice(0, 3500);

  // 信息栏文本（IT之家 .info 含 YYYY/MM/DD HH:MM:SS、一般文章 meta 栏含发布时间与作者）
  const infoTexts = [...document.querySelectorAll('.info, .post-info, .article-info, .meta, .byline, #pubDate')]
    .slice(0, 3).map(e => (e.innerText || '').trim()).filter(t => t.length < 300);

  return {
    title: document.title || '',
    ogTitle: meta('meta[property="og:title"]'),
    ogDesc: meta('meta[property="og:description"]'),
    metaAuthor: meta('meta[name="author"]'),
    canonical: meta('link[rel="canonical"]', 'href'),
    jsonldPubs, jsonldMods, jsonldHeads,
    metaTimes: metaAll(['article:published_time', 'og:published_time', 'publishdate', 'publish_date', 'pubdate', 'sailthru.date', 'parsely-pub-date', 'weibo:article:create_at', 'date', 'lastmod', 'article:modified_time']),
    timeEls, ageTitles, hnUsers, hnStoryTitle, hnStoryHref, infoTexts,
    v2exAuthors, v2exTimes,
    h1: (document.querySelector('h1') && document.querySelector('h1').innerText || '').trim().slice(0, 200),
    bodyText,
    bodyLen: bodyText.length,
    aCount: document.querySelectorAll('a').length,
  };
}
"""

BLOCK_TITLE_RE = re.compile(
    r"(Just a moment|Attention Required|Access denied|Security Check|Error 1020|"
    r"验证您是真人|安全验证|人机验证|Access to this page has been denied|Please enable JavaScript)",
    re.I,
)


def _cache_path() -> Path:
    return runtime_dir() / "verified-cache.json"


def load_cache() -> dict:
    p = _cache_path()
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_cache(cache: dict) -> None:
    # 只保留最近 7 天记录，防止无限膨胀
    now_ts = time.time()
    pruned = {k: v for k, v in cache.items() if now_ts - v.get("checked_at", 0) < 7 * 86400}
    _cache_path().write_text(json.dumps(pruned, ensure_ascii=False, indent=1), encoding="utf-8")


X_STATUS_RE = re.compile(
    r"^https?://(?:www\.)?x\.com/(?=[A-Za-z0-9_]{1,15}/status/)([A-Za-z0-9_]{1,15})/status/(\d{15,25})(?:[/?#].*)?$",
    re.I,
)
X_ALLOWED_PINNED = {"thsottiaux", "codexresets_"}
X_RESET_KEYWORDS = ("reset", "quota", "limit", "额度", "重置", "配额", "恢复")
X_TWITTER_EPOCH_MS = 1288834974657
# 第三部分（X 平台 AI 热帖）浏览量自适应阈值：从 100 万起逐档递减，取第一个能凑满 20 条的档位
X_VIEW_LADDER = [1_000_000, 900_000, 800_000, 700_000, 600_000, 500_000, 400_000, 300_000]
X_MIN_ITEMS_FALLBACK = 8  # 连 30 万档都凑不满 20 条时的兜底最少条数（须加精简说明）


def extract_x_status(url: str) -> tuple[str | None, str | None]:
    """解析 x.com/<handle>/status/<id>，返回 (handle, tweet_id)；非 X 原帖返回 (None, None)。"""
    m = X_STATUS_RE.match((url or "").strip())
    if not m:
        return None, None
    return m.group(1), m.group(2)


def x_snowflake_cn(tweet_id: str | int) -> datetime | None:
    """由 X 帖子 ID（雪花时间戳）换算北京时间；非法 ID 返回 None。"""
    try:
        tid = int(tweet_id)
    except (TypeError, ValueError):
        return None
    ms = (tid >> 22) + X_TWITTER_EPOCH_MS
    try:
        return datetime.fromtimestamp(ms / 1000.0, TZ_CN)
    except (OverflowError, OSError, ValueError):
        return None


def lookup_recorded_evidence(url: str) -> dict | None:
    """按 URL 查找 WebFetch/record-manual 录入的证据（先查 7 天缓存，再查当日证据汇总文件）。"""
    nu = norm_url(url)
    ent = load_cache().get(nu)
    if isinstance(ent, dict) and isinstance(ent.get("result"), dict):
        return ent["result"]
    try:
        files = sorted(runtime_dir().glob("webfetch-evidence-*.json"), key=lambda q: q.stat().st_mtime, reverse=True)
    except OSError:
        files = []
    for f in files[:3]:
        try:
            arr = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(arr, list):
            for it in arr:
                if isinstance(it, dict) and norm_url(it.get("url", "")) == nu:
                    return it
    return None


def validate_x_part(items: list[dict], evidence_lookup=None) -> tuple[list[str], list[str], list[dict]]:
    """第三部分（X 平台 AI 热帖）确定性校验：链接形态、作者一致、热度证据、置顶 Tibo、浏览量降序、账号数。

    返回 (fatal, warn, heat_rows)。heat_rows 每项 {index, author, views, url}。
    """
    fatal: list[str] = []
    warn: list[str] = []
    heat_rows: list[dict] = []
    lookup = evidence_lookup or lookup_recorded_evidence
    label = "第三部分"
    floor = None
    floor_count = 0
    handles: list[str] = []
    for it in items:
        where = f"{label} 第{it.get('index')}条《{(it.get('title') or '')[:30]}》"
        url = it.get("url") or ""
        handle, tid = extract_x_status(url)
        if not handle or not tid:
            if domain_of(url) in ("x.com", "twitter.com"):
                fatal.append(f"{where}: 链接须为 x.com/<handle>/status/<id> 形态的原帖地址，实际 {url}")
            continue
        handles.append(handle.lower())
        author = (it.get("author") or "").strip()
        if not author:
            fatal.append(f"{where}: 缺少 `发布者: @{handle}` 字段")
        elif author.lstrip("@").lower() != handle.lower():
            fatal.append(f"{where}: 发布者 {author} 与链接 handle @{handle} 不一致（须以帖子页面实际作者为准）")
        # 雪花时间与证据发布时间一致性
        snow_dt = x_snowflake_cn(tid)
        ev = lookup(url)
        views = None
        if not ev or not ev.get("ok"):
            fatal.append(f"{where}: 未找到该帖的核验证据（须先 WebFetch 核正文并用 record-manual 录入，含 --views）")
        else:
            views = ev.get("x_views")
            if views is None:
                views = (ev.get("x_metrics") or {}).get("views") if isinstance(ev.get("x_metrics"), dict) else None
            if views is None:
                fatal.append(f"{where}: 缺少浏览量热度数据（须用 record-manual --views 录入后重跑）")
            else:
                try:
                    views = int(views)
                except (TypeError, ValueError):
                    views = None
                if views is not None and views <= 0:
                    fatal.append(f"{where}: 浏览量 {views} 无效（必须为正整数）")
                    views = None
            ev_pub, _ = parse_datetime(str(ev.get("published_at") or ""), assume_tz=TZ_CN)
            if snow_dt and ev_pub and abs((ev_pub - snow_dt).total_seconds()) > 300:
                fatal.append(
                    f"{where}: 证据发布时间 {fmt_bj_min(ev_pub)} 与帖子 ID 雪花时间 {fmt_bj_min(snow_dt)} 相差超过 5 分钟，疑似时间/ID 错配"
                )
        heat_rows.append({"index": it.get("index"), "author": handle, "views": views, "url": url})

    if len(items) >= 20:
        uniq = len(set(handles))
        if uniq < 5:
            fatal.append(f"{label}（X 平台 AI 热帖）至少需覆盖 5 个不同 X 账号，当前仅 {uniq} 个")
        # 置顶第一条必须为赛博义父 Tibo 的额度重置/配额动态（24h 内无新帖时允许 @codexresets_ 替代）
        first = items[0]
        fhandle, _ = extract_x_status(first.get("url") or "")
        fh = (fhandle or "").lower()
        if fh not in X_ALLOWED_PINNED:
            fatal.append(
                f"{label} 第1条必须置顶赛博义父 Tibo（@thsottiaux）的 GPT/Codex 额度动态（无新帖时可用 @codexresets_ 替代），实际作者为 @{fhandle or '?'}"
            )
        else:
            probe = " ".join([str(first.get("title") or ""), str(first.get("summary") or "")]).lower()
            if not any(k in probe for k in X_RESET_KEYWORDS):
                fatal.append(f"{label} 第1条（置顶）须为额度重置/配额/恢复动态，当前标题与摘要未体现相关关键词")
        # 第 2 条起须按浏览量非递增排序（热度优先；置顶项不受热度顺序约束）
        ordered = heat_rows[1:]
        for a, b in zip(ordered, ordered[1:]):
            if a["views"] is None or b["views"] is None:
                continue
            if a["views"] < b["views"]:
                fatal.append(
                    f"{label} 第{a['index']}条@{a['author']}（{a['views']} 浏览）低于第{b['index']}条@{b['author']}（{b['views']} 浏览），未按热度降序排列"
                )
        # 自适应阈值：从 100 万逐档递减（90/80/70/60/50/40/30 万），取第一个 ≥20 条的档位
        with_views = [r for r in heat_rows if r["views"] is not None]
        for rung in X_VIEW_LADDER:
            cnt = sum(1 for r in with_views if r["views"] >= rung)
            if cnt >= 20:
                floor, floor_count = rung, cnt
                break
        if floor is None:
            floor = X_VIEW_LADDER[-1]
            floor_count = sum(1 for r in with_views if r["views"] >= floor)
        for row in heat_rows:
            if row["views"] is not None and row["views"] < floor:
                fatal.append(
                    f"{label} 第{row['index']}条@{row['author']} 仅 {row['views']} 次浏览（低于本档 {floor} 硬下限），必须更换为 ≥{floor} 浏览的热帖"
                )
    return fatal, warn, heat_rows, floor


def is_cn_domain(url: str) -> bool:
    d = domain_of(url)
    return any(d == cd or d.endswith("." + cd) for cd in CN_DOMAINS)


async def launch_browser(p):
    """优先系统 Chrome（channel=chrome），失败回退常见 Chrome 可执行路径。"""
    args = ["--disable-blink-features=AutomationControlled"]
    try:
        return await p.chromium.launch(channel="chrome", headless=True, args=args)
    except Exception:
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            "/usr/bin/google-chrome",
            "/usr/bin/chromium",
        ]
        for exe in candidates:
            if Path(exe).is_file():
                try:
                    return await p.chromium.launch(executable_path=exe, headless=True, args=args)
                except Exception:
                    continue
        # 最后尝试 Playwright 自带 chromium（若用户下载过）
        return await p.chromium.launch(headless=True, args=args)


async def check_one_url(browser, url: str, hours: float, hist_used: dict[str, list[str]], sem: asyncio.Semaphore, use_cache: bool = True, cache: dict | None = None) -> dict:
    nu = norm_url(url)
    now_ts = time.time()
    if cache is not None and use_cache and nu in cache:
        ent = cache[nu]
        age = now_ts - ent.get("checked_at", 0)
        status = ent.get("result", {}).get("status")
        ttl = 6 * 3600 if status == "ok" else (24 * 3600 if status in ("out_of_window", "http_error") else 0)
        if ttl and age < ttl:
            res = dict(ent["result"])
            res["from_cache"] = True
            # 仍然重新比对历史黑名单（历史可能在本次会话里新增）
            prev_files = [f for f in hist_used.get(nu, [])]
            if prev_files:
                res["ok"] = False
                res["status"] = "cross_day_duplicate"
                res.setdefault("reasons", []).append(f"历史早报已引用同链接: {prev_files[:3]}")
            return res

    async with sem:
        result = await _fetch_and_eval(browser, url, hours)
        result["from_cache"] = False
        # 写入缓存（瞬时网络错误不写，下次可重试）
        if cache is not None and result["status"] not in ("network_error", "exception"):
            cache[nu] = {"checked_at": now_ts, "result": result}
        return result


UTC_NAIVE_DOMAINS = {"news.ycombinator.com"}


def naive_tz_for(url: str):
    d = domain_of(url)
    if d in UTC_NAIVE_DOMAINS:
        return timezone.utc
    return TZ_CN if is_cn_domain(url) else timezone.utc


async def _fetch_and_eval(browser, url: str, hours: float) -> dict:
    now = now_cn()
    base = {
        "url": url, "norm_url": norm_url(url), "domain": domain_of(url),
        "checked_at_iso": iso_cn(now), "ok": False, "status": "unknown", "reasons": [],
        "http_status": 0, "final_url": url, "page_title": "", "html_title": "", "og_desc": "",
        "h1": "", "body_text": "", "body_len": 0, "published_at": "", "published_raw": "",
        "time_source": "", "time_tz_assumed": False, "time_candidates_preview": [],
        "authors": [], "author": "", "age_hours": None, "in_window": False,
        "is_list_page": False, "from_cache": False, "verified_via": "playwright",
    }
    sem_lock = None

    async def _attempt(proxy_server: str | None) -> dict:
        ctx = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            locale="zh-CN" if is_cn_domain(url) else "en-US",
            viewport={"width": 1366, "height": 900},
            proxy={"server": proxy_server} if proxy_server else None,
        )
        try:
            page = await ctx.new_page()

            async def _handle_route(route):
                if route.request.resource_type == "media":
                    await route.abort()
                else:
                    await route.continue_()
            await page.route("**/*", _handle_route)

            resp = await page.goto(url, wait_until="domcontentloaded", timeout=25000)
            status = resp.status if resp is not None else 0

            # 按信号智能等待：就绪立即走；SPA 最多等 9s；Cloudflare 验证页最多等 2.5s（实测不会自动放行，早转 WebFetch）
            data = None
            elapsed_ms = 0
            deadline_ms = 9500
            data = await page.evaluate(JS_EXTRACT)
            if BLOCK_TITLE_RE.search(data["title"]) or "正在进行安全验证" in data["bodyText"][:120]:
                await page.wait_for_timeout(2200)
                data = await page.evaluate(JS_EXTRACT)
            else:
                while elapsed_ms < deadline_ms:
                    t_clean = data["title"]
                    has_time_signal = bool(
                        data["jsonldPubs"]
                        or any(m["val"] for m in data["metaTimes"] if m["key"] not in ("lastmod", "article:modified_time"))
                        or data["timeEls"]
                        or data["ageTitles"]
                        or data["infoTexts"]
                    )
                    is_spa_shell = len(t_clean) < 8 and data["bodyLen"] < 1200
                    is_loading_stub = "Loading this article" in (data["bodyText"] or "") or "正在进行安全验证" in (data["bodyText"] or "")[:100]
                    if has_time_signal and not is_spa_shell and not is_loading_stub and data["bodyLen"] >= 350:
                        break
                    if data["bodyLen"] >= 1500 and not is_spa_shell and not is_loading_stub and data["h1"]:
                        break
                    await page.wait_for_timeout(600)
                    elapsed_ms += 600
                    data = await page.evaluate(JS_EXTRACT)
            final_url = page.url
            return {"http_status": status, "final_url": final_url, "dom": data, "error": None}
        finally:
            await ctx.close()

    info = None
    last_err = None
    for proxy_try in [None, os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")]:
        if proxy_try is not None and last_err is not None and "ERR_" not in str(last_err) and "Timeout" not in str(last_err):
            break
        try:
            info = await _attempt(proxy_try)
            if info["http_status"] and info["http_status"] < 500 and info["dom"]["bodyLen"] > 0:
                break
            last_err = f"http_{info['http_status']}"
        except Exception as e:
            last_err = f"{type(e).__name__}: {str(e)[:180]}"

    if info is None:
        base["status"] = "network_error"
        base["reasons"].append(f"页面打开失败: {last_err}")
        return base

    dom = info["dom"]
    status = info["http_status"]
    is_hn = "news.ycombinator.com" in info["final_url"]
    page_title = (dom["hnStoryTitle"] if is_hn and dom["hnStoryTitle"] else (dom["ogTitle"] or dom["title"])).strip()
    base["http_status"] = status
    base["final_url"] = info["final_url"]
    base["page_title"] = page_title
    base["html_title"] = dom["title"]
    base["og_desc"] = dom["ogDesc"]
    base["h1"] = dom["h1"]
    base["body_text"] = dom["bodyText"]
    base["body_len"] = dom["bodyLen"]
    if is_hn and dom.get("hnStoryHref") and dom["hnStoryHref"].startswith("http"):
        base["external_story_url"] = dom["hnStoryHref"]

    if status in (404, 410) or status >= 500:
        base["status"] = "http_error"
        base["reasons"].append(f"HTTP {status}")
        return base

    combined_head = f"{dom['title']} {dom['h1']}"
    if BLOCK_TITLE_RE.search(combined_head) or "正在进行安全验证" in (dom["bodyText"] or "")[:150] or (status in (401, 403, 429) and dom["bodyLen"] < 1500):
        base["status"] = "blocked"
        base["reasons"].append(f"反爬/安全验证拦截 (HTTP {status})。请用 WebFetch 打开该 URL 核验后用 record-manual 录入证据，或换用其他来源")
        return base

    # 收集发布时间候选（按可信度排序）
    time_candidates: list[tuple[str, str, object]] = []
    tz = naive_tz_for(url)

    def add_cand(label: str, raw: str | None, tz_arg: timezone):
        if not raw:
            return
        cleaned = str(raw).strip().split()[0] if label.startswith("hn.") and " " in str(raw) else str(raw).strip()
        dt, assumed = parse_datetime(cleaned, assume_tz=tz_arg)
        if dt is not None:
            time_candidates.append((label, fmt_bj_min(dt), (dt, raw, assumed)))

    for raw in dom["jsonldPubs"][:3]:
        add_cand("jsonld.datePublished", raw, tz)
    for mt in dom["metaTimes"]:
        if mt["key"] not in ("lastmod", "article:modified_time"):
            add_cand(f"meta.{mt['key']}", mt["val"], tz)
    for raw in dom["v2exTimes"][:3]:
        add_cand("v2ex.time_title", raw, TZ_CN)
    for raw in dom["ageTitles"][:3]:
        add_cand("hn.age_title", raw, timezone.utc if is_hn else tz)
    for raw in dom["timeEls"][:3]:
        # GitHub relative-time 可能是 commit 时间，排后并单独标注
        add_cand("time[datetime]", raw, tz)
    # 正文信息栏日期（如 IT之家 .info 的 2026/12/29 14:21:07）
    for info_t in dom.get("infoTexts", [])[:3]:
        m_dt = re.search(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2}(?::\d{2})?", info_t)
        if m_dt:
            add_cand("info_bar_date", m_dt.group(0), TZ_CN if is_cn_domain(url) else tz)

    chosen = time_candidates[0] if time_candidates else None
    pub_dt = chosen[2][0] if chosen else None
    pub_assumed = chosen[2][2] if chosen else None

    # 首选候选超过 72h 时，看是否有其它候选落在 24h 窗口（避免把页脚推荐旧文时间当正文时间）
    if pub_dt is not None:
        age0 = (now - pub_dt).total_seconds() / 3600.0
        if age0 > 72:
            for label, _, (dt_c, raw_c, ass_c) in time_candidates[1:]:
                age_c = (now - dt_c).total_seconds() / 3600.0
                if -1.0 <= age_c <= hours:
                    chosen = (label, fmt_bj_min(dt_c), (dt_c, raw_c, ass_c))
                    pub_dt, pub_assumed = dt_c, ass_c
                    break

    base["published_at"] = chosen[1] if chosen else ""
    base["published_raw"] = chosen[2][1] if chosen else ""
    base["time_source"] = chosen[0] if chosen else ""
    base["time_tz_assumed"] = pub_assumed
    base["time_candidates_preview"] = [{"source": l, "bj_time": b} for l, b, _ in time_candidates[:5]]

    authors: list[str] = []
    if is_hn and dom.get("hnUsers"):
        authors = list(dict.fromkeys(dom["hnUsers"]))
    elif dom["v2exAuthors"]:
        authors = list(dict.fromkeys(dom["v2exAuthors"]))
    elif dom["metaAuthor"]:
        authors = [dom["metaAuthor"]]
    base["authors"] = authors[:3]
    base["author"] = authors[0] if authors else ""

    reasons: list[str] = []
    # GitHub 仓库主页：README 属于长期迭代文档，最新 commit 时间不等于发布日期，不可当 24h 新闻原文页
    is_repo_home = bool(re.search(r"^https?://(www\.)?github\.com/[^/]+/[^/]+/?$", info["final_url"]))
    if is_repo_home:
        reasons.append("GitHub 仓库主页非文章页（最新 commit 时间不代表项目发布时间）；Show HN 项目请改用其 HN 讨论帖页 URL 作为原文并核验帖子时间")

    if is_list_page_url_final(info["final_url"]):
        base["is_list_page"] = True
        reasons.append("最终 URL 为栏目/列表/标签页而非文章页")

    if pub_dt is None:
        age_h = None
        in_window = False
        if not is_repo_home:
            reasons.append("原文页未找到可确认的发布时间（按铁律丢弃或用 WebFetch/页面人工核时后 record-manual）")
    else:
        age_h = (now - pub_dt).total_seconds() / 3600.0
        in_window = (-1.0 <= age_h <= hours)
        if age_h > hours:
            reasons.append(f"发布时间超出 {hours}h 窗口（已 {age_h:.1f}h，发布于 {base['published_at']}）")
        elif age_h < -1.0:
            reasons.append(f"发布时间异常偏未来（{base['published_at']}，超前 {-age_h:.1f}h）")

    base["age_hours"] = round(age_h, 2) if age_h is not None else None
    base["in_window"] = in_window
    base["pub_epoch"] = pub_dt.timestamp() if pub_dt is not None else None

    if "Loading this article" in (dom["bodyText"] or "") or (dom["bodyLen"] < 200 and not is_hn):
        reasons.append(f"正文未完成加载或可见文本过少（{dom['bodyLen']} 字），请换来源或用 WebFetch 补核后 record-manual")

    base["ok"] = (200 <= status < 400) and (not reasons) and in_window
    if base["ok"]:
        base["status"] = "ok"
    else:
        if base["is_list_page"] or is_repo_home:
            base["status"] = "non_article_page"
        elif any("时间窗口" in r or "超出" in r for r in reasons):
            base["status"] = "out_of_window"
        elif pub_dt is None:
            base["status"] = "no_pub_time"
        else:
            base["status"] = "content_mismatch"
    return base


def is_list_page_url_final(url: str) -> bool:
    from discover import is_list_page_url
    p = urlsplit(url)
    path = p.path or "/"
    if path in ("/", ""):
        return True
    # 首页无路径时 is_list_page_url 为 True；频道页如 /ai /news /markets /technology
    return is_list_page_url(url)


def check_urls_batch(
    urls: list[str], hours: float = 24.0, target_date: str | None = None,
    concurrency: int = 5, use_cache: bool = True,
) -> list[dict]:
    from playwright.async_api import async_playwright

    target_date = target_date or now_cn().strftime("%Y-%m-%d")
    hist = build_history_url_index()
    hist_used: dict[str, list[str]] = {}
    for u, fnames in hist.items():
        other = [f for f in fnames if target_date not in f]
        if other:
            hist_used[u] = other

    # 保留输入顺序、去重
    seen = set()
    ordered_urls = []
    for u in urls:
        nu = norm_url(u)
        if nu and nu not in seen:
            seen.add(nu)
            ordered_urls.append(u.strip())

    cache = load_cache() if use_cache else {}

    async def runner() -> list[dict]:
        sem = asyncio.Semaphore(concurrency)
        async with async_playwright() as p:
            browser = await launch_browser(p)
            try:
                results = await asyncio.gather(*[
                    check_one_url(browser, u, hours, hist_used, sem, use_cache=use_cache, cache=cache)
                    for u in ordered_urls
                ])
            finally:
                await browser.close()
        return list(results)

    results = asyncio.run(runner())
    # 标注跨天历史 URL 复用
    for r in results:
        prev = [f for f in hist_used.get(r["norm_url"], [])]
        r["cross_day_files"] = prev[:5]
        if prev:
            r["ok"] = False
            if r["status"] == "ok":
                r["status"] = "cross_day_duplicate"
            r["reasons"] = list(dict.fromkeys(r["reasons"] + [f"历史早报已发过同链接: {prev[:2]}"]))

    save_cache(cache)
    return results


# ========================= verify-md 终稿确定性 QA =========================

def _banned_hits(text: str, words: list[str]) -> list[str]:
    low = text.lower()
    hits = []
    for w in words:
        if w.lower() in low:
            hits.append(w)
    return sorted(set(hits))


def _jaccard_tokens(a: str, b: str) -> float:
    from discover import title_tokens
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def parse_news_items(body: str, expected_parts: int = 2) -> tuple[list[dict], list[str]]:
    """把正文解析为（各部分条目列表、全局结构问题列表）。

    默认 2 个部分（第一部分、第二部分）；AI 新闻早报自 2026-12-31 起为 3 个部分
    （第三部分为「X 平台 AI 热帖」20 条）。
    """
    h2_matches = list(re.finditer(r"(?m)^##\s+(.+?)\s*$", body))
    issues: list[str] = []
    cn_nums = ["一", "二", "三", "四", "五"]
    if len(h2_matches) != expected_parts:
        expect_desc = "、".join(f"第{cn_nums[i]}部分" for i in range(expected_parts))
        issues.append(f"正文必须恰好有 {expected_parts} 个二级标题（{expect_desc}），实际 {len(h2_matches)} 个: {[m.group(1) for m in h2_matches]}")

    parts: list[list[dict]] = [[] for _ in range(expected_parts)]
    part_spans: list[tuple[int, int]] = []
    for i, m in enumerate(h2_matches[:expected_parts]):
        end = h2_matches[i + 1].start() if i + 1 < len(h2_matches) else len(body)
        part_spans.append((m.end(), end))
        head_txt = m.group(1)
        expected_cn = cn_nums[i] if i < len(cn_nums) else str(i + 1)
        if f"第{expected_cn}部分" not in head_txt:
            issues.append(f"第 {i+1} 个 H2 应以「第{expected_cn}部分」开头，实际为「{head_txt}」")

    for pidx, (start, end) in enumerate(part_spans):
        seg = body[start:end]
        h3s = list(re.finditer(r"(?m)^###\s+(.+?)\s*$", seg))
        for j, h in enumerate(h3s):
            bstart = h.end()
            bend = h3s[j + 1].start() if j + 1 < len(h3s) else len(seg)
            block = seg[bstart:bend]
            items_idx = len(parts[pidx])
            item = {
                "part": pidx + 1,
                "index": items_idx + 1,
                "title": h.group(1).strip(),
                "raw_block": block.strip(),
            }
            src_m = re.search(r"(?m)^\s*来源\s*[:：]\s*(.+?)\s*$", block)
            item["source"] = src_m.group(1).strip() if src_m else ""
            auth_m = re.search(r"(?m)^\s*发布者\s*[:：]\s*(.+?)\s*$", block)
            item["author"] = auth_m.group(1).strip() if auth_m else ""
            urls = re.findall(r"\[原文\]\((https?://[^)\s]+)\)", block)
            item["urls"] = urls
            item["url"] = urls[0] if urls else ""
            sum_m = re.search(r"(?m)^\s*摘要\s*[:：]\s*(.+?)\s*$", block)
            # 摘要若跨行（不以字段名或标题开头的续行），合并后续非空非字段行
            summary = sum_m.group(1).strip() if sum_m else ""
            if sum_m:
                after = block[sum_m.end():]
                cont = []
                for ln in after.splitlines():
                    s = ln.strip()
                    if not s:
                        if cont:
                            break
                        continue
                    if re.match(r"^(来源|发布者|原文|标签|摘要)\s*[:：]", s) or s.startswith("#"):
                        break
                    cont.append(s)
                if cont:
                    summary = summary + " " + " ".join(cont)
            item["summary"] = summary
            parts[pidx].append(item)

    return parts, issues


def verify_markdown_file(path: Path, target_date: str | None = None, check_diversity: bool = True, evidence_lookup=None) -> dict:
    fatal: list[str] = []
    warn: list[str] = []
    text = path.read_text(encoding="utf-8")

    try:
        fm_raw, body = split_frontmatter(text)
    except ValueError as e:
        return {"file": str(path), "ok": False, "fatal": [str(e)], "warn": [], "item_count": 0, "part_counts": [0, 0], "urls": []}

    fm = parse_frontmatter_dict(fm_raw)

    # 识别是哪一类早报
    slug = str(fm.get("slug") or "")
    fname_stem = path.stem
    kind = None
    if slug.startswith("ai-morning-news-") or fname_stem.startswith("ai-morning-news-"):
        kind = "ai"
    elif slug.startswith("financial-morning-news-") or fname_stem.startswith("financial-morning-news-"):
        kind = "finance"

    date_m = re.search(r"\d{4}-\d{2}-\d{2}", slug or fname_stem)
    slug_date = date_m.group(0) if date_m else (target_date or now_cn().strftime("%Y-%m-%d"))
    # AI 新闻早报自 2026-12-31 起固定为三部分：产业要闻 + 副业独立开发 + X 平台 AI 热帖（20 条）
    expected_parts = 3 if (kind == "ai" and slug_date >= "2026-12-31") else 2
    if kind is None:
        fatal.append(f"无法识别早报类别（slug={slug!r} 或文件名={fname_stem}），应为 ai-morning-news- 或 financial-morning-news- 前缀")
    else:
        prefix, title_prefix = EXPECTED_SLUGS[kind]
        expected_slug = f"{prefix}-{slug_date}"
        if slug != expected_slug:
            fatal.append(f"slug 必须为 {expected_slug}，实际 {slug!r}")
        if fname_stem != slug:
            fatal.append(f"文件名必须与 slug 一致（{slug}.md），实际文件名 {path.name}")
        expected_title = f"{title_prefix} {slug_date}"
        if str(fm.get("title") or "") != expected_title:
            fatal.append(f"title 固定为 {expected_title!r}（简洁带日期，正文头条由模板自动摘取，禁止塞 100 字长标题），实际 {fm.get('title')!r}")
        if str(fm.get("series") or "") != prefix:
            fatal.append(f"series 必须为 {prefix!r}，实际 {fm.get('series')!r}")
        tdate = target_date or slug_date
        if slug_date != tdate:
            warn.append(f"slug 日期 {slug_date} 与目标日期 {tdate} 不同")

    # date 完整时间戳与「不晚于当前时刻」硬检查（旧 verify.sh 只比日期字符串，漏掉同日晚间未来时间）
    date_val = str(fm.get("date") or "")
    if not re.search(r'^date:\s*"', fm_raw, re.M):
        warn.append("建议 date 用双引号包裹（如 date: \"2026-12-29T07:55:00+08:00\"）")
    dt, _ = parse_datetime(date_val, assume_tz=TZ_CN)
    if dt is None:
        fatal.append(f"date 无法解析为完整 ISO 时间戳: {date_val!r}（必须含 YYYY-MM-DDTHH:MM:SS+08:00）")
    else:
        now = now_cn()
        diff_min = (now - dt).total_seconds() / 60.0
        if dt > now:
            fatal.append(f"date 是未来时间（{date_val} 晚于当前 {iso_cn(now)}），Hugo 生产构建会整篇排除该页面！")
        elif diff_min > 180:
            fatal.append(f"date 距现在已超过 180 分钟（{diff_min:.0f} 分钟前），会影响当日排序；发布前用 publish.py 自动刷新为当前-5分钟")

    if fm.get("draft") is not False:
        fatal.append("draft 必须为 false（布尔值）")
    if fm.get("hiddenFromHomePage") is not True:
        fatal.append("hiddenFromHomePage 必须为 true（布尔值）")
    if fm.get("categories") != ["行业快讯"]:
        fatal.append(f"categories 必须为单行数组 ['行业快讯']，实际 {fm.get('categories')!r}")

    desc = str(fm.get("description") or "")
    if any(ch in desc for ch in ("http://", "https://", "[", "]", "`")):
        fatal.append("description 必须是纯文本，不得含链接或 markdown 符号")
    if not (45 <= len(desc) <= 120):
        fatal.append(f"description 长度须为 50-100 字左右（硬性 45-120 字符），当前 {len(desc)} 字符")
    elif len(desc) > 105:
        warn.append(f"description 当前 {len(desc)} 字符，建议压到 50-100 字")

    tags = fm.get("tags")
    if not isinstance(tags, list) or not (2 <= len(tags) <= 5):
        fatal.append(f"tags 须为 2-5 个精准名词的单行数组，实际 {tags!r}")
    else:
        bad_t = [t for t in tags if t.strip() in BAD_TAGS]
        if bad_t:
            fatal.append(f"tags 含空泛标签 {bad_t}（如新闻/早报/财经/市场），请换成具体公司/技术/资产名词")

    # 正文结构
    if re.search(r"(?m)^#\s+", body):
        fatal.append("正文不得再写 H1（# 标题），页面主标题由 frontmatter title 提供")
    if re.search(r"\]\(#", body):
        fatal.append("正文禁止内部锚点链接 [文本](#...)（会产生 data-linktype 链接，导致公众号跨发报 ret=64562；且全文仅两部分无需内链目录）")

    parts_items, struct_issues = parse_news_items(body, expected_parts=expected_parts)
    for si in struct_issues:
        fatal.append(si)

    # 全文件禁词扫描
    p_hits = _banned_hits(text, PRIVACY_BANS)
    if p_hits:
        fatal.append(f"命中隐私/抓取痕迹/内部流程禁词（hugo-writer §7 铁律）: {p_hits}")
    s_hits = _banned_hits(body, FORBIDDEN_STRUCTURE)
    if s_hits:
        fatal.append(f"命中占位符/废弃模板结构词: {s_hits}")

    # 裸 URL 检查（剔除合法 markdown 链接后不应再出现 http:// 或 https://）
    body_no_links = re.sub(r"\[[^\]]*\]\(https?://[^)]+\)", "", body)
    bare_urls = re.findall(r"https?://[^\s\)\]]+", body_no_links)
    if bare_urls:
        fatal.append(f"正文存在裸 URL（必须用 [原文](url) 格式）: {bare_urls[:3]}")

    part_counts = [len(ps) for ps in parts_items]
    part_names = ["第一部分", "第二部分", "第三部分", "第四部分", "第五部分"]
    all_items = []
    for pidx, items in enumerate(parts_items):
        label = part_names[pidx] if pidx < len(part_names) else f"第{pidx+1}部分"
        is_x_part = (kind == "ai" and pidx == 2)
        if not is_x_part and len(items) < 3:
            fatal.append(f"{label} 仅 {len(items)} 条新闻，低于最低 3 条底线（禁止硬凑，但源枯竭到 <3 条时应暂缓该期并说明）")
        elif len(items) < 5:
            # 精简版检查：文首需有面向读者的精简说明
            head_zone = body[:600]
            if not re.search(r"(精简|高质量候选|公开渠道.*有限|本期篇幅)", head_zone):
                warn.append(f"{label} 为 {len(items)} 条（偏少），若非刻意精选，请在开头用一行「> 精简说明：...」向读者说明今日高质量候选有限")
        for it in items:
            all_items.append(it)
            where = f"{label} 第{it['index']}条《{it['title'][:30]}》"
            if not it["source"]:
                fatal.append(f"{where}: 缺少 `来源: xxx` 字段")
            if len(it["urls"]) != 1 or not it["url"]:
                fatal.append(f"{where}: 必须有且仅有一个 `原文: [原文](url)` 链接（实际 {len(it['urls'])} 个）")
            if is_x_part and it["url"]:
                if domain_of(it["url"]) != "x.com":
                    fatal.append(f"{where}: 第三部分（X 平台 AI 热帖）仅收录 x.com 帖文链接，实际为 {domain_of(it['url'])}")
                else:
                    _xh, _xtid = extract_x_status(it["url"])
                    if not _xh or not _xtid:
                        fatal.append(f"{where}: 第三部分链接须为 x.com/<handle>/status/<id> 原帖地址，实际 {it['url']}")
            s = it["summary"]
            slen = len(s)
            if slen < 45 or slen > 320:
                fatal.append(f"{where}: 摘要长度 {slen} 字不在 45-320 字区间（要求 2-3 句实质信息提炼，约 80-180 字）")
            elif slen > 230:
                warn.append(f"{where}: 摘要 {slen} 字偏长，建议精简到 2-3 句")
            if "**" in s or "__" in s:
                fatal.append(f"{where}: 摘要内禁止堆砌加粗（**...**），用平实文字写清事实与数字")
            if "发布者" in it["raw_block"] and not it["author"]:
                fatal.append(f"{where}: 写了「发布者:」但内容为空")
            if "v2ex.com" in it["url"] and not it["author"]:
                fatal.append(f"{where}: V2EX 帖子必须核验并写明 `发布者: <真实用户名>`")
            # 标题与摘要关键词一致性检查（防标题贴错链接/跑题）：字符 bigram 或英数词至少一类有实质重叠
            clean_t = re.sub(r"^(Show HN|HN)\s*[:：-]\s*", "", it["title"])
            t_big = {clean_t[i:i+2] for i in range(len(clean_t) - 1) if not clean_t[i:i+2].isspace()}
            s_big = {s[i:i+2] for i in range(len(s) - 1) if not s[i:i+2].isspace()}
            t_ascii = set(re.findall(r"[A-Za-z0-9]{2,}", clean_t.lower()))
            s_ascii = set(re.findall(r"[A-Za-z0-9]{2,}", s.lower()))
            if len(t_big & s_big) < 3 and not (t_ascii & s_ascii):
                fatal.append(f"{where}: 标题与摘要几乎无重叠语义（bigram 重叠 {len(t_big & s_big)} 个），疑似标题贴错链接或摘要跑题")
            # 标题长度与格式
            if len(it["title"]) < 8 or len(it["title"]) > 55:
                warn.append(f"{where}: 条目标题长度 {len(it['title'])} 字（建议 12-40 字，含关键主体与数字）")

    # 第三部分（AI 早报 X 平台 AI 热帖）专项校验：作者/链接一致、热度证据、置顶 Tibo、浏览量降序、账号数
    x_heat: list[dict] = []
    x_floor = None
    if kind == "ai" and expected_parts == 3 and len(parts_items) >= 3:
        xf, xw, x_heat, x_floor = validate_x_part(parts_items[2], evidence_lookup=evidence_lookup)
        fatal.extend(xf)
        warn.extend(xw)
        x_items = parts_items[2]
        head_zone = body[:800]
        if x_floor is not None:
            cnt = sum(1 for r in x_heat if r["views"] is not None and r["views"] >= x_floor)
            if len(x_items) < 20:
                fatal.append(
                    f"第三部分按本档 {x_floor} 浏览已核验到 {cnt} 条达标帖，稿内仅 {len(x_items)} 条，须补足至 20 条"
                )
        else:
            cnt30 = sum(1 for r in x_heat if r["views"] is not None and r["views"] >= 300_000)
            if len(x_items) < X_MIN_ITEMS_FALLBACK:
                fatal.append(
                    f"第三部分（X 平台 AI 热帖）≥30 万浏览的核验达标帖仅 {cnt30} 条（低于兜底下限 {X_MIN_ITEMS_FALLBACK} 条），本期应暂缓或降级处理"
                )
            elif len(x_items) < 20:
                if not re.search(r"(精简说明|高质量候选)", head_zone):
                    fatal.append(
                        f"第三部分 仅 {len(x_items)} 条（不足 20 条硬性结构），须在文首加一行「> 精简说明：…共 N 条…」向读者说明"
                    )
                else:
                    warn.append(f"第三部分 本期 {len(x_items)} 条（不足常规 20 条），已在文首加精简说明")

    # 文内重复 URL
    seen_urls: dict[str, str] = {}
    urls_all = []
    for it in all_items:
        u = it["url"]
        if not u:
            continue
        urls_all.append(u)
        nu = norm_url(u)
        if nu in seen_urls:
            fatal.append(f"同一早报内重复引用同一链接: {u}（同时出现在《{seen_urls[nu]}》与《{it['title']}》）")
        else:
            seen_urls[nu] = it["title"]

    # 标题事件近似去重（同一文件内 + 与今日其它早报交叉在 verify_md_multi 中做）
    dup_pairs = []
    for i in range(len(all_items)):
        for j in range(i + 1, len(all_items)):
            sim = _jaccard_tokens(all_items[i]["title"], all_items[j]["title"])
            if sim >= 0.42:
                dup_pairs.append((all_items[i]["title"][:30], all_items[j]["title"][:30], round(sim, 2)))
    if dup_pairs:
        fatal.append(f"疑似同一事件拆成多条新闻（标题相似度过高，须合并为一则或多源取一）: {dup_pairs[:3]}")

    # 来源多样性与主体集中度（按部分）
    part_sources_summary = []
    for pidx, items in enumerate(parts_items):
        if not items or not check_diversity:
            continue
        domains = [domain_of(it["url"]) for it in items if it["url"]]
        src_names = [it["source"] for it in items if it["source"]]
        uniq_domains = len(set(domains))
        uniq_sources = len(set(src_names))
        cnt = Counter(domains)
        top_domain, top_n = cnt.most_common(1)[0] if cnt else ("", 0)
        share = top_n / len(items) if items else 0
        part_sources_summary.append({
            "part": pidx + 1, "uniq_domains": uniq_domains, "uniq_sources": uniq_sources,
            "top_domain": top_domain, "top_domain_share": round(share, 2),
        })
        # 第三部分（AI 早报 X 平台 AI 热帖）天然全部来自 x.com：豁免域名数量/单站占比检查；
        # 副业部分（AI 早报第二部分）以社区帖为主：放宽到 ≥2 域名 + 单站 ≤50%（≥3 域名给提醒）；
        # 其余新闻媒体型部分均要求 ≥3 域名 + 单站 ≤50%。
        if kind == "ai" and pidx == 2:
            continue
        is_community_part = (pidx == 1 and kind == "ai")
        min_domains = 2 if is_community_part else 3
        if len(items) >= 4 and uniq_domains < min_domains:
            fatal.append(f"{part_names[pidx]} {len(items)} 条内容仅来自 {uniq_domains} 个不同网站域名（本部分要求 ≥{min_domains} 个不同网站）")
        elif is_community_part and len(items) >= 4 and uniq_domains < 3:
            warn.append(f"{part_names[pidx]} 当前覆盖 {uniq_domains} 个网站域名，建议补充 HN/Reddit/开发者博客等来源到 ≥3 个域名")
        if len(items) >= 4 and share > 0.5:
            fatal.append(f"{part_names[pidx]} 单一网站 {top_domain} 占比 {share:.0%}（超过 50% 上限，禁止单一来源刷屏）")
        # 主体实体集中度：提取标题里的英文大写专名（公司/机构/代币符号）
        generic = {"THE", "AND", "FOR", "INC", "CEO", "CFO", "USD", "ETF", "IPO", "AI", "US", "EU", "UK", "AGENT", "AGENTS", "SHOW", "HN", "SKILL"}
        ent_counts: Counter = Counter()
        for it in items:
            clean_title_for_ent = re.sub(r"^(Show HN|HN)\s*[:：-]\s*", "", it["title"], flags=re.I)
            ents = set(w for w in re.findall(r"\b[A-Z][A-Za-z0-9]{2,}\b", clean_title_for_ent) if w.upper() not in generic)
            for e in ents:
                ent_counts[e.lower()] += 1
        for ent, ec in ent_counts.items():
            if ec >= 3 and ec > len(items) * 0.4:
                warn.append(f"{part_names[pidx]} 有 {ec}/{len(items)} 条标题都围绕同一主体「{ent}」，请确认不是同一事件多角度凑条数（非同一事件可保留）")

    # AI 套话检查
    cliche_hits = _banned_hits(body, AI_CLICHES)
    if len(cliche_hits) >= 1:
        warn.append(f"出现泛化/AI 腔套话词 {cliche_hits}，建议改写为具体事实陈述")

    return {
        "file": str(path), "ok": len(fatal) == 0, "fatal": fatal, "warn": warn,
        "item_count": len(all_items), "part_counts": part_counts, "urls": urls_all,
        "items": [{"part": it["part"], "title": it["title"], "url": it["url"], "summary": it["summary"]} for it in all_items],
        "part_sources": part_sources_summary,
        "x_heat": x_heat, "x_floor": x_floor,
    }



def record_manual_entry(
    url: str, title: str, body: str, author: str = "",
    published_at: str = "", age_hours: float | None = None,
    hours: float = 24.0, target_date: str | None = None,
    views: int | None = None, likes: int | None = None,
    retweets: int | None = None, replies: int | None = None,
) -> tuple[bool, str]:
    """将 Agent 用 WebFetch 核验到的原文事实写入本地验证缓存（带严格防作弊校验）。

    防作弊约束：
    1. 必须提供真实标题（>=4 字）与原文正文/要点（>=60 字）——拒绝凭印象只报时间。
    2. 必须提供 published_at 或 age_hours 之一（x.com 帖子可由雪花 ID 自动换算并强校验）；
       计算出的发布时间必须在 24h（或 hours）窗口内，超窗直接拒绝。
    3. 跨天 URL 去重照常强制生效：该 URL 若已在非目标日期的历史早报出现，拒绝录入。
    4. V2EX 链接必须给出非占位的真实作者名。
    5. x.com 帖子：--author 必须等于 URL 中的真实 handle；发布时间以雪花 ID 为准；
       必须提供 --views 浏览量（第三部分按热度排序的客观依据）。
    """
    from common import parse_datetime as _pdt
    target_date = target_date or now_cn().strftime("%Y-%m-%d")
    url = url.strip()
    if not url.startswith("http"):
        return False, "URL 必须以 http 开头"
    if is_list_page_url_final(url):
        return False, "该 URL 是栏目/列表页，不能作为原文录入"

    now = now_cn()
    margin = 0.0
    x_handle, x_tid = extract_x_status(url)
    _dom = domain_of(url)
    is_x = (_dom == "x.com" or _dom == "twitter.com" or _dom.endswith(".x.com") or _dom.endswith(".twitter.com"))
    a_clean = author.strip()
    x_views = x_likes = x_retweets = x_replies = None
    if is_x:
        if not x_handle or not x_tid:
            return False, "x.com 链接必须为 https://x.com/<handle>/status/<id> 原帖地址（不支持主页/搜索/趋势聚合页）"
        if not a_clean:
            return False, f"X 帖子必须提供 --author，且必须等于链接中的真实作者 @{x_handle}"
        if a_clean.lstrip("@").lower() != x_handle.lower():
            return False, f"--author {a_clean} 与链接 handle @{x_handle} 不一致，拒绝录入（作者须以帖子页为准）"
        a_clean = "@" + x_handle
        snow_dt = x_snowflake_cn(x_tid)
        if snow_dt is None:
            return False, f"无法由帖子 ID {x_tid} 换算发布时间"
        if published_at:
            given_dt, _ = _pdt(published_at, assume_tz=TZ_CN)
            if given_dt is None:
                return False, f"published_at 无法解析: {published_at!r}"
            if abs((given_dt - snow_dt).total_seconds()) > 300:
                return False, f"published_at {published_at} 与帖子 ID 雪花时间 {fmt_bj_min(snow_dt)} 相差超过 5 分钟，请改用雪花时间换算的北京时间"
        pub_dt = snow_dt.replace(microsecond=0)
        age_h = (now - pub_dt).total_seconds() / 3600.0
        margin = 0.0
        if views is None:
            return False, "X 帖子必须提供 --views（浏览量），用于按热度排序与终稿热度校验（可用 fxtwitter/帖子页数据）"
        for label_, val in (("views", views), ("likes", likes), ("retweets", retweets), ("replies", replies)):
            if val is not None and (not isinstance(val, int) or val < 0):
                return False, f"--{label_} 必须为非负整数，实际 {val!r}"
        if views <= 0:
            return False, f"--views 必须为正整数，实际 {views}"
        x_views, x_likes, x_retweets, x_replies = views, likes, retweets, replies
    else:
        if published_at:
            pub_dt, _ = _pdt(published_at, assume_tz=TZ_CN)
            if pub_dt is None:
                return False, f"published_at 无法解析: {published_at!r}（示例 '2026-12-29 14:30'）"
            age_h = (now - pub_dt).total_seconds() / 3600.0
        elif age_hours is not None:
            # 只有相对时间（如「23 小时 53 分钟前」）时，要求至少 12 分钟余量（预留后续写作与构建耗时）
            pub_dt = now - timedelta(hours=float(age_hours))
            age_h = (now - pub_dt).total_seconds() / 3600.0
            margin = 0.2
        else:
            return False, "必须提供 --published-at（精确发布时间）或 --age-hours（如 '23 小时 53 分钟前' 换算为 23.88）"

    if age_h + margin >= hours or round(age_h, 2) >= hours:
        reason = f"（含 {int(margin*60)} 分钟后续发布余量要求）" if margin else ""
        return False, f"该条发布时间距今约 {age_h:.2f}h，已贴近或超出 {hours}h 时间窗{reason}，拒绝录入（铁律不允许超窗条目入库）"
    if age_h < -1.0:
        return False, f"发布时间推算超前当前时间 {-age_h:.1f}h，异常，请核对时区（+08:00）"

    t_clean = title.strip()
    if len(t_clean) < 4 or t_clean in ("帖子标题", "标题", "待确认"):
        return False, "title 必须是页面真实标题（>=4 字），不能是占位文本"
    b_clean = body.strip()
    if len(b_clean) < 60:
        return False, f"body 正文/要点摘录仅 {len(b_clean)} 字（<60 字），不足以证明已实际阅读页面内容，拒绝录入"

    if "v2ex.com" in url:
        if not a_clean or a_clean.lower() in ("xxx", "未知", "待确认", "username"):
            return False, "V2EX 链接必须提供真实作者名（--author），拒绝占位用户名"

    # 跨天 URL 去重（即使手动录入也不能违反 8-03 跨天不重发铁律）
    hist = build_history_url_index()
    nu = norm_url(url)
    prev = [fn for fn in hist.get(nu, []) if target_date not in fn]
    if prev:
        return False, f"该 URL 已在历史早报发布过（{prev[:3]}），违反跨天去重铁律，拒绝录入"

    result = {
        "url": url, "norm_url": nu, "domain": domain_of(url),
        "checked_at_iso": iso_cn(now), "ok": True, "status": "ok", "reasons": [],
        "http_status": 200, "final_url": url, "page_title": t_clean, "html_title": t_clean,
        "og_desc": "", "h1": t_clean, "body_text": b_clean[:5000], "body_len": len(b_clean),
        "published_at": fmt_bj_min(pub_dt), "published_raw": published_at or f"age_hours={age_hours}",
        "time_source": "webfetch_exact" if published_at else "webfetch_relative_age",
        "time_tz_assumed": bool(published_at), "time_candidates_preview": [],
        "authors": [a_clean] if a_clean else [], "author": a_clean,
        "age_hours": round(age_h, 2), "in_window": True, "is_list_page": False,
        "pub_epoch": pub_dt.timestamp(),
        "from_cache": False, "verified_via": "webfetch",
    }
    if is_x:
        result.update({
            "x_handle": "@" + x_handle,
            "x_tweet_id": x_tid,
            "x_views": x_views,
            "x_likes": x_likes,
            "x_retweets": x_retweets,
            "x_replies": x_replies,
            "x_metrics_source": "webfetch_x_status_page",
            "time_source": "x_snowflake_id",
        })
    cache = load_cache()
    cache[nu] = {"checked_at": time.time(), "result": result}
    save_cache(cache)

    # 同时汇总到当日 WebFetch 证据汇总文件，方便撰写时 Read
    ev_path = runtime_dir() / f"webfetch-evidence-{target_date}.json"
    ev_list = []
    if ev_path.is_file():
        try:
            ev_list = json.loads(ev_path.read_text(encoding="utf-8"))
        except Exception:
            ev_list = []
    ev_list = [x for x in ev_list if norm_url(x.get("url", "")) != nu]
    ev_list.append(result)
    ev_path.write_text(json.dumps(ev_list, ensure_ascii=False, indent=2), encoding="utf-8")

    return True, (
        f"已录入 WebFetch 核验证据：发布时间 {result['published_at']}（约 {result['age_hours']}h 前）"
        + (f"，发布者 {a_clean}" if a_clean else "")
        + (f"，浏览量 {x_views}" if is_x else "")
        + f"。证据汇总文件：{ev_path}"
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="早报原文核验与终稿自检工具")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("check-urls", help="并发打开原文页核验时间窗/作者/正文并产出证据包 JSON")
    p1.add_argument("--urls", nargs="*", default=[], help="直接给 URL 列表")
    p1.add_argument("--input", action="append", default=[], help="输入文件：discover JSON、纯 URL 列表文本、或含候选对象的 JSON 数组")
    p1.add_argument("--parts", action="append", default=[], help="当 --input 为 discover JSON 时，筛选其中哪些 part")
    p1.add_argument("--from-discovery-top", type=int, default=0, help="从每个指定 part 的候选池按评分取前 N 条 URL 一起核验（0 表示取全部）")
    p1.add_argument("--hours", type=float, default=24.0, help="时间窗小时数（默认 24）")
    p1.add_argument("--target-date", default=None, help="早报目标日期 YYYY-MM-DD（排除当天自身历史文件）")
    p1.add_argument("--concurrency", type=int, default=5, help="并发浏览器页面数（默认 5）")
    p1.add_argument("--no-cache", action="store_true", help="忽略本地验证缓存，强制重新打开页面")
    p1.add_argument("--out", default=None, help="证据包 JSON 输出路径")
    p1.add_argument("--max-body-chars", type=int, default=2200, help="证据 JSON 中每条正文摘录截断字数（默认 2200）")

    p2 = sub.add_parser("verify-md", help="对终稿 Markdown 做确定性自检（可加 --check-links 链接终验）")
    p2.add_argument("--files", nargs="+", required=True, help="要校验的 Markdown 文件路径（可一次传当日两份）")
    p2.add_argument("--target-date", default=None, help="目标日期 YYYY-MM-DD（默认从 slug 提取）")
    p2.add_argument("--check-links", action="store_true", help="同时复核所有 [原文] 链接的在线可达与时间窗（命中缓存瞬时完成）")
    p2.add_argument("--hours", type=float, default=24.0, help="链接复核时间窗小时数（默认 24）")
    p2.add_argument("--no-cache", action="store_true", help="链接复核时强制重新打开所有页面")

    p3 = sub.add_parser("record-manual", help="将 WebFetch 已核验的原文证据录入缓存（带24h窗口/作者/正文/跨天去重校验）")
    p3.add_argument("--url", required=True)
    p3.add_argument("--title", required=True, help="页面真实标题")
    p3.add_argument("--author", default="", help="作者/发布者（V2EX 必填）")
    p3.add_argument("--published-at", default="", help="精确发布时间，如 '2026-12-29 14:30'（与 --age-hours 二选一）")
    p3.add_argument("--age-hours", type=float, default=None, help="页面相对时间换算的小时数，如 '23 小时 53 分钟前' 传 23.88")
    p3.add_argument("--body", default="", help="正文关键段落摘录/要点（>=60字），或直接 --body-file")
    p3.add_argument("--body-file", default="", help="存放正文摘录的 UTF-8 文本文件路径")
    p3.add_argument("--hours", type=float, default=24.0)
    p3.add_argument("--target-date", default=None)
    p3.add_argument("--views", type=int, default=None, help="X 帖子浏览量（x.com 必填，用于热度排序）")
    p3.add_argument("--likes", type=int, default=None, help="X 帖子点赞数（可选）")
    p3.add_argument("--retweets", type=int, default=None, help="X 帖子转发数（可选）")
    p3.add_argument("--replies", type=int, default=None, help="X 帖子回复数（可选）")

    args = ap.parse_args()

    if args.cmd == "record-manual":
        body_txt = args.body
        if args.body_file:
            body_txt = Path(args.body_file).read_text(encoding="utf-8")
        ok, msg = record_manual_entry(
            url=args.url, title=args.title, body=body_txt, author=args.author,
            published_at=args.published_at, age_hours=args.age_hours,
            hours=args.hours, target_date=args.target_date,
            views=args.views, likes=args.likes, retweets=args.retweets, replies=args.replies,
        )
        print(("✅ " if ok else "❌ ") + msg)
        return 0 if ok else 1

    if args.cmd == "check-urls":
        urls = list(args.urls or [])
        for fpath in args.input:
            p = Path(fpath)
            raw = p.read_text(encoding="utf-8")
            if p.suffix.lower() == ".json":
                obj = json.loads(raw)
                if isinstance(obj, dict) and "parts" in obj:
                    for part_key, part_data in obj["parts"].items():
                        if args.parts and part_key not in args.parts:
                            continue
                        cands = part_data.get("candidates", [])
                        top = args.from_discovery_top
                        chosen_cands = cands[:top] if top else cands
                        for c in chosen_cands:
                            if isinstance(c, dict) and c.get("url"):
                                urls.append(c["url"])
                elif isinstance(obj, list):
                    for el in obj:
                        if isinstance(el, str):
                            urls.append(el)
                        elif isinstance(el, dict) and el.get("url"):
                            urls.append(el["url"])
            else:
                urls.extend(re.findall(r"https?://[^\s\]\)\"'<>，。；]+", raw))

        if not urls:
            print("未收到任何待核验 URL", file=sys.stderr)
            return 2

        t0 = time.time()
        results = check_urls_batch(
            urls, hours=args.hours, target_date=args.target_date,
            concurrency=args.concurrency, use_cache=not args.no_cache,
        )
        elapsed = time.time() - t0

        # 写精简后的证据包（控制 LLM 阅读体积：每条正文 2200 字足够写准 2-3 句摘要）
        slim_results = []
        for r in results:
            rr = dict(r)
            rr["body_text"] = (rr.get("body_text") or "")[: args.max_body_chars]
            slim_results.append(rr)

        out_path = Path(args.out) if args.out else runtime_dir() / f"verified-evidence-{time.time_ns()}.json"
        out_path.write_text(json.dumps({"generated_at": iso_cn(now_cn()), "hours": args.hours, "results": slim_results}, ensure_ascii=False, indent=2), encoding="utf-8")

        ok_n = sum(1 for r in results if r["ok"])
        inwin_extra = sum(1 for r in results if r["ok"] is False and r.get("in_window") and r["status"] in ("cross_day_duplicate",))
        print(f"核验完成: 共 {len(results)} 条，✅ 直接可用 {ok_n} 条（另 {inwin_extra} 条页面合规但跨天已发过 URL），耗时 {elapsed:.1f}s")
        print(f"证据包（含原文正文摘录，写摘要唯一事实来源）: {out_path}\n")
        for idx, r in enumerate(results, start=1):
            mark = "✅" if r["ok"] else ("🚫" if r["status"] == "cross_day_duplicate" else ("⏰" if r["status"] == "out_of_window" else "❌"))
            age = f"{r['age_hours']}h" if r.get("age_hours") is not None else "无时间"
            cached_tag = "(缓存)" if r.get("from_cache") else ""
            print(f"{idx:2d}. {mark} [{r['status']}]{cached_tag} {age} | {r['published_at'] or '-'} | {r['domain']}")
            print(f"    标题: {(r.get('page_title') or '')[:90]}")
            if r.get("author") or "v2ex" in r["domain"]:
                print(f"    发布者: {r.get('author') or '(未提取到)'}")
            if r["reasons"]:
                print(f"    原因: {'; '.join(r['reasons'])[:180]}")
            print(f"    URL: {r['url']}")
        return 0 if ok_n > 0 else 1

    if args.cmd == "verify-md":
        reports = []
        fatal_total = 0
        warn_total = 0
        for f in args.files:
            p = Path(f).resolve()
            if not p.is_file():
                print(f"❌ 文件不存在: {f}")
                fatal_total += 1
                continue
            r = verify_markdown_file(p, target_date=args.target_date)
            reports.append(r)
            fatal_total += len(r["fatal"])
            warn_total += len(r["warn"])
            pc_desc = " + ".join(f"第{i+1}部分 {n}" for i, n in enumerate(r['part_counts']))
            print(f"{'✅' if r['ok'] else '❌'} {p.name} | 条目: {pc_desc} = {r['item_count']}")
            for fi in r["fatal"]:
                print(f"  ❌ [FATAL] {fi}")
            for wi in r["warn"]:
                print(f"  ⚠️ [WARN] {wi}")
            for ps in r.get("part_sources", []):
                print(f"  ℹ️ 第{ps['part']}部分来源: {ps['uniq_domains']} 个域名 / {ps['uniq_sources']} 个来源名，最大单站占比 {ps['top_domain_share']:.0%}（{ps['top_domain']}）")
            if r.get("x_heat"):
                heat_desc = " → ".join(
                    f"@{h['author']}({h['views'] if h['views'] is not None else '?'})" for h in r["x_heat"]
                )
                print(f"  🔥 第三部分热度序（浏览，阈值 {r.get('x_floor')}）: {heat_desc}")

        url_owner: dict[str, str] = {}
        for r in reports:
            for it in r.get("items", []):
                url_owner.setdefault(norm_url(it["url"]), Path(r["file"]).name)
        # 跨文件（今日两份早报之间）URL 与事件重复检查
        if len(reports) >= 2:
            cross_dups = []
            title_pairs = []
            for r in reports:
                for it in r.get("items", []):
                    nu = norm_url(it["url"])
                    if nu in url_owner:
                        cross_dups.append((it["url"], url_owner[nu], Path(r["file"]).name))
                    else:
                        url_owner[nu] = Path(r["file"]).name
            for i in range(len(reports)):
                for j in range(i + 1, len(reports)):
                    for a in reports[i].get("items", []):
                        for b in reports[j].get("items", []):
                            sim = _jaccard_tokens(a["title"], b["title"])
                            if sim >= 0.42:
                                title_pairs.append((a["title"][:25], b["title"][:25], round(sim, 2)))
            if cross_dups:
                fatal_total += len(cross_dups)
                print(f"❌ [跨早报重复 URL] 同一条链接不得同时出现在当天两份早报里: {cross_dups[:3]}")
            if title_pairs:
                fatal_total += len(title_pairs)
                print(f"❌ [跨早报同一事件] 两份早报收录了同一事件: {title_pairs[:3]}")
            if not cross_dups and not title_pairs:
                print("✅ 跨早报去重通过：当日两份早报之间无重复 URL、无同事件重复")

        # 历史 URL 跨天去重（排除今天目标文件自身）
        target_date = args.target_date or now_cn().strftime("%Y-%m-%d")
        hist = build_history_url_index()
        hist_hits = []
        for r in reports:
            for u in r.get("urls", []):
                prev = [fn for fn in hist.get(norm_url(u), []) if target_date not in fn]
                if prev:
                    hist_hits.append((u, prev[:2]))
        if hist_hits:
            fatal_total += len(hist_hits)
            print(f"❌ [历史跨天重复 URL] 以下链接已在过去早报发布过: {hist_hits[:5]}")
        else:
            print(f"✅ 历史跨天 URL 去重通过（对照 content/posts/news/ 全部历史早报，共 {len(url_owner) if reports else 0} 条链接）")

        if args.check_links:
            pairs = []
            for r in reports:
                for it in r.get("items", []):
                    pairs.append((Path(r["file"]).name, it["url"]))
            print(f"\n开始链接终验（{len(pairs)} 条链接，命中近 6h 真实浏览器核验缓存的直接复用）...")
            link_errors = asyncio.run(_run_links_check(pairs, args.hours, target_date, not args.no_cache))
            if link_errors:
                fatal_total += len(link_errors)
                print("❌ 链接终验失败项:")
                for le in link_errors:
                    print(f"  - {le}")
            else:
                print("✅ 链接终验通过")

        print(f"\n=== 自检结论: {'✅ 全部通过' if fatal_total == 0 else f'❌ 未通过（{fatal_total} 个致命项）'}，警告 {warn_total} 项 ===")
        return 0 if fatal_total == 0 else 1

    return 2


async def _run_links_check(pairs: list[tuple[str, str]], hours: float, target_date: str, use_cache: bool) -> list[str]:
    # check_urls_batch 内部是同步 asyncio.run，放到线程里避免嵌套事件循环报错
    import concurrent.futures
    urls = [u for _, u in pairs]
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
        results = await asyncio.wrap_future(ex.submit(
            check_urls_batch, urls, hours, target_date, 5, use_cache
        ))
    by_norm = {norm_url(r["url"]): r for r in results}
    errors: list[str] = []
    seen_file = set()
    for file_label, u in pairs:
        if (file_label, norm_url(u)) in seen_file:
            continue
        seen_file.add((file_label, norm_url(u)))
        r = by_norm.get(norm_url(u))
        if r is None:
            errors.append(f"[{file_label}] 未完成核验: {u}")
            continue
        if r["status"] == "http_error" and r.get("http_status") in (404, 410):
            errors.append(f"[{file_label}] 原文 404/410 不存在: {u}")
        elif r["status"] == "cross_day_duplicate":
            errors.append(f"[{file_label}] 原文链接跨天重复: {u}")
        elif r.get("pub_epoch") is not None:
            live_age = (time.time() - float(r["pub_epoch"])) / 3600.0
            if live_age > hours or live_age < -1.0:
                errors.append(f"[{file_label}] 终验时刻距原文发布时间 {r.get('published_at')} 已 {live_age:.2f}h（超出 {hours}h 窗口）: {u}")
        elif r.get("in_window") is False and r.get("published_at"):
            errors.append(f"[{file_label}] 原文发布时间 {r.get('published_at')} 超出 {hours}h 窗口: {u}")
        elif r.get("status") in ("blocked", "network_error", "no_pub_time"):
            # 这些状态要求撰写阶段已人工/WebFetch 核过；终验给显式警告而非误杀
            print(f"  ⚠️ [{r['status']}] {u} —— {('；'.join(r.get('reasons', [])))[:120]}（撰写时已核正文与时间即可）")
        elif not r.get("ok") and r.get("body_len", 0) < 180 and r.get("body_len", 0) > 0:
            print(f"  ⚠️ [正文偏短] {u} 可见文本 {r.get('body_len')} 字（可能付费墙/页面结构特殊，请确认撰写时已核实）")
    return errors


if __name__ == "__main__":
    raise SystemExit(main())
