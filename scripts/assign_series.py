#!/usr/bin/env python3
"""为快讯文章补齐 ``series`` 字段，启用「早报系列」导航与系列索引页。

归属规则：按**文件名前缀**判定（文件名稳定；有 4 篇早期文章 slug 与文件名不一致，
不能用 slug 判）。只有带 ``-YYYY-MM-DD`` 日期后缀的文件参与归属。

用法:
    python3 scripts/assign_series.py          # dry-run
    python3 scripts/assign_series.py --apply  # 写盘
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

NEWS_DIR = Path("content/posts/news")

# 顺序有意义：更长的前缀先匹配。
# 现役每日更新系列：ai-morning-news（含 AI 产业 + AI 副业两部分）、
# financial-morning-news（含全球宏观财经 + Web3/加密货币两部分）。
# 其余前缀为 2026-12-29 之前的旧专栏归档，保留映射以保证历史文章 series 字段不变。
SERIES_PREFIXES: tuple[tuple[str, str], ...] = (
    ("ai-side-hustle-", "ai-side-hustle"),
    ("ai-morning-news-", "ai-morning-news"),
    ("financial-morning-news-", "financial-morning-news"),
    ("web3-morning-news-", "web3-morning-news"),
    ("web3-evening-news-", "web3-evening-news"),
    ("ai-evening-news-", "ai-evening-news"),
    ("x-timeline-", "x-timeline"),
)

DATE_SUFFIX_RE = re.compile(r"-\d{4}-\d{2}-\d{2}$")
SERIES_LINE_RE = re.compile(r"^(series)\s*[:=]", re.MULTILINE)


def series_for(stem: str) -> str | None:
    if not DATE_SUFFIX_RE.search(stem):
        return None
    for prefix, name in SERIES_PREFIXES:
        if stem.startswith(prefix):
            return name
    return None


def split_frontmatter(text: str):
    """返回 (delimiter, fm_lines, rest_lines)；无 frontmatter 返回 None。"""
    lines = text.split("\n")
    if not lines or lines[0].strip() not in ("---", "+++"):
        return None
    delim = lines[0].strip()
    for i in range(1, len(lines)):
        if lines[i].strip() == delim:
            return delim, lines[1:i], lines[i:]
    return None


def insert_series(delim: str, fm_lines: list[str], series: str) -> list[str]:
    """在 categories 行之后插入 series（没有 categories 时插在末行前）。"""
    sep = ":" if delim == "---" else " ="
    line = f'series{sep} "{series}"'
    out = list(fm_lines)
    for i, ln in enumerate(out):
        if re.match(r"^categories\s*[:=]", ln):
            out.insert(i + 1, line)
            return out
    out.append(line)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--news-dir", default=str(NEWS_DIR))
    args = ap.parse_args()

    news_dir = Path(args.news_dir)
    files = sorted(news_dir.glob("*.md"))
    stats = {"total": 0, "assigned": 0, "already": 0, "skipped": 0, "changed": 0}
    skipped: list[str] = []
    mismatched: list[str] = []

    for path in files:
        if path.name == "_index.md":
            continue
        stats["total"] += 1
        series = series_for(path.stem)
        if not series:
            stats["skipped"] += 1
            skipped.append(path.name)
            continue

        text = path.read_text(encoding="utf-8")
        parts = split_frontmatter(text)
        if not parts:
            stats["skipped"] += 1
            skipped.append(path.name)
            continue
        delim, fm_lines, rest = parts
        fm = "\n".join(fm_lines)

        existing = re.search(r"^\s*series\s*[:=]\s*[\"']?([^\"'\n]+)", fm, re.MULTILINE)
        if existing:
            if existing.group(1).strip() == series:
                stats["already"] += 1
            else:
                mismatched.append(f"{path.name}: 现有 series={existing.group(1).strip()} ≠ 推导 {series}")
            continue

        new_fm = insert_series(delim, fm_lines, series)
        new_text = "\n".join([delim, *new_fm, *rest])
        stats["assigned"] += 1
        if args.apply:
            path.write_text(new_text, encoding="utf-8")
            stats["changed"] += 1

    print("扫描 news 文章:", stats["total"])
    print("  需补 series:", stats["assigned"], "（已写入）" if args.apply else "（dry-run 未写盘）")
    print("  已有且一致:", stats["already"])
    print("  跳过（非系列文件）:", stats["skipped"])
    if skipped:
        print("    " + ", ".join(skipped[:10]))
    if mismatched:
        print("  冲突（人工检查）:", len(mismatched))
        for m in mismatched[:10]:
            print("    " + m)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
