#!/usr/bin/env python3
"""为尚未标注 topics 的文章回填受控主题，供文末相关推荐使用。

用法:
    python3 scripts/backfill_topics.py
    python3 scripts/backfill_topics.py --apply
"""

from __future__ import annotations

import argparse
import os
import re
import tempfile
from pathlib import Path

ALLOWED = ("coding-agent", "ai-agent", "open-source-ai-tools")

CODING_HINTS = (
    "claude code", "codex", "cline", "cursor", "copilot", "coding agent",
    "coding-agent", "aider", "opencode", "continue.dev", "kilo code",
    "roo code", "windsurf", "trae", "devin", "github copilot",
)
CODING_SUPPORT_HINTS = (
    "mcp", "agent skills", "harness", "skill",
)
AGENT_HINTS = (
    "ai agent", "langgraph", "multi-agent", "多智能体", "agent memory",
    "crewai", "autogen", "agent framework", "agent harness", "rag",
    "智能体", "记忆系统",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="content/posts")
    parser.add_argument("--apply", action="store_true")
    return parser.parse_args()


def split_frontmatter(text: str) -> tuple[str, str, str] | None:
    match = re.match(r"^(---|\+\+\+)\n(.*?)\n\1\n?", text, re.S)
    if not match:
        return None
    return match.group(1), match.group(2), text[match.end():]


def field_value(fm: str, key: str) -> str:
    match = re.search(rf"^{re.escape(key)}\s*[:=]\s*(.+)$", fm, re.M)
    return match.group(1).strip().strip("\"'") if match else ""


def list_values(fm: str, key: str) -> list[str]:
    inline = re.search(rf"^{re.escape(key)}\s*[:=]\s*\[(.*?)\]\s*$", fm, re.M | re.S)
    if inline:
        return re.findall(r'["\']([^"\']+)["\']', inline.group(1))
    block = re.search(rf"^{re.escape(key)}\s*[:=]\s*\n((?:\s*-\s*.+\n?)+)", fm, re.M)
    if not block:
        return []
    return [re.sub(r'^[\s\-]+["\']?|["\']?\s*$', "", line) for line in block.group(1).splitlines() if line.strip()]


def classify(path: Path, fm: str) -> str | None:
    categories = list_values(fm, "categories")
    primary = categories[0] if categories else ""
    if primary in {"行业快讯", "财富自由", "羊毛战记"}:
        return None

    haystack = " ".join(
        [
            field_value(fm, "title"),
            field_value(fm, "description"),
            field_value(fm, "github_repo"),
            " ".join(list_values(fm, "tags")),
            path.as_posix(),
        ]
    ).lower()

    coding_hit = any(hint in haystack for hint in CODING_HINTS)
    support_hit = any(hint in haystack for hint in CODING_SUPPORT_HINTS)
    if coding_hit or (support_hit and any(token in haystack for token in ("claude", "codex", "coding", "cursor", "copilot"))):
        return "coding-agent"
    if any(hint in haystack for hint in AGENT_HINTS):
        return "ai-agent"
    if primary in {"技术笔记", "视频精读"}:
        return "open-source-ai-tools"
    return None


def insert_topics(fm: str, topic: str, delim: str) -> str:
    line = f'topics: ["{topic}"]' if delim == "---" else f'topics = ["{topic}"]'
    dash = re.search(r"^(categories\s*[:=]\s*)\n((?:[ \t]+-[^\n]*\n?)*)", fm, re.M)
    if dash:
        end = dash.end()
        prefix = fm[:end]
        if not prefix.endswith("\n"):
            prefix += "\n"
        return prefix + line + "\n" + fm[end:]
    if re.search(r"^categories\s*[:=]", fm, re.M):
        return re.sub(r"^(categories\s*[:=].*)$", rf"\1\n{line}", fm, count=1, flags=re.M)
    return fm.rstrip() + "\n" + line


def write_atomic(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".backfill_topics.", suffix=".tmp")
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


def main() -> None:
    args = parse_args()
    root = Path(args.root)
    scanned = 0
    skipped_existing = 0
    skipped_other = 0
    planned: list[tuple[Path, str]] = []

    for path in sorted(root.rglob("*.md")):
        if path.name == "_index.md":
            continue
        text = path.read_text(encoding="utf-8")
        parsed = split_frontmatter(text)
        if not parsed:
            skipped_other += 1
            continue
        delim, fm, body = parsed
        scanned += 1
        if list_values(fm, "topics"):
            skipped_existing += 1
            continue
        topic = classify(path, fm)
        if topic not in ALLOWED:
            skipped_other += 1
            continue
        planned.append((path, topic))

    counts = {topic: 0 for topic in ALLOWED}
    for _, topic in planned:
        counts[topic] += 1

    print(f"扫描文章: {scanned}")
    print(f"已有 topics: {skipped_existing}")
    print(f"跳过: {skipped_other}")
    print(f"待回填: {len(planned)}")
    for topic, count in counts.items():
        print(f"  {topic}: {count}")

    if not args.apply:
        print("(dry-run, 加 --apply 才会写盘)")
        return

    for path, topic in planned:
        text = path.read_text(encoding="utf-8")
        parsed = split_frontmatter(text)
        if not parsed:
            continue
        delim, fm, body = parsed
        new_fm = insert_topics(fm, topic, delim)
        write_atomic(path, f"{delim}\n{new_fm}\n{delim}\n{body}")
    print(f"已写盘 {len(planned)} 个文件")


if __name__ == "__main__":
    main()
