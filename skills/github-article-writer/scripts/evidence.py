#!/usr/bin/env python3
"""仓库深度取证与可自包含阅读的 context.md 证据包生成。

每个入选候选生成一个独立目录（位于 state/github-article-writer/evidence/ 下）：
  meta.json          GraphQL 实时元数据 + Trending 排名/得分拆解 + 同 owner 已写清单 + 指定 slug
  readme.md          README 全文（原文）
  tree.txt           裁剪后的目录结构 + 目录文件数统计
  manifests.json     pyproject.toml / package.json / Cargo.toml / go.mod 等真实内容
  releases.json      最近 5 个 Release（tag / 发布时间 / 摘要）
  commits.json       最近 10 次提交（日期 + 首行 message）
  docs.md            补充官方文档摘录（README 不足或存在架构文档时）
  context.md         自包含任务包 = 任务契约 + 已核实元数据 + 同 owner 防撞提示 + 上述全部证据精选

防「无米硬写」：若 README + 文档证据不足以支撑可验证技术文章（assess_evidence 不通过），
标记 usable=False 并写明原因，调度方自动顺延下一个候选，绝不让模型凭仓库名编文章。
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    gh_graphql_batch, gh_rest, gh_rest_json, iso_cn, now_cn, write_json, write_text_atomic,
    normalize_repo,
)
from contract import render_writing_contract  # noqa: E402

MANIFEST_PRIORITY = (
    "pyproject.toml", "package.json", "Cargo.toml", "go.mod",
    "requirements.txt", "setup.py", "CMakeLists.txt", "Dockerfile",
    "docker-compose.yml", "compose.yml", "Makefile",
)

DOC_NAME_PRIORITY = (
    "architecture", "arch", "design", "getting-started", "quickstart", "quick-start",
    "overview", "internals", "concepts", "cli", "configuration",
)

SKIP_DIR_PARTS = {
    "node_modules", ".git", "dist", "build", "vendor", "__pycache__", ".next",
    ".venv", "venv", "target", "out", "coverage", ".github", "assets", "static/img",
    "docs/images", "docs/img",
}


def wrap_long_lines(text: str, width: int = 600) -> str:
    """把超长单行（压缩后的 minified 配置等）折行，避免 Read 工具按 2000 字符截断丢内容。"""
    out = []
    for ln in (text or "").splitlines():
        if len(ln) <= width:
            out.append(ln)
        else:
            for i in range(0, len(ln), width):
                out.append(ln[i:i + width])
    return "\n".join(out)


def _fetch_file_raw(repo: str, path: str) -> str:
    # 单个文件补证不宜死等：20s 超时 + 2 次尝试，整体由并发池总时限与 cancel_futures 兜底
    code, out = gh_rest(f"repos/{repo}/contents/{quote(path)}", raw_accept=True, timeout=20, retries=2)
    if code != 0 or not out:
        return ""
    return out.decode("utf-8", "replace")


def collect_repo_evidence(candidate: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    """抓取单仓库证据并写入 out_dir，返回包含 usable 与 context_md 路径的结果字典。"""
    repo = candidate["repo"]
    branch = candidate.get("branch") or "main"
    out_dir.mkdir(parents=True, exist_ok=True)

    tasks = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        tasks["readme"] = ex.submit(
            lambda: gh_rest(f"repos/{repo}/readme", raw_accept=True, timeout=40)
        )
        tasks["tree"] = ex.submit(
            lambda: gh_rest_json(f"repos/{repo}/git/trees/{quote(branch)}?recursive=1", timeout=45)
        )
        tasks["releases"] = ex.submit(
            lambda: gh_rest_json(f"repos/{repo}/releases?per_page=5", timeout=30)
        )
        tasks["commits"] = ex.submit(
            lambda: gh_rest_json(f"repos/{repo}/commits?per_page=10", timeout=30)
        )
        fetched: dict[str, Any] = {}
        for name, fut in tasks.items():
            try:
                fetched[name] = fut.result(timeout=65)
            except Exception as e:  # noqa: BLE001
                fetched[name] = e

    # README
    readme_text = ""
    r_res = fetched.get("readme")
    if isinstance(r_res, tuple) and r_res[0] == 0:
        readme_text = r_res[1].decode("utf-8", "replace")
    if len(readme_text.strip()) < 50:
        # 兜底：Contents API 根目录探测常见 README 大小写/位置变体
        for cand_path in ("README.md", "readme.md", "README.rst", "README.txt", "README_zh.md", "README.en.md"):
            t = _fetch_file_raw(repo, cand_path)
            if len(t.strip()) >= 50:
                readme_text = t
                break

    # 目录树裁剪
    tree_data = fetched.get("tree")
    tree_items = (tree_data or {}).get("tree") if isinstance(tree_data, dict) else None
    if not isinstance(tree_items, list):
        tree_items = []
    tree_truncated = bool((tree_data or {}).get("truncated")) if isinstance(tree_data, dict) else False

    paths = [it.get("path", "") for it in tree_items if it.get("type") == "blob" and it.get("path")]
    clean_paths = [
        p for p in paths
        if not any(part in p.split("/") or p.startswith(part) for part in SKIP_DIR_PARTS)
    ]
    # 若粗过滤误删过多（例如目录名带 assets 的源码目录），退回只排除重型构建目录
    heavy_only = {"node_modules", ".git", "dist", "build", "vendor", "__pycache__", ".next", ".venv", "venv", "target"}
    clean_paths = [
        p for p in paths
        if not any(part in heavy_only for part in p.split("/")) and not re.search(r"\.(png|jpg|jpeg|gif|svg|webp|mp4|zip|bin|woff2?|ttf|ico)$", p, re.I)
    ]

    dir_counter: Counter[str] = Counter()
    for p in paths:
        parts = p.split("/")
        prefix = "/".join(parts[:2]) if len(parts) > 2 else parts[0]
        dir_counter[prefix] += 1

    top_level: set[str] = set()
    for it in tree_items:
        p = it.get("path", "")
        if p and "/" not in p.strip("/"):
            top_level.add(p + ("/" if it.get("type") == "tree" else ""))

    tree_lines = [f"## 顶层条目（{len(top_level)}）", ", ".join(sorted(top_level))[:1500], "", "## 主要目录文件数（前 40）"]
    for d, n in dir_counter.most_common(40):
        tree_lines.append(f"- {d}: {n} 个文件")

    # 根目录精确匹配 manifest（也支持 package.json 在根目录）
    root_names = {x.rstrip("/") for x in top_level}
    manifests_present = [m for m in MANIFEST_PRIORITY if m in root_names][:4]

    doc_paths = sorted(
        [p for p in clean_paths if re.match(r"^(docs?|documentation)/.*\.(md|mdx|rst)$", p, re.I)],
        key=lambda p: (_doc_rank(p), p),
    )[:30]
    example_paths = sorted(
        [p for p in clean_paths if re.match(r"^(examples?|samples?)/", p, re.I) and not p.endswith((".lock", ".jsonl"))],
        key=lambda p: (p.count("/"), p),
    )[:30]
    src_dirs_hint = [
        p for p in clean_paths if p.count("/") <= 2 and re.search(r"\.(py|rs|go|ts|tsx|js|c|cc|cpp|h|java)$", p)
    ][:45]

    tree_lines.append("\n## 关键文档（docs/）")
    tree_lines += [f"- {p}" for p in doc_paths] or ["- （无 docs 目录）"]
    tree_lines.append("\n## 示例入口（examples/）")
    tree_lines += [f"- {p}" for p in example_paths] or ["- （无 examples 目录）"]
    tree_lines.append("\n## 浅层源码文件抽样")
    tree_lines += [f"- {p}" for p in src_dirs_hint] or ["- （未抽取到浅层源码文件）"]
    if tree_truncated:
        tree_lines.append("\n（注：GitHub Trees API 返回 truncated=true，目录树仅覆盖部分路径）")
    tree_txt = "\n".join(tree_lines)

    # 并发抓 manifests、补充 docs 与 1~2 个示例 README/入口
    manifests: dict[str, str] = {}
    docs_texts: dict[str, str] = {}
    selected_docs: list[str] = []
    for p in doc_paths[:2]:
        selected_docs.append(p)
    # 若无 docs 目录但 README 很短，尝试抓 examples 下说明或入口文件补证
    if len(readme_text) < 2500 and not selected_docs:
        for p in example_paths[:3]:
            if p.endswith((".py", ".ts", ".rs", ".go", ".js", ".sh")):
                selected_docs.append(p)
                break

    from concurrent.futures import TimeoutError as FuturesTimeoutError
    ex2 = ThreadPoolExecutor(max_workers=5)
    try:
        futs = {}
        for m in manifests_present:
            futs[ex2.submit(_fetch_file_raw, repo, m)] = ("manifest", m)
        for p in selected_docs:
            futs[ex2.submit(_fetch_file_raw, repo, p)] = ("doc", p)
        try:
            for fut in as_completed(futs, timeout=50):
                kind, name = futs[fut]
                try:
                    txt = fut.result(timeout=3) or ""
                except Exception:  # noqa: BLE001
                    txt = ""
                txt = txt.strip()
                if txt:
                    if kind == "manifest":
                        manifests[name] = txt[:9000]
                    else:
                        docs_texts[name] = txt[:12000]
        except FuturesTimeoutError:
            # 50s 未完成的次要补证直接放弃，保住已完成的清单/文档结果，绝不拖垮整个候选取证
            pass
    finally:
        ex2.shutdown(wait=False, cancel_futures=True)

    releases_raw = fetched.get("releases")
    releases = []
    if isinstance(releases_raw, list):
        for r in releases_raw[:5]:
            releases.append({
                "tag_name": r.get("tag_name") or "",
                "name": r.get("name") or "",
                "published_at": r.get("published_at") or "",
                "body": (r.get("body") or "")[:1500],
            })

    commits_raw = fetched.get("commits")
    commits = []
    if isinstance(commits_raw, list):
        for c in commits_raw[:10]:
            cm = c.get("commit") or {}
            msg = (cm.get("message") or "").splitlines()[0][:200] if (cm.get("message") or "") else ""
            date = ((cm.get("author") or {}).get("date") or (cm.get("committer") or {}).get("date") or "")
            commits.append({"date": date, "message": msg})

    # 证据充足度评估（宁可换候选，也不让模型凭空编文章）
    evidence_chars = len(readme_text.strip()) + sum(len(v) for v in docs_texts.values()) + sum(len(v) for v in manifests.values()) * 2
    usable = True
    unusable_reason = ""
    if len(readme_text.strip()) < 500 and evidence_chars < 2600:
        usable = False
        unusable_reason = (
            f"公开文档过少（README {len(readme_text.strip())} 字符，补充文档 {len(docs_texts)} 篇，合计有效证据 {evidence_chars} 字符），"
            "不足以支撑可验证的技术长文"
        )

    meta_full = dict(candidate)
    meta_full["evidence_chars"] = evidence_chars
    meta_full["readme_chars"] = len(readme_text)
    meta_full["evidence_collected_at"] = iso_cn()

    write_json(out_dir / "meta.json", meta_full)
    write_text_atomic(out_dir / "readme.md", readme_text or "（未获取到 README）\n")
    write_text_atomic(out_dir / "tree.txt", tree_txt + "\n")
    write_json(out_dir / "paths.json", sorted(set(clean_paths))[:12000])
    write_json(out_dir / "manifests.json", manifests)
    write_json(out_dir / "releases.json", releases)
    write_json(out_dir / "commits.json", commits)
    write_json(out_dir / "docs.json", docs_texts)

    context_md = build_context_md(meta_full, out_dir)
    write_text_atomic(out_dir / "context.md", context_md)

    return {
        "repo": repo, "usable": usable, "reason": unusable_reason,
        "evidence_dir": str(out_dir), "context_md": str(out_dir / "context.md"),
        "readme_chars": len(readme_text), "evidence_chars": evidence_chars,
        "context_chars": len(context_md),
    }


def _doc_rank(path: str) -> tuple[int, int]:
    name = path.rsplit("/", 1)[-1].lower()
    for i, key in enumerate(DOC_NAME_PRIORITY):
        if key in name:
            return (i, len(path))
    return (len(DOC_NAME_PRIORITY), len(path))


def suggest_shape(candidate: dict[str, Any], readme_text: str, tree_txt: str) -> str:
    """按证据信号路由文章主形态（与 references/article-shapes.md 对齐）。"""
    text_l = (readme_text[:18000] + "\n" + json.dumps(candidate.get("topics", []))).lower()
    created = candidate.get("created_at", "")
    days_old = 9999
    from common import parse_iso_dt
    cdt = parse_iso_dt(created)
    if cdt:
        days_old = (now_cn().astimezone() - cdt.astimezone()).days

    arch_hits = sum(
        1 for kw in (
            "architecture", "benchmark", "latency", "throughput", "scheduler", "runtime",
            "distributed", "compiler", "planner", "memory", "parallel", "consensus",
            "vector", "executor", "protocol", "state machine", "并发", "架构", "调度",
        )
        if kw in text_l
    )
    cli_code_blocks = len(re.findall(r"```(?:bash|sh|shell|zsh|console)\b", readme_text, re.I))
    if arch_hits >= 5 and (len(readme_text) >= 6000 or "docs/" in tree_txt):
        return "原理拆解"
    if cli_code_blocks >= 6 and ("install" in text_l or "quickstart" in text_l or "快速开始" in text_l):
        return "快速上手"
    if days_old < 120 and len(readme_text) < 7000:
        return "实验性评估"
    if len(readme_text) >= 8000 and arch_hits >= 3:
        return "原理拆解"
    return "项目导读"




def _topics_for(candidate: dict[str, Any], readme: str) -> list[str]:
    """与站点 data/topics.yaml 严格对齐的受控 topics（只返回合法 key 或空列表）。"""
    blob = " ".join([
        candidate["repo"], candidate.get("description", ""), " ".join(candidate.get("topics", [])),
        readme[:4000],
    ]).lower()
    coding_hits = any(k in blob for k in (
        "claude code", "codex", "coding agent", "aider", "opencode", "cursor",
        "mcp server", "code review", "cli agent",
    ))
    agent_hits = any(k in blob for k in (
        "multi-agent", "multi agent", "ai agent", "agent framework", "agent memory",
        "langgraph", "rag", "tool calling", "智能体",
    ))
    tool_hits = any(k in blob for k in ("open-source", "cli", "toolkit", "framework", "sdk", "开源工具"))
    if coding_hits and not agent_hits:
        return ["coding-agent"]
    if agent_hits:
        return ["ai-agent"]
    if coding_hits:
        return ["coding-agent"]
    return []


def build_context_md(meta: dict[str, Any], evidence_dir: Path) -> str:
    draft_json = meta.get("draft_json_path") or str(evidence_dir / "draft.json")
    shape_hint = meta.get("shape_hint") or "项目导读"
    parts: list[str] = []
    parts.append(f"# 仓库证据包与写作任务：{meta['repo']}\n")
    parts.append(f"- 规范仓库全名（frontmatter `github_repo` 将用此值，脚本自动写入）：`{meta['repo']}`")
    parts.append(f"- 仓库 node_id（脚本自动记录用于跨改名去重）：`{meta.get('node_id', '')}`")
    parts.append(f"- 本次指定文章 slug（脚本固定，模型无需处理）：`{meta.get('slug', '')}`")
    parts.append(f"- 你的唯一交付物（用 Write 写这个 JSON 文件）：`{draft_json}`\n")

    parts.append(render_writing_contract(draft_json, shape_hint))
    parts.append("\n---\n\n## 已核实仓库元数据（GitHub GraphQL 实时返回）\n")
    check_date = now_cn().strftime("%Y-%m-%d")
    meta_rows = [
        ("仓库", f"[{meta['repo']}]({meta.get('url') or ('https://github.com/' + meta['repo'])})"),
        ("Stars / Forks", f"{meta.get('stars', 0):,} / {meta.get('forks', 0):,}（核对日期 {check_date}）"),
        ("主要语言", meta.get("language") or "未标明"),
        ("许可证", meta.get("license_name") or meta.get("license") or "未标明（采用前请自行核实）"),
        ("最新 Release", f"{meta.get('latest_release') or '无正式 Release'}" + (f"（{(meta.get('latest_release_date') or '')[:10]}）" if meta.get("latest_release_date") else "")),
        ("最近代码提交", f"{(meta.get('commit_date') or meta.get('pushed_at') or '')[:10]}（默认分支 `{meta.get('branch', 'main')}`）"),
        ("创建时间", (meta.get("created_at") or "")[:10]),
        ("开放 Issue / PR", f"{meta.get('open_issues', 0)} / {meta.get('open_prs', 0)}"),
        ("Trending 在榜表现", "、".join(f"{d} 第 {v['rank']} 名" + (f"（+{v['period_stars']:,} stars）" if v.get("period_stars") else "") for d, v in (meta.get("dims") or {}).items()) or "补充候选池来源"),
        ("一句话定位（官方 description）", meta.get("description") or ""),
        ("主页 / 文档站", meta.get("homepage") or "未填写"),
        ("主题标签", ", ".join(meta.get("topics") or []) or "无"),
        ("选题综合评分", f"{meta.get('score', '')} / 100+（跨榜热度、排名、增长动能、社区规模、fork 比、维护新鲜度等综合加权）"),
    ]
    parts.append("\n以下速览表已由脚本用真实 API 数据生成，无需你重复写进 `body`（你可在 `lead` 中定性提及热度与在榜情况）：\n")
    parts.append("| 项目信息 | 内容 |\n| --- | --- |")
    for k, v in meta_rows:
        val_clean = str(v).replace("|", "\\|").replace("\n", " ")
        parts.append(f"| {k} | {val_clean} |")
    parts.append("\n")

    sibs = (meta.get("dedup_info") or {}).get("same_owner_written") or []
    if sibs:
        parts.append("### ⚠️ 同 owner 已发布文章（避免选题角度重叠，写出本仓库独有的机制差异）\n")
        for s in sibs:
            parts.append(f"- `{s.get('repo', '')}` → 《{s.get('title', '')}》（slug: `{s.get('slug', '')}`）")
        parts.append("")

    parts.append("\n---\n\n## 证据材料（以下内容为唯一事实依据，禁止超出证据编造命令/版本/数字）\n")
    readme_raw = (evidence_dir / "readme.md").read_text(encoding="utf-8", errors="ignore")
    # 限制 README 进入 context 的长度到 ~32k 字符（保留完整安装/用法/架构段落：前 24k + 尾部 8k 常见 FAQ/troubleshooting）
    if len(readme_raw) > 34000:
        readme_cut = readme_raw[:26000] + "\n\n…（中段超长部分省略，完整 README 见同目录 readme.md，可用 Read 补读）…\n\n" + readme_raw[-8000:]
    else:
        readme_cut = readme_raw
    parts.append("### README 原文（以下为原始 Markdown，未做二次围栏包裹）\n\n" + wrap_long_lines(readme_cut) + "\n\n")

    tree_txt = (evidence_dir / "tree.txt").read_text(encoding="utf-8", errors="ignore")
    parts.append("### 目录结构与模块地图\n\n~~~~text\n" + wrap_long_lines(tree_txt) + "\n~~~~\n")

    manifests = json.loads((evidence_dir / "manifests.json").read_text(encoding="utf-8") or "{}")
    if manifests:
        parts.append("### 构建与包清单（pyproject / package.json / Cargo.toml / go.mod —— CLI 入口与依赖的真实来源）\n")
        for name, txt in manifests.items():
            parts.append(f"#### `{name}`\n\n```toml\n{wrap_long_lines(txt)}\n```\n")

    releases = json.loads((evidence_dir / "releases.json").read_text(encoding="utf-8") or "[]")
    parts.append("### 近期 Release（前 5 个）\n")
    if releases:
        for r in releases:
            parts.append(f"#### {r['tag_name']} {r['name']}（{r['published_at'][:10]}）\n{wrap_long_lines(r['body'][:1200]) or '（无发布说明）'}\n")
    else:
        parts.append("（无 GitHub Release，可能以滚动提交或包管理器分发为主）\n")

    commits = json.loads((evidence_dir / "commits.json").read_text(encoding="utf-8") or "[]")
    parts.append("### 最近提交（维护活跃度证据）\n")
    for c in commits:
        parts.append(f"- `{c['date'][:10]}` {c['message']}")
    parts.append("")

    docs = json.loads((evidence_dir / "docs.json").read_text(encoding="utf-8") or "{}")
    if docs:
        parts.append("### 补充文档摘录\n")
        for name, txt in docs.items():
            parts.append(f"#### `{name}`\n\n" + wrap_long_lines(txt[:12000]) + "\n")

    ctx = "\n".join(parts)
    # 硬上限保护：避免单文件超过 ~110k 字符导致单次 Read 截断（Read 默认 2000 行）
    lines = ctx.splitlines()
    if len(lines) > 1650:
        ctx = "\n".join(lines[:1650]) + "\n\n…（证据包已达单次读取行数上限；如需更多细节，可直接 Read 本目录下 readme.md / docs.json）…\n"
    return ctx


def prepare_for_candidate(candidate: dict[str, Any], out_dir: Path, slug: str,
                          draft_json_path: str, used_topics_check: list[str] | None = None) -> dict[str, Any]:
    """准备单个候选的证据包并返回 plan 条目。"""
    repo_safe = candidate["repo"].replace("/", "__")
    ev_dir = out_dir / repo_safe
    ev_dir.mkdir(parents=True, exist_ok=True)
    cand = dict(candidate)
    cand["slug"] = slug
    cand["draft_json_path"] = draft_json_path

    result = collect_repo_evidence(cand, ev_dir)
    readme = (ev_dir / "readme.md").read_text(encoding="utf-8", errors="ignore")
    tree_txt = (ev_dir / "tree.txt").read_text(encoding="utf-8", errors="ignore")
    shape = suggest_shape(cand, readme, tree_txt)
    cand["shape_hint"] = shape
    cand["topics_auto"] = _topics_for(cand, readme)

    # 重新写入带 shape/slug/draft_json 的完整 context.md（collect_repo_evidence 里第一次写时缺 shape）
    write_json(ev_dir / "meta.json", cand)
    ctx = build_context_md(cand, ev_dir)
    write_text_atomic(ev_dir / "context.md", ctx)
    result["context_chars"] = len(ctx)
    result.update({
        "slug": slug, "draft_json": draft_json_path, "shape_hint": shape,
        "topics_auto": cand["topics_auto"],
    })
    return result


# 单仓库手动模式入口（用户给一个 GitHub 链接要求写文章时，与每日 Trending 共用同一取证与质量管线）
def fetch_candidate_meta_for_single(repo_input: str) -> dict[str, Any]:
    norm = normalize_repo(repo_input)
    if not norm:
        raise ValueError(f"非法的 GitHub 仓库标识: {repo_input!r}")
    res = gh_graphql_batch([("q0", norm)])
    node = res.get(norm)
    if not node or not node.get("nameWithOwner"):
        raise RuntimeError(f"GitHub 仓库不存在或不可访问: {norm}")
    return {
        "repo": node["nameWithOwner"],
        "lookup_full": norm,
        "node_id": node.get("id", ""),
        "url": node.get("url") or f"https://github.com/{node['nameWithOwner']}",
        "description": (node.get("description") or "").strip(),
        "homepage": node.get("homepageUrl") or "",
        "stars": int(node.get("stargazerCount") or 0),
        "forks": int(node.get("forkCount") or 0),
        "language": ((node.get("primaryLanguage") or {}).get("name") or ""),
        "license": ((node.get("licenseInfo") or {}).get("spdxId") or ""),
        "license_name": ((node.get("licenseInfo") or {}).get("name") or ""),
        "archived": bool(node.get("isArchived")),
        "is_fork": bool(node.get("isFork")),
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
        "score": None,
        "score_breakdown": {"模式": "单仓库指定分析（非 Trending 选题）"},
        "dedup_info": {},
    }
