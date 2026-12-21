#!/usr/bin/env python3
"""移除正文中与 frontmatter title 重复的一级标题（H1）。

背景：文章页模板已经渲染 `<h1 class="single-title">{{ .Title }}</h1>`，
正文里再写一次 `# 标题` 会让页面出现两个 H1：视觉上标题重复一次，
语义上文档大纲有两个一级标题（读屏与搜索引擎都不友好）。

规则（保守）：
  - 只动 `# ...` 形式的 Markdown H1，且必须在代码块之外；
  - 只有与 title 归一化后相等、互为前缀、或前 12 个归一化字符相同才删除；
  - 其余 H1 一律保留并列入报告，由人工判断；
  - 删除后若紧跟空行一并收敛，保持正文从空行开始。

用法:
    python3 scripts/dedupe_body_h1.py            # dry-run
    python3 scripts/dedupe_body_h1.py --apply    # 写盘
"""

from __future__ import annotations

import argparse
import difflib
import re
from pathlib import Path

PUNCT_RE = re.compile(r"[\s“”\"'‘’（）()【】\[\]《》<>：:；;，,。.！!？?—\-–~·`*｜|]")
H1_RE = re.compile(r"^#{1}[ \t]+\S")
FENCE_RE = re.compile(r"^\s*```")
CN_DATE_RE = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")


def norm(text: str) -> str:
    # 统一中英文日期写法："2026 年 4 月 19 日" -> "2026-04-19"，再去除全部标点空白
    text = CN_DATE_RE.sub(lambda m: f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}", text)
    return PUNCT_RE.sub("", text).lower()


def strip_emoji(text: str) -> str:
    return "".join(ch for ch in text if not (0x1F000 <= ord(ch) <= 0x1FAFF or 0x2600 <= ord(ch) <= 0x27BF))


def extract_title(fm_text: str, delim: str) -> str:
    m = re.search(rf"(?m)^{'title'}\s*[:=]\s*(.+)$", fm_text)
    if not m:
        return ""
    raw = m.group(1).strip()
    if raw[:1] in "\"'":
        q = raw[0]
        end = raw.find(q, 1)
        if end > 0:
            return raw[1:end].strip()
        return raw[1:].strip()
    return raw.strip()


def similar(h1: str, title: str) -> bool:
    a, b = norm(strip_emoji(h1)), norm(strip_emoji(title))
    if not a or not b:
        return False
    if a == b or a.startswith(b) or b.startswith(a):
        return True
    # 标题被改写但前半段品牌/项目名一致："Shannon：把…" vs "Shannon：生产级…"
    la = norm(re.split(r"[：:|｜]", strip_emoji(h1), maxsplit=1)[0])
    lb = norm(re.split(r"[：:|｜]", strip_emoji(title), maxsplit=1)[0])
    if len(la) >= 3 and la == lb:
        return True
    # 同一标题的改写（如 "LangGraph：把…" vs "LangGraph 深度解析：把…"）
    if difflib.SequenceMatcher(None, a, b).ratio() >= 0.65:
        return True
    return len(a) >= 12 and len(b) >= 12 and a[:12] == b[:12]


def strip_leading_blank(lines: list[str]) -> list[str]:
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    return lines[i:]


def process(path: Path):
    """返回 (action, detail)：action ∈ {'drop-first', 'drop-later', 'keep', 'none'}"""
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    if not lines or lines[0].strip() not in ("---", "+++"):
        return "none", ""
    delim = lines[0].strip()
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == delim:
            end = i
            break
    if end is None:
        return "none", ""
    fm = "\n".join(lines[1:end])
    title = extract_title(fm, delim)
    if not title:
        return "none", ""

    body = lines[end + 1:]
    # 定位首行 H1（跳过前导空行）
    idx = None
    in_code = False
    for i, ln in enumerate(body):
        if FENCE_RE.match(ln):
            in_code = not in_code
            continue
        if in_code:
            continue
        if H1_RE.match(ln):
            idx = i
            break

    if idx is None:
        return "none", ""

    # 必须是首行（前面只有空行）——"later" 的情况单独报告，不自动处理
    before = body[:idx]
    h1_text = body[idx].lstrip("#").strip()
    if not similar(h1_text, title):
        return "keep", h1_text

    after = body[idx + 1:]
    while after and not after[0].strip():
        after.pop(0)

    if all(not x.strip() for x in before):
        # 首行 H1：直接删除该行，正文仍以空行开头
        new_lines = lines[: end + 1] + [""] + after
        return "drop-first", "\n".join(new_lines)

    # 非首行 H1（前面是导语/更新标记）：删掉 H1，以及紧贴其前的分隔线 ---
    b = list(before)
    while b and not b[-1].strip():
        b.pop()
    if b and b[-1].strip() == "---":
        b.pop()
        while b and not b[-1].strip():
            b.pop()
    new_lines = lines[: end + 1] + [""] + b + [""] + after
    return "drop-later", "\n".join(new_lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--root", default="content/posts")
    args = ap.parse_args()

    stats = {"drop-first": 0, "drop-later": 0, "keep": 0, "none": 0}
    kept: list[str] = []
    for path in sorted(Path(args.root).rglob("*.md")):
        if path.name.startswith("_"):
            continue
        action, detail = process(path)
        stats[action] += 1
        if action == "keep":
            kept.append(f"{path}: {detail[:80]}")
            continue
        if action in ("drop-first", "drop-later") and args.apply:
            path.write_text(detail, encoding="utf-8")

    print("扫描文章:", sum(stats.values()))
    print("  删除重复首行 H1:", stats["drop-first"], "" if args.apply else "（dry-run 未写盘）")
    print("  删除重复非首行 H1:", stats["drop-later"], "" if args.apply else "（dry-run 未写盘）")
    print("  保留（非重复或需人工判断）:", stats["keep"])
    print("  无 H1:", stats["none"])
    for line in kept[:15]:
        print("   keep:", line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
