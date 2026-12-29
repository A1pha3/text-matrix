#!/usr/bin/env python3
"""草稿组装、质量门禁、隔离 worktree 构建验证与幂等安全发布（v2.1 对抗审查加固版）。

核心安全不变量（全部代码强制）：
1. frontmatter 由脚本生成：全字段双引号转义、单行内联数组、`categories: ["技术笔记"]`、精确大小写 `github_repo`、
   `source_key = "gh:" + github_repo`、`github_repo_id`（node_id）、`date` = 北京时间 -5 分钟且带双引号
   （原地修订保留原 date），绝不输出 `weight` / `hiddenFromHomePage`。
2. 目录（TOC）由脚本从正文 `##` 标题生成，并在隔离 worktree 构建后用真实 HTML `<h2 id>` 校准与全页锚点核验。
3. **隔离构建预检**：内存静态门禁 → 基于最新 `HEAD` 创建临时 `git worktree`，在其中写入候选文件、跑仓库门禁、
   Hugo production 构建、逐篇隔离 HTML 门禁（任何失败只清理 worktree，绝不碰真实 `content/` 与 `public/`，
   也不受工作区里 02:00 改稿或其它未提交脏文件影响）→ 全部通过后才拷贝回真实工作区做显式文件提交。
4. **Git 安全与回滚**：
   - rebase 前强制「本地脏文件 ∩ 远端变更文件」重叠预检（大小写不敏感比对），有重叠直接拒绝且零文件改动；
     绝不用 autoStash 赌用户未提交改稿不与远端冲突（Apple Git 2.50.1 实测 autostash pop 冲突 rebase 返回 0 并留 UU 标记）。
   - rebase 后复查未合并项、rebase 状态目录与新增 `autostash` stash；只对真实在途 rebase 执行 `rebase --abort`。
   - 只 `git add -- <显式文件>` 与 `git commit -F <msg> -- <显式文件>`（正常走 pre-commit，绝不 `--no-verify`）。
     commit 被拒绝时：只恢复本次目标文件在 index 的条目 + 按快照恢复磁盘文件，绝不留下孤儿文章污染 `content/`。
   - commit 后 `diff-tree` 复核范围；若被污染用 `git reset --soft <提交前HEAD>` 精确退回本次提交（不动工作区文件），绝不 `--hard`。
   - push 结果以**远端祖先关系**为准（`git fetch` + `merge-base --is-ancestor <sha> origin/main`），防本地超时误报。
   - push 失败但本地 commit 已落盘：保留本地提交并记台账 `committed_not_pushed`（不写入已发布 repo 去重集合），
     下次 `prepare`/`finish` 通过 `ensure_pushed_and_verify` 自动补推并续验线上，绝不丢弃或重造第二篇。
5. 所有子进程超时由 `common.run` 统一收敛为退出码 124，绝不抛裸 `TimeoutExpired` 绕过回滚路径。
"""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    BASE_URL, CATEGORY, CATEGORY_CANONICAL_URL, CATEGORY_LEGACY_URL, LOCAL_PATH_FORBIDDEN,
    PipelineError, curl_fetch, find_hugo_bin, git, hugo_slug, iso_cn, normalize_repo,
    now_cn, parse_iso_dt, publish_date_str, python_with_yaml_cmd, read_json, repo_root,
    run, split_frontmatter, state_dir, write_json, write_text_atomic, yq,
)
from contract import (  # noqa: E402
    AI_SLOP_HARD_BAN, ALLOWED_SHAPES, ALLOWED_TOPICS, BODY_REQUIRED_IDEA_KEYWORDS,
    GENERIC_TAGS_BAN, INTERNAL_PROCESS_BAN, TEMPLATE_HEADINGS,
)
from dedup import WrittenIndex, load_ledger, make_slug, save_ledger  # noqa: E402

MIN_BODY_CJK = 1200
MIN_TOTAL_SCORE = 95
ALLOWED_TEMPLATES_MAX = 1

FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([^\s`~]*)")
SHORTCUT_BAN_TITLE = ("神器", "YYDS", "yyds", "吊打", "碾压", "震惊", "最强")


# ---------------------------------------------------------------------------
# 统一围栏解析（所有 Markdown 处理共用同一状态机）
# ---------------------------------------------------------------------------

def iter_fenced_lines(text: str) -> Iterator[tuple[str, bool, bool, str | None]]:
    """逐行产出 (line, in_code, is_fence_line, lang_if_opener)。

    严格跟踪围栏字符（` vs ~）与长度（闭合串长度必须 >= 起始长度）；
    闭合围栏行标记为 is_fence_line=True 且 in_code=True，起始围栏行标记 is_fence_line=True 且 in_code=False。
    """
    ch, ln_len = "", 0
    in_code = False
    for line in text.split("\n"):
        if not in_code:
            m = FENCE_RE.match(line)
            if m:
                tok = m.group(2)
                ch, ln_len = tok[0], len(tok)
                lang = (m.group(3) or "").strip().lower()
                in_code = True
                yield line, False, True, lang
            else:
                yield line, False, False, None
        else:
            s = line.strip()
            is_close = bool(s) and set(s) == {ch} and len(s) >= ln_len
            if is_close:
                yield line, True, True, None
                in_code = False
            else:
                yield line, True, False, None


def extract_code_blocks(text: str) -> tuple[list[dict[str, str]], bool]:
    blocks: list[dict[str, str]] = []
    ch, ln_len = "", 0
    in_code = False
    lang, buf = "", []
    for line in text.split("\n"):
        if not in_code:
            m = FENCE_RE.match(line)
            if m:
                tok = m.group(2)
                ch, ln_len = tok[0], len(tok)
                lang = (m.group(3) or "").strip().lower()
                buf = []
                in_code = True
        else:
            s = line.strip()
            if s and set(s) == {ch} and len(s) >= ln_len:
                blocks.append({"lang": lang, "content": "\n".join(buf)})
                in_code = False
            else:
                buf.append(line)
    closed = not in_code
    if in_code:
        blocks.append({"lang": lang, "content": "\n".join(buf)})
    return blocks, closed


def prose_only(text: str) -> str:
    sp = split_frontmatter(text)
    body = sp[2] if sp else text
    return "\n".join(line for line, in_code, is_fence, _ in iter_fenced_lines(body) if not in_code and not is_fence)


def strip_inline_code_and_urls(line: str) -> str:
    s = re.sub(r"`[^`]*`", " ", line)
    s = re.sub(r"(\]\()\s*[^)]+\)", r"\1 ", s)
    s = re.sub(r"https?://[^\s)>]+", " ", s)
    return s


def count_cjk(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def _map_prose_text(text: str, fn) -> str:
    return "\n".join(line if (in_code or is_fence) else fn(line) for line, in_code, is_fence, _ in iter_fenced_lines(text))


def cjk_spacing_on_prose(text: str) -> str:
    def fix(line: str) -> str:
        tokens = re.split(r"(`[^`]+`|\[[^\]]*\]\([^)]*\)|https?://[^\s)]+)", line)
        for i in range(0, len(tokens), 2):
            seg = tokens[i]
            seg = re.sub(r"(?<=[\u4e00-\u9fff])(?=[A-Za-z0-9])", " ", seg)
            seg = re.sub(r"(?<=[A-Za-z0-9])(?=[\u4e00-\u9fff])", " ", seg)
            tokens[i] = seg
        return "".join(tokens)

    return _map_prose_text(text, fix)


def _looks_like_shell(content: str) -> bool:
    for ln in content.strip().splitlines()[:4]:
        s = ln.strip()
        if s.startswith(("$ ", "pip ", "uv ", "git ", "npm ", "npx ", "pnpm ", "curl ", "cd ", "export ", "brew ", "cargo ", "go ", "docker ", "make ", "python ", "python3 ", "chmod ")):
            return True
    return False


def clean_body_markdown(raw_body: str) -> str:
    text = raw_body.replace("\r\n", "\n").lstrip("\ufeff").strip()
    sp = split_frontmatter(text)
    if sp:
        text = sp[2].strip()

    # 1) 只剥正文开头位置的最多一个 H1
    step1: list[str] = []
    h1_removed, seen_nonblank = False, False
    for line, in_code, is_fence, _ in iter_fenced_lines(text):
        if not in_code and not is_fence and not h1_removed and line.startswith("# ") and not seen_nonblank:
            h1_removed = True
            continue
        if line.strip():
            seen_nonblank = True
        step1.append(line)

    # 2) 删除模型手写的「## ...目录...」整段（脚本统一生成精确目录）
    step2: list[str] = []
    skipping_toc = False
    for line, in_code, is_fence, _ in iter_fenced_lines("\n".join(step1)):
        if not in_code and not is_fence:
            if re.match(r"^##\s+.*目录.*$", line):
                skipping_toc = True
                continue
            if skipping_toc:
                if line.startswith("## "):
                    skipping_toc = False
                else:
                    continue
        elif skipping_toc:
            continue
        step2.append(line)

    # 3) 补无语言围栏 tag、块间空行规整（单遍状态机，不重复跑 iter_fenced_lines 互相错位）
    out_lines: list[str] = []
    open_fence_idx = -1
    buf: list[str] = []
    for line, in_code, is_fence, _ in iter_fenced_lines("\n".join(step2)):
        if is_fence and not in_code:
            if out_lines and out_lines[-1].strip() != "":
                out_lines.append("")
            open_fence_idx = len(out_lines)
            out_lines.append(line)
            buf = []
            continue
        if is_fence and in_code:
            if open_fence_idx >= 0:
                cur = out_lines[open_fence_idx]
                stripped = cur.lstrip()
                if not stripped[3:].strip():
                    indent = cur[:len(cur) - len(stripped)]
                    out_lines[open_fence_idx] = f"{indent}{stripped}{'bash' if _looks_like_shell(chr(10).join(buf)) else 'text'}"
            out_lines.append(line)
            out_lines.append("")
            open_fence_idx = -1
            continue
        if in_code:
            buf.append(line)
            out_lines.append(line)
            continue

        s = line.strip()
        prev_nonempty = next((p.strip() for p in reversed(out_lines) if p.strip()), "")
        if line.startswith("#"):
            if out_lines and out_lines[-1].strip() != "":
                out_lines.append("")
            out_lines.append(line.rstrip())
            out_lines.append("")
            continue
        if s.startswith("|") and prev_nonempty and not prev_nonempty.startswith("|"):
            out_lines.append("")
        out_lines.append(line.rstrip())

    joined = re.sub(r"\n{3,}", "\n\n", "\n".join(out_lines)).strip()
    joined = re.sub(r"^(?:---\s*\n\s*)+", "", joined)
    joined = re.sub(r"(?:\n\s*---\s*)+$", "", joined)
    return cjk_spacing_on_prose(joined.strip()) + "\n"


# ---------------------------------------------------------------------------
# 证据 URL / 文件路径语料库（反幻觉白名单）
# ---------------------------------------------------------------------------

def load_evidence_corpus(evidence_dir: Path) -> tuple[set[str], str, set[str]]:
    urls: set[str] = set()
    raw_chunks: list[str] = []
    meta = read_json(evidence_dir / "meta.json", {}) or {}
    repo_canon = str(meta.get("repo") or "")
    if meta.get("url"):
        urls.add(str(meta["url"]).rstrip("/"))
    if repo_canon:
        urls.add(f"https://github.com/{repo_canon}")
        urls.add(f"https://github.com/{repo_canon.lower()}")
    if meta.get("homepage"):
        hp = str(meta["homepage"]).strip().rstrip("/")
        if hp.startswith("http"):
            urls.add(hp)

    for fname in ("readme.md", "tree.txt"):
        fp = evidence_dir / fname
        if fp.is_file():
            t = fp.read_text(encoding="utf-8", errors="ignore")
            raw_chunks.append(t)
            for m in re.finditer(r"\]\(\s*(https?://[^\s)]+)\s*\)", t):
                urls.add(m.group(1).rstrip("/"))
            for m in re.finditer(r"https?://[^\s<>\"')]+", t):
                u = m.group(0).rstrip(".,;，。；")
                if re.search(r"\.(svg|png|jpg|jpeg|gif|webp|ico)(\?|$)", u, re.I):
                    continue
                if any(b in u for b in ("shields.io", "badge.fury.io", "img.shields", "trendshift.io/api/badge", "trendoday.com/badge")):
                    continue
                urls.add(u.rstrip("/"))

    for fname in ("docs.json", "releases.json", "manifests.json"):
        data = read_json(evidence_dir / fname, None)
        t = json.dumps(data, ensure_ascii=False) if data is not None else ""
        raw_chunks.append(t)
        for m in re.finditer(r"https?://[^\s<>\"')]+", t):
            u = m.group(0).rstrip(".,;，。；").replace("\\u0026", "&")
            if re.search(r"\.(svg|png|jpg|jpeg|gif|webp)(\?|$)", u, re.I):
                continue
            urls.add(u.rstrip("/"))

    if meta.get("latest_release"):
        raw_chunks.append(str(meta["latest_release"]))
    repo_files = set(read_json(evidence_dir / "paths.json", []) or [])
    return urls, "\n".join(raw_chunks), repo_files


def _url_allowed(url: str, allowed_urls: set[str], repo_canonical: str,
                 repo_files: set[str] | None = None, branch: str = "main") -> bool:
    u = url.strip().rstrip("/")
    if not u.startswith(("http://", "https://")):
        return False
    allowed_norm = {a.rstrip("/") for a in allowed_urls}
    if u in allowed_norm:
        return True
    low = u.lower()
    for a in allowed_norm:
        if low == a.lower() or low.startswith(a.lower() + "#") or low.startswith(a.lower() + "?"):
            return True

    parsed = urlsplit(u)
    if parsed.scheme == "https" and parsed.netloc.lower() == "github.com":
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2 and f"{parts[0]}/{parts[1]}".lower() == repo_canonical.lower():
            if len(parts) == 2:
                return True
            rest = parts[2:]
            if rest == ["releases"]:
                return True
            if len(rest) >= 2 and rest[0] in ("blob", "tree"):
                sub_ref = rest[1]
                rel_parts = rest[2:]
                rel_path = "/".join(rel_parts)
                files = repo_files or set()
                if rel_parts and files:
                    if rest[0] == "blob" and rel_path in files:
                        return True
                    if rest[0] == "tree" and any(p.startswith(rel_path + "/") for p in files):
                        return True
                if not rel_parts and sub_ref in (branch, "main", "master"):
                    return True
            return False
    return False


# ---------------------------------------------------------------------------
# Draft JSON 静态质量门禁
# ---------------------------------------------------------------------------

def validate_payload(
    payload: dict[str, Any], candidate: dict[str, Any], evidence_dir: Path,
) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    repo = candidate["repo"]
    repo_name = repo.split("/", 1)[1]
    clean: dict[str, Any] = {}

    if not isinstance(payload, dict):
        return {}, [f"draft JSON 顶层必须是对象，实际是 {type(payload).__name__}"]

    title = re.sub(r"\s*\n\s*", " ", str(payload.get("title") or "").strip())
    if not (10 <= len(title) <= 60):
        errors.append(f"title 长度需 10~60 字符（当前 {len(title)}）：{title!r}")
    base_key = re.sub(r"[^a-z0-9]", "", repo_name.lower())
    title_key = re.sub(r"[^a-z0-9]", "", title.lower())
    if repo_name.lower() not in title.lower() and (len(base_key) < 3 or base_key not in title_key):
        errors.append(f"title 必须包含项目名 `{repo_name}`（保持官方写法）")
    for bad_w in SHORTCUT_BAN_TITLE:
        if bad_w in title:
            errors.append(f"title 含标题党词汇 {bad_w!r}，请改为具体机制/收益判断")
    clean["title"] = title

    desc = re.sub(r"\s+", " ", str(payload.get("description") or "").strip())
    if not (50 <= len(desc) <= 100):
        errors.append(f"description 需 50~100 字符（当前 {len(desc)} 字），请压缩/扩写为完整纯文本摘要")
    if re.search(r"\[[^\]]*\]\([^)]*\)|\*\*|`|^#", desc):
        errors.append("description 不能包含 Markdown 链接、加粗、反引号或标题符号")
    if desc and desc[-1] in ("，", "、", "；", "：", ",", ";", ":"):
        errors.append(f"description 结尾不能停在半句标点 {desc[-1]!r}，请写完整句子")
    clean["description"] = desc

    raw_tags = payload.get("tags") or []
    tags: list[str] = []
    if not isinstance(raw_tags, list):
        errors.append("tags 必须是字符串数组")
    else:
        for t in raw_tags:
            s = str(t).strip()
            if not s:
                continue
            if not (1 <= len(s) <= 24):
                errors.append(f"标签长度应在 1~24 字符：{s!r}")
            if s.lower() in GENERIC_TAGS_BAN:
                errors.append(f"标签 {s!r} 过于空泛，请换成具体技术/领域名词")
            if not any(s.lower() == x.lower() for x in tags):
                tags.append(s)
    if not (2 <= len(tags) <= 5):
        errors.append(f"有效 tags 需 2~5 个（去重后当前 {len(tags)} 个）")
    clean["tags"] = tags[:5]

    topics = payload.get("topics")
    if topics is None:
        topics = candidate.get("topics_auto") or []
    if not isinstance(topics, list):
        errors.append("topics 必须是数组（或 []）")
        topics = []
    valid_topics: list[str] = []
    for t in topics:
        ts = str(t).strip()
        if ts and ts in ALLOWED_TOPICS and ts not in valid_topics:
            valid_topics.append(ts)
        elif ts:
            errors.append(f"topics 含未登记值 {ts!r}（只允许 {list(ALLOWED_TOPICS)}，或不填）")
    clean["topics"] = valid_topics[:1]

    shape = str(payload.get("shape") or candidate.get("shape_hint") or "项目导读").strip()
    if shape not in ALLOWED_SHAPES:
        shape = str(candidate.get("shape_hint") or "项目导读")
    clean["shape"] = shape

    lead_clean = clean_body_markdown(str(payload.get("lead") or "").strip()).strip()
    lead_cjk = count_cjk(prose_only(lead_clean))
    lead_prose_plain = "\n".join(strip_inline_code_and_urls(ln) for ln in lead_clean.split("\n"))
    if lead_cjk < 80:
        errors.append(f"lead 导语过短（中文字符 {lead_cjk}，建议 150~350 字核心判断）")
    if lead_cjk > 480:
        errors.append(f"lead 导语过长（中文字符 {lead_cjk}，请精简到 150~350 字）")
    if re.search(r"^#{1,6}\s", lead_clean, re.M):
        errors.append("lead 导语里不能写 Markdown 标题（用纯段落）")
    if re.search(r"^\s*[-*]\s|^\s*\|", lead_prose_plain, re.M):
        errors.append("lead 导语保持纯段落，不要写列表或表格（速览表与目录由脚本生成）")
    clean["lead"] = lead_clean

    body_clean = clean_body_markdown(str(payload.get("body") or ""))
    code_blocks, fences_closed = extract_code_blocks(body_clean)
    if not fences_closed:
        errors.append("body 存在未闭合的代码块围栏（``` 或 ~~~ 未正确收尾）")
    prose = prose_only(body_clean)
    prose_no_inline = "\n".join(strip_inline_code_and_urls(ln) for ln in prose.split("\n"))

    if re.search(r"^#\s+.+", prose, re.M):
        errors.append("body 禁止出现 H1（`# ...`），主标题由 frontmatter 渲染")
    if re.findall(r"\{\{[<{]", body_clean):
        errors.append("body 禁止包含 Hugo shortcode（{{< ... >}} 或 {{% ... %}}）")
    html_tags = re.findall(r"<(div|picture|svg|img|source|h[1-6]|table|thead|tbody|section|article)\b", prose, re.I)
    if html_tags:
        errors.append(f"body 不要粘贴 README 里的原始 HTML 标签 {sorted(set(html_tags))}（请用 Markdown）")
    manual_anchors = re.findall(r"\[[^\]]+\]\(#[^)]+\)", prose)
    if manual_anchors:
        errors.append(f"body 里不要手写 `[文字](#锚点)` 内部跳转链接（共 {len(manual_anchors)} 处）")

    h2s = [h for h in re.findall(r"^##\s+(.+?)\s*$", prose, re.M) if h.strip()]
    if not (5 <= len(h2s) <= 12):
        errors.append(f"body 的 `##` 章节数需在 5~12 个之间（当前 {len(h2s)} 个）")

    tpl_hits = []
    for ln in prose.split("\n"):
        m = re.match(r"^#{1,6}\s+(.+?)\s*$", ln.strip())
        if m and re.sub(r"^[§\d\s\.、\-（）()]+", "", m.group(1)).strip() in TEMPLATE_HEADINGS:
            tpl_hits.append(re.sub(r"^[§\d\s\.、\-（）()]+", "", m.group(1)).strip())
    if len(tpl_hits) > ALLOWED_TEMPLATES_MAX:
        errors.append(f"模板化标题命中过多 {tpl_hits}（最多 {ALLOWED_TEMPLATES_MAX} 个）")

    body_cjk = count_cjk(prose)
    if body_cjk < MIN_BODY_CJK:
        errors.append(f"body 正文中文字符数不足（当前 {body_cjk}，要求 ≥ {MIN_BODY_CJK}）")

    for p in re.split(r"\n\s*\n", prose):
        lines = [x for x in p.strip().split("\n") if x.strip()]
        if not lines:
            continue
        is_structured = all(re.match(r"^\s*([-*+] |\d+[.)] |\||#)", x) for x in lines)
        if len(lines) >= 10 and not is_structured:
            errors.append(f"存在超长段落（{len(lines)} 行，首句：{lines[0][:36]}…），请拆成短段落")
            break

    good_code = [b for b in code_blocks if b["lang"] and b["lang"] != "mermaid" and b["content"].strip()]
    if len(good_code) < 2:
        errors.append(f"需要至少 2 个带语言标签的非 mermaid 代码块，当前只有 {len(good_code)} 个")

    table_ok = any(
        len(ls) >= 2 and ls[0].startswith("|") and re.match(r"^\|[\s:\-|]+\|$", ls[1]) and "-" in ls[1]
        for ls in ([x.strip() for x in p.strip().splitlines() if x.strip()] for p in re.split(r"\n\s*\n", prose))
    )
    if not table_ok:
        errors.append("body 缺少合法 Markdown 表格（需表头行紧跟 |---| 分隔行，前后留空行）")

    missing_concepts = [f"{label}（{' 或 '.join(kws)}）" for label, kws in BODY_REQUIRED_IDEA_KEYWORDS.items() if not any(k in prose for k in kws)]
    if missing_concepts:
        errors.append("正文未自然覆盖以下主题词：" + "、".join(missing_concepts))
    if not re.search(r"^##\s+.*参考.*$", prose, re.M):
        errors.append("正文末尾需要 `## 参考资料` 小节")

    slop_hits = [w for w in AI_SLOP_HARD_BAN if w in prose_no_inline]
    if slop_hits:
        errors.append(f"正文含禁用 AI 套话：{slop_hits}")
    leak_hits = sorted(set([w for w in INTERNAL_PROCESS_BAN if w in body_clean] + [w for w in INTERNAL_PROCESS_BAN if w in lead_clean]))
    if leak_hits:
        errors.append(f"正文/导语混入内部流程词：{leak_hits}")

    all_text_full = body_clean + "\n" + lead_clean
    local_hits = [p for p in LOCAL_PATH_FORBIDDEN if p in all_text_full]
    if local_hits:
        errors.append(f"含本机绝对路径泄漏：{local_hits}")
    users_hits = [
        m.group(0) for m in re.finditer(r"/Users/[A-Za-z0-9_.-]+", all_text_full)
        if not m.group(0).startswith(("/Users/username", "/Users/demo", "/Users/alice"))
    ]
    if users_hits:
        errors.append(f"正文含真实风格 `/Users/<用户名>` 路径 {sorted(set(users_hits))[:4]}，请改用 `~` 或 `<工作目录>`")

    allowed_urls, corpus_text, repo_files = load_evidence_corpus(evidence_dir)
    branch = str(candidate.get("branch") or "main")
    link_urls = [m.group(1) for m in re.finditer(r"\[[^\]]*\]\(\s*(https?://[^\s)]+)\s*\)", body_clean + "\n" + lead_clean)]
    bad_links = sorted({u for u in link_urls if not _url_allowed(u, allowed_urls, repo, repo_files, branch)})
    if bad_links:
        errors.append("以下链接不在证据白名单内（禁止脑补文档 URL 或不存在的仓库文件路径）：" + "、".join(bad_links[:6]))
    if not link_urls and f"https://github.com/{repo}" not in body_clean:
        errors.append(f"正文至少需要给出官方仓库链接（如 [仓库主页]({candidate.get('url') or ('https://github.com/' + repo)})）")

    for code_b in code_blocks:
        for m in re.finditer(r"\bgit\s+clone\s+([^\s'\"`]+)", code_b["content"]):
            target_url = m.group(1)
            nr = normalize_repo(target_url)
            if nr and nr != repo.lower() and target_url.rstrip("/") not in {u.rstrip("/") for u in allowed_urls}:
                errors.append(f"`git clone` 目标地址 `{target_url}` 与本仓库 `{repo}` 不一致且不在证据中")

    version_tokens = set(re.findall(r"\bv\d+\.\d+\.\d+\b", body_clean))
    halluc_versions = [vt for vt in sorted(version_tokens) if vt not in corpus_text and vt[1:] not in corpus_text]
    if halluc_versions:
        errors.append(f"文中出现证据里不存在的具体版本号 {halluc_versions[:6]}（最新正式版 {candidate.get('latest_release') or '无'}）")

    clean["body"] = body_clean
    return clean, errors


# ---------------------------------------------------------------------------
# 组装与目录
# ---------------------------------------------------------------------------

def render_frontmatter(
    *, title: str, slug: str, github_repo: str, node_id: str, description: str,
    categories: list[str], topics: list[str], tags: list[str], date_str: str, draft: bool,
) -> str:
    lines = [
        "---",
        f"title: {yq(title)}",
        f"date: {yq(date_str)}",
        f"slug: {yq(slug)}",
        f"github_repo: {yq(github_repo)}",
    ]
    if node_id:
        lines.append(f"github_repo_id: {yq(node_id)}")
    lines += [
        f"source_key: {yq('gh:' + github_repo)}",
        f"description: {yq(description)}",
        f"draft: {'true' if draft else 'false'}",
        "categories: [" + ", ".join(yq(c) for c in categories) + "]",
    ]
    if topics:
        lines.append("topics: [" + ", ".join(yq(t) for t in topics) + "]")
    lines.append("tags: [" + ", ".join(yq(t) for t in tags) + "]")
    lines.append("---")
    return "\n".join(lines)


def verified_overview_table(candidate: dict[str, Any]) -> str:
    check_date = now_cn().strftime("%Y-%m-%d")
    repo_url = candidate.get("url") or f"https://github.com/{candidate['repo']}"
    dims = candidate.get("dims") or {}
    trend_str = "、".join(f"{k} 第 {v['rank']} 名" for k, v in dims.items()) if dims else "GitHub 高关注开源项目（指定分析）"
    lic = candidate.get("license_name") or candidate.get("license") or "未在仓库中明确标注"
    rows = [
        ("仓库", f"[{candidate['repo']}]({repo_url})"),
        ("Stars / Forks", f"{int(candidate.get('stars') or 0):,} / {int(candidate.get('forks') or 0):,}（{check_date} 核对）"),
        ("主要语言", str(candidate.get("language") or "未标明")),
        ("许可证", lic),
        ("最新 Release", f"{candidate.get('latest_release') or '未发布正式 Release'}" + (f"（{str(candidate.get('latest_release_date') or '')[:10]}）" if candidate.get("latest_release_date") else "")),
        ("最近代码提交", f"{str(candidate.get('commit_date') or candidate.get('pushed_at') or '')[:10]}（分支 `{candidate.get('branch', 'main')}`）"),
        ("热度来源", trend_str),
        ("官方定位", (candidate.get("description") or "").replace("|", "/").replace("\n", " ")),
    ]
    out = ["## 项目速览", "", "| 项目信息 | 内容 |", "| --- | --- |"]
    for k, v in rows:
        out.append(f"| {k} | {v} |")
    return "\n".join(out)


def build_toc_section(h2_titles: list[str]) -> str:
    lines = ["## 目录", ""]
    seen_counts: dict[str, int] = {}
    for t in h2_titles:
        if t.strip() == "目录":
            continue
        base = hugo_slug(t)
        cnt = seen_counts.get(base, 0)
        seen_counts[base] = cnt + 1
        anchor = base if cnt == 0 else f"{base}-{cnt}"
        lines.append(f"- [{t}](#{anchor})")
    return "\n".join(lines)


def assemble_markdown(candidate: dict[str, Any], clean: dict[str, Any], slug: str,
                      existing_date: str | None = None, draft: bool = False) -> str:
    date_str = existing_date or publish_date_str()
    fm = render_frontmatter(
        title=clean["title"], slug=slug, github_repo=candidate["repo"],
        node_id=str(candidate.get("node_id") or ""), description=clean["description"],
        categories=[CATEGORY], topics=clean.get("topics") or [], tags=clean["tags"],
        date_str=date_str, draft=draft,
    )
    body_h2s = re.findall(r"^##\s+(.+?)\s*$", prose_only(clean["body"]), re.M)
    parts = [
        fm, "",
        clean["lead"].strip(), "",
        build_toc_section(body_h2s), "",
        verified_overview_table(candidate), "",
        clean["body"].strip(), "",
    ]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(parts))


# ---------------------------------------------------------------------------
# 仓库门禁、AI 味与评分器
# ---------------------------------------------------------------------------

def load_repo_module(root: Path, module_name: str):
    key = f"ghw_{module_name}_{abs(hash(str(root.resolve())))}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, str(root / "scripts" / f"{module_name}.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def check_ai_tone_gate(root: Path, md_path: Path) -> tuple[bool, list[str]]:
    script = root / "skills" / "cn-doc-writer" / "scripts" / "check_ai_tone.py"
    if not script.is_file():
        return True, []
    p = run([sys.executable, str(script), str(md_path), "--json"], cwd=root, timeout=60)
    try:
        data = json.loads(p.stdout)
    except json.JSONDecodeError:
        return False, [f"check_ai_tone 输出无法解析 JSON: {p.stdout[-300:]}"]
    return bool(data.get("gate_passed")), list(data.get("issues") or [])


def score_article_full(root: Path, content: str) -> tuple[dict[str, int], int]:
    return load_repo_module(root, "optimize-article-to-100").score_article(content)


def run_static_file_gates(root: Path, rel_files: list[str]) -> list[str]:
    errors: list[str] = []
    cmd = python_with_yaml_cmd(["scripts/frontmatter_lint.py", "--root", "content", "--target", *rel_files])
    p = run(cmd, cwd=root, timeout=120)
    if p.returncode != 0:
        errors.append(f"frontmatter_lint 未通过:\n{(p.stdout + p.stderr)[-1500:]}")
    for rel in rel_files:
        txt = (root / rel).read_text(encoding="utf-8")
        sp = split_frontmatter(txt)
        if sp:
            dm = re.search(r'^date\s*:\s*["\']?([^"\'\n]+)', sp[1], re.M)
            dt = parse_iso_dt(dm.group(1).strip()) if dm else None
            if dt is None or dt >= datetime.now(timezone.utc):
                errors.append(f"{rel}: date 非法或为未来时间 ({dm.group(1) if dm else None})")
        for bad_prefix in ("/Volumes/mini_matrix", "/Volumes/damon", "/Users/damon", "/Users/matrix"):
            if bad_prefix in txt:
                errors.append(f"{rel}: 含本机路径前缀 {bad_prefix}")
    return errors


# ---------------------------------------------------------------------------
# Hugo 构建与 HTML 核验（在隔离 worktree 中执行）
# ---------------------------------------------------------------------------

def _extract_html_ids(html: str) -> set[str]:
    ids: set[str] = set()
    for m in re.finditer(r'\bid=(?:"([^"]+)"|\'([^\']+)\'|([^\s>]+))', html):
        val = next((g for g in m.groups() if g is not None), "")
        ids.add(urllib.parse.unquote(val))
    return ids


def repair_toc_against_html(md_text: str, html_text: str) -> tuple[str, bool]:
    ids = _extract_html_ids(html_text)
    h2_map: dict[str, str] = {}
    for m in re.finditer(r'<h2\b([^>]*)>(.*?)</h2>', html_text, re.S | re.I):
        attrs = m.group(1)
        im = re.search(r'\bid=(?:"([^"]+)"|\'([^\']+)\'|([^\s>]+))', attrs)
        hid = next((g for g in im.groups() if g is not None), "") if im else ""
        title_text = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        h2_map.setdefault(title_text, hid)

    changed, in_toc = False, False
    out_lines = []
    for ln in md_text.split("\n"):
        if ln.strip() == "## 目录":
            in_toc = True
            out_lines.append(ln)
            continue
        if in_toc and ln.startswith("## "):
            in_toc = False
        if in_toc:
            m = re.match(r"^-\s+\[(.+)\]\(#([^)]+)\)\s*$", ln)
            if m:
                title, frag = m.group(1), m.group(2)
                if urllib.parse.unquote(frag) not in ids:
                    new_frag = h2_map.get(title) or h2_map.get(title.strip())
                    if new_frag and new_frag != urllib.parse.unquote(frag):
                        ln = f"- [{title}](#{new_frag})"
                        changed = True
        out_lines.append(ln)
    return "\n".join(out_lines), changed


def build_hugo(root: Path) -> None:
    env = dict(os.environ, HUGO_BIN=find_hugo_bin())
    p = run(["sh", "scripts/build_hugo.sh", "--gc", "--minify", "--environment", "production"], cwd=root, timeout=300, env=env)
    if p.returncode != 0:
        raise PipelineError(f"Hugo production 构建失败:\n{p.stdout[-1500:]}\n{p.stderr[-1500:]}", "hugo_build")


def verify_built_pages(root: Path, items: list[dict[str, Any]]) -> tuple[dict[str, list[str]], int]:
    pub = (root / "public").resolve()
    vae = load_repo_module(root, "validate_article_end")
    cil = load_repo_module(root, "check_internal_links")
    lc = cil.LinkChecker(pub, BASE_URL)

    errs_map: dict[str, list[str]] = {}
    pages_to_check: list[Path] = []
    for item in items:
        slug = item["slug"]
        e: list[str] = []
        hp = pub / "posts" / "tech" / slug / "index.html"
        if not hp.is_file():
            matches = list(pub.glob(f"posts/**/{slug}/index.html"))
            hp = matches[0] if matches else hp
        if not hp.is_file():
            errs_map[slug] = [f"构建产物缺页 public/.../{slug}/index.html"]
            continue
        pages_to_check.append(hp.resolve())
        html = hp.read_text(encoding="utf-8", errors="replace")
        if len(re.findall(r"<h1[\s>]", html)) != 1:
            e.append("页面 `<h1>` 数量不是 1")
        if "data-article-end" not in html:
            e.append("页面缺少文末结构（data-article-end）")
        if len(re.findall(r"<table[\s>]", html)) < 2:
            e.append("页面 `<table>` 数量 < 2")
        if len(re.findall(r"<pre[\s>]", html)) < 2:
            e.append("页面 `<pre>` 代码块数量 < 2")

        ids = _extract_html_ids(html)
        bad_frags: list[str] = []
        for m in re.finditer(r'href=(?:"([^"]*)"|\'([^\']*)\'|([^\s>]+))', html):
            href = next((g for g in m.groups() if g is not None), "")
            # 裸 `href="#"` 是回到页面顶部的合法链接，不是标题锚点目标；仅校验带具体 fragment 的链接
            if href.startswith("#") and len(href) > 1:
                frag = urllib.parse.unquote(href[1:])
                if frag and frag not in ids:
                    bad_frags.append(frag)
        if bad_frags:
            e.append(f"页面存在断锚点链接 {sorted(set(bad_frags))[:8]}")

        v_errs, v_checked = vae.validate_html(hp.resolve(), pub, "", graph={})
        if not v_checked or v_errs:
            e.extend([f"文末结构门禁: {x}" for x in (v_errs or ["未识别为文章页"])[:5]])
        errs_map[slug] = e

    cat_html = pub / "categories" / "tech" / "index.html"
    if cat_html.is_file():
        cat_txt = cat_html.read_text(encoding="utf-8", errors="replace")
        for item in items:
            if f"/posts/tech/{item['slug']}/" not in cat_txt:
                errs_map.setdefault(item["slug"], []).append("分类页 /categories/tech/ 时间线未收录该文章链接")
        pages_to_check.append(cat_html.resolve())
    else:
        for item in items:
            errs_map.setdefault(item["slug"], []).append("分类页 public/categories/tech/index.html 不存在")

    for pg in pages_to_check:
        lc.check_html(pg)
    if lc.broken:
        sample = {k: sorted(v)[:3] for k, v in list(lc.broken.items())[:6]}
        for item in items:
            errs_map.setdefault(item["slug"], []).append(f"内部链接检查存在断链: {sample}")
    return errs_map, lc.checked


@contextlib.contextmanager
def temporary_worktree(root: Path, base_ref: str = "HEAD") -> Iterator[Path]:
    wt_base = state_dir() / "tmp" / "worktrees"
    wt_base.mkdir(parents=True, exist_ok=True)
    git(root, "worktree", "prune", timeout=60)
    wt_dir = wt_base / f"wt-{uuid.uuid4().hex[:12]}"
    try:
        cp = run(["git", "worktree", "add", "--detach", str(wt_dir), base_ref], cwd=root, timeout=180)
        if cp.returncode != 0:
            raise PipelineError(f"创建临时构建 worktree 失败: {cp.stderr[-600:]}", "git_worktree")
        yield wt_dir
    finally:
        rm = run(["git", "worktree", "remove", "--force", str(wt_dir)], cwd=root, timeout=120)
        if rm.returncode != 0 and wt_dir.exists():
            shutil.rmtree(wt_dir, ignore_errors=True)
        git(root, "worktree", "prune", timeout=60)


# ---------------------------------------------------------------------------
# Git 安全原语（重叠预检、安全同步、精确回滚、远端祖先确认）
# ---------------------------------------------------------------------------

def _porcelain_unmerged(root: Path) -> list[str]:
    out = git(root, "status", "--porcelain").stdout.splitlines()
    bad_prefixes = ("UU", "AA", "DD", "AU", "UA", "DU", "UD")
    return [ln[3:] for ln in out if ln[:2] in bad_prefixes]


def _git_dir_path(root: Path) -> Path:
    out = git(root, "rev-parse", "--git-dir", check=True).stdout.strip()
    gd = Path(out)
    return gd if gd.is_absolute() else (root / gd).resolve()


def is_rebase_in_progress(root: Path) -> bool:
    gd = _git_dir_path(root)
    return (gd / "rebase-merge").exists() or (gd / "rebase-apply").exists()


def safe_abort_rebase_if_active(root: Path) -> None:
    if is_rebase_in_progress(root):
        git(root, "rebase", "--abort", timeout=60)


def local_dirty_tracked_paths(root: Path) -> set[str]:
    """返回所有工作区/暂存区脏路径（已跟踪修改 + 已暂存 + 未跟踪非忽略文件）。

    未跟踪文件也必须纳入重叠预检：若远端恰好新增了同路径文件，rebase/checkout 会因覆盖未跟踪文件而失败或弄脏现场。
    """
    unstaged = git(root, "diff", "--name-only", "-z").stdout.split("\0")
    staged = git(root, "diff", "--cached", "--name-only", "-z").stdout.split("\0")
    untracked = git(root, "ls-files", "--others", "--exclude-standard", "-z").stdout.split("\0")
    return {p for p in (unstaged + staged + untracked) if p and p.strip()}


def sync_remote_and_rebase_if_needed(root: Path) -> dict[str, Any]:
    """安全 fetch + rebase：带脏文件重叠预检与 post-rebase 冲突/autostash 残留复核。"""
    pre_unmerged = _porcelain_unmerged(root)
    if pre_unmerged:
        raise PipelineError(f"工作区已存在未解决冲突文件 {pre_unmerged[:6]}，拒绝执行 git 同步/提交。", "git_preexisting_unmerged")
    fetch = git(root, "fetch", "origin", "main", timeout=90)
    if fetch.returncode != 0:
        raise PipelineError(f"git fetch origin main 失败: {fetch.stderr[-400:]}", "git_fetch")

    behind = int(git(root, "rev-list", "--count", "HEAD..origin/main", check=True).stdout.strip() or "0")
    info: dict[str, Any] = {"fetched": True, "behind_before": behind, "rebased": False}
    if behind == 0:
        return info

    dirty = local_dirty_tracked_paths(root)
    incoming = set(git(root, "diff", "--name-only", "HEAD..origin/main", check=True).stdout.splitlines())
    dirty_l = {p.lower() for p in dirty}
    overlap = sorted(p for p in incoming if p.lower() in dirty_l)
    if overlap:
        raise PipelineError(
            f"远端 main 有 {behind} 个新提交，且改动了本地未提交脏文件 {overlap[:8]}（共 {len(overlap)} 个）。"
            "已拒绝执行 rebase/autoStash，你的未提交文件 100% 保持原样未被触碰；请先人工合并这些文件。",
            "git_dirty_overlap",
        )

    stash_before = git(root, "stash", "list", "--format=%H %gs").stdout.splitlines()
    rb = git(root, "-c", "rebase.autoStash=true", "rebase", "origin/main", timeout=180)
    unmerged_after = _porcelain_unmerged(root)
    stash_after = git(root, "stash", "list", "--format=%H %gs").stdout.splitlines()
    new_stashes = [s for s in stash_after if s not in stash_before]
    auto_stash_left = [s for s in new_stashes if "autostash" in s.lower()]

    if rb.returncode != 0 or unmerged_after or auto_stash_left:
        safe_abort_rebase_if_active(root)
        raise PipelineError(
            f"同步远端 rebase/autostash 出现异常（rc={rb.returncode}, 未合并文件={unmerged_after[:5]}, "
            f"残留 autostash={auto_stash_left[:2]}）。已保留 stash 内容绝不删除，请人工查看 `git status` 与 `git stash list`。",
            "git_rebase_conflict",
        )
    info["rebased"] = True
    return info


def rollback_files(root: Path, snapshot: dict[str, str | None]) -> None:
    for rel, orig in snapshot.items():
        p = root / rel
        if orig is None:
            if p.is_file():
                p.unlink()
        else:
            write_text_atomic(p, orig)


def restore_index_for_files(root: Path, rel_files: list[str]) -> None:
    if not rel_files:
        return
    if git(root, "rev-parse", "--verify", "HEAD").returncode == 0:
        git(root, "restore", "--staged", "--source=HEAD", "--", *rel_files, check=False)
    else:
        git(root, "rm", "--cached", "-r", "--ignore-unmatch", "-q", "--", *rel_files, check=False)


def _head_text(root: Path, rel: str) -> str | None:
    p = git(root, "show", f"HEAD:{rel}")
    return p.stdout if p.returncode == 0 else None


def is_ancestor_of_origin_main(root: Path, sha: str) -> bool:
    git(root, "fetch", "origin", "main", check=False, timeout=60)
    return git(root, "merge-base", "--is-ancestor", sha, "origin/main").returncode == 0


def _unpushed_files(root: Path) -> set[str]:
    return set(git(root, "diff", "--name-only", "origin/main..HEAD").stdout.splitlines())


def _push_once_with_safe_retry(root: Path, head_sha: str) -> tuple[bool, str]:
    last_err = ""
    for attempt in range(2):
        pp = git(root, "push", "origin", "HEAD:main", timeout=180)
        if is_ancestor_of_origin_main(root, head_sha):
            return True, ""
        last_err = (pp.stderr or pp.stdout)[-600:]
        if attempt == 0 and ("non-fast-forward" in last_err or "fetch first" in last_err or "rejected" in last_err):
            sync_remote_and_rebase_if_needed(root)
            continue
    return False, last_err


def _find_remote_repo_duplicates(root: Path, validated: list[dict[str, Any]], rel_files: list[str]) -> dict[str, list[str]]:
    dup: dict[str, list[str]] = {}
    for v in validated:
        gp = git(root, "grep", "-i", "-l", "-E", f'^github_repo:[[:space:]]*["\']?{re.escape(v["repo"])}["\']?[[:space:]]*$', "origin/main", "--", "content")
        hits: list[str] = []
        for ln in gp.stdout.splitlines():
            if not ln.strip():
                continue
            path_part = ln[len("origin/main:"):] if ln.startswith("origin/main:") else (ln.split(":", 1)[1] if ":" in ln else ln)
            if path_part not in rel_files and path_part not in hits:
                hits.append(path_part)
        nid = v.get("node_id") or ""
        if not hits and nid:
            gn = git(root, "grep", "-l", "-F", nid, "origin/main", "--", "content")
            for ln in gn.stdout.splitlines():
                if not ln.strip():
                    continue
                path_part = ln[len("origin/main:"):] if ln.startswith("origin/main:") else (ln.split(":", 1)[1] if ":" in ln else ln)
                if path_part not in rel_files and path_part not in hits:
                    hits.append(path_part)
        if hits:
            dup[v["slug"]] = sorted(hits)[:3]
    return dup


def commit_and_push_if_changed(
    root: Path, rel_files: list[str], validated: list[dict[str, Any]], *,
    push: bool = True, verify_online_flag: bool = True, online_timeout: int = 900,
    pre_snapshot: dict[str, str | None] | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {"committed": False, "pushed": False, "skipped": False, "kept_items": list(validated)}
    # 关键不变量：回滚快照必须是「写盘之前」的磁盘状态（调用方写入后调用本函数时必须显式传 pre_snapshot）
    snapshot: dict[str, str | None] = dict(pre_snapshot) if pre_snapshot is not None else {
        rel: ((root / rel).read_text(encoding="utf-8") if (root / rel).is_file() else None)
        for rel in rel_files
    }

    # 本地未推送提交保护：只允许与本次目标完全重合的未推文件（无 origin/main ref 的纯本地仓库自动跳过该检查）
    has_origin_main = git(root, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/main").returncode == 0
    if has_origin_main:
        git(root, "fetch", "origin", "main", check=False, timeout=60)
        has_origin_main = git(root, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/main").returncode == 0
    unpushed_before = int(git(root, "rev-list", "--count", "origin/main..HEAD", check=True).stdout.strip() or "0") if has_origin_main else 0
    if unpushed_before > 0:
        extra = sorted(_unpushed_files(root) - set(rel_files))
        if extra:
            rollback_files(root, snapshot)
            return {
                **out, "skipped": True, "status": "blocked_unpushed_foreign", "online_confirmed": False,
                "error": f"本地存在与本次目标无关的未推送提交改动 {extra[:8]}，已回滚本次目标文件并拒绝代推。",
            }

    if push:
        out["sync"] = sync_remote_and_rebase_if_needed(root)
        dup_map = _find_remote_repo_duplicates(root, validated, rel_files)
        if dup_map:
            keep = [v for v in validated if v["slug"] not in dup_map]
            # 被远端去重拦截的冗余文件回滚到 HEAD 状态（HEAD 没有则删除，绝不把刚写的新草稿留在 content/）
            drop_map = {v["rel"]: _head_text(root, v["rel"]) for v in validated if v["slug"] in dup_map}
            rollback_files(root, drop_map)
            out["remote_dedup_skipped"] = [
                {"repo": v["repo"], "slug": v["slug"], "remote_existing_files": dup_map[v["slug"]]}
                for v in validated if v["slug"] in dup_map
            ]
            out["kept_items"] = keep
            validated = keep
            rel_files = [v["rel"] for v in validated]
            snapshot = {k: snapshot[k] for k in rel_files}
            if not validated:
                out.update({"skipped": True, "skipped_reason": "远端已存在同仓库文章（跨机并发去重拦截）", "online_confirmed": False})
                return out

    changed = [rel for rel in rel_files if _head_text(root, rel) != (root / rel).read_text(encoding="utf-8")]
    message_lines = [f"feat(tech): {validated[0]['title']}"] if len(validated) == 1 else [
        f"feat(tech): GitHub 趋势榜技术笔记 {len(validated)} 篇（{now_cn().strftime('%Y-%m-%d')}）",
    ]
    message_lines.append("")
    for v in validated:
        message_lines.append(f"- {v['repo']} | slug={v['slug']} | source_key=gh:{v['repo']} | 本地质量分={v['score']}/100")

    if not changed:
        out["skipped"] = True
        out["skipped_reason"] = "目标文件与 HEAD 内容一致（幂等跳过 commit）"
        out["head_sha"] = git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    else:
        prev_head = git(root, "rev-parse", "HEAD", check=True).stdout.strip()
        git(root, "add", "--", *changed, check=True)
        msg_path = state_dir() / "tmp" / f"commit-msg-{uuid.uuid4().hex[:8]}.txt"
        write_text_atomic(msg_path, "\n".join(message_lines) + "\n")
        cp = git(root, "commit", "-F", str(msg_path), "--", *changed, timeout=180)
        if cp.returncode != 0:
            restore_index_for_files(root, changed)
            rollback_files(root, {r: snapshot[r] for r in changed})
            return {
                **out, "committed": False, "pushed": False, "commit_failed": True,
                "status": "rejected_git_commit", "rolled_back": True, "online_confirmed": False,
                "commit_error": f"git commit / pre-commit 拒绝:\n{(cp.stdout + cp.stderr)[-2000:]}",
            }
        committed_names = git(root, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD", check=True).stdout.splitlines()
        unexpected = [n for n in committed_names if n not in changed]
        if unexpected:
            git(root, "reset", "--soft", prev_head, timeout=60)
            restore_index_for_files(root, changed)
            rollback_files(root, snapshot)
            raise PipelineError(
                f"安全闸触发：commit 混入非预期文件 {unexpected}，已 soft 撤回本次提交并回滚目标文件，未 push。",
                "git_commit_scope_guard",
            )
        out["committed"] = True
        out["committed_files"] = committed_names
        out["head_sha"] = git(root, "rev-parse", "HEAD", check=True).stdout.strip()

    if push:
        # 若本次未新建 commit 且 HEAD 已在 origin/main 祖先链上（纯幂等重跑），直接跳过 git push 网络调用
        if not changed and is_ancestor_of_origin_main(root, out["head_sha"]):
            out["pushed"] = False
            out["already_on_remote"] = True
        else:
            pushed, push_err = _push_once_with_safe_retry(root, out["head_sha"])
            out["pushed"] = pushed
            if not pushed:
                out.update({"push_failed": True, "push_error": push_err, "status": "committed_not_pushed", "online_confirmed": False})
                return out

    if push and verify_online_flag:
        slugs = [v["slug"] for v in validated]
        repos = {v["slug"]: v["repo"] for v in validated}
        online = verify_online(slugs, repos, timeout_s=online_timeout)
        out["online"] = online["articles"]
        out["category_online"] = online["category"]
        out["online_confirmed"] = online["all_ok"]
    else:
        out["online_confirmed"] = False
    return out


def ensure_pushed_and_verify(
    root: Path, slugs: list[str], rel_files: list[str], repos_map: dict[str, str], *,
    online_timeout: int = 900,
) -> dict[str, Any]:
    """恢复助手：确保已提交的本批 slug 已推上 origin/main 并核验线上 200（绝不新写任何文章）。"""
    fetch = git(root, "fetch", "origin", "main", check=False, timeout=90)
    if fetch.returncode != 0:
        raise PipelineError(f"恢复推送时 git fetch 失败: {fetch.stderr[-400:]}", "git_fetch")

    unpushed_n = int(git(root, "rev-list", "--count", "origin/main..HEAD", check=True).stdout.strip() or "0")
    cur_head = git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    if unpushed_n > 0:
        extra = sorted(_unpushed_files(root) - set(rel_files))
        if extra:
            return {
                "pushed": False, "online_confirmed": False, "status": "committed_not_pushed",
                "commit_sha": cur_head, "error": f"本地存在超出本批文件范围的未推提交改动 {extra[:8]}，需人工确认后推送。",
            }
        sync_remote_and_rebase_if_needed(root)
        cur_head = git(root, "rev-parse", "HEAD", check=True).stdout.strip()
        pushed, push_err = _push_once_with_safe_retry(root, cur_head)
    else:
        pushed, push_err = True, ""

    if not pushed:
        return {
            "pushed": False, "online_confirmed": False, "status": "committed_not_pushed",
            "commit_sha": cur_head, "push_error": push_err,
        }

    online = verify_online(slugs, repos_map, timeout_s=online_timeout)
    return {
        "pushed": True, "online_confirmed": online["all_ok"],
        "status": "published" if online["all_ok"] else "deployment_pending",
        "commit_sha": cur_head, "online": online,
    }


def _http_get_text(url: str, timeout: int = 20) -> tuple[int, str]:
    try:
        code, body, _ = curl_fetch(url, timeout=timeout, retries=1)
        return code, body.decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return 0, ""


def verify_online(slugs: list[str], repos: dict[str, str], timeout_s: int = 900, poll_interval: int = 20) -> dict[str, Any]:
    t0 = time.time()
    pending = set(slugs)
    articles: dict[str, dict[str, Any]] = {}
    category_state: dict[str, Any] = {"tech_ascii": {"ok": False}, "legacy_cn": {"ok": False}}

    while time.time() - t0 < timeout_s:
        for slug in list(pending):
            url = f"{BASE_URL}/posts/tech/{slug}/"
            code, html = _http_get_text(url, timeout=20)
            ok = False
            if code == 200 and "data-article-end" in html and "未找到页面" not in html:
                tm = re.search(r"<title>(.*?)</title>", html)
                title = tm.group(1) if tm else ""
                repo_name = repos.get(slug, "").split("/", 1)[-1].lower()
                if title and "未找到页面" not in title and (slug in html) and (not repo_name or repo_name in html.lower()):
                    ok = True
            articles[slug] = {"url": url, "http_code": code, "ok": ok, "elapsed_s": int(time.time() - t0)}
            if ok:
                pending.discard(slug)
        if not pending:
            break
        time.sleep(min(poll_interval, max(1, timeout_s - int(time.time() - t0))))

    cat_deadline = min(240, max(60, int(timeout_s * 0.4)))
    cat_t0 = time.time()
    tech_url, legacy_url = CATEGORY_CANONICAL_URL, CATEGORY_LEGACY_URL
    while time.time() - cat_t0 < cat_deadline:
        c1, h1 = _http_get_text(tech_url, timeout=20)
        ascii_ok = (c1 == 200 and "技术笔记" in h1 and all(f"/posts/tech/{s}/" in h1 for s in slugs))
        category_state["tech_ascii"] = {
            "url": tech_url, "http_code": c1, "ok": ascii_ok,
            "listed": [s for s in slugs if f"/posts/tech/{s}/" in h1],
            "missing": [s for s in slugs if f"/posts/tech/{s}/" not in h1],
        }
        c2, h2 = _http_get_text(legacy_url, timeout=20)
        category_state["legacy_cn"] = {
            "url": legacy_url, "http_code": c2,
            "ok": c2 == 200 and all(f"/posts/tech/{s}/" in h2 for s in slugs),
        }
        if category_state["tech_ascii"]["ok"] and category_state["legacy_cn"]["ok"]:
            break
        time.sleep(15)

    category_state["legacy_cn"]["note"] = "辅助观测项：Cloudflare 非 ASCII 路径边缘负缓存/部署清单过渡期内可能局部 404，不影响 tech_ascii 判定"
    all_ok = (not pending) and all(a.get("ok") for a in articles.values()) and category_state["tech_ascii"]["ok"]
    return {"articles": articles, "category": category_state, "all_ok": all_ok}


# ---------------------------------------------------------------------------
# 台账写入
# ---------------------------------------------------------------------------

def record_committed_batch(
    ledger: dict[str, Any], kept_validated: list[dict[str, Any]], *, status: str,
    commit_sha: str | None, online_ok: bool, day_key: str,
) -> None:
    now_iso = iso_cn()
    if status in ("published", "deployment_pending"):
        for v in kept_validated:
            rec = {
                "repo": v["repo"], "repo_lower": v["repo"].lower(), "node_id": v.get("node_id") or "",
                "slug": v["slug"], "path": v["rel"], "title": v["title"], "score": v.get("score"),
                "url": f"{BASE_URL}/posts/tech/{v['slug']}/", "date": now_iso,
                "commit_sha": commit_sha, "online_confirmed": status == "published",
            }
            ledger.setdefault("by_repo_lower", {})[v["repo"].lower()] = rec
            if v.get("node_id"):
                ledger.setdefault("by_node_id", {})[v["node_id"]] = rec
    days = ledger.setdefault("days", {})
    prev = days.get(day_key) or {}
    prev_slugs = prev.get("slugs") or []
    merged = list(prev_slugs) + [v["slug"] for v in kept_validated if v["slug"] not in prev_slugs]
    days[day_key] = {
        **prev, "status": status, "slugs": merged,
        "last_commit_sha": commit_sha or prev.get("last_commit_sha"), "updated_at": now_iso,
        "online_confirmed_at": (now_iso if (online_ok and status == "published") else prev.get("online_confirmed_at")),
    }
    hist = ledger.setdefault("history", [])
    hist.append({
        "ts": now_iso, "day": day_key, "status": status,
        "slugs": [v["slug"] for v in kept_validated], "commit_sha": commit_sha,
    })
    ledger["history"] = hist[-200:]
    save_ledger(ledger)


# ---------------------------------------------------------------------------
# 主流程：同步+内存校验 → worktree 隔离构建 → 拷回真实工作区 → 提交推送
# ---------------------------------------------------------------------------

def prepare_and_publish(
    candidates_payloads: list[tuple],
    *,
    root: Path | None = None,
    commit: bool = True,
    push: bool = True,
    verify_online_flag: bool = True,
    build_check: bool = True,
    online_timeout: int = 900,
    strict_dedup: bool = True,
    day_key_override: str | None = None,
) -> dict[str, Any]:
    root = (root or repo_root()).resolve()
    report: dict[str, Any] = {
        "started_at": iso_cn(), "committed": False, "pushed": False, "skipped": False,
        "rejected": [], "online": {},
    }
    day_key = day_key_override or now_cn().strftime("%Y-%m-%d")

    # ---- 第 0 步：在写任何文件前安全对齐远端（脏文件重叠预检保护用户工作区）----
    if commit and push:
        try:
            report["pre_sync"] = sync_remote_and_rebase_if_needed(root)
        except PipelineError as e:
            report.update({"status": "error_git_sync", "stage": e.stage, "error": str(e), "finished_at": iso_cn()})
            return report

    ledger = load_ledger()
    idx_base = WrittenIndex(root, ledger=ledger)
    other_used_base = set(idx_base.used_slugs)

    # ---- 第 1 步：纯内存/临时 state 目录静态校验（绝不写真实 content/）----
    validated: list[dict[str, Any]] = []
    for item_tuple in candidates_payloads:
        if len(item_tuple) == 5:
            cand, payload, ev_dir, slug, rel_override = item_tuple
        else:
            cand, payload, ev_dir, slug = item_tuple
            rel_override = None
        clean, errs = validate_payload(payload, cand, Path(ev_dir))
        rel = rel_override or f"content/posts/tech/{slug}.md"

        if rel_override is None:
            own_slug: str | None = None
            if (root / rel).is_file():
                m_own = re.search(r'^slug\s*:\s*["\']?([^"\'\n]+)', (root / rel).read_text(encoding="utf-8", errors="ignore"), re.M)
                if m_own:
                    own_slug = m_own.group(1).strip().lower()
            used_except_self = set(other_used_base)
            if own_slug:
                used_except_self.discard(own_slug)
            other_same_name = [p for p in (root / "content").glob(f"**/{slug}.md") if p.relative_to(root).as_posix() != rel]
            batch_slugs_used = {v["slug"] for v in validated}
            if own_slug:
                batch_slugs_used.discard(own_slug)
            if other_same_name or slug in batch_slugs_used or (slug in used_except_self and own_slug != slug):
                slug = make_slug(slug, used_except_self | batch_slugs_used, cand["repo"].split("/")[0])
                rel = f"content/posts/tech/{slug}.md"

        if strict_dedup:
            existing_hits = [h for h in idx_base.by_repo_lower.get(cand["repo"].lower(), []) if h.get("path") != rel]
            nid = str(cand.get("node_id") or "")
            node_hit = idx_base.by_node_id.get(nid) if nid else None
            if node_hit and node_hit.get("path") and node_hit.get("path") != rel:
                existing_hits.append(node_hit)
            if existing_hits:
                paths_shown = sorted({str(h.get("path", "")) for h in existing_hits if h.get("path")})[:4]
                errs.append(f"去重拦截：仓库 {cand['repo']} 已有其它已提交文章 {paths_shown}，拒绝创建第二篇")

        if not errs:
            tmp_md = "\n\n".join([
                render_frontmatter(
                    title=clean["title"], slug=slug, github_repo=cand["repo"],
                    node_id=str(cand.get("node_id") or ""), description=clean["description"],
                    categories=[CATEGORY], topics=clean.get("topics") or [], tags=clean["tags"],
                    date_str=publish_date_str(), draft=False,
                ),
                clean["lead"].strip(), "## 目录", build_toc_section(
                    re.findall(r"^##\s+(.+?)\s*$", prose_only(clean["body"]), re.M),
                ),
                verified_overview_table(cand), clean["body"].strip(),
            ]) + "\n"
            tmp_path = state_dir() / "tmp" / f"check-{slug}-{uuid.uuid4().hex[:6]}.md"
            write_text_atomic(tmp_path, tmp_md)
            try:
                ok_ai, ai_issues = check_ai_tone_gate(root, tmp_path)
            finally:
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            dims, score = score_article_full(root, tmp_md)
            if not ok_ai:
                errs.append(f"AI 味门槛未通过：{'；'.join(ai_issues)}")
            if score < MIN_TOTAL_SCORE:
                errs.append(f"仓库五维评分器总分 {score} < {MIN_TOTAL_SCORE}（分项 {dims}）")
            clean["_score"] = score
            clean["_score_dims"] = dims

        if errs:
            report["rejected"].append({
                "repo": cand["repo"], "slug": slug, "stage": "static_quality", "errors": errs,
                "draft_path": str(Path(ev_dir) / "draft.json"),
            })
            continue

        existing_rel_date = None
        if (root / rel).is_file():
            m = re.search(r'^date\s*:\s*"([^"]+)"', (root / rel).read_text(encoding="utf-8", errors="ignore"), re.M)
            if m:
                existing_rel_date = m.group(1)
        full_md = assemble_markdown(cand, clean, slug, existing_date=existing_rel_date, draft=False)
        validated.append({
            "candidate": cand, "slug": slug, "rel": rel, "text": full_md,
            "title": clean["title"], "score": clean["_score"], "dims": clean["_score_dims"],
            "repo": cand["repo"], "node_id": cand.get("node_id", ""),
        })
        other_used_base.add(slug)

    if not validated:
        report["status"] = "rejected_all_static"
        report["finished_at"] = iso_cn()
        return report

    # ---- 第 2 步：在临时隔离 worktree 中做仓库门禁 + Hugo 构建 + HTML 门禁（零污染真实工作区）----
    build_secs = 0.0
    if build_check:
        try:
            with temporary_worktree(root, base_ref="HEAD") as wt_root:
                snap_wt: dict[str, str | None] = {}
                for v in validated:
                    fp = wt_root / v["rel"]
                    fp.parent.mkdir(parents=True, exist_ok=True)
                    snap_wt[v["rel"]] = fp.read_text(encoding="utf-8") if fp.is_file() else None
                    write_text_atomic(fp, v["text"])

                if run_static_file_gates(wt_root, [v["rel"] for v in validated]):
                    still_ok: list[dict[str, Any]] = []
                    for v in validated:
                        one_errs = run_static_file_gates(wt_root, [v["rel"]])
                        if one_errs:
                            report["rejected"].append({"repo": v["repo"], "slug": v["slug"], "stage": "static_repo_gates", "errors": one_errs})
                            rollback_files(wt_root, {v["rel"]: snap_wt[v["rel"]]})
                        else:
                            still_ok.append(v)
                    validated = still_ok
                    if not validated:
                        report["status"] = "rejected_repo_gates"
                        report["finished_at"] = iso_cn()
                        return report

                while validated:
                    t0 = time.time()
                    try:
                        build_hugo(wt_root)
                    except PipelineError as e:
                        for v in validated:
                            report["rejected"].append({"repo": v["repo"], "slug": v["slug"], "stage": "hugo_build", "errors": [str(e)]})
                        report["status"] = "rejected_hugo_build"
                        report["finished_at"] = iso_cn()
                        return report

                    repaired_any = False
                    for v in validated:
                        hp = wt_root / "public" / "posts" / "tech" / v["slug"] / "index.html"
                        if hp.is_file():
                            fixed_md, did = repair_toc_against_html(v["text"], hp.read_text(encoding="utf-8", errors="replace"))
                            if did:
                                v["text"] = fixed_md
                                write_text_atomic(wt_root / v["rel"], fixed_md)
                                repaired_any = True
                    if repaired_any:
                        try:
                            build_hugo(wt_root)
                        except PipelineError as e:
                            for v in validated:
                                report["rejected"].append({"repo": v["repo"], "slug": v["slug"], "stage": "hugo_build", "errors": [str(e)]})
                            report["status"] = "rejected_hugo_build"
                            report["finished_at"] = iso_cn()
                            return report
                    build_secs += time.time() - t0

                    errs_map, link_cnt = verify_built_pages(wt_root, validated)
                    bad = [v for v in validated if errs_map.get(v["slug"])]
                    if not bad:
                        report["checked_internal_links"] = link_cnt
                        report["hugo_build_seconds"] = round(build_secs, 2)
                        break
                    for v in bad:
                        report["rejected"].append({"repo": v["repo"], "slug": v["slug"], "stage": "html_gate", "errors": errs_map[v["slug"]]})
                        rollback_files(wt_root, {v["rel"]: snap_wt[v["rel"]]})
                    validated = [v for v in validated if not errs_map.get(v["slug"])]

                if not validated:
                    report["status"] = "rejected_html_gates"
                    report["finished_at"] = iso_cn()
                    return report
        except PipelineError as e:
            report["status"] = "rejected_build_infra"
            report["rejected"].append({"repo": "infrastructure", "slug": "", "stage": e.stage, "errors": [str(e)]})
            report["finished_at"] = iso_cn()
            return report

    report["validated"] = [{"slug": v["slug"], "title": v["title"], "repo": v["repo"], "score": v["score"], "rel": v["rel"]} for v in validated]

    # ---- 第 3 步：通过全部隔离验证后，才写入真实工作区并做 git 提交 ----
    snapshot: dict[str, str | None] = {}
    for v in validated:
        fp = root / v["rel"]
        snapshot[v["rel"]] = fp.read_text(encoding="utf-8") if fp.is_file() else None
    for v in validated:
        write_text_atomic(root / v["rel"], v["text"])

    if not commit:
        report["status"] = "validated_no_commit"
        report["finished_at"] = iso_cn()
        return report

    try:
        res_git = commit_and_push_if_changed(
            root, [v["rel"] for v in validated], validated,
            push=push, verify_online_flag=verify_online_flag, online_timeout=online_timeout,
            pre_snapshot=snapshot,
        )
    except Exception as e:
        # 任何未提交成功的异常都必须把真实工作区精确还原到写前快照（已提交到 HEAD 的文件保留以便断点续推）
        not_committed_rels = [v["rel"] for v in validated if _head_text(root, v["rel"]) != v["text"]]
        if not_committed_rels:
            restore_index_for_files(root, not_committed_rels)
            rollback_files(root, {r: snapshot.get(r) for r in not_committed_rels})
        report["status"] = "error_git_exception"
        report["stage"] = getattr(e, "stage", "unexpected")
        report["error"] = str(e)
        report["rolled_back"] = True
        report["finished_at"] = iso_cn()
        return report
    report.update(res_git)
    kept = res_git["kept_items"] if "kept_items" in res_git else validated
    report["validated"] = [{"slug": v["slug"], "title": v["title"], "repo": v["repo"], "score": v["score"], "rel": v["rel"]} for v in kept]
    report["published"] = [
        {"repo": v["repo"], "slug": v["slug"], "title": v["title"], "score": v["score"], "url": f"{BASE_URL}/posts/tech/{v['slug']}/", "rel": v["rel"]}
        for v in kept
    ]

    if res_git.get("status") == "blocked_unpushed_foreign":
        report["status"] = "blocked_unpushed_foreign"
        report["rolled_back"] = True
        report["finished_at"] = iso_cn()
        return report

    if res_git.get("commit_failed") or res_git.get("status") == "rejected_git_commit":
        err_txt = res_git.get("commit_error") or "git commit 失败"
        dp_map = {t[3]: str(Path(t[2]) / "draft.json") for t in candidates_payloads}
        for v in validated:
            report["rejected"].append({"repo": v["repo"], "slug": v["slug"], "stage": "git_commit", "draft_path": dp_map.get(v["slug"], ""), "errors": [err_txt]})
        report["status"] = "rejected_git_commit"
        report["rolled_back"] = True
        report["finished_at"] = iso_cn()
        return report

    if not push:
        if report.get("remote_dedup_skipped") and not kept:
            report["status"] = "skipped_remote_dedup"
        else:
            report["status"] = "committed_not_pushed" if res_git.get("committed") else "skipped_local_unchanged"
        report["finished_at"] = iso_cn()
        return report

    if res_git.get("push_failed") or res_git.get("status") == "committed_not_pushed":
        report["status"] = "committed_not_pushed"
        record_committed_batch(ledger, kept, status="committed_not_pushed", commit_sha=res_git.get("head_sha"), online_ok=False, day_key=day_key)
        report["finished_at"] = iso_cn()
        return report

    report["status"] = (
        "published" if report.get("online_confirmed")
        else ("pushed_no_online_check" if not verify_online_flag else "published_pending_deploy")
    )
    if kept:
        ledger_status = "published" if report["status"] == "published" else "deployment_pending"
        record_committed_batch(ledger, kept, status=ledger_status, commit_sha=res_git.get("head_sha"), online_ok=(report["status"] == "published"), day_key=day_key)
    else:
        report["status"] = "skipped_remote_dedup"
    report["finished_at"] = iso_cn()
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="草稿质量门禁、隔离 worktree 构建与幂等安全发布")
    ap.add_argument("--plan-json", default="", help="按 plan.json 中的候选条目批量发布")
    ap.add_argument("--repo", default="", help="单仓库模式：owner/repo（配合 --draft-json 与 --evidence-dir）")
    ap.add_argument("--draft-json", default="", help="单个草稿 JSON 路径（单仓库模式使用）")
    ap.add_argument("--evidence-dir", default="", help="单个 draft 对应的证据目录（缺省取 draft 同目录）")
    ap.add_argument("--slug", default="", help="固定 slug（单仓库新建时可选）")
    ap.add_argument("--allow-update", action="store_true", help="单仓库已有文章时原地更新原文件（保留原 URL 与 date）")
    ap.add_argument("--no-commit", action="store_true", help="只写文件并验证，不 git commit/push")
    ap.add_argument("--no-push", action="store_true", help="本地 commit 但不 push")
    ap.add_argument("--no-online-check", action="store_true", help="push 后跳过线上轮询")
    ap.add_argument("--no-build-check", action="store_true", help="跳过本地 Hugo 构建与 HTML 门禁")
    ap.add_argument("--online-timeout", type=int, default=900, help="线上轮询超时秒数")
    ap.add_argument("--target-count", type=int, default=0, help="plan 模式下最多发布几篇")
    ap.add_argument("--day-key", default="", help="台账日期分组键覆盖（测试隔离用）")
    args = ap.parse_args()

    root = repo_root()
    triples: list[tuple] = []
    strict_dedup = True

    if args.plan_json:
        plan = read_json(Path(args.plan_json), {})
        for item in plan.get("candidates", []):
            dp = Path(item["draft_json"])
            if not dp.is_file():
                continue
            payload = read_json(dp, None)
            if not isinstance(payload, dict):
                print(json.dumps({"status": "error", "error": f"draft JSON 解析失败: {dp}"}, ensure_ascii=False))
                return 2
            triples.append((item["candidate"], payload, Path(item["evidence_dir"]) if item.get("evidence_dir") else Path(item["context_md"]).parent, item["slug"], item.get("rel_override")))
        if args.target_count and args.target_count > 0:
            triples = triples[:args.target_count]
    else:
        if not args.draft_json or not args.repo:
            print("请提供 --plan-json，或同时提供 --repo 与 --draft-json", file=sys.stderr)
            return 2
        dp = Path(args.draft_json)
        payload = read_json(dp, None)
        if not isinstance(payload, dict):
            print(json.dumps({"status": "error", "error": f"无法读取 draft JSON: {dp}"}, ensure_ascii=False))
            return 2
        ev_dir = Path(args.evidence_dir) if args.evidence_dir else dp.parent
        cand = read_json(ev_dir / "meta.json", {}) or {}
        if not cand.get("repo"):
            from evidence import fetch_candidate_meta_for_single
            cand = fetch_candidate_meta_for_single(args.repo)
        idx = WrittenIndex(root)
        existing = next((e for e in idx.by_repo_lower.get(cand["repo"].lower(), []) if e.get("path")), None)
        if existing and args.allow_update:
            slug, rel_override = (args.slug or existing["slug"]), existing["path"]
        else:
            slug, rel_override = (args.slug or make_slug(cand["repo"].split("/", 1)[1], idx.used_slugs, cand["repo"].split("/", 1)[0])), None
        triples.append((cand, payload, ev_dir, slug, rel_override))

    res = prepare_and_publish(
        triples, root=root, commit=not args.no_commit, push=not (args.no_commit or args.no_push),
        verify_online_flag=not args.no_online_check, build_check=not args.no_build_check,
        online_timeout=args.online_timeout, strict_dedup=strict_dedup, day_key_override=args.day_key or None,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    ok_statuses = {
        "published", "validated_no_commit", "committed_not_pushed",
        "published_pending_deploy", "pushed_no_online_check",
        "skipped_local_unchanged", "skipped_remote_dedup", "committed_not_pushed",
    }
    return 0 if res.get("status") in ok_statuses else (3 if res.get("rejected") else 1)


def _entry() -> int:
    try:
        return main()
    except PipelineError as e:
        print(json.dumps({"status": "error", "stage": e.stage, "error": str(e)}, ensure_ascii=False, indent=2))
        return 1
    except Exception as e:  # noqa: BLE001
        import traceback
        tb = traceback.format_exc()
        try:
            write_text_atomic(state_dir() / "logs" / f"publish-crash-{int(time.time())}.log", tb)
        except OSError:
            pass
        print(json.dumps({"status": "error", "stage": "unexpected", "error": str(e), "traceback_tail": tb[-1200:]}, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(_entry())
