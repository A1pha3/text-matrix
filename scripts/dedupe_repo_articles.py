#!/usr/bin/env python3
"""同一 GitHub 仓库的近重复文章：保留主文，旧文改草稿并留下跳转。

用法:
    python3 scripts/dedupe_repo_articles.py
    python3 scripts/dedupe_repo_articles.py --apply
"""

from __future__ import annotations

import argparse
import difflib
import os
import re
import tempfile
from collections import defaultdict
from pathlib import Path

SIM_REDIRECT = 0.70
GUIDE_MARKERS = ("上手", "导读", "入门")
DEEP_MARKERS = ("拆解", "架构", "深度")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="content/posts")
    parser.add_argument("--redirects", default="static/_redirects")
    parser.add_argument("--apply", action="store_true")
    return parser.parse_args()


def split_frontmatter(text: str) -> tuple[str, str, str] | None:
    match = re.match(r"^(---|\+\+\+)\n(.*?)\n\1\n?", text, re.S)
    if not match:
        return None
    return match.group(1), match.group(2), text[match.end():]


def field(fm: str, key: str) -> str:
    match = re.search(rf"^{re.escape(key)}\s*[:=]\s*(.+)$", fm, re.M)
    return match.group(1).strip().strip("\"'") if match else ""


def permalink(path: Path, slug: str) -> str:
    rel = path.relative_to("content")
    return f"/{rel.parent.as_posix()}/{slug}/"


def complementary(title_a: str, title_b: str) -> bool:
    a_guide = any(marker in title_a for marker in GUIDE_MARKERS)
    b_guide = any(marker in title_b for marker in GUIDE_MARKERS)
    a_deep = any(marker in title_a for marker in DEEP_MARKERS)
    b_deep = any(marker in title_b for marker in DEEP_MARKERS)
    if a_deep != b_deep:
        return True
    return (a_guide and b_deep) or (b_guide and a_deep)


class UnionFind:
    def __init__(self, items: list[str]) -> None:
        self.parent = {item: item for item in items}

    def find(self, item: str) -> str:
        while self.parent[item] != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def write_atomic(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".dedupe.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def set_scalar(fm: str, key: str, value: str, delim: str) -> str:
    line = f"{key}: {value}" if delim == "---" else f"{key} = {value}"
    if re.search(rf"^{re.escape(key)}\s*[:=]", fm, re.M):
        return re.sub(rf"^{re.escape(key)}\s*[:=]\s*.+$", line, fm, count=1, flags=re.M)
    return fm.rstrip() + "\n" + line


def add_aliases(fm: str, aliases: list[str], delim: str) -> str:
    existing = re.findall(r'["\'](/[^"\']+)["\']', fm[fm.find("aliases"):] if "aliases" in fm else "")
    merged = []
    for alias in existing + aliases:
        if alias not in merged:
            merged.append(alias)
    if not merged:
        return fm
    if delim == "---":
        block = "aliases:\n" + "\n".join(f'  - "{alias}"' for alias in merged)
        if re.search(r"^aliases:\s*$", fm, re.M):
            return re.sub(r"^aliases:\s*\n(?:[ \t]+-[^\n]*\n?)*", block + "\n", fm, count=1, flags=re.M)
        if re.search(r"^aliases:\s*\[", fm, re.M):
            return re.sub(r"^aliases:\s*\[.*?\]\s*$", block, fm, count=1, flags=re.M)
        return fm.rstrip() + "\n" + block
    quoted = ", ".join(f'"{alias}"' for alias in merged)
    line = f"aliases = [{quoted}]"
    if re.search(r"^aliases\s*=", fm, re.M):
        return re.sub(r"^aliases\s*=\s*.+$", line, fm, count=1, flags=re.M)
    return fm.rstrip() + "\n" + line


def set_related(fm: str, url: str, delim: str) -> str:
    if re.search(r"^relatedPosts\s*[:=]", fm, re.M):
        return fm
    line = f'relatedPosts: ["{url}"]' if delim == "---" else f'relatedPosts = ["{url}"]'
    return fm.rstrip() + "\n" + line


def load_articles(root: Path) -> list[dict]:
    articles = []
    for path in sorted(root.rglob("*.md")):
        if path.name == "_index.md":
            continue
        text = path.read_text(encoding="utf-8")
        parsed = split_frontmatter(text)
        if not parsed:
            continue
        delim, fm, body = parsed
        repo = field(fm, "github_repo").lower()
        if not repo:
            continue
        slug = field(fm, "slug") or path.stem
        articles.append(
            {
                "path": path,
                "text": text,
                "delim": delim,
                "fm": fm,
                "body": body,
                "repo": repo,
                "title": field(fm, "title"),
                "slug": slug,
                "url": permalink(path, slug),
                "draft": field(fm, "draft").lower() == "true",
                "words": len(text),
                "lastmod": field(fm, "lastmod") or field(fm, "date"),
            }
        )
    return articles


def plan(articles: list[dict]) -> tuple[list[tuple[dict, dict]], list[tuple[dict, dict]]]:
    by_repo: dict[str, list[dict]] = defaultdict(list)
    for article in articles:
        if not article["draft"]:
            by_repo[article["repo"]].append(article)

    redirects: list[tuple[dict, dict]] = []
    related: list[tuple[dict, dict]] = []

    for repo, items in by_repo.items():
        if len(items) < 2:
            continue
        uf = UnionFind([item["path"].as_posix() for item in items])
        index = {item["path"].as_posix(): item for item in items}
        for i, left in enumerate(items):
            for right in items[i + 1 :]:
                sim = difflib.SequenceMatcher(None, left["title"], right["title"]).ratio()
                if sim >= SIM_REDIRECT and not complementary(left["title"], right["title"]):
                    uf.union(left["path"].as_posix(), right["path"].as_posix())

        groups: dict[str, list[dict]] = defaultdict(list)
        for item in items:
            groups[uf.find(item["path"].as_posix())].append(item)

        published = items[:]
        canonical_all = max(published, key=lambda item: (item["words"], item["lastmod"]))
        redirected_paths = set()
        for group in groups.values():
            if len(group) < 2:
                continue
            canonical = max(group, key=lambda item: (item["words"], item["lastmod"]))
            for item in group:
                if item is canonical:
                    continue
                redirects.append((item, canonical))
                redirected_paths.add(item["path"])

        remaining = [item for item in items if item["path"] not in redirected_paths]
        if len(remaining) >= 2:
            canonical = max(remaining, key=lambda item: (item["words"], item["lastmod"]))
            for item in remaining:
                if item is not canonical:
                    related.append((item, canonical))
        elif remaining and remaining[0] is not canonical_all and canonical_all["path"] not in redirected_paths:
            related.append((remaining[0], canonical_all))

    return redirects, related


def apply_redirects_file(path: Path, redirects: list[tuple[dict, dict]]) -> None:
    text = path.read_text(encoding="utf-8")
    marker = "# ========== 近重复文章主文跳转 =========="
    block = [marker, "# 同一 GitHub 仓库、标题高度相似的旧文 301 到保留主文。"]
    for source, target in redirects:
        block.append(f"{source['url']}  {target['url']}  301")
        block.append(f"{source['url'].rstrip('/')}  {target['url']}  301")
    addition = "\n".join(block) + "\n"
    if marker in text:
        text = text[: text.index(marker)].rstrip() + "\n\n" + addition
    else:
        text = text.rstrip() + "\n\n" + addition
    write_atomic(path, text)


def main() -> None:
    args = parse_args()
    articles = load_articles(Path(args.root))
    redirects, related = plan(articles)

    print(f"近重复跳转: {len(redirects)}")
    for source, target in redirects:
        print(f"  {source['url']} -> {target['url']}")
        print(f"    {source['title'][:60]}")
        print(f"    {target['title'][:60]}")
    print(f"同仓库互链: {len(related)}")
    for source, target in related[:12]:
        print(f"  {source['slug']} -> {target['slug']}")

    if not args.apply:
        print("(dry-run, 加 --apply 才会写盘)")
        return

    aliases_for: dict[Path, list[str]] = defaultdict(list)
    for source, target in redirects:
        aliases_for[target["path"]].extend([source["url"], source["url"].rstrip("/")])
        text = source["path"].read_text(encoding="utf-8")
        parsed = split_frontmatter(text)
        if not parsed:
            continue
        delim, fm, body = parsed
        fm = set_scalar(fm, "draft", "true", delim)
        fm = set_scalar(fm, "recommend", "false", delim)
        write_atomic(source["path"], f"{delim}\n{fm}\n{delim}\n{body}")

    for path, aliases in aliases_for.items():
        text = path.read_text(encoding="utf-8")
        parsed = split_frontmatter(text)
        if not parsed:
            continue
        delim, fm, body = parsed
        fm = add_aliases(fm, aliases, delim)
        write_atomic(path, f"{delim}\n{fm}\n{delim}\n{body}")

    for source, target in related:
        text = source["path"].read_text(encoding="utf-8")
        parsed = split_frontmatter(text)
        if not parsed:
            continue
        delim, fm, body = parsed
        fm = set_related(fm, target["url"], delim)
        write_atomic(source["path"], f"{delim}\n{fm}\n{delim}\n{body}")

    apply_redirects_file(Path(args.redirects), redirects)
    print("已写盘")


if __name__ == "__main__":
    main()
