#!/usr/bin/env python3
"""morning-report 多源候选发现（替代已失效的 ~/.openclaw/workspace/fetch_feeds.py）。

用法：
  python3 skills/morning-report/scripts/discover.py --report ai
  python3 skills/morning-report/scripts/discover.py --part finance_macro --part web3
  # 合并 WebSearch 补充发现的 URL（每行一个，或 markdown 列表里的 URL）：
  python3 skills/morning-report/scripts/discover.py --report finance --extra-urls-file extra.txt

特点：
- 只用 2026-12-29 实测可用的 RSS / Atom / sitemap / 官方 JSON API；自动剔除已死源。
- 并发抓取、超时与重试、RSS/Atom/sitemap 双命名空间兼容。
- 内置「跨天 URL 去重」：扫全部 content/posts/news/*.md（增量缓存），排除目标日期当天自身文件。
- 标题事件簇预分组（cluster_id）：同一事件的多篇报道/多个角度打上同簇标记，提醒 LLM 一簇只选一条。
- 单源候选软上限与相关性打分，防止单一媒体刷屏（12-10 IT之家 7/7、东方财富 7/7 的教训）。
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    TZ_CN, build_history_url_index, clean_url_fragment, curl_get, curl_get_text,
    domain_of, norm_url, now_cn, parse_datetime, strip_html,
)
from sources import (  # noqa: E402
    AI_NEGATIVE_NOISE, HUSTLE_JOB_BONUS, PART_TITLES, REPORT_PARTS, SOURCES,
    WEB3_LOW_QUALITY_HINT, has_ai, has_finance, has_hustle,
)

ATOM_NS = "{http://www.w3.org/2005/Atom}"
SM_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
NEWS_NS = "{http://www.google.com/schemas/sitemap-news/0.9}"
DC_NS = "{http://purl.org/dc/elements/1.1/}"

STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "over", "after", "amid", "new",
    "says", "say", "report", "reports", "into", "out", "about", "its", "his", "her", "are",
    "was", "will", "has", "have", "how", "why", "what", "more", "than", "first", "top",
    "的", "了", "与", "和", "在", "是", "将", "称", "表示", "宣布", "最新", "今日", "昨日",
    "如何", "什么", "一个", "我们", "可以", "为什么",
}

LANDING_SLUGS = {
    "announcements", "features", "models", "partnerships", "policy", "product",
    "safeguards", "security", "research", "news", "engineering", "blog", "company",
    "careers", "about", "home", "products", "stories", "posts",
}

LIST_PAGE_RE = re.compile(
    r"(?:/category/[^/]+/?$|/tag/[^/]+/?$|/tags/[^/]+/?$|/author/[^/]+/?$|"
    r"/topics?/[^/]+/?$|/page/\d+/?$|/feed/?$|/rss|sitemap)",
    re.I,
)


def is_list_page_url(url: str) -> bool:
    p = re.sub(r"^https?://[^/]+", "", url)
    if not p or p == "/" or p in ("/ai", "/news", "/technology", "/markets", "/world"):
        return True
    if LIST_PAGE_RE.search(p):
        return True
    # 泛化首页/频道页末尾无 slug（如 https://www.ithome.com/）
    return False


def _text_of(el: ET.Element, tag: str) -> str:
    found = el.find(tag)
    return (found.text or "").strip() if found is not None and found.text else ""


def parse_feed_xml(raw: bytes, source: dict) -> list[dict]:
    root = ET.fromstring(raw)
    items: list[dict] = []

    if source["kind"] == "atom":
        entries = root.findall(f"{ATOM_NS}entry") or root.findall("entry")
        for e in entries:
            title = (e.findtext(f"{ATOM_NS}title") or e.findtext("title") or "").strip()
            link = ""
            # Atom 优先 rel="alternate" 或无 rel 的 link
            links = e.findall(f"{ATOM_NS}link") or e.findall("link")
            for l_el in links:
                rel = l_el.get("rel", "alternate")
                href = l_el.get("href", "")
                if href and rel == "alternate":
                    link = href
                    break
                if href and not link:
                    link = href
            # V2EX/PH 用 published（首发时间）；updated 在 V2EX 是最后回复时间，不能当发布时间
            pub_raw = (
                e.findtext(f"{ATOM_NS}published") or e.findtext("published")
                or e.findtext(f"{ATOM_NS}updated") or e.findtext("updated") or ""
            )
            summ = strip_html(
                e.findtext(f"{ATOM_NS}summary") or e.findtext("summary")
                or e.findtext(f"{ATOM_NS}content") or ""
            )
            author = ""
            a_el = e.find(f"{ATOM_NS}author")
            if a_el is None:
                a_el = e.find("author")
            if a_el is not None:
                author = (a_el.findtext(f"{ATOM_NS}name") or a_el.findtext("name") or "").strip()
            if link and title:
                items.append({
                    "title": re.sub(r"\s+", " ", title).strip(),
                    "url": clean_url_fragment(link),
                    "published_raw": pub_raw,
                    "summary": summ[:500],
                    "author_hint": author,
                })
        return items

    # RSS 2.0
    for it in root.findall(".//item"):
        title = re.sub(r"\s+", " ", (it.findtext("title") or "").strip())
        link = (it.findtext("link") or "").strip()
        if not link:
            for l_el in it.findall(f"{ATOM_NS}link"):
                if l_el.get("href"):
                    link = l_el.get("href")
                    break
        pub = it.findtext("pubDate") or it.findtext(f"{DC_NS}date") or ""
        summ = strip_html(it.findtext("description") or "")[:500]
        if link and title:
            items.append({
                "title": title, "url": clean_url_fragment(link),
                "published_raw": pub, "summary": summ, "author_hint": "",
            })
    return items


def parse_sitemap(raw: bytes, source: dict) -> list[dict]:
    root = ET.fromstring(raw)
    now_ts = now_cn().timestamp()
    cutoff = now_ts - 36 * 3600  # sitemap 宽松预筛 36h，精确 24h 由下方与页面核验把关
    out = []
    inc_re = re.compile(source.get("include_path", r"."))
    exc_re = re.compile(source.get("exclude_path", r"$^"))
    for u in root.iter():
        if u.tag not in (f"{SM_NS}url", "url"):
            continue
        loc = u.findtext(f"{SM_NS}loc") or u.findtext("loc") or ""
        if not loc or not inc_re.search(loc) or exc_re.search(loc):
            continue
        last_seg = loc.rstrip("/").split("/")[-1].lower()
        if last_seg in LANDING_SLUGS or ("-" not in last_seg and len(last_seg) < 25 and not last_seg[0].isdigit()):
            # 剔除栏目聚合页（如 anthropic.com/news/models 这类无日期短词落地页）
            continue
        lastmod = u.findtext(f"{SM_NS}lastmod") or u.findtext("lastmod") or ""
        news_el = u.find(f"{NEWS_NS}news")
        title = ""
        pub = ""
        if news_el is not None:
            title = (news_el.findtext(f"{NEWS_NS}title") or "").strip()
            pub = (news_el.findtext(f"{NEWS_NS}publication_date") or "").strip()
        # PANews 中文 alternate 链接
        target_url = loc
        if source.get("prefer_zh_alt"):
            for l_el in u.iter():
                if l_el.tag.endswith("link") and l_el.get("hreflang") == "zh" and l_el.get("href"):
                    target_url = l_el.get("href")
                    break
        if not title:
            # 从 URL slug 生成占位标题（仅用于候选排序，正文标题以打开页面为准）
            slug = loc.rstrip("/").split("/")[-1]
            title = re.sub(r"[-_]", " ", slug)[:120]
        from datetime import timezone as _tz
        dt, _ = parse_datetime(pub or lastmod, assume_tz=TZ_CN if source["lang"] == "zh" else _tz.utc)
        # sitemap 无时间戳的 <url> 一律视为常青页/栏目页，不进入新闻候选池
        if dt is None or dt.timestamp() < cutoff:
            continue
        out.append({
            "title": title.strip(),
            "url": clean_url_fragment(target_url),
            "published_raw": pub or lastmod,
            "summary": "",
            "author_hint": "",
        })
        # 控制 sitemap 预筛规模（按 lastmod 更新近的优先在后面排序）
    out.sort(key=lambda x: x.get("published_raw") or "", reverse=True)
    return out[:80]


def fetch_wscn(source: dict) -> list[dict]:
    out: list[dict] = []
    seen_ids: set = set()
    url = source["url"]
    pages = source.get("pages", 1)
    for _ in range(pages):
        code, txt = curl_get_text(url, timeout=12, retries=2)
        if code != 200:
            break
        try:
            d = json.loads(txt)
        except json.JSONDecodeError:
            break
        data = d.get("data")
        if not isinstance(data, dict):
            break
        items = data.get("items") or []
        for it in items:
            iid = it.get("id")
            uri = it.get("uri") or (f"https://wallstreetcn.com/articles/{iid}" if iid else "")
            if not iid or iid in seen_ids or not uri or "/articles/" not in uri:
                continue
            # 跳过华尔街见闻 VIP 专享（/premium/ 链接付费墙外读者读不到全文）
            if "/premium/" in uri or it.get("is_paid") or it.get("is_priced"):
                continue
            seen_ids.add(iid)
            ts = it.get("display_time") or it.get("created_at")
            pub_iso = ""
            if ts:
                from datetime import datetime, timezone
                pub_iso = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
            out.append({
                "title": re.sub(r"\s+", " ", it.get("title") or "").strip(),
                "url": uri,
                "published_raw": pub_iso,
                "summary": strip_html(it.get("content_short") or it.get("subtitle") or "")[:500],
                "author_hint": "",
                "is_paid": bool(it.get("is_paid") or it.get("is_priced")),
            })
        cur = data.get("next_cursor")
        if not cur or not items:
            break
        sep = "&" if "?" in url else "?"
        url = f"{source['url']}{sep}cursor={cur}"
    return out


def fetch_hn(source: dict) -> list[dict]:
    code, txt = curl_get_text(source["url"], timeout=12, retries=3)
    ids = []
    if code == 200:
        try:
            ids = json.loads(txt)[: source.get("fetch_limit", 45)]
        except Exception:
            ids = []

    if not ids:
        # Firebase 被代理偶发限流时回退 hnrss.org RSS（只作候选发现，后续仍开原文页核验）
        rss_url = "https://hnrss.org/frontpage" if source.get("key") == "hn-ai" else "https://hnrss.org/newest?points=10"
        rc, rraw = curl_get(rss_url, timeout=12, retries=2)
        if rc == 200 and rraw:
            try:
                items = parse_feed_xml(rraw, {"kind": "rss"})
                out = []
                for it in items:
                    u = it["url"]
                    if "news.ycombinator.com/item" in u and it.get("summary"):
                        m = re.search(r"Article URL:\s*(https?://[^\s<]+)", it["summary"])
                        if m:
                            u = m.group(1)
                    out.append({
                        "title": it["title"], "url": u, "published_raw": it["published_raw"],
                        "summary": "Hacker News RSS 候选", "author_hint": "",
                    })
                return out
            except Exception:
                pass
        return []
    items: list[dict] = []

    def get_one(iid: int) -> dict | None:
        c, t = curl_get_text(f"https://hacker-news.firebaseio.com/v0/item/{iid}.json", timeout=8, retries=1)
        if c != 200:
            return None
        try:
            it = json.loads(t)
        except Exception:
            return None
        if not it or it.get("deleted") or it.get("dead"):
            return None
        url = it.get("url") or f"https://news.ycombinator.com/item?id={iid}"
        from datetime import datetime, timezone
        pub_iso = datetime.fromtimestamp(it.get("time", 0), tz=timezone.utc).isoformat()
        return {
            "title": re.sub(r"\s+", " ", it.get("title") or "").strip(),
            "url": clean_url_fragment(url),
            "published_raw": pub_iso,
            "summary": f"HN score={it.get('score', 0)} comments={it.get('descendants', 0)}",
            "author_hint": it.get("by") or "",
            "hn_score": it.get("score", 0),
            "hn_item_url": f"https://news.ycombinator.com/item?id={iid}",
        }

    with ThreadPoolExecutor(max_workers=6) as ex:
        for res in ex.map(get_one, ids):
            if res and res["title"]:
                items.append(res)
    return items


def fetch_source(source: dict) -> dict:
    t0 = time.time()
    try:
        if source["kind"] == "wscn":
            raw_items = fetch_wscn(source)
        elif source["kind"] == "hn":
            raw_items = fetch_hn(source)
        else:
            code, raw = curl_get(source["url"], timeout=14, retries=2)
            if code != 200 or not raw:
                return {"key": source["key"], "name": source["name"], "status": f"http_{code}", "items": [], "ms": int((time.time() - t0) * 1000)}
            raw_items = (
                parse_sitemap(raw, source)
                if source["kind"] == "sitemap"
                else parse_feed_xml(raw, source)
            )
        return {
            "key": source["key"], "name": source["name"],
            "status": "ok" if raw_items else "empty_or_upstream_error",
            "items": raw_items, "ms": int((time.time() - t0) * 1000),
        }
    except Exception as e:  # 单个源失败不影响其他源
        return {"key": source["key"], "name": source["name"], "status": f"error:{type(e).__name__}", "items": [], "ms": int((time.time() - t0) * 1000)}


# ---------- 标题分词与事件聚类 ----------

def title_tokens(title: str) -> set[str]:
    t = title.lower()
    tokens: set[str] = set()
    for w in re.findall(r"[a-z][a-z0-9]{2,}", t):
        if w not in STOPWORDS:
            tokens.add(w)
    for num in re.findall(r"\d+(?:\.\d+)?%?", t):
        if len(num) >= 2 or num.endswith("%"):
            tokens.add("n:" + num)
    # 中文 2-gram（跳过停用词组合）
    for seg in re.findall(r"[一-鿿]{2,}", title):
        for i in range(len(seg) - 1):
            bg = seg[i : i + 2]
            if bg not in STOPWORDS:
                tokens.add(bg)
    return tokens


class UnionFind:
    def __init__(self, n: int):
        self.p = list(range(n))

    def find(self, x: int) -> int:
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def cluster_candidates(cands: list[dict]) -> None:
    """标题 token Jaccard 相似度 >= 0.36 归为同一事件簇（跨源/跨稿合并提示）。"""
    n = len(cands)
    uf = UnionFind(n)
    toks = [title_tokens(c.get("feed_title", "")) for c in cands]
    for i in range(n):
        if not toks[i]:
            continue
        for j in range(i + 1, n):
            if not toks[j]:
                continue
            inter = len(toks[i] & toks[j])
            if inter < 3:
                continue
            union_sz = len(toks[i] | toks[j])
            if union_sz and inter / union_sz >= 0.36:
                uf.union(i, j)
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(uf.find(i), []).append(i)
    for gid, (root, members) in enumerate(sorted(groups.items(), key=lambda kv: -len(kv[1])), start=1):
        for idx in members:
            cands[idx]["cluster_id"] = gid
            cands[idx]["cluster_size"] = len(members)


def relevance_score(source: dict, title: str, summary: str, age_hours: float | None) -> float:
    text = f"{title} {summary}"
    score = 10.0
    # 来源权威性基础分（一手官方与头部媒体优先，但不唯来源）
    authority = {
        "openai": 5.0, "deepmind": 4.5, "anthropic": 5.0, "qbitai": 4.0, "techcrunch-ai": 3.5,
        "hf-blog": 3.0, "wscn-macro": 3.5, "theblock": 4.0, "cnbc-top": 3.5, "ftchinese": 3.0,
        "panews": 3.0, "decrypt": 2.5, "thedefiant": 2.5,
    }
    score += authority.get(source.get("key", ""), 0.0)

    if re.search(r"(发布|推出|上线|开源|发布.*模型|发布.*芯片|收购|融资|估值|亿美元|billion|million|launch|release|unveil|announce|raises|funding|acqui)", title, re.I):
        score += 3.0
    if re.search(r"(禁令|监管|法案|起诉|罚款|安全漏洞|泄露|攻击|破产|暴跌|暴涨|创新高|新低)", title):
        score += 2.5
    if source.get("hustle_score"):
        if has_hustle(title):
            score += 5.0
        if has_ai(title):
            score += 4.0
    if age_hours is not None:
        score += max(0.0, 3.0 - age_hours * 0.12)
    return round(score, 2)


def discover_parts(
    parts: list[str],
    hours: float = 24.0,
    target_date: str | None = None,
    per_part_pool: int = 45,
    per_source_cap: int = 14,
    extra_urls: list[str] | None = None,
) -> dict:
    now = now_cn()
    target_date = target_date or now.strftime("%Y-%m-%d")

    all_sources: dict[str, dict] = {}
    tasks: list[tuple[str, dict]] = []
    for part in parts:
        for s in SOURCES[part]:
            all_sources[s["key"]] = s
            tasks.append((part, s))

    # 并发抓取（按 source key 去重，同一源被多个 part 用时只抓一次）
    fetched: dict[str, dict] = {}
    unique_keys = list(all_sources.keys())
    with ThreadPoolExecutor(max_workers=10) as ex:
        fmap = {ex.submit(fetch_source, all_sources[k]): k for k in unique_keys}
        for fut in as_completed(fmap):
            k = fmap[fut]
            fetched[k] = fut.result()

    # 历史 URL 黑名单（排除目标日期当天文件，防止重写当天早报时被旧草稿自我锁死）
    hist = build_history_url_index()
    hist_used = {}
    for u, fnames in hist.items():
        other_days = [f for f in fnames if target_date not in f]
        if other_days:
            hist_used[u] = other_days

    result_parts: dict[str, dict] = {}
    for part in parts:
        raw_count = 0
        out_of_window = 0
        cross_day_dup = 0
        list_page_dropped = 0
        irrelevant_dropped = 0
        source_stats = []
        pool: dict[str, dict] = {}  # norm_url -> candidate

        for s in SOURCES[part]:
            f = fetched[s["key"]]
            raw_items = f["items"]
            raw_count += len(raw_items)
            fresh_cnt = 0
            kept_from_src = 0
            seen_src_urls: set[str] = set()

            # 先为条目算时间与初步过滤
            prepped = []
            for it in raw_items:
                title = it["title"].strip()
                url = it["url"].strip()
                summ = it.get("summary", "")
                if not title or not url.startswith("http"):
                    continue
                if is_list_page_url(url):
                    list_page_dropped += 1
                    continue
                nu = norm_url(url)
                if nu in hist_used or nu in seen_src_urls:
                    if nu in hist_used:
                        cross_day_dup += 1
                    continue
                seen_src_urls.add(nu)

                from datetime import timezone as _tz
                assume_tz = TZ_CN if s["lang"] == "zh" else _tz.utc
                dt, assumed = parse_datetime(it.get("published_raw"), assume_tz=assume_tz)
                age_h = None
                if dt is not None:
                    age_h = (now - dt).total_seconds() / 3600.0
                    # RSS 预筛：超过窗口 + 1.5h 余量直接丢（页面核验再卡精确窗口）
                    if age_h > hours + 1.5 or age_h < -2.0:
                        out_of_window += 1
                        continue
                fresh_cnt += 1

                # 主题硬过滤只看「标题」（RSS 摘要尾部常带「相关阅读」串词，会把希腊央行新闻误判成 AI）
                text_for_filter = title
                if s.get("filter_ai") and not has_ai(text_for_filter):
                    irrelevant_dropped += 1
                    continue
                if re.search(AI_NEGATIVE_NOISE, title):
                    irrelevant_dropped += 1
                    continue
                if s.get("filter_finance") and not has_finance(text_for_filter):
                    irrelevant_dropped += 1
                    continue

                # 副业类软排序：V2EX 创意等过滤纯闲聊（无任何项目/工具/变现信号且是疑问句）
                if part == "ai_hustle" and s.get("is_v2ex"):
                    has_signal = has_hustle(text_for_filter) or bool(re.search(r"(上线|开源|做了|写了|开发|工具|产品|项目|赚|收入|接单)", text_for_filter))
                    if s["key"] == "v2ex-jobs" and not has_signal and not re.search(HUSTLE_JOB_BONUS, text_for_filter, re.I):
                        irrelevant_dropped += 1
                        continue
                    if s["key"] in ("v2ex-ideas", "v2ex-create") and s["key"] == "v2ex-ideas" and not has_signal and ("？" in title or "?" in title or len(title) < 12):
                        irrelevant_dropped += 1
                        continue

                sc_source = dict(s)
                if "hn_score" in it:
                    score = relevance_score(sc_source, title, summ, age_h) + math.log1p(it.get("hn_score", 0))
                else:
                    score = relevance_score(sc_source, title, summ, age_h)
                if part == "ai_hustle":
                    if has_ai(title):
                        score += 4.0
                    if has_hustle(title):
                        score += 3.0
                if it.get("is_paid"):
                    score -= 3.0
                if re.search(WEB3_LOW_QUALITY_HINT, title, re.I):
                    score -= 4.0

                prepped.append({
                    "url": url,
                    "norm_url": nu,
                    "domain": domain_of(url),
                    "source_key": s["key"],
                    "source_name": s["name"],
                    "lang": s["lang"],
                    "feed_title": title,
                    "feed_summary": summ[:260],
                    "feed_published": dt.astimezone(TZ_CN).strftime("%Y-%m-%dT%H:%M:%S+08:00") if dt else "",
                    "feed_age_hours": round(age_h, 2) if age_h is not None else None,
                    "relevance_score": round(score, 2),
                    "is_paid": bool(it.get("is_paid")),
                    "note": s.get("note", ""),
                    "extra_from_search": False,
                })

            prepped.sort(key=lambda x: (-x["relevance_score"], x["feed_age_hours"] if x["feed_age_hours"] is not None else 99))
            for c in prepped[:per_source_cap]:
                if c["norm_url"] not in pool:
                    pool[c["norm_url"]] = c
                    kept_from_src += 1

            source_stats.append({
                "key": s["key"], "name": s["name"], "status": f["status"],
                "raw": len(raw_items), "in_window_fresh": fresh_cnt, "kept": kept_from_src,
            })

        # 合并额外补充 URL（例如 WorkBuddy WebSearch freshness=d1 找到的链接）
        for eu in extra_urls or []:
            eu_clean = clean_url_fragment(eu.strip().rstrip(").,，。；"))
            if not eu_clean.startswith("http") or is_list_page_url(eu_clean):
                continue
            nu = norm_url(eu_clean)
            if nu in pool:
                continue
            if nu in hist_used:
                cross_day_dup += 1
                continue
            pool[nu] = {
                "url": eu_clean, "norm_url": nu, "domain": domain_of(eu_clean),
                "source_key": "extra-search", "source_name": domain_of(eu_clean),
                "lang": "zh" if re.search(r"[\u4e00-\u9fff]", eu_clean) else "en",
                "feed_title": "(外部补充候选，标题待页面核验)", "feed_summary": "",
                "feed_published": "", "feed_age_hours": None,
                "relevance_score": 8.0, "is_paid": False, "note": "WebSearch 等补充来源，须核发布时间与标题",
                "extra_from_search": True,
            }

        candidates = sorted(pool.values(), key=lambda x: (-x["relevance_score"], x["feed_age_hours"] or 0))[:per_part_pool]
        cluster_candidates(candidates)
        result_parts[part] = {
            "label": PART_TITLES[part],
            "pool_size": len(candidates),
            "source_stats": source_stats,
            "dropped": {
                "out_of_window_feed": out_of_window,
                "cross_day_url_reused": cross_day_dup,
                "list_or_category_page": list_page_dropped,
                "off_topic_or_noise": irrelevant_dropped,
            },
            "candidates": candidates,
        }

    return {
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "target_date": target_date,
        "window_hours": hours,
        "parts": result_parts,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="morning-report 多源候选发现（24h 时间窗预筛 + 跨天 URL 去重 + 事件簇分组）")
    ap.add_argument("--report", choices=["ai", "finance"], help="发现该早报对应两部分候选")
    ap.add_argument("--part", action="append", choices=list(SOURCES.keys()), help="只发现指定部分（可多次传）")
    ap.add_argument("--hours", type=float, default=24.0, help="预筛时间窗小时数（默认 24；放宽须页面核验确认）")
    ap.add_argument("--target-date", default=None, help="早报日期 YYYY-MM-DD（默认今天，用于排除当天自身历史）")
    ap.add_argument("--pool", type=int, default=45, help="每部分候选池上限（默认 45）")
    ap.add_argument("--per-source-cap", type=int, default=14, help="单一来源在每部分候选池上限（默认 14，终稿发布占比由 verify-md 另行卡 ≤50%）")
    ap.add_argument("--extra-urls-file", action="append", default=[], help="额外候选 URL 文本文件（如 WebSearch 结果）")
    ap.add_argument("--out", default=None, help="输出 JSON 路径（默认写 .workbuddy/tmp/morning-report/）")
    args = ap.parse_args()

    parts: list[str] = []
    if args.report:
        parts.extend(REPORT_PARTS[args.report])
    if args.part:
        for p in args.part:
            if p not in parts:
                parts.append(p)
    if not parts:
        parts = list(SOURCES.keys())

    extra_urls: list[str] = []
    for fpath in args.extra_urls_file:
        txt = Path(fpath).read_text(encoding="utf-8")
        extra_urls.extend(re.findall(r"https?://[^\s\]\)\"'<>，。；]+", txt))
    if not sys.stdin.isatty():
        # 管道输入时也支持直接喂 URL 列表
        try:
            piped = sys.stdin.read()
            if piped.strip() and "http" in piped:
                extra_urls.extend(re.findall(r"https?://[^\s\]\)\"'<>，。；]+", piped))
        except Exception:
            pass

    data = discover_parts(
        parts, hours=args.hours, target_date=args.target_date,
        per_part_pool=args.pool, per_source_cap=args.per_source_cap,
        extra_urls=extra_urls,
    )
    from common import runtime_dir
    out_path = Path(args.out) if args.out else runtime_dir() / f"candidates-{data['target_date']}-{time.time_ns()}.json"
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"候选池 JSON: {out_path}")
    print(f"生成时间: {data['generated_at']} | 时间窗: {args.hours}h（RSS 预筛，最终以原文页核验为准）\n")
    for part in parts:
        p = data["parts"][part]
        print(f"== {p['label']} ==")
        ok_src = [s for s in p["source_stats"] if s["status"] == "ok"]
        bad_src = [s for s in p["source_stats"] if s["status"] != "ok"]
        print(f"源状态: {len(ok_src)} 正常 / {len(bad_src)} 异常" + (f"（异常: {', '.join(s['name'] + ':' + s['status'] for s in bad_src)}）" if bad_src else ""))
        print("源分布: " + ", ".join(f"{s['name']} {s['kept']}/{s['raw']}" for s in ok_src))
        print(f"预筛剔除: {p['dropped']} | 候选池: {p['pool_size']}")
        for idx, c in enumerate(p["candidates"][:30], start=1):
            age = f"{c['feed_age_hours']}h" if c["feed_age_hours"] is not None else "未知时"
            cl = f"[簇{c['cluster_id']}x{c['cluster_size']}]" if c["cluster_size"] > 1 else ""
            print(f"  {idx:2d}. {age:>7} | {c['source_name']} {cl} {c['feed_title'][:72]}\n       {c['url']}")
        if len(p["candidates"]) > 30:
            print(f"  ... 其余 {len(p['candidates']) - 30} 条见 JSON 文件")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
