#!/usr/bin/env python3
"""GitHub Trending 多源发现、过滤、去重与可解释选题评分。

相对旧流程（parse-trending.py + trending-daily-filter.py + trending-dedup-check.sh 三段手工拼接）的改进：
1. 一个入口一次完成抓取 → 解析 → GraphQL 批量元数据 → 硬门槛过滤 → 多锚点去重 → 评分排序，
   中间不需要 agent 手工重定向 stdout 或拼接 `--cache=` 参数。
2. 解析用 HTMLParser 基于 DOM 结构而非裸正则匹配 `class="Box-row"`；即使外层 class 改名，
   只要 `<article>` / `<h2><a href="/owner/repo">` 语义结构还在就能解析，且带正则兜底与失败显式报错
   （绝不静默返回空列表假装「今天没有新项目」）。
3. 候选池防枯竭：主三榜（daily / weekly / monthly）合并；新鲜候选不足时自动补充语言趋势榜与
   GitHub Search API（近 45 天新创高星项目、近 14 天活跃高星项目），避免已写库上千后无米下锅。
4. 元数据一次 GraphQL 批量拉取（30 个/批），自动跟随 GitHub 改名/owner 迁移返回最新 nameWithOwner
   与不变的 node_id；同时拿到 isFork / license / latestRelease / open issues & PRs 等真实社区信号。
5. 每个候选的得分拆解（score_breakdown）与被丢弃原因全部写入 JSON，可审计、可复盘。

CLI：
  python3 discover.py --pool-size 6 --min-stars 1000 --out path/to/discovery.json
  python3 discover.py --offline-html DIR --pool-size 6    # 用已保存的 daily.html/weekly.html/monthly.html 回放（测试/排障）
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import timedelta
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    PipelineError, curl_fetch, gh_rest_json, gh_graphql_batch,
    now_cn, iso_cn, parse_iso_dt, read_json, state_dir, write_json,
    normalize_repo, last_err_log,
)
from dedup import WrittenIndex  # noqa: E402

MAIN_DIMS = ("daily", "weekly", "monthly")
FALLBACK_LANGS = ("python", "typescript", "go", "rust", "java")

PERIOD_RE = re.compile(r"([\d,]+)\s+stars\s+(today|this week|this month)", re.I)


def parse_int_commas(s: str) -> int:
    digits = re.sub(r"[^\d]", "", s or "")
    return int(digits) if digits else 0


class TrendingCardParser(HTMLParser):
    """基于 HTML 语义标签解析 GitHub Trending 卡片（不依赖 Box-row 等易变样式类名）。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.cards: list[dict[str, Any]] = []
        self.in_article = False
        self.article_depth = 0
        self.cur: dict[str, Any] | None = None
        self.in_h2 = False
        self.h2_depth = 0
        self.h2_text: list[str] = []
        self.in_p = False
        self.p_text: list[str] = []
        self.cur_a_href: str | None = None
        self.cur_a_text: list[str] = []

    def _begin_article(self) -> None:
        self.in_article = True
        self.article_depth = 1
        self.cur = {
            "href": "", "h2_raw": "", "description": "",
            "language": "", "stars": 0, "forks": 0,
            "period_stars": 0, "period_label": "",
            "_paras": [], "_all_text": [], "_stargazers_text": "",
            "_forks_text": "",
        }

    def _end_article(self) -> None:
        c = self.cur
        self.in_article = False
        self.cur = None
        self.cur_a_href = None
        self.cur_a_text = []
        if not c:
            return
        full = ""
        if c["href"]:
            m = re.match(r"^/([^/]+)/([^/?#]+)/?$", c["href"])
            if m:
                full = normalize_repo(f"{m.group(1)}/{m.group(2)}")
        if not full and c["h2_raw"]:
            m = re.search(r"([A-Za-z0-9_.-]+)\s*/\s*([A-Za-z0-9_.-]+)", c["h2_raw"])
            if m:
                full = normalize_repo(f"{m.group(1)}/{m.group(2)}")
        if not full:
            return  # 广告/非仓库 article 直接忽略
        paras = [p for p in c["_paras"] if p and not p.startswith("Built by")]
        desc = paras[0] if paras else ""
        all_text = " ".join(" ".join(c["_all_text"]).split())
        m_per = PERIOD_RE.search(all_text)
        period_stars, period_label = 0, ""
        if m_per:
            period_stars = parse_int_commas(m_per.group(1))
            period_label = m_per.group(2).lower()
        self.cards.append({
            "full": full,
            "description": desc,
            "language": c["language"],
            "stars": parse_int_commas(c["_stargazers_text"]),
            "forks": parse_int_commas(c["_forks_text"]),
            "period_stars": period_stars,
            "period_label": period_label,
        })

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        d = {k: (v or "") for k, v in attrs}
        if tag == "article" and not self.in_article:
            self._begin_article()
            return
        if not self.in_article or self.cur is None:
            return
        self.article_depth += 1
        if tag == "h2":
            self.in_h2 = True
            self.h2_depth = self.article_depth
            self.h2_text = []
        elif self.in_h2 and tag == "a" and d.get("href") and not self.cur["href"]:
            if re.match(r"^/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/?$", d["href"]):
                self.cur["href"] = d["href"]
        if tag == "p":
            self.in_p = True
            self.p_text = []
        if tag == "a":
            self.cur_a_href = d.get("href", "")
            self.cur_a_text = []
        if tag == "span" and d.get("itemprop") == "programmingLanguage":
            self.cur["_in_lang"] = True

    def handle_endtag(self, tag: str) -> None:
        if not self.in_article:
            return
        if tag == "h2" and self.in_h2:
            self.in_h2 = False
            if self.cur is not None:
                self.cur["h2_raw"] = " ".join("".join(self.h2_text).split())
        if tag == "p" and self.in_p:
            self.in_p = False
            if self.cur is not None:
                t = " ".join("".join(self.p_text).split()).strip()
                if t:
                    self.cur["_paras"].append(t)
        if tag == "a" and self.cur_a_href is not None:
            href = self.cur_a_href
            txt = " ".join("".join(self.cur_a_text).split()).strip()
            if href.endswith("/stargazers"):
                self.cur["_stargazers_text"] = txt
            elif href.endswith("/forks"):
                self.cur["_forks_text"] = txt
            self.cur_a_href = None
            self.cur_a_text = []
        if tag == "span":
            self.cur.pop("_in_lang", None)
        self.article_depth -= 1
        if tag == "article" or self.article_depth <= 0:
            self._end_article()

    def handle_data(self, data: str) -> None:
        if not self.in_article or self.cur is None:
            return
        if self.in_h2:
            self.h2_text.append(data)
        if self.in_p:
            self.p_text.append(data)
        if self.cur_a_href is not None:
            self.cur_a_text.append(data)
        if self.cur.get("_in_lang") and data.strip():
            self.cur["language"] = data.strip()
        self.cur["_all_text"].append(data)


def parse_trending_html(html: str, dim_label: str) -> list[dict[str, Any]]:
    parser = TrendingCardParser()
    try:
        parser.feed(html)
        parser.close()
    except Exception:
        pass
    cards = parser.cards
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    rank = 0
    for c in cards:
        if c["full"] in seen:
            continue
        seen.add(c["full"])
        rank += 1
        item = {k: v for k, v in c.items() if not k.startswith("_")}
        item["rank"] = rank
        item["dim"] = dim_label
        out.append(item)

    # 兜底：若页面结构把 article 改成了 div，退化到 <h2> 链接锚点提取（保证榜单项目不丢）
    if len(out) < 3:
        for m in re.finditer(r'<h2[^>]*>\s*<a[^>]*href="/([^"/]+)/([^"/?#]+)"', html, re.S):
            full = normalize_repo(f"{m.group(1)}/{m.group(2)}")
            if not full or full in seen:
                continue
            seen.add(full)
            rank += 1
            out.append({
                "full": full, "description": "", "language": "",
                "stars": 0, "forks": 0, "period_stars": 0, "period_label": "",
                "rank": rank, "dim": dim_label,
            })
    return out


def _merge_card(pool: dict[str, dict], card: dict[str, Any]) -> None:
    key = card["full"].lower()
    if key not in pool:
        pool[key] = {
            "full": card["full"], "description": card.get("description", ""),
            "language": card.get("language", ""), "dims": {},
        }
    p = pool[key]
    if not p["description"] and card.get("description"):
        p["description"] = card["description"]
    if not p["language"] and card.get("language"):
        p["language"] = card["language"]
    dim = card["dim"]
    # 同一 repo 在同一维度取最佳排名（理论上不重复）
    if dim not in p["dims"] or card["rank"] < p["dims"][dim]["rank"]:
        p["dims"][dim] = {
            "rank": card["rank"],
            "period_stars": card.get("period_stars", 0),
            "period_label": card.get("period_label", ""),
        }


def fetch_pool_from_web(langs: tuple[str, ...] = FALLBACK_LANGS) -> tuple[dict[str, dict], dict[str, Any]]:
    pool: dict[str, dict] = {}
    fetch_report: dict[str, Any] = {"dimensions": {}, "supplemental": [], "errors": []}
    raw_dir = state_dir() / "evidence" / "_trending" / now_cn().strftime("%Y-%m-%d")
    raw_dir.mkdir(parents=True, exist_ok=True)

    ok_dims = 0
    for dim in MAIN_DIMS:
        url = f"https://github.com/trending?since={dim}"
        try:
            code, body, _ = curl_fetch(url, timeout=35, retries=3)
            html = body.decode("utf-8", "replace")
            (raw_dir / f"{dim}.html").write_text(html, encoding="utf-8")
            if code != 200:
                raise PipelineError(f"HTTP {code}", "trending_fetch")
            cards = parse_trending_html(html, dim)
            fetch_report["dimensions"][dim] = {"url": url, "http": code, "parsed": len(cards)}
            if not cards:
                fetch_report["errors"].append(f"{dim}: HTTP 200 但解析出 0 个仓库（DOM 结构可能变更）")
                continue
            ok_dims += 1
            for c in cards:
                _merge_card(pool, c)
        except Exception as e:  # noqa: BLE001
            fetch_report["dimensions"][dim] = {"url": url, "error": str(e)}
            fetch_report["errors"].append(f"{dim}: {e}")

    if ok_dims == 0 or len(pool) < 5:
        # 主三榜 HTML 全部失败时，尝试用 Search API 救场（绝不无声空转）
        rising = search_supplemental_repos()
        for r in rising:
            _merge_card(pool, r)
        fetch_report["supplemental"].append(f"search-rescue: {len(rising)}")

    if len(pool) < 5:
        raise PipelineError(
            f"GitHub Trending 抓取与兜底后候选池仍只有 {len(pool)} 个：{json.dumps(fetch_report['errors'], ensure_ascii=False)}",
            "trending_fetch",
        )
    return pool, fetch_report


def fetch_supplemental_pool(existing: dict[str, dict], min_fresh_needed: int,
                            idx: WrittenIndex) -> list[str]:
    """新鲜候选不足时，补充语言趋势榜与 Search API，返回新增来源说明。"""
    notes: list[str] = []
    for lang in FALLBACK_LANGS:
        dim_label = f"lang:{lang}:weekly"
        url = f"https://github.com/trending/{quote(lang)}?since=weekly"
        try:
            code, body, _ = curl_fetch(url, timeout=30, retries=2)
            if code != 200:
                notes.append(f"{dim_label}: HTTP {code}")
                continue
            cards = parse_trending_html(body.decode("utf-8", "replace"), dim_label)
            for c in cards:
                _merge_card(existing, c)
            notes.append(f"{dim_label}: +{len(cards)} 抓取")
        except Exception as e:  # noqa: BLE001
            notes.append(f"{dim_label}: 失败 {e}")
        # 够用了就提前停（不必把所有语言榜都抓一遍）
        if _count_obvious_fresh(existing, idx) >= min_fresh_needed:
            return notes

    for r in search_supplemental_repos():
        _merge_card(existing, r)
    notes.append("search-api: 已合并近 45 天新创高星与近 14 天活跃高星项目")
    return notes


def _count_obvious_fresh(pool: dict[str, dict], idx: WrittenIndex) -> int:
    n = 0
    for key in pool:
        if key not in idx.by_repo_lower and key not in idx.by_node_id:
            n += 1
    return n


def search_supplemental_repos() -> list[dict[str, Any]]:
    """GitHub Search API 兜底候选（官方 JSON 接口，不受 HTML DOM 改版影响）。"""
    today = now_cn().date()
    created_cutoff = (today - timedelta(days=45)).isoformat()
    pushed_cutoff = (today - timedelta(days=14)).isoformat()
    queries = [
        ("search:rising", f"created:>={created_cutoff} stars:>800 pushed:>={pushed_cutoff} archived:false fork:false", 1),
        ("search:active", f"stars:>4000 pushed:>={pushed_cutoff} archived:false fork:false", 1),
    ]
    out: list[dict[str, Any]] = []
    rank_base = 0
    for dim_label, q, _ in queries:
        data = gh_rest_json(
            f"search/repositories?q={quote(q)}&sort=stars&order=desc&per_page=30"
        )
        items = (data or {}).get("items") or []
        for i, it in enumerate(items, 1):
            full = normalize_repo(it.get("full_name") or "")
            if not full:
                continue
            out.append({
                "full": full,
                "description": (it.get("description") or "").strip(),
                "language": it.get("language") or "",
                "stars": int(it.get("stargazers_count") or 0),
                "forks": int(it.get("forks_count") or 0),
                "period_stars": 0,
                "period_label": "",
                "rank": i + rank_base,
                "dim": dim_label,
            })
        rank_base += 30
    return out


def enrich_pool(
    pool: dict[str, dict],
    *, min_stars: int = 1000, active_days: int = 60, min_fresh_needed: int = 12,
    idx: WrittenIndex | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """GraphQL 批量补全 → 硬过滤 → 多锚点去重 → 评分。返回 (ranked_survivors, dropped, stats)。"""
    pool_map = dict(pool)
    supp_notes: list[str] = []
    # 先用本地离线索引快速估计新鲜候选数，决定是否要拉补充源
    quick_idx = idx or WrittenIndex()
    if _count_obvious_fresh(pool_map, quick_idx) < min_fresh_needed:
        notes = fetch_supplemental_pool(pool_map, min_fresh_needed, quick_idx)
        supp_notes.extend(notes)

    fulls = [v["full"] for v in pool_map.values()]
    gql = gh_graphql_batch([(f"r{i}", f) for i, f in enumerate(fulls)])

    # 先按 GraphQL 返回的 canonical nameWithOwner 合并（同一仓库因改名出现两条时归并 dims）
    merged: dict[str, dict] = {}
    dropped: list[dict[str, Any]] = []
    cutoff_active = now_cn() - timedelta(days=active_days)

    for card in pool_map.values():
        full = card["full"]
        node = gql.get(full)
        if not node or not node.get("nameWithOwner"):
            dropped.append({"repo": full, "stage": "metadata", "reason": "GraphQL 查询不到仓库（可能已删除/转私有）"})
            continue
        canon_full = node["nameWithOwner"]
        canon_l = canon_full.lower()
        if canon_l not in merged:
            merged[canon_l] = {
                "repo": canon_full, "lookup_full": full, "node_id": node.get("id", ""),
                "url": node.get("url") or f"https://github.com/{canon_full}",
                "description": (node.get("description") or card.get("description") or "").strip(),
                "homepage": node.get("homepageUrl") or "",
                "stars": int(node.get("stargazerCount") or 0),
                "forks": int(node.get("forkCount") or 0),
                "language": ((node.get("primaryLanguage") or {}).get("name") or card.get("language") or ""),
                "license": ((node.get("licenseInfo") or {}).get("spdxId") or ""),
                "license_name": ((node.get("licenseInfo") or {}).get("name") or ""),
                "archived": bool(node.get("isArchived")),
                "is_fork": bool(node.get("isFork")),
                "parent_repo": ((node.get("parent") or {}) or {}).get("nameWithOwner") or "",
                "pushed_at": node.get("pushedAt") or "",
                "created_at": node.get("createdAt") or "",
                "branch": ((node.get("defaultBranchRef") or {}).get("name") or "main"),
                "commit_date": (((node.get("defaultBranchRef") or {}).get("target") or {}).get("committedDate") or ""),
                "latest_release": (node.get("latestRelease") or {}).get("tagName") or "",
                "latest_release_date": (node.get("latestRelease") or {}).get("publishedAt") or "",
                "topics": [n["topic"]["name"] for n in ((node.get("repositoryTopics") or {}).get("nodes") or []) if n.get("topic")],
                "open_issues": int(((node.get("issues") or {}) or {}).get("totalCount") or 0),
                "open_prs": int(((node.get("pullRequests") or {}) or {}).get("totalCount") or 0),
                "has_issues_enabled": bool(node.get("hasIssuesEnabled", True)),
                "dims": {},
            }
        for dk, dv in card["dims"].items():
            cur = merged[canon_l]["dims"].get(dk)
            if cur is None or dv.get("rank", 999) < cur.get("rank", 999):
                merged[canon_l]["dims"][dk] = dict(dv)

    # 硬门槛过滤
    survivors_pre_dedup: list[dict[str, Any]] = []
    for canon_l, item in merged.items():
        reason = _hard_filter_reason(item, min_stars, cutoff_active)
        if reason:
            dropped.append({"repo": item["repo"], "stage": "hard_filter", "reason": reason})
            continue
        survivors_pre_dedup.append(item)

    # 多锚点去重（含改名 node_id 二次核验）
    idx = idx or WrittenIndex()
    resolved_existing = idx.resolve_colliding_written_repos([s["repo"] for s in survivors_pre_dedup])
    survivors: list[dict[str, Any]] = []
    for item in survivors_pre_dedup:
        r = idx.lookup(item["repo"], item["lookup_full"], item["node_id"], resolved_existing)
        if r["written"]:
            dropped.append({
                "repo": item["repo"], "stage": "dedup",
                "reason": f"already_written:{r['reason']}:{r['matched_repo']}",
                "existing_path": (r.get("existing") or {}).get("path", ""),
            })
            continue
        item["dedup_info"] = {
            "same_owner_written": r.get("same_owner_written", []),
            "same_repo_name_written": r.get("same_repo_name_written", []),
        }
        survivors.append(item)

    # 评分与多样性排序
    for item in survivors:
        score, breakdown = score_candidate(item)
        item["score"] = round(score, 2)
        item["score_breakdown"] = breakdown
    ordered = _diversity_order(survivors)

    stats = {
        "raw_unique_cards": len(pool_map),
        "after_canonical_merge": len(merged),
        "survivors_fresh": len(ordered),
        "supplemental_notes": supp_notes,
        "dropped_by_stage": {
            stage: sum(1 for d in dropped if d["stage"] == stage)
            for stage in ("metadata", "hard_filter", "dedup")
        },
    }
    return ordered, dropped, stats


def _hard_filter_reason(item: dict[str, Any], min_stars: int, cutoff_active: Any) -> str:
    if item["archived"]:
        return "已归档仓库"
    if item["is_fork"]:
        return f"fork 仓库（上游 {item['parent_repo'] or '?'}，避免与主仓重复解读）"
    if len(item["description"]) < 8:
        return "缺少有效 description（无法确认技术定位）"
    if item["stars"] < min_stars:
        return f"stars {item['stars']} < 门槛 {min_stars}"
    pushed = parse_iso_dt(item["pushed_at"])
    if pushed is None or pushed < cutoff_active.astimezone(pushed.tzinfo):
        return f"超过 {active_days_str(cutoff_active)} 无代码提交（pushed_at={item['pushed_at'][:10]}）"
    ratio = item["forks"] / max(item["stars"], 1)
    if item["stars"] >= 20000 and ratio < 0.008:
        return f"star/fork 比异常（stars={item['stars']}, forks={item['forks']}，疑似刷量收藏）"
    return ""


def active_days_str(cutoff_active: Any) -> str:
    days = (now_cn() - cutoff_active.astimezone(now_cn().tzinfo)).days
    return f"{days} 天"


def _velocity_per_day(item: dict[str, Any]) -> float:
    best = 0.0
    for dim, info in item["dims"].items():
        ps = float(info.get("period_stars") or 0)
        lbl = info.get("period_label") or ""
        if ps <= 0:
            continue
        if lbl == "today" or dim == "daily":
            v = ps
        elif lbl == "this week" or "weekly" in dim:
            v = ps / 7.0
        else:
            v = ps / 30.0
        best = max(best, v)
    return best


def score_candidate(item: dict[str, Any]) -> tuple[float, dict[str, float | str]]:
    dims = item["dims"]
    main_present = [d for d in MAIN_DIMS if d in dims]
    main_count = len(main_present)
    cross_bonus = {0: 4.0, 1: 8.0, 2: 18.0, 3: 26.0}[main_count]

    if main_present:
        best_rank = min(int(dims[d]["rank"]) for d in main_present)
        rank_score = max(4.0, 28.0 - 1.5 * (best_rank - 1))
    elif dims:
        best_rank = min(int(v["rank"]) for v in dims.values() if "rank" in v)
        rank_score = max(4.0, 16.0 - best_rank)
    else:
        best_rank = 0
        rank_score = 8.0

    vel = _velocity_per_day(item)
    vel_score = min(22.0, 3.2 * math.log2(1.0 + vel))

    stars = max(int(item["stars"]), 1)
    scale_score = min(18.0, max(0.0, 6.0 * (math.log10(stars) - 2.0)))
    fork_ratio = item["forks"] / stars
    fork_score = min(10.0, 45.0 * fork_ratio)

    activity_bonus = 0.0
    if item.get("has_issues_enabled", True) and (int(item.get("open_issues") or 0) + int(item.get("open_prs") or 0)) >= 10:
        activity_bonus = 4.0

    pushed = parse_iso_dt(item["pushed_at"])
    days_since_push = (now_cn().astimezone() - pushed.astimezone()).days if pushed else 999
    fresh_score = 5.0 if days_since_push <= 7 else (3.0 if days_since_push <= 14 else 1.0)

    rel_date = parse_iso_dt(item.get("latest_release_date") or "")
    rel_score = 0.0
    if item.get("latest_release") and rel_date:
        rel_age_days = (now_cn().astimezone() - rel_date.astimezone()).days
        rel_score = 3.0 if rel_age_days <= 365 else 1.0

    lic = item.get("license") or ""
    lic_score = 3.0 if (lic and lic != "NOASSERTION") else 0.0

    penalty = 0.0
    penalty_reasons: list[str] = []
    name_l = item["repo"].split("/", 1)[1].lower()
    topics_l = {str(t).lower() for t in (item.get("topics") or [])}
    if name_l.startswith("awesome") or "awesome-list" in topics_l:
        penalty -= 20.0
        penalty_reasons.append("awesome 清单类项目降权")
    if (item.get("dedup_info") or {}).get("same_repo_name_written"):
        penalty -= 18.0
        penalty_reasons.append("同名仓库已有不同 owner 文章，防撞车降权")
    desc_l = (item["description"] or "").lower()
    if "continuation of" in desc_l or "community fork" in desc_l:
        penalty -= 20.0
        penalty_reasons.append("社区接续 fork/分叉延续项目降权（优先原创主仓）")

    total = (
        cross_bonus + rank_score + vel_score + scale_score + fork_score
        + activity_bonus + fresh_score + rel_score + lic_score + penalty
    )
    breakdown: dict[str, float | str] = {
        "跨榜热度": round(cross_bonus, 2),
        "榜单排名": round(rank_score, 2),
        "star 增长动能": round(vel_score, 2),
        "社区规模": round(scale_score, 2),
        "fork 真实使用比": round(fork_score, 2),
        "issue/PR 活跃度": round(activity_bonus, 2),
        "维护新鲜度": round(fresh_score, 2),
        "版本发布节奏": round(rel_score, 2),
        "许可证规范": round(lic_score, 2),
        "扣分合计": round(penalty, 2),
        "扣分说明": "；".join(penalty_reasons) if penalty_reasons else "无",
        "主榜在榜数": str(main_count),
        "最佳名次": str(best_rank),
    }
    return total, breakdown


def _diversity_order(survivors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """确定性排序 + 同批次 owner 多样性贪心：同一 owner 在本轮已入选过，后续有效分 -25。"""
    remaining = list(survivors)
    chosen: list[dict[str, Any]] = []
    used_owners: set[str] = set()
    while remaining:
        best = None
        best_eff = -1e9
        best_key = None
        for item in remaining:
            owner_l = item["repo"].split("/", 1)[0].lower()
            owner_pen = -25.0 if owner_l in used_owners else 0.0
            eff = item["score"] + owner_pen
            # 确定性与人工可读 tie-break：有效分高优先，平分时原始 score 高、名次靠前、名字字典序小优先
            cand_tie = (item["score"], -int(item["score_breakdown"]["最佳名次"]), item["repo"].lower())
            if best is None:
                best, best_eff = item, eff
            else:
                best_tie = (best["score"], -int(best["score_breakdown"]["最佳名次"]), best["repo"].lower())
                if eff > best_eff + 1e-6 or (abs(eff - best_eff) <= 1e-6 and _tie_better(cand_tie, best_tie)):
                    best, best_eff = item, eff
        if best is None:
            break
        item = dict(best)
        if item["repo"].split("/", 1)[0].lower() in used_owners:
            item["score_breakdown"]["同批次同 owner 分散降权"] = -25.0
            item["effective_pick_score"] = round(best_eff, 2)
        else:
            item["effective_pick_score"] = round(best_eff, 2)
        used_owners.add(item["repo"].split("/", 1)[0].lower())
        chosen.append(item)
        remaining = [x for x in remaining if x["repo"].lower() != item["repo"].lower()]
    return chosen


def _tie_better(cand_tie: tuple, best_tie: tuple) -> bool:
    # score 高优先；最佳名次数字小优先（前面存的是 -rank，所以大优先）；名字字典序小优先
    if cand_tie[0] != best_tie[0]:
        return cand_tie[0] > best_tie[0]
    if cand_tie[1] != best_tie[1]:
        return cand_tie[1] > best_tie[1]
    return cand_tie[2] < best_tie[2]


def discover_candidates(
    *, pool_size: int = 6, min_stars: int = 1000, active_days: int = 60,
    offline_html_dir: str = "", idx: WrittenIndex | None = None,
) -> dict[str, Any]:
    if offline_html_dir:
        pool: dict[str, dict] = {}
        dim_report: dict[str, Any] = {}
        for dim in MAIN_DIMS:
            fp = Path(offline_html_dir) / f"{dim}.html"
            if not fp.is_file():
                dim_report[dim] = {"error": "文件不存在"}
                continue
            cards = parse_trending_html(fp.read_text(encoding="utf-8", errors="ignore"), dim)
            dim_report[dim] = {"parsed": len(cards), "offline": True}
            for c in cards:
                _merge_card(pool, c)
        fetch_report = {"dimensions": dim_report, "supplemental": [], "errors": [], "offline": True}
    else:
        pool, fetch_report = fetch_pool_from_web()

    ranked, dropped, stats = enrich_pool(
        pool, min_stars=min_stars, active_days=active_days,
        min_fresh_needed=max(10, pool_size * 2), idx=idx,
    )
    stats["fetch"] = fetch_report
    result = {
        "generated_at": iso_cn(),
        "stats": stats,
        "selected_pool": ranked[:pool_size],
        "ranked_summary": [
            {"repo": x["repo"], "stars": x["stars"], "language": x["language"],
             "score": x["score"], "effective_pick_score": x["effective_pick_score"],
             "dims": {k: v["rank"] for k, v in x["dims"].items()}}
            for x in ranked[:30]
        ],
        "dropped_sample": dropped[:40],
    }
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="GitHub Trending 多源选题发现（自包含、可解释评分）")
    ap.add_argument("--pool-size", type=int, default=6, help="返回前多少个未写候选详情（默认 6）")
    ap.add_argument("--min-stars", type=int, default=1000, help="最低 stars 门槛（默认 1000）")
    ap.add_argument("--active-days", type=int, default=60, help="最近多少天内有代码提交（默认 60）")
    ap.add_argument("--offline-html", default="", help="可选：从本地目录读取 daily/weekly/monthly.html 回放")
    ap.add_argument("--out", default="", help="可选：完整 JSON 结果写入路径")
    args = ap.parse_args()

    result = discover_candidates(
        pool_size=max(1, args.pool_size), min_stars=args.min_stars,
        active_days=max(7, args.active_days), offline_html_dir=args.offline_html,
    )
    if args.out:
        write_json(Path(args.out), result)
    # stdout 打印精简摘要，完整池详情在 out 文件里
    brief = {
        "stats": {k: v for k, v in result["stats"].items() if k != "fetch"},
        "fetch_errors": result["stats"]["fetch"].get("errors", []),
        "top_picks": [
            {
                "repo": x["repo"], "stars": x["stars"], "language": x["language"],
                "score": x["score"], "dims": {k: v["rank"] for k, v in x["dims"].items()},
            }
            for x in result["selected_pool"]
        ],
        "out": args.out or None,
    }
    print(json.dumps(brief, ensure_ascii=False, indent=2))
    return 0 if result["selected_pool"] else 3


def _entry() -> int:
    try:
        return main()
    except PipelineError as e:
        print(json.dumps({"status": "error", "stage": e.stage, "error": str(e)}, ensure_ascii=False))
        return 1
    except Exception as e:  # noqa: BLE001
        import traceback
        last_err_log(f"discover 未预期异常: {traceback.format_exc()}")
        print(json.dumps({"status": "error", "stage": "unexpected", "error": str(e)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(_entry())
