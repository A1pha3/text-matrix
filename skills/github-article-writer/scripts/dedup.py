#!/usr/bin/env python3
"""多锚点仓库去重索引（替代旧版只扫 content/posts/tech 且 exit 1 表示有已写的脚本）。

覆盖的漏判根因（均有历史实证）：
1. 扫描范围：`content/**/*.md` 全量扫描，而非仅 `content/posts/tech` —— 历史上有 8 篇带
   `github_repo` 的文章散落在 `ai-tech/`、`ai-coding/`、`video-reading/` 目录。
2. 字段缺失兜底：`github_repo` 为空的文件，若正文只指向唯一一个 GitHub 仓库，用该唯一链接兜底。
3. `source_key: "gh:owner/repo"`、`github_repo_id` / `repo_node_id`（GraphQL node_id）、
   本地发布台账 `ledger.json` 三重身份锚点合并。
4. 改名/迁移识别：用 GitHub GraphQL `node_id` 与规范化后的 `nameWithOwner` 比对 ——
   仓库改名（如 facebook/astryx -> meta/astryx）或转移 owner 后 node_id 不变，绝不会误判为未写。
5. 未上线草稿与活跃计划保留：存量 `draft: true` 文件的 repo、进行中 plan.json 预留的 repo
   也计入已占用集合，防止并发或中断重跑产生同一仓库的两篇文件。
6. slug 占用集合：合并所有 frontmatter `slug`、文件名 stem、page bundle 目录名、以及
   `static/_redirects` 中出现过的旧 URL slug，杜绝新文 slug 撞上旧 301 跳转源。

退出码契约（友好且直观）：
  默认任何正常查询都 exit 0（JSON 里写清 written/fresh，杜绝 `grep exit 1` 式误 abort）；
  显式传 `--fail-if-any-written` 时，若存在已写仓库才 exit 1。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    extract_frontmatter, gh_graphql_batch, normalize_repo, body_repo_links,
    read_json, repo_root, state_dir, REPO_NAME_RE,
)

LEDGER_FILENAME = "ledger.json"


def load_ledger() -> dict[str, Any]:
    data = read_json(state_dir() / LEDGER_FILENAME, default={})
    if not isinstance(data, dict):
        return {}
    data.setdefault("by_repo_lower", {})
    data.setdefault("by_node_id", {})
    data.setdefault("days", {})
    return data


def save_ledger(ledger: dict[str, Any]) -> None:
    from common import write_json
    write_json(state_dir() / LEDGER_FILENAME, ledger)


def _subject_matches_repo(repo_lower: str, title: str, body_text: str) -> bool:
    """确认文章主叙事确实是该仓库，而非顺带提了一句链接。"""
    name = repo_lower.split("/", 1)[1].lower()
    key = re.sub(r"[^a-z0-9一-鿿]", "", name)
    tkey = re.sub(r"[^a-z0-9一-鿿]", "", (title or "").lower())
    if len(key) >= 3 and key in tkey:
        return True
    if len(key) < 3:
        return False
    first = (body_text or "")[:800].lower()
    pat = r"(?<![a-z0-9_-])" + re.escape(name) + r"(?![a-z0-9_-])"
    return bool(re.search(pat, first))


class WrittenIndex:
    """一次构建、多次查询的内存去重索引。"""

    def __init__(self, root: Path | None = None, ledger: dict[str, Any] | None = None,
                 extra_reserved: dict[str, dict] | None = None):
        self.root = root or repo_root()
        self.ledger = ledger if ledger is not None else load_ledger()
        self.by_repo_lower: dict[str, list[dict]] = defaultdict(list)
        self.by_node_id: dict[str, dict] = {}
        self.by_repo_name: dict[str, set[str]] = defaultdict(set)
        self.by_owner: dict[str, dict[str, dict]] = defaultdict(dict)
        self.used_slugs: set[str] = set()
        self.scanned_files = 0
        self.missing_repo_field_files = 0
        self.uncommitted_skipped: list[str] = []
        self.committed_paths = self._committed_head_paths()
        self._scan_content()
        self._scan_redirect_slugs()
        self._merge_ledger()

        # extra_reserved: {repo_lower: info}（本批次或同日期活跃计划中已预留的仓库）
        self.extra_reserved = extra_reserved or {}
        for repo_l, info in self.extra_reserved.items():
            self.by_repo_lower.setdefault(repo_l, []).append({**info, "kind": "active_plan"})

    # ------------------------------------------------------------------
    # 构建
    # ------------------------------------------------------------------

    def _record(self, repo_lower: str, info: dict, node_id: str = "") -> None:
        if not repo_lower:
            return
        self.by_repo_lower[repo_lower].append(info)
        name_l = repo_lower.split("/", 1)[1]
        self.by_repo_name[name_l].add(repo_lower)
        owner_l = repo_lower.split("/", 1)[0]
        self.by_owner[owner_l].setdefault(repo_lower, {
            "repo": repo_lower, "title": info.get("title", ""), "slug": info.get("slug", ""),
            "path": info.get("path", ""),
        })
        if node_id:
            self.by_node_id.setdefault(node_id, info)

    def _committed_head_paths(self) -> set[str] | None:
        """返回 git HEAD 中已提交的路径集合（排除未提交孤儿文件对去重的污染）。非独立 git 仓库根/无 HEAD 返回 None。"""
        try:
            from common import git
            top = git(self.root, "rev-parse", "--show-toplevel", timeout=15)
            if top.returncode != 0 or Path(top.stdout.strip()).resolve() != self.root.resolve():
                # 非 git 根（如嵌在外层仓库里的测试目录）时不能误用外层仓库 HEAD
                return None
            r = git(self.root, "ls-tree", "-r", "--name-only", "HEAD", "--", "content", timeout=30)
            if r.returncode != 0:
                return None
            return {ln.strip() for ln in r.stdout.splitlines() if ln.strip()}
        except Exception:  # noqa: BLE001
            return None

    def _scan_content(self) -> None:
        content_dir = self.root / "content"
        for p in sorted(content_dir.rglob("*.md")):
            if p.name == "_index.md":
                continue
            rel_early = p.relative_to(self.root).as_posix()
            is_committed = True if self.committed_paths is None else (rel_early in self.committed_paths)
            try:
                with open(p, encoding="utf-8", errors="ignore") as f:
                    head = f.read(16384)
            except OSError:
                continue
            self.scanned_files += 1
            fm, _ = extract_frontmatter(head)
            rel = p.relative_to(self.root).as_posix()
            stem = p.stem
            slug = str(fm.get("slug") or "").strip().strip('"').strip("'")
            if slug:
                self.used_slugs.add(slug.lower())
            if stem != "index":
                self.used_slugs.add(stem.lower())
            else:
                self.used_slugs.add(p.parent.name.lower())

            # 后续仅对缺身份字段的文件读取全文
            raw_repo = fm.get("github_repo")
            source_key = str(fm.get("source_key") or "").strip()
            node_id = str(fm.get("github_repo_id") or fm.get("repo_node_id") or "").strip()

            repo_l = normalize_repo(raw_repo)
            if not repo_l and source_key.lower().startswith("gh:"):
                repo_l = normalize_repo(source_key[3:])
            draft_val = str(fm.get("draft", "false")).strip().lower() in ("true", "1", "yes")

            title = str(fm.get("title") or "").strip()
            slug_final = slug or (stem if stem != "index" else p.parent.name)
            info = {
                "path": rel, "slug": slug_final, "title": title,
                "date": str(fm.get("date") or ""), "draft": draft_val,
                "raw_github_repo": str(raw_repo or "").strip(),
            }
            # 未提交进 HEAD 的新增/孤儿文件绝不把仓库标记为「已发布」锁死（但上面已占住其 slug 防文件名覆盖）
            if not is_committed:
                self.uncommitted_skipped.append(rel)
                continue

            if repo_l:
                self._record(repo_l, info, node_id)
                continue

            # 兜底：frontmatter 没有 github_repo / source_key —— 必须是非常严格的单主题技术文章才推断身份
            self.missing_repo_field_files += 1
            raw_cats = fm.get("categories")
            if isinstance(raw_cats, str):
                cats = [c.strip() for c in raw_cats.strip("[]").split(",") if c.strip()] if raw_cats.strip().startswith("[") else [raw_cats.strip()]
            elif isinstance(raw_cats, (list, tuple)):
                cats = [str(c) for c in raw_cats]
            else:
                cats = []
            path_parts = p.parts
            # 早报/快讯/视频/羊毛等非单项目专栏一律不做正文链接身份推断（实证 40+ 个仓库仅被早报提及一次就被误杀）
            if any(c in ("行业快讯", "羊毛战记", "视频精读") for c in cats):
                continue
            if any(seg in ("news", "wool", "video") for seg in path_parts):
                continue
            if re.search(r"早报|午报|晚报", title):
                continue
            is_tech_item = ("技术笔记" in cats) or ("posts" in path_parts and "tech" in path_parts)
            if not is_tech_item:
                continue
            try:
                full_text = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            from common import split_frontmatter
            sp_full = split_frontmatter(full_text)
            body_text = sp_full[2] if sp_full else full_text
            candidates = body_repo_links(body_text)
            if len(candidates) == 1:
                only = next(iter(candidates))
                if _subject_matches_repo(only, title, body_text):
                    info2 = dict(info)
                    info2["inferred_from_body"] = True
                    self._record(only, info2, node_id)

    def _scan_redirect_slugs(self) -> None:
        redir = self.root / "static" / "_redirects"
        if not redir.is_file():
            return
        try:
            for line in redir.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                m = re.match(r"^/posts/(?:tech/)?([a-z0-9][a-z0-9-]+)/?(?:\s|$)", s)
                if m:
                    self.used_slugs.add(m.group(1).lower())
        except OSError:
            pass

    def _merge_ledger(self) -> None:
        for repo_l, rec in (self.ledger.get("by_repo_lower") or {}).items():
            if not isinstance(rec, dict):
                continue
            info = {
                "path": rec.get("path", ""), "slug": rec.get("slug", ""),
                "title": rec.get("title", ""), "date": rec.get("date", ""),
                "draft": False, "from_ledger": True,
            }
            self._record(str(repo_l).lower(), info, str(rec.get("node_id") or ""))
        for nid, rec in (self.ledger.get("by_node_id") or {}).items():
            if isinstance(nid, str) and isinstance(rec, dict) and nid not in self.by_node_id:
                self.by_node_id[nid] = {
                    "path": rec.get("path", ""), "slug": rec.get("slug", ""),
                    "title": rec.get("title", ""), "from_ledger": True,
                }

    # ------------------------------------------------------------------
    # 查询
    # ------------------------------------------------------------------

    def lookup(self, canonical_full: str, lookup_full: str = "", node_id: str = "",
               resolved_existing_names: dict[str, dict] | None = None) -> dict[str, Any]:
        """返回单个仓库的去重判定结果。canonical_full 应为 GraphQL 返回的最新 nameWithOwner。"""
        canon_l = (canonical_full or "").lower().strip("/")
        lookup_l = (lookup_full or "").lower().strip("/")
        resolved_existing_names = resolved_existing_names or {}

        # 1) node_id 精确命中（跨改名/迁移最可靠的锚点）
        if node_id and node_id in self.by_node_id:
            return {
                "written": True, "reason": "node_id",
                "matched_repo": canon_l, "existing": self.by_node_id[node_id],
            }
        # 2) 精确 repo 字符串（含 GraphQL 规范化后的新名 + 原始榜单名）
        for cand_l, kind in ((canon_l, "canonical_full"), (lookup_l, "lookup_full")):
            if cand_l and cand_l in self.by_repo_lower:
                return {
                    "written": True, "reason": kind,
                    "matched_repo": cand_l, "existing": self.by_repo_lower[cand_l][0],
                }
        # 3) 改名/迁移二次确认：解析「repo 名段相同但 full 不同」的存量仓库当前 nameWithOwner
        if canon_l:
            repo_name_l = canon_l.split("/", 1)[1]
            for old_full in sorted(self.by_repo_name.get(repo_name_l, ())):
                if old_full == canon_l:
                    continue
                res = resolved_existing_names.get(old_full)
                if res is None:
                    continue
                new_full_l, old_nid = res.get("nameWithOwner", "").lower(), res.get("id", "")
                if new_full_l == canon_l or (node_id and old_nid and old_nid == node_id):
                    return {
                        "written": True, "reason": "renamed_or_transferred",
                        "matched_repo": old_full, "existing": self.by_repo_lower[old_full][0],
                    }

        owner_l = canon_l.split("/", 1)[0] if canon_l else ""
        sibs = []
        if owner_l in self.by_owner:
            sibs = [v for k, v in sorted(self.by_owner[owner_l].items()) if k != canon_l][:5]
        same_name_others = []
        if canon_l:
            rn = canon_l.split("/", 1)[1]
            for other_l in sorted(self.by_repo_name.get(rn, ())):
                if other_l != canon_l and other_l in self.by_repo_lower:
                    same_name_others.append(other_l)
        return {
            "written": False, "reason": "fresh",
            "existing": None,
            "same_owner_written": sibs,
            "same_repo_name_written": same_name_others,
        }

    def resolve_colliding_written_repos(self, candidate_canon_names: list[str]) -> dict[str, dict]:
        """对候选 repo 名段与存量 repo 名段撞车的存量仓库，批量查一次 GraphQL 拿当前规范名与 node_id。

        成本极低：只有「repo 名相同」的存量仓库才进批量查询（通常每批 0~5 个）。
        """
        need: list[str] = []
        seen: set[str] = set()
        for c in candidate_canon_names:
            if "/" not in c:
                continue
            rn = c.lower().split("/", 1)[1]
            for old_l in self.by_repo_name.get(rn, ()):
                if old_l != c.lower() and old_l not in seen and old_l in self.by_repo_lower:
                    seen.add(old_l)
                    need.append(old_l)
        if not need:
            return {}
        res = gh_graphql_batch([(f"b{i}", full) for i, full in enumerate(need)])
        out: dict[str, dict] = {}
        for i, full_l in enumerate(need):
            node = res.get(full_l) or {}
            if node.get("nameWithOwner"):
                out[full_l] = {"nameWithOwner": node["nameWithOwner"], "id": node.get("id", "")}
        return out


def make_slug(candidate_slug: str, used_slugs: set[str], owner_fallback: str = "") -> str:
    """把 slug 清洗为小写连字符合法串，并保证不与任何已用 slug 冲突（确定性）。"""
    s = re.sub(r"[^a-z0-9]+", "-", str(candidate_slug or "").lower()).strip("-")
    s = re.sub(r"-{2,}", "-", s)[:72].rstrip("-")
    if not s or s == "index" or not s[0].isalnum():
        s = "repo-note"
    if s not in used_slugs and s != "index":
        return s
    if owner_fallback:
        of = re.sub(r"[^a-z0-9]+", "-", owner_fallback.lower()).strip("-")[:24]
        alt = f"{s}-{of}"[:80].rstrip("-")
        if alt not in used_slugs:
            return alt
    i = 2
    while f"{s}-{i}" in used_slugs or f"{s}-{i}" == "index":
        i += 1
    return f"{s}-{i}"


def main() -> int:
    ap = argparse.ArgumentParser(description="多锚点 GitHub 仓库去重查询（JSON 输出，默认恒 exit 0）")
    ap.add_argument("repos", nargs="*", help="owner/repo 列表；也支持从 --file 或 stdin 读取")
    ap.add_argument("--file", help="每行一个 owner/repo 的文件")
    ap.add_argument("--stdin", action="store_true", help="从标准输入读取每行一个 owner/repo")
    ap.add_argument("--fail-if-any-written", action="store_true", help="有任一已写仓库时退出码为 1")
    args = ap.parse_args()

    queries = list(args.repos)
    if args.file:
        queries += [x.strip() for x in Path(args.file).read_text(encoding="utf-8").splitlines() if x.strip()]
    if args.stdin or (not queries and not sys.stdin.isatty()):
        queries += [x.strip() for x in sys.stdin.read().splitlines() if x.strip()]
    # 过滤非 owner/repo 行（避免误把 URL 外的说明文字传进来）
    norm_queries = []
    for q in queries:
        n = normalize_repo(q) if "/" in q else ""
        if n and n not in norm_queries:
            norm_queries.append(n)

    idx = WrittenIndex()
    # 先批量规范化一次（处理改名/大小写），再做去重判定
    gql = gh_graphql_batch([(f"q{i}", q) for i, q in enumerate(norm_queries)]) if norm_queries else {}
    canon_list = []
    for q in norm_queries:
        node = gql.get(q) or {}
        canon_list.append((node.get("nameWithOwner") or q, q, node.get("id") or ""))
    resolved = idx.resolve_colliding_written_repos([c[0] for c in canon_list])

    results = []
    for canon_full, lookup_full, nid in canon_list:
        r = idx.lookup(canon_full, lookup_full, nid, resolved)
        results.append({
            "query": lookup_full, "canonical": canon_full, "node_id": nid, **r,
        })
    written_n = sum(1 for r in results if r["written"])
    summary = {
        "total": len(results), "written": written_n, "fresh": len(results) - written_n,
        "scanned_content_files": idx.scanned_files, "indexed_repo_keys": len(idx.by_repo_lower),
        "used_slugs": len(idx.used_slugs),
    }
    print(json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2))
    if args.fail_if_any_written and written_n:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
