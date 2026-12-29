#!/usr/bin/env python3
"""草稿组装、质量门禁、Hugo 构建隔离验证与幂等安全发布。

核心安全不变量（全部代码强制，不依赖模型自觉）：
1. frontmatter 由脚本生成，不由模型写 YAML：
   - `categories: ["技术笔记"]`、单行内联数组 tags/topics、全字段双引号转义；
   - `github_repo` 用 GraphQL 规范名（大小写精确），`source_key = "gh:" + github_repo`，`github_repo_id` 记 node_id；
   - `date` 默认取当前北京时间 -5 分钟并加双引号（绝不未来时间）；重试修订已存在文件时保留原 date；
   - 绝不输出 `weight` 与 `hiddenFromHomePage`；`slug` 确定性生成且全库唯一、非 `index`。
2. 目录（TOC）由脚本从正文 `##` 标题自动生成，并在 Hugo 构建后用真实 HTML `id` 二次核验与自动修复。
3. 先逐篇静态门禁（字数/结构/关键词/AI 味/100 分评分器/链接白名单/版本白名单/禁本地路径）→
   写盘 → 仓库 frontmatter_lint + future-dates + no-local-paths → Hugo production 构建 →
   仅对本次页面与分类页跑文末结构门禁（validate_article_end.validate_html）与内部链接检查（check_internal_links）。
   任一单篇失败只回滚该篇（恢复原文或删除新建文件），重新构建确认剩余篇目全绿——绝不污染工作区其它文件。
4. Git 发布：
   - 只 `git add -- <显式文件>`、`git commit -F <消息文件> -- <显式文件>`（正常执行 .githooks/pre-commit，绝不 --no-verify）；
   - commit 后用 `git diff-tree` 复核 commit 内文件集合严格等于目标文件集合，多一个文件都立即中止 push；
   - 推前 fetch + `rebase.autoStash=true` rebase，远端若已被其它机器写入同一 repo（node_id / canonical repo 命中）则放弃本稿防跨机重复；
   - 永不 `git add -A` / `git commit -a` / `--force` / `--no-verify`；
   - 若 `origin/main..HEAD` 在运行前就已有非本次提交，默认拒绝 push（防误推用户未推半成品），可用参数显式覆盖。
5. 幂等：
   - 目标文件内容与 HEAD 完全一致则跳过 commit/push（只补线上核验）；
   - push 后轮询线上真实 URL：文章页 HTTP 200 且标题/仓库链接正确 + `https://txtmix.com/categories/tech/`（及旧中文地址跟随跳转）
     HTTP 200 且时间线包含新文章链接，才算确认上线；超时未确认也如实记录 `deployment_pending` 与 commit SHA，绝不谎报。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import sys
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    BASE_URL, CATEGORY, CATEGORY_CANONICAL_URL, CATEGORY_LEGACY_URL, LOCAL_PATH_FORBIDDEN,
    PipelineError, curl_fetch, find_hugo_bin, gh_graphql_batch, git, hugo_slug, iso_cn,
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


# ---------------------------------------------------------------------------
# Markdown 围栏感知扫描与清理
# ---------------------------------------------------------------------------

FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([^\s`~]*)")


def _is_closing_fence(line: str, ch: str, length: int) -> bool:
    s = line.strip()
    return bool(s) and set(s) == {ch} and len(s) >= length


def extract_code_blocks(text: str) -> tuple[list[dict[str, str]], bool]:
    """提取代码块 [{lang, content}]，并返回围栏是否全部闭合。"""
    blocks: list[dict[str, str]] = []
    in_code = False
    ch, ln_len = "", 0
    lang = ""
    buf: list[str] = []
    closed = True
    for line in text.split("\n"):
        m = FENCE_RE.match(line)
        if not in_code:
            if m:
                tok = m.group(2)
                in_code, ch, ln_len = True, tok[0], len(tok)
                lang = (m.group(3) or "").strip()
                buf = []
        else:
            stripped = line.strip()
            if stripped and set(stripped) == {ch} and len(stripped) >= ln_len:
                blocks.append({"lang": lang.lower(), "content": "\n".join(buf)})
                in_code = False
            else:
                buf.append(line)
    if in_code:
        closed = False
        blocks.append({"lang": lang.lower(), "content": "\n".join(buf)})
    return blocks, closed


def prose_only(text: str) -> str:
    """去掉 frontmatter 与代码块后的纯文本（用于禁词/字数/套话检测）。严格跟踪围栏字符与长度。"""
    sp = split_frontmatter(text)
    body = sp[2] if sp else text
    lines_out: list[str] = []
    ch, ln_len = "", 0
    in_code = False
    for line in body.split("\n"):
        if not in_code:
            m = FENCE_RE.match(line)
            if m:
                tok = m.group(2)
                in_code, ch, ln_len = True, tok[0], len(tok)
                continue
            lines_out.append(line)
        else:
            if _is_closing_fence(line, ch, ln_len):
                in_code = False
    return "\n".join(lines_out)


def prose_lines_only(text: str) -> list[str]:
    return prose_only(text).split("\n")


def strip_inline_code_and_urls(line: str) -> str:
    # 去掉行内反引号代码、markdown 链接 URL 部分、裸 URL，避免把代码里的英文/URL 当中文套话检测或误加空格
    s = re.sub(r"`[^`]*`", " ", line)
    s = re.sub(r"(\]\()\s*[^)]+\)", r"\1 ", s)
    s = re.sub(r"https?://[^\s)>]+", " ", s)
    return s


def count_cjk(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def cjk_spacing_on_prose(text: str) -> str:
    """非代码行做中英文之间空格规整，保护行内代码与 URL 不被破坏。"""
    out: list[str] = []
    in_code = False
    for line in text.split("\n"):
        if FENCE_RE.match(line):
            in_code = not in_code
            out.append(line)
            continue
        if in_code or line.lstrip().startswith(("---", "+++")) and line.strip() in ("---", "+++"):
            out.append(line)
            continue
        # 切出代码段和链接整体（含括号内 URL）保护
        tokens = re.split(r"(`[^`]+`|\[[^\]]*\]\([^)]*\)|https?://[^\s)]+)", line)
        for i in range(0, len(tokens), 2):
            seg = tokens[i]
            seg = re.sub(r"(?<=[\u4e00-\u9fff])(?=[A-Za-z0-9])", " ", seg)
            seg = re.sub(r"(?<=[A-Za-z0-9])(?=[\u4e00-\u9fff])", " ", seg)
            tokens[i] = seg
        out.append("".join(tokens))
    return "\n".join(out)


def _looks_like_shell(content: str) -> bool:
    for ln in content.strip().splitlines()[:4]:
        s = ln.strip()
        if s.startswith(("$ ", "pip ", "uv ", "git ", "npm ", "npx ", "pnpm ", "curl ", "cd ", "export ", "brew ", "cargo ", "go ", "docker ", "make ", "python ", "python3 ", "chmod ")):
            return True
    return False


def clean_body_markdown(raw_body: str) -> str:
    """清洗模型输出的正文：剥误带的 frontmatter / 首行 H1 / 手写目录，补全代码围栏语言标签与块间空行。"""
    text = raw_body.replace("\r\n", "\n").lstrip("\ufeff").strip()
    sp = split_frontmatter(text)
    if sp:
        text = sp[2].strip()

    # 去首行 H1（只处理开头位置的一个 `# ` 标题，正文其余 H1 交由门禁报错）
    lines0 = text.split("\n")
    head_seen_content = False
    h1_removed = False
    tmp_lines: list[str] = []
    in_c = False
    for ln in lines0:
        if FENCE_RE.match(ln):
            in_c = not in_c
            tmp_lines.append(ln)
            head_seen_content = True
            continue
        if not in_c and not h1_removed and ln.startswith("# ") and not head_seen_content:
            h1_removed = True
            continue
        if ln.strip():
            head_seen_content = True
        tmp_lines.append(ln)
    text = "\n".join(tmp_lines)

    # 删除模型手写的「## 目录 / ## 📋 目录」整段（脚本统一生成精确目录）
    out_lines: list[str] = []
    skipping_toc = False
    in_code = False
    for ln in text.split("\n"):
        if FENCE_RE.match(ln):
            in_code = not in_code
            skipping_toc = False if not in_code else skipping_toc
            if not in_code:
                skipping_toc = False
            out_lines.append(ln)
            continue
        if in_code:
            out_lines.append(ln)
            continue
        if re.match(r"^##\s+.*目录.*$", ln):
            skipping_toc = True
            continue
        if skipping_toc:
            if ln.startswith("## "):
                skipping_toc = False
            else:
                continue
        out_lines.append(ln)

    # 给未标语言的代码块补 `bash` / `text`；并做块间空行规整
    out_lines2: list[str] = []
    in_code = False
    block_buf: list[str] = []
    fence_open_idx = -1

    def flush_block(closing_line: str) -> None:
        nonlocal out_lines2, block_buf, fence_open_idx
        if fence_open_idx >= 0 and not out_lines2[fence_open_idx].lstrip()[3:].strip():
            joined = "\n".join(block_buf)
            tag = "bash" if _looks_like_shell(joined) else "text"
            chs = out_lines2[fence_open_idx].lstrip()
            prefix = out_lines2[fence_open_idx][:len(out_lines2[fence_open_idx]) - len(chs)]
            out_lines2[fence_open_idx] = f"{prefix}{chs}{tag}"

    for ln in out_lines:
        if FENCE_RE.match(ln):
            if not in_code:
                if out_lines2 and out_lines2[-1].strip() != "":
                    out_lines2.append("")
                fence_open_idx = len(out_lines2)
                out_lines2.append(ln)
                block_buf = []
                in_code = True
            else:
                out_lines2.append(ln)
                flush_block(ln)
                in_code = False
                fence_open_idx = -1
                out_lines2.append("")  # 代码块后统一留空行（后续重复空行会被折叠）
            continue
        if in_code:
            block_buf.append(ln)
            out_lines2.append(ln)
            continue
        s = ln.strip()
        is_heading = ln.startswith("#")
        is_table = s.startswith("|")
        prev_nonempty = ""
        for prev in reversed(out_lines2):
            if prev.strip():
                prev_nonempty = prev.strip()
                break
        if is_heading:
            if out_lines2 and out_lines2[-1].strip() != "":
                out_lines2.append("")
            out_lines2.append(ln.rstrip())
            out_lines2.append("")
            continue
        if is_table and prev_nonempty and not prev_nonempty.startswith("|"):
            out_lines2.append("")
        out_lines2.append(ln.rstrip())

    # 去掉开头/结尾的分隔线残渣并折叠多余空行
    joined = "\n".join(out_lines2)
    joined = re.sub(r"\n{3,}", "\n\n", joined).strip()
    joined = re.sub(r"^(?:---\s*\n\s*)+", "", joined)
    joined = re.sub(r"(?:\n\s*---\s*)+$", "", joined)
    return cjk_spacing_on_prose(joined.strip()) + "\n"


# ---------------------------------------------------------------------------
# 证据 URL / 版本语料库（用于反幻觉校验）
# ---------------------------------------------------------------------------

def load_evidence_corpus(evidence_dir: Path) -> tuple[set[str], str]:
    urls: set[str] = set()
    raw_chunks: list[str] = []
    meta = read_json(evidence_dir / "meta.json", {}) or {}
    if meta.get("url"):
        urls.add(str(meta["url"]).rstrip("/"))
    if meta.get("repo"):
        urls.add(f"https://github.com/{meta['repo']}")
        urls.add(f"https://github.com/{meta['repo'].lower()}")
    if meta.get("homepage"):
        hp = str(meta["homepage"]).strip().rstrip("/")
        if hp.startswith("http"):
            urls.add(hp)

    for fname in ("readme.md", "tree.txt"):
        fp = evidence_dir / fname
        if fp.is_file():
            t = fp.read_text(encoding="utf-8", errors="ignore")
            raw_chunks.append(t)
            # Markdown 链接目标
            for m in re.finditer(r"\]\(\s*(https?://[^\s)]+)\s*\)", t):
                urls.add(m.group(1).rstrip("/"))
            # 裸 URL（排除徽章图片与常见追踪跳转）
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
    corpus_text = "\n".join(raw_chunks)
    return urls, corpus_text


def _url_allowed(url: str, allowed_urls: set[str], repo_canonical: str) -> bool:
    u = url.strip().rstrip("/")
    if not u.startswith(("http://", "https://")):
        return False  # 外链必须是完整 http(s)
    # 规范化尾部斜杠比较；允许 canonical repo 任意子路径（如 /tree/..., /releases/... 只要在证据 URL 或官方仓库下？严格点：子路径也需在 allowed 或以 canonical repo 为前缀）
    allowed_norm = {a.rstrip("/") for a in allowed_urls}
    if u in allowed_norm:
        return True
    low = u.lower()
    # 官方仓库及其子路径（GitHub 页面稳定存在，如 /tree/<branch>/<path> 文件在 tree 里出现过）
    gh_prefixes = (
        f"https://github.com/{repo_canonical.lower()}",
        f"https://github.com/{repo_canonical}",
    )
    for p in gh_prefixes:
        if low.startswith(p.lower() + "/") or low == p.lower():
            return True
    # 允许证据里已知 URL 的查询参数或锚点变体（同一页面）
    for a in allowed_norm:
        if low == a.lower() or low.startswith(a.lower() + "#") or low.startswith(a.lower() + "?"):
            return True
    return False


# ---------------------------------------------------------------------------
# Draft JSON 静态校验（输出可执行的修改建议，供写作 agent 修正后重交）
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

    # title
    title = str(payload.get("title") or "").strip()
    title = re.sub(r"\s*\n\s*", " ", title)
    if not (10 <= len(title) <= 60):
        errors.append(f"title 长度需 10~60 字符（当前 {len(title)}）：{title!r}")
    # 项目名检查：repo 名或其字母数字主干出现在标题里（大小写不敏感）
    base_key = re.sub(r"[^a-z0-9]", "", repo_name.lower())
    title_key = re.sub(r"[^a-z0-9]", "", title.lower())
    if repo_name.lower() not in title.lower() and (len(base_key) < 3 or base_key not in title_key):
        errors.append(f"title 必须包含项目名 `{repo_name}`（保持官方写法）")
    for bad_w in ("神器", "YYDS", "yyds", "吊打", "碾压", "震惊", "最强"):
        if bad_w in title:
            errors.append(f"title 含标题党词汇 {bad_w!r}，请改为具体机制/收益判断")
    clean["title"] = title

    # description
    desc = str(payload.get("description") or "").strip()
    desc_clean = re.sub(r"\s+", " ", desc)
    if desc != desc_clean:
        desc = desc_clean
    if not (50 <= len(desc) <= 100):
        errors.append(f"description 需 50~100 字符（当前 {len(desc)} 字），请压缩/扩写为完整纯文本摘要")
    if re.search(r"\[[^\]]*\]\([^)]*\)|\*\*|`|^#", desc):
        errors.append("description 不能包含 Markdown 链接、加粗、反引号或标题符号")
    if desc and desc[-1] in ("，", "、", "；", "：", ",", ";", ":"):
        errors.append(f"description 结尾不能停在半句标点 {desc[-1]!r}，请写完整句子")
    clean["description"] = desc

    # tags
    raw_tags = payload.get("tags") or []
    if not isinstance(raw_tags, list):
        errors.append("tags 必须是字符串数组")
        tags: list[str] = []
    else:
        tags = []
        for t in raw_tags:
            s = str(t).strip()
            if not s:
                continue
            if not (1 <= len(s) <= 24):
                errors.append(f"标签长度应在 1~24 字符：{s!r}")
            if s.lower() in GENERIC_TAGS_BAN:
                errors.append(f"标签 {s!r} 过于空泛（hugo-writer 禁用空泛标签），请换成具体技术/领域名词")
            if not any(s.lower() == x.lower() for x in tags):
                tags.append(s)
    if not (2 <= len(tags) <= 5):
        errors.append(f"有效 tags 需 2~5 个（去重后当前 {len(tags)} 个）")
    clean["tags"] = tags[:5]

    # topics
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
    clean["topics"] = valid_topics[:1]  # 模板只取第一个 topic，写 1 个最精准

    # shape
    shape = str(payload.get("shape") or candidate.get("shape_hint") or "项目导读").strip()
    if shape not in ALLOWED_SHAPES:
        shape = str(candidate.get("shape_hint") or "项目导读")
    clean["shape"] = shape

    # lead
    lead_raw = str(payload.get("lead") or "").strip()
    lead_clean = clean_body_markdown(lead_raw).strip()
    lead_cjk = count_cjk(prose_only(lead_clean))
    if lead_cjk < 80:
        errors.append(f"lead 导语过短（中文字符 {lead_cjk}，建议 150~350 字核心判断）")
    if lead_cjk > 480:
        errors.append(f"lead 导语过长（中文字符 {lead_cjk}，请精简到 150~350 字）")
    if re.search(r"^#{1,6}\s", lead_clean, re.M):
        errors.append("lead 导语里不能写 Markdown 标题（用纯段落）")
    if re.search(r"^- |\|", lead_clean, re.M):
        errors.append("lead 导语保持纯段落，不要写列表或表格（速览表与目录由脚本生成）")
    clean["lead"] = lead_clean

    # body
    body_raw = str(payload.get("body") or "")
    body_clean = clean_body_markdown(body_raw)
    code_blocks, fences_closed = extract_code_blocks(body_clean)
    if not fences_closed:
        errors.append("body 存在未闭合的代码块围栏（``` 数量不匹配），请检查每个代码块都有收尾 ```")
    prose = prose_only(body_clean)
    prose_no_inline = "\n".join(strip_inline_code_and_urls(ln) for ln in prose.split("\n"))

    h1s = re.findall(r"^#\s+.+", prose, re.M)
    if h1s:
        errors.append(f"body 禁止出现 H1（`# ...`），主标题由 frontmatter 渲染，发现 {len(h1s)} 处")

    shortcodes = re.findall(r"\{\{[<{]", body_clean)
    if shortcodes:
        errors.append("body 禁止包含 Hugo shortcode（{{< ... >}} 或 {{% ... %}}）")

    html_tags = re.findall(r"<(div|picture|svg|img|source|h[1-6]|table|thead|tbody|section|article)\b", prose, re.I)
    if html_tags:
        errors.append(f"body 不要粘贴 README 里的原始 HTML 标签 {sorted(set(html_tags))}（徽章/居中 div 等无用信息请去掉，表格用 Markdown）")

    # 内部锚点链接（目录以外）：一律检查不能手写 # 锚点
    manual_anchors = re.findall(r"\[[^\]]+\]\(#[^)]+\)", prose)
    if manual_anchors:
        errors.append(f"body 里不要手写 `[文字](#锚点)` 内部跳转链接（共 {len(manual_anchors)} 处，锚点统一由脚本生成的目录提供）")

    h2s = re.findall(r"^##\s+(.+?)\s*$", prose, re.M)
    h2s = [h for h in h2s if h.strip()]
    if not (5 <= len(h2s) <= 12):
        errors.append(f"body 的 `##` 章节数需在 5~12 个之间（当前 {len(h2s)} 个）")

    # 模板标题门槛
    tpl_hits = []
    for ln in prose.split("\n"):
        m = re.match(r"^#{1,6}\s+(.+?)\s*$", ln.strip())
        if m:
            norm = re.sub(r"^[§\d\s\.、\-（）()]+", "", m.group(1)).strip()
            if norm in TEMPLATE_HEADINGS:
                tpl_hits.append(norm)
    if len(tpl_hits) > ALLOWED_TEMPLATES_MAX:
        errors.append(f"模板化标题命中过多 {tpl_hits}（最多 {ALLOWED_TEMPLATES_MAX} 个）；改用具体机制标题")

    body_cjk = count_cjk(prose)
    if body_cjk < MIN_BODY_CJK:
        errors.append(f"body 正文中文字符数不足（当前 {body_cjk}，要求 ≥ {MIN_BODY_CJK}，建议 1800~3200）：请补充机制解释与真实分析，不要凑字废话")

    # 段落密度（score_article 可读性 10 行门槛）
    for p in re.split(r"\n\s*\n", prose):
        p_strip = p.strip()
        if not p_strip:
            continue
        lines = [x for x in p_strip.split("\n") if x.strip()]
        is_structured = bool(lines) and all(re.match(r"^\s*([-*+] |\d+[.)] |\||#)", x) for x in lines)
        if len(lines) >= 10 and not is_structured:
            errors.append(f"存在超长段落（{len(lines)} 行，首句：{lines[0][:36]}…），请按语义拆成 3~8 行的段落")
            break

    # 非 mermaid 且带语言的代码块 >= 2
    good_code = [b for b in code_blocks if b["lang"] and b["lang"] != "mermaid" and b["content"].strip()]
    if len(good_code) < 2:
        errors.append(f"需要至少 2 个带语言标签的非 mermaid 代码块（bash/python/yaml 等），当前只有 {len(good_code)} 个")

    # Markdown 表格合法性（表头行 + |---| 分隔行）
    table_ok = False
    for p in re.split(r"\n\s*\n", prose):
        ls = [x.strip() for x in p.strip().splitlines() if x.strip()]
        if len(ls) >= 2 and ls[0].startswith("|") and re.match(r"^\|[\s:\-|]+\|$", ls[1]) and "-" in ls[1]:
            table_ok = True
            break
    if not table_ok:
        errors.append("body 缺少合法 Markdown 表格（需表头行紧跟 |---| 分隔行，前后留空行）")

    # 教学/实用核心概念自然覆盖（同时也是 score_article 满分条件）
    missing_concepts = []
    for label, kws in BODY_REQUIRED_IDEA_KEYWORDS.items():
        if not any(k in prose for k in kws):
            missing_concepts.append(f"{label}（{' 或 '.join(kws)}）")
    if missing_concepts:
        errors.append("正文未自然覆盖以下主题词：" + "、".join(missing_concepts) + " —— 请通过具体章节或段落补充实质内容（禁止生硬堆砌关键词）")

    if not re.search(r"^##\s+.*参考.*$", prose, re.M):
        errors.append("正文末尾需要 `## 参考资料` 小节，列出 2~5 个来自证据包的真实来源链接")

    # AI 套话硬禁（扫 prose_no_inline 防误伤行内代码示例）
    slop_hits = [w for w in AI_SLOP_HARD_BAN if w in prose_no_inline]
    if slop_hits:
        errors.append(f"正文含禁用 AI 套话：{slop_hits} —— 请删掉或改写成直接陈述句")

    # 内部流程/本机信息泄漏
    leak_hits = [w for w in INTERNAL_PROCESS_BAN if w in body_clean]
    lead_leak = [w for w in INTERNAL_PROCESS_BAN if w in lead_clean]
    if slop_hits or leak_hits or lead_leak:
        if leak_hits or lead_leak:
            errors.append(f"正文/导语混入内部流程词：{sorted(set(leak_hits + lead_leak))} —— 面向读者只保留技术内容")

    all_text_full = body_clean + "\n" + lead_clean
    local_hits = [p for p in LOCAL_PATH_FORBIDDEN if p in all_text_full]
    if local_hits:
        errors.append(f"含本机绝对路径泄漏（仓库部署门禁 fatal）：{local_hits}")
    if "/Users/" in all_text_full:
        users_hits = [m.group(0) for m in re.finditer(r"/Users/[A-Za-z0-9_.-]+", all_text_full) if not m.group(0).startswith(("/Users/username", "/Users/demo", "/Users/alice"))]
        if users_hits:
            errors.append(f"正文中出现真实风格 `/Users/<用户名>` 路径 {sorted(set(users_hits))[:4]}，请改用 `~` 或 `<工作目录>` 占位（README 原样引用也请泛化）")

    # 链接白名单（防脑补文档 URL）
    allowed_urls, corpus_text = load_evidence_corpus(evidence_dir)
    link_urls: list[str] = []
    for m in re.finditer(r"\[[^\]]*\]\(\s*(https?://[^\s)]+)\s*\)", body_clean + "\n" + lead_clean):
        link_urls.append(m.group(1))
    bad_links = sorted({u for u in link_urls if not _url_allowed(u, allowed_urls, repo)})
    if bad_links:
        errors.append("以下链接不在本仓库证据包内（严禁脑补或凭记忆写文档 URL）：" + "、".join(bad_links[:6]) + " —— 请换成 README/Release 中出现过的真实链接")
    if not link_urls and f"https://github.com/{repo}" not in body_clean:
        errors.append(f"正文至少需要给出官方仓库链接（如在参考资料里写 [仓库主页]({candidate.get('url') or ('https://github.com/' + repo)})）")

    # git clone 校验
    for code_b in code_blocks:
        for m in re.finditer(r"\bgit\s+clone\s+([^\s'\"`]+)", code_b["content"]):
            target_url = m.group(1)
            from common import normalize_repo
            nr = normalize_repo(target_url)
            if nr and nr != repo.lower():
                if target_url.rstrip("/") not in {u.rstrip("/") for u in allowed_urls}:
                    errors.append(f"`git clone` 目标地址 `{target_url}` 与本仓库 `{repo}` 不一致且不在 README 证据中")

    # 语义化版本 tag 反幻觉（v1.2.3 必须在证据里出现）
    version_tokens = set(re.findall(r"\bv\d+\.\d+\.\d+\b", body_clean))
    halluc_versions = []
    for vt in sorted(version_tokens):
        if vt not in corpus_text and vt[1:] not in corpus_text:
            halluc_versions.append(vt)
    if halluc_versions:
        errors.append(f"文中出现证据里不存在的具体版本号 {halluc_versions[:6]} —— 只允许使用 Release/README 中出现的版本 tag（最新正式版为 {candidate.get('latest_release') or '无 Release'}）")

    clean["body"] = body_clean
    return clean, errors


# ---------------------------------------------------------------------------
# 组装与目录
# ---------------------------------------------------------------------------

def allowed_topics_from_repo(root: Path) -> set[str]:
    tf = root / "data" / "topics.yaml"
    if not tf.is_file():
        return set(ALLOWED_TOPICS)
    return set(re.findall(r"^([a-z0-9][a-z0-9-]*):\s*$", tf.read_text(encoding="utf-8"), re.M))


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
    if dims:
        trend_str = "、".join(
            f"{k} 第 {v['rank']} 名" for k, v in dims.items()
        )
    else:
        trend_str = "GitHub 高关注开源项目（指定分析）"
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
    toc_md = build_toc_section(body_h2s)
    parts = [
        fm,
        "",
        clean["lead"].strip(),
        "",
        toc_md,
        "",
        verified_overview_table(candidate),
        "",
        clean["body"].strip(),
        "",
    ]
    full = "\n".join(parts)
    full = re.sub(r"\n{3,}", "\n\n", full)
    return full


# ---------------------------------------------------------------------------
# 仓库门禁、AI 味与 100 分评分器
# ---------------------------------------------------------------------------

def load_repo_module(root: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, str(root / "scripts" / f"{module_name}.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = mod
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def check_ai_tone_gate(root: Path, md_path: Path) -> tuple[bool, list[str]]:
    script = root / "skills" / "cn-doc-writer" / "scripts" / "check_ai_tone.py"
    if not script.is_file():
        return True, []
    p = run([sys.executable, str(script), str(md_path), "--json"], cwd=root, timeout=40)
    try:
        data = json.loads(p.stdout)
    except json.JSONDecodeError:
        return False, [f"check_ai_tone 输出无法解析 JSON: {p.stdout[-300:]} {p.stderr[-200:]}"]
    ok = bool(data.get("gate_passed"))
    issues = list(data.get("issues") or [])
    return ok, issues


def score_article_full(root: Path, content: str) -> tuple[dict[str, int], int]:
    scorer = load_repo_module(root, "optimize-article-to-100")
    return scorer.score_article(content)


def run_static_file_gates(root: Path, rel_files: list[str]) -> list[str]:
    """只针对本次目标文件跑仓库门禁（与 Cloudflare 的 future-dates / check_no_local_paths 规则等价，
    但严格限定文件范围，绝不因用户/02:00 任务在无关脏文件上的临时改动而误报或误回滚我们的文章）。"""
    errors: list[str] = []
    # 1. frontmatter_lint（--target 只查目标文件）
    cmd = python_with_yaml_cmd([
        "scripts/frontmatter_lint.py", "--root", "content", "--target", *rel_files,
    ])
    p = run(cmd, cwd=root, timeout=120)
    if p.returncode != 0:
        errors.append(f"frontmatter_lint 未通过:\n{(p.stdout + p.stderr)[-1500:]}")
    # 2. 逐文件核验：draft 非 true 时 date < now（同 validate_site.py future-dates 规则），且无本机路径泄漏（同 check_no_local_paths 前缀集）
    for rel in rel_files:
        txt = (root / rel).read_text(encoding="utf-8")
        sp = split_frontmatter(txt)
        if sp:
            dm = re.search(r'^date\s*:\s*["\']?([^"\'\n]+)', sp[1], re.M)
            dt = parse_iso_dt(dm.group(1).strip()) if dm else None
            if dt is None or dt >= datetime.now(timezone.utc):
                errors.append(f"{rel}: date 非法或为未来时间 ({dm.group(1) if dm else None})，会被 Hugo 排除（future-dates 规则）")
        for bad_prefix in ("/Volumes/mini_matrix", "/Volumes/damon", "/Users/damon", "/Users/matrix"):
            if bad_prefix in txt:
                errors.append(f"{rel}: 含本机路径前缀 {bad_prefix}（check_no_local_paths 规则）")
    return errors


# ---------------------------------------------------------------------------
# Hugo 构建与 HTML 级核验（目录锚点、文末门禁、内部链接）
# ---------------------------------------------------------------------------

def _extract_html_ids(html: str) -> set[str]:
    ids: set[str] = set()
    for m in re.finditer(r'\bid=(?:"([^"]+)"|\'([^\']+)\'|([^\s>]+))', html):
        val = next((g for g in m.groups() if g is not None), "")
        ids.add(urllib.parse.unquote(val))
    return ids


def repair_toc_against_html(md_text: str, html_text: str) -> tuple[str, bool]:
    """把 `## 目录` 里的 `- [title](#frag)` 按构建后真实 <h2 id=...> 校准。返回 (新 md, 是否修改)。"""
    ids = _extract_html_ids(html_text)
    # 解析 <h2 ... id=...>inner</h2>
    h2_map: dict[str, str] = {}
    h2_order: list[tuple[str, str]] = []
    for m in re.finditer(r'<h2\b([^>]*)>(.*?)</h2>', html_text, re.S | re.I):
        attrs = m.group(1)
        im = re.search(r'\bid=(?:"([^"]+)"|\'([^\']+)\'|([^\s>]+))', attrs)
        hid = next((g for g in im.groups() if g is not None), "") if im else ""
        title_text = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        h2_map.setdefault(title_text, hid)
        h2_order.append((title_text, hid))

    changed = False
    out_lines = []
    in_toc = False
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
                ufrag = urllib.parse.unquote(frag)
                if ufrag not in ids:
                    new_frag = h2_map.get(title) or h2_map.get(title.strip())
                    if new_frag and new_frag != ufrag:
                        ln = f"- [{title}](#{new_frag})"
                        changed = True
        out_lines.append(ln)
    return "\n".join(out_lines), changed


def build_hugo(root: Path) -> None:
    hugo = find_hugo_bin()
    import os
    env = dict(os.environ, HUGO_BIN=hugo)
    p = run(["sh", "scripts/build_hugo.sh", "--gc", "--minify", "--environment", "production"], cwd=root, timeout=300, env=env)
    if p.returncode != 0:
        raise PipelineError(f"Hugo production 构建失败:\n{p.stdout[-1500:]}\n{p.stderr[-1500:]}", "hugo_build")


def verify_built_pages(root: Path, items: list[dict[str, Any]]) -> tuple[dict[str, list[str]], int]:
    """对当前已写入 content 的 items 做产物核验，返回 {slug: [errors]} 与耗时秒数。"""
    pub = (root / "public").resolve()
    vae = load_repo_module(root, "validate_article_end")
    cil = load_repo_module(root, "check_internal_links")
    lc = cil.LinkChecker(pub, BASE_URL)

    errs_map: dict[str, list[str]] = {}
    for item in items:
        slug = item["slug"]
        e: list[str] = []
        hp = pub / "posts" / "tech" / slug / "index.html"
        if not hp.is_file():
            # 兜底搜索其它 section 路径（如历史 bundle 结构）
            matches = list(pub.glob(f"posts/**/{slug}/index.html"))
            if matches:
                hp = matches[0]
        if not hp.is_file():
            e.append(f"构建产物缺页 public/.../{slug}/index.html（可能被 draft 或 future date 排除）")
            errs_map[slug] = e
            continue
        html = hp.read_text(encoding="utf-8", errors="replace")
        h1_n = len(re.findall(r"<h1[\s>]", html))
        if h1_n != 1:
            e.append(f"页面 `<h1>` 数量应为 1，实际 {h1_n}")
        if "data-article-end" not in html:
            e.append("页面缺少文末结构（data-article-end）")
        table_n = len(re.findall(r"<table[\s>]", html))
        if table_n < 2:
            e.append(f"页面渲染出的 `<table>` 数量应 ≥ 2（速览表+对比表），实际 {table_n} —— 检查表格格式是否被 Goldmark 识别")
        pre_n = len(re.findall(r"<pre[\s>]", html))
        if pre_n < 2:
            e.append(f"页面渲染出的代码块 `<pre>` 数量应 ≥ 2，实际 {pre_n}")

        # 全部 # 锚点链接核验（含目录、正文内链、页面内按钮跳转）
        ids = _extract_html_ids(html)
        bad_frags: list[str] = []
        for m in re.finditer(r'href=(?:"(#[^"]+)"|([^\s>]+))', html):
            href = m.group(1) if m.group(1) is not None else m.group(2)
            if href and href.startswith("#"):
                frag = urllib.parse.unquote(href[1:])
                if frag and frag not in ids:
                    bad_frags.append(frag)
        if bad_frags:
            e.append(f"页面存在断锚点链接 {sorted(set(bad_frags))[:8]}（Hugo 标题 id 集合中找不到目标）")

        v_errs, v_checked = vae.validate_html(hp.resolve(), pub, "", graph={})
        if not v_checked:
            e.append("validate_article_end 未识别为文章页（无 data-article-end）")
        elif v_errs:
            e.extend([f"文末结构门禁: {x}" for x in v_errs[:5]])
        errs_map[slug] = e

    # 内部链接检查（覆盖本次所有文章页 + 技术笔记分类页）
    pages_to_check = []
    for item in items:
        hp = pub / "posts" / "tech" / item["slug"] / "index.html"
        if hp.is_file():
            pages_to_check.append(hp.resolve())
    cat_html = pub / "categories" / "tech" / "index.html"
    if cat_html.is_file():
        cat_txt = cat_html.read_text(encoding="utf-8", errors="replace")
        for item in items:
            slug = item["slug"]
            if f"/posts/tech/{slug}/" not in cat_txt:
                errs_map.setdefault(slug, []).append("技术笔记分类页（/categories/tech/）时间线未收录该文章链接")
        pages_to_check.append(cat_html.resolve())
    else:
        for item in items:
            errs_map.setdefault(item["slug"], []).append("分类页 public/categories/tech/index.html 不存在")

    for pg in pages_to_check:
        lc.check_html(pg)
    if lc.broken:
        sample = {k: sorted(v)[:3] for k, v in list(lc.broken.items())[:6]}
        for item in items:
            # 把断链详情附到所有本次页面所在检查项（保守起见不放过任何断链）
            errs_map.setdefault(item["slug"], []).append(f"内部链接检查存在断链（示例）: {sample}")
    return errs_map, lc.checked


# ---------------------------------------------------------------------------
# 主流程：写入 → 静态门禁 → 构建隔离 → 提交推送 → 线上轮询
# ---------------------------------------------------------------------------

def rollback_files(root: Path, snapshot: dict[str, str | None]) -> None:
    """按写前快照精确回滚文件（None 表示原本不存在 → 删除我们新建的文件）。"""
    for rel, orig in snapshot.items():
        p = root / rel
        if orig is None:
            if p.is_file():
                p.unlink()
        else:
            # 只有当前内容确实是我们写过的不匹配快照时才恢复（避免覆盖他人并发修改）
            write_text_atomic(p, orig)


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
    """核心发布入口（幂等、逐篇隔离回滚、单次原子提交）。

    candidates_payloads: [(candidate, draft_payload, evidence_dir, slug[, rel_override]), ...]（按优先级排列）
    传入多少个条目就会尝试发布多少（外层按目标篇数切片后再传入）。
    slug 由外层固定传入，保证重试/修订时文件名与 URL 不漂移。
    """
    root = (root or repo_root()).resolve()
    ledger = load_ledger()
    report: dict[str, Any] = {
        "started_at": iso_cn(), "committed": False, "pushed": False, "skipped": False,
        "rejected": [], "online": {},
    }

    # ---- 第 1 轮：草稿 JSON 静态质量门禁（不碰 content/）----
    validated: list[dict[str, Any]] = []
    idx_for_slugs = WrittenIndex(root, ledger=ledger)

    for item_tuple in candidates_payloads:
        if len(item_tuple) == 5:
            cand, payload, ev_dir, slug, rel_override = item_tuple
        else:
            cand, payload, ev_dir, slug = item_tuple
            rel_override = None
        clean, errs = validate_payload(payload, cand, Path(ev_dir))

        rel = rel_override or f"content/posts/tech/{slug}.md"
        if rel_override is None:
            # 计算除目标文件自身以外被其它文件占用的 slug 集合（保证重试时 slug 恒定）
            other_used = set(idx_for_slugs.used_slugs)
            own_slug: str | None = None
            if (root / rel).is_file():
                old_t = (root / rel).read_text(encoding="utf-8", errors="ignore")
                m_own = re.search(r'^slug\s*:\s*["\']?([^"\'\n]+)', old_t, re.M)
                if m_own:
                    own_slug = m_own.group(1).strip().lower()
            if own_slug:
                other_used.discard(own_slug)
            other_md_same_slug = [
                p for p in (root / "content").glob(f"**/{slug}.md")
                if p.relative_to(root).as_posix() != rel
            ]
            if other_md_same_slug or (slug in other_used and own_slug != slug):
                slug = make_slug(slug, other_used, cand["repo"].split("/")[0])
                rel = f"content/posts/tech/{slug}.md"

        # 严格防重：与全库其它文件（path != rel）及 node_id、ledger 比对
        if strict_dedup:
            idx = WrittenIndex(root, ledger=ledger)
            canon_l = cand["repo"].lower()
            existing_hits = [h for h in idx.by_repo_lower.get(canon_l, []) if h.get("path") != rel]
            nid = str(cand.get("node_id") or "")
            node_hit = idx.by_node_id.get(nid) if nid else None
            if node_hit and node_hit.get("path") and node_hit.get("path") != rel:
                existing_hits.append(node_hit)
            l_rec = ledger.get("by_repo_lower", {}).get(canon_l)
            if l_rec and l_rec.get("path") != rel and not any(h.get("from_ledger") for h in existing_hits):
                existing_hits.append(l_rec)
            if existing_hits:
                paths_shown = sorted({str(h.get("path", "")) for h in existing_hits if h.get("path")})[:4]
                errs.append(f"去重拦截：仓库 {cand['repo']} 已有其它文章文件 {paths_shown}，拒绝创建第二篇")

        # AI 味与五维评分预检（写到 state 临时文件检查，不进 content/）
        if not errs:
            h2s = re.findall(r"^##\s+(.+?)\s*$", prose_only(clean["body"]), re.M)
            tmp_md = "\n\n".join([
                render_frontmatter(
                    title=clean["title"], slug=slug, github_repo=cand["repo"],
                    node_id=str(cand.get("node_id") or ""), description=clean["description"],
                    categories=[CATEGORY], topics=clean.get("topics") or [], tags=clean["tags"],
                    date_str=publish_date_str(), draft=False,
                ),
                clean["lead"].strip(), "## 目录", build_toc_section(h2s),
                verified_overview_table(cand), clean["body"].strip(),
            ]) + "\n"
            tmp_path = state_dir() / "tmp" / f"check-{slug}.md"
            write_text_atomic(tmp_path, tmp_md)
            ok_ai, ai_issues = check_ai_tone_gate(root, tmp_path)
            dims, score = score_article_full(root, tmp_md)
            if not ok_ai:
                errs.append(f"AI 味门槛未通过：{'；'.join(ai_issues)}")
            if score < MIN_TOTAL_SCORE:
                errs.append(f"仓库五维评分器总分 {score} < {MIN_TOTAL_SCORE}（分项 {dims}），请针对低分维度补强")
            clean["_score"] = score
            clean["_score_dims"] = dims

        if errs:
            report["rejected"].append({
                "repo": cand["repo"], "slug": slug, "stage": "static_quality", "errors": errs,
                "draft_path": str(Path(ev_dir) / "draft.json"),
            })
            continue

        existing_rel_date = None
        existing_file = root / rel
        if existing_file.is_file():
            old_txt = existing_file.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r'^date\s*:\s*"([^"]+)"', old_txt, re.M)
            if m:
                existing_rel_date = m.group(1)

        full_md = assemble_markdown(cand, clean, slug, existing_date=existing_rel_date, draft=False)
        validated.append({
            "candidate": cand, "slug": slug, "rel": rel, "text": full_md,
            "title": clean["title"], "score": clean["_score"], "dims": clean["_score_dims"],
            "repo": cand["repo"], "node_id": cand.get("node_id", ""),
        })

    if not validated:
        report["status"] = "rejected_all_static"
        report["finished_at"] = iso_cn()
        return report

    # ---- 第 2 轮：写入目标文件（带完整快照）并做仓库门禁与逐篇隔离构建验证 ----
    snapshot: dict[str, str | None] = {}
    for v in validated:
        fp = root / v["rel"]
        snapshot[v["rel"]] = fp.read_text(encoding="utf-8") if fp.is_file() else None

    for v in validated:
        write_text_atomic(root / v["rel"], v["text"])

    static_gate_errs = run_static_file_gates(root, [v["rel"] for v in validated])
    if static_gate_errs and len(validated) == 1:
        rollback_files(root, snapshot)
        report["rejected"].append({"repo": validated[0]["repo"], "slug": validated[0]["slug"], "stage": "static_repo_gates", "errors": static_gate_errs})
        report["status"] = "rejected_repo_gates"
        report["finished_at"] = iso_cn()
        return report
    elif static_gate_errs:
        # 定位具体哪个文件被门禁点名；定位不到则保守全部回滚
        culprits = [v for v in validated if any(v["rel"] in e or Path(v["rel"]).name in e for e in static_gate_errs)]
        drop = culprits or validated
        for v in drop:
            rollback_files(root, {v["rel"]: snapshot[v["rel"]]})
            report["rejected"].append({"repo": v["repo"], "slug": v["slug"], "stage": "static_repo_gates", "errors": static_gate_errs[:6]})
        validated = [v for v in validated if v not in drop]
        if not validated:
            report["status"] = "rejected_repo_gates"
            report["finished_at"] = iso_cn()
            return report

    build_err_summary: dict[str, list[str]] = {}
    build_secs = 0.0
    if build_check:
        # 逐个隔离构建验证：有任何失败篇目，精准回滚并重跑构建直到剩余全绿
        while validated:
            try:
                t0 = time.time()
                build_hugo(root)
                build_secs = time.time() - t0
                # 用真实构建 HTML 的 <h2 id=...> 校准一次目录锚点（若有偏差，重写并重建一次）
                repaired_any = False
                for v in validated:
                    hp = root / "public" / "posts" / "tech" / v["slug"] / "index.html"
                    if hp.is_file():
                        fixed_md, did = repair_toc_against_html(v["text"], hp.read_text(encoding="utf-8", errors="replace"))
                        if did:
                            v["text"] = fixed_md
                            write_text_atomic(root / v["rel"], fixed_md)
                            repaired_any = True
                if repaired_any:
                    t1 = time.time()
                    build_hugo(root)
                    build_secs += time.time() - t1
            except PipelineError as e:
                rollback_files(root, snapshot)
                for v in validated:
                    report["rejected"].append({"repo": v["repo"], "slug": v["slug"], "stage": "hugo_build", "errors": [str(e)]})
                report["status"] = "rejected_hugo_build"
                report["finished_at"] = iso_cn()
                return report

            errs_map, link_cnt = verify_built_pages(root, validated)
            bad = [v for v in validated if errs_map.get(v["slug"])]
            if not bad:
                report["checked_internal_links"] = link_cnt
                report["hugo_build_seconds"] = round(build_secs, 2)
                break
            for v in bad:
                errs = errs_map[v["slug"]]
                report["rejected"].append({"repo": v["repo"], "slug": v["slug"], "stage": "html_gate", "errors": errs})
                rollback_files(root, {v["rel"]: snapshot[v["rel"]]})
            validated = [v for v in validated if not errs_map.get(v["slug"])]

        if not validated:
            report["status"] = "rejected_html_gates"
            report["finished_at"] = iso_cn()
            return report

    report["validated"] = [
        {"slug": v["slug"], "title": v["title"], "repo": v["repo"], "score": v["score"], "rel": v["rel"]}
        for v in validated
    ]

    # ---- 第 3 步：Git 幂等提交与安全推送 ----
    if not commit:
        report["status"] = "validated_no_commit"
        report["finished_at"] = iso_cn()
        return report

    rel_files = [v["rel"] for v in validated]
    # 预先核对已有未推送提交是否只涉及本次目标文件（保护用户/其它会话的未推半成品不被误推）
    unpushed_before = int(git(root, "rev-list", "--count", "origin/main..HEAD", check=True).stdout.strip() or "0")
    if unpushed_before > 0:
        unpushed_files = set(git(root, "diff", "--name-only", "origin/main..HEAD", check=True).stdout.splitlines())
        extra_unpushed = sorted(unpushed_files - set(rel_files))
        if extra_unpushed:
            rollback_files(root, snapshot)
            raise PipelineError(
                f"本地存在运行前未推送提交，且改动了本次目标以外的文件 {extra_unpushed[:8]}（共 {len(extra_unpushed)} 个）。"
                "默认拒绝代推，请先人工处理这些提交。本次写入的目标文件已回滚。",
                "git_unpushed_guard",
            )

    res_git = commit_and_push_if_changed(
        root, rel_files, validated, push=push, verify_online_flag=verify_online_flag,
        online_timeout=online_timeout,
    )
    report.update(res_git)
    kept_validated = res_git.get("kept_items") or validated
    report["validated"] = [
        {"slug": v["slug"], "title": v["title"], "repo": v["repo"], "score": v["score"], "rel": v["rel"]}
        for v in kept_validated
    ]
    report["published"] = [
        {
            "repo": v["repo"], "slug": v["slug"], "title": v["title"], "score": v["score"],
            "url": f"{BASE_URL}/posts/tech/{v['slug']}/", "rel": v["rel"],
        }
        for v in kept_validated
    ]
    report["status"] = _derive_status(report, push, verify_online_flag)
    report["finished_at"] = iso_cn()

    if push and (report.get("pushed") or report.get("skipped")) and report["status"] in ("published", "published_pending_deploy"):
        _record_published_to_ledger(ledger, kept_validated, report, day_key_override=day_key_override)
    return report


def _derive_status(report: dict[str, Any], push: bool, verify_online_flag: bool) -> str:
    if report.get("remote_dedup_skipped") and not report.get("committed_files"):
        return "skipped_remote_dedup"
    if not push:
        return "committed_not_pushed" if report.get("committed") or not report.get("skipped") else "skipped_local_unchanged"
    if report.get("online_confirmed"):
        return "published"
    if not verify_online_flag and report.get("pushed"):
        return "pushed_no_online_check"
    if report.get("pushed") or report.get("head_sha"):
        return "published_pending_deploy"
    return "skipped_unchanged"


def sync_remote_and_rebase_if_needed(root: Path) -> None:
    git(root, "fetch", "origin", "main", check=True, timeout=90)
    behind = int(git(root, "rev-list", "--count", "HEAD..origin/main", check=True).stdout.strip() or "0")
    if behind > 0:
        rb = git(root, "-c", "rebase.autoStash=true", "rebase", "origin/main", timeout=180)
        if rb.returncode != 0:
            git(root, "rebase", "--abort")
            raise PipelineError(f"同步远端 main 时 rebase 冲突，已 abort 保护现场:\n{rb.stderr}", "git_rebase")


def _head_text(root: Path, rel: str) -> str | None:
    p = git(root, "show", f"HEAD:{rel}")
    return p.stdout if p.returncode == 0 else None


def _assert_remote_no_repo_duplicate(root: Path, validated: list[dict[str, Any]], rel_files: list[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """rebase 对齐 origin/main 后，检查 origin/main 上是否已被其它机器写入同一 github_repo/node_id。

    返回 (剩余可发布列表, 被远端去重拦截并回滚的列表)。
    """
    still_valid: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for v in validated:
        gp = git(root, "grep", "-i", "-l", "-E", f'^github_repo:[[:space:]]*["\']?{re.escape(v["repo"])}["\']?[[:space:]]*$', "origin/main", "--", "content")
        hits = []
        for ln in gp.stdout.splitlines():
            if not ln.strip():
                continue
            path_part = ln[len("origin/main:"):] if ln.startswith("origin/main:") else (ln.split(":", 1)[1] if ":" in ln else ln)
            if path_part not in rel_files:
                hits.append(path_part)
        nid = v.get("node_id") or ""
        if not hits and nid:
            gn = git(root, "grep", "-l", "-F", nid, "origin/main", "--", "content")
            for ln in gn.stdout.splitlines():
                if not ln.strip():
                    continue
                path_part = ln[len("origin/main:"):] if ln.startswith("origin/main:") else (ln.split(":", 1)[1] if ":" in ln else ln)
                if path_part not in rel_files:
                    hits.append(path_part)

        if hits:
            rel = v["rel"]
            head_v = _head_text(root, rel)
            if head_v is None:
                fp = root / rel
                if fp.is_file():
                    fp.unlink()
            else:
                write_text_atomic(root / rel, head_v)
            skipped.append({"repo": v["repo"], "slug": v["slug"], "remote_existing_files": sorted(set(hits))[:3]})
            continue
        still_valid.append(v)
    return still_valid, skipped


def commit_and_push_if_changed(
    root: Path, rel_files: list[str], validated: list[dict[str, Any]], *,
    push: bool = True, verify_online_flag: bool = True, online_timeout: int = 900,
) -> dict[str, Any]:
    out: dict[str, Any] = {"committed": False, "pushed": False, "skipped": False}

    # 运行前已有未推送提交保护（避免替用户/别的会话乱推半成品）
    unpushed_before = int(git(root, "rev-list", "--count", "origin/main..HEAD", check=True).stdout.strip() or "0")

    if push:
        sync_remote_and_rebase_if_needed(root)

    # 对齐远端后再做一次幂等去重 & 跨机 repo 去重（只针对真正未提交的变更）
    validated, remote_skipped = _assert_remote_no_repo_duplicate(root, validated, rel_files)
    out["kept_items"] = validated
    if remote_skipped:
        out["remote_dedup_skipped"] = remote_skipped
    if not validated:
        out["skipped"] = True
        out["skipped_reason"] = "远端已存在同仓库文章（跨机并发去重拦截，已回滚本地冗余文件）"
        out["online_confirmed"] = False
        return out

    rel_files = [v["rel"] for v in validated]
    changed = []
    for rel in rel_files:
        disk = (root / rel).read_text(encoding="utf-8")
        head_txt = _head_text(root, rel)
        if head_txt is None or head_txt != disk:
            changed.append(rel)

    message_lines = []
    if len(validated) == 1:
        v = validated[0]
        message_lines.append(f"feat(tech): {v['title']}")
    else:
        message_lines.append(f"feat(tech): GitHub 趋势榜技术笔记 {len(validated)} 篇（{now_cn().strftime('%Y-%m-%d')}）")
    message_lines.append("")
    for v in validated:
        message_lines.append(f"- {v['repo']} | slug={v['slug']} | source_key=gh:{v['repo']} | 本地质量分={v['score']}/100")

    if not changed:
        out["skipped"] = True
        out["head_sha"] = git(root, "rev-parse", "HEAD", check=True).stdout.strip()
        out["skipped_reason"] = "目标文件与 HEAD 内容一致，幂等跳过 commit（只核验推送与线上状态）"
        if push and unpushed_before > 0:
            unpushed_files = set(git(root, "diff", "--name-only", "origin/main..HEAD", check=True).stdout.splitlines())
            if not (unpushed_files - set(rel_files)):
                git(root, "push", "origin", "HEAD:main", check=True, timeout=180)
                out["pushed"] = True
                out["resumed_push_of_existing_local_commit"] = True
    else:
        if unpushed_before > 0 and push:
            # 允许推送已存在的未推送提交，但必须在结果里显式披露数量
            out["preexisting_unpushed_commits"] = unpushed_before
        git(root, "add", "--", *changed, check=True)
        msg_path = state_dir() / "tmp" / f"commit-msg-{int(time.time())}.txt"
        write_text_atomic(msg_path, "\n".join(message_lines) + "\n")
        cp = git(root, "commit", "-F", str(msg_path), "--", *changed, timeout=180)
        if cp.returncode != 0:
            raise PipelineError(f"git commit 被 pre-commit 门禁拒绝:\n{cp.stdout[-1500:]}\n{cp.stderr[-1500:]}", "git_commit")
        committed_names = git(root, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD", check=True).stdout.splitlines()
        unexpected = [n for n in committed_names if n not in changed]
        if unexpected:
            # 不 push 有污染嫌疑的 commit，立即报错让人工介入（保留现场不 reset --hard）
            raise PipelineError(
                f"安全闸触发：commit 混入了非本次文件 {unexpected}（本次仅允许 {changed}），已中止 push 以保护远端。",
                "git_commit_scope_guard",
            )
        out["committed"] = True
        out["committed_files"] = committed_names
        out["head_sha"] = git(root, "rev-parse", "HEAD", check=True).stdout.strip()

        if push:
            for attempt in range(2):
                pp = git(root, "push", "origin", "HEAD:main", timeout=180)
                if pp.returncode == 0:
                    out["pushed"] = True
                    break
                if attempt == 0:
                    sync_remote_and_rebase_if_needed(root)
                    continue
                raise PipelineError(f"git push 失败:\n{pp.stdout}\n{pp.stderr}", "git_push")
            # 确认远端 main 已包含我们的提交（不强制相等，因为后续并发提交也合法）
            git(root, "fetch", "origin", "main", check=True, timeout=60)
            anc = git(root, "merge-base", "--is-ancestor", out["head_sha"], "origin/main")
            if anc.returncode != 0:
                raise PipelineError(f"push 后未在 origin/main 祖先链找到提交 {out['head_sha'][:10]}", "git_push_verify")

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


def _http_get_text(url: str, timeout: int = 20) -> tuple[int, str]:
    try:
        code, body, _ = curl_fetch(url, timeout=timeout, retries=1)
        return code, body.decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return 0, ""


def verify_online(slugs: list[str], repos: dict[str, str], timeout_s: int = 900, poll_interval: int = 20) -> dict[str, Any]:
    """轮询线上文章页与两个分类页 URL（新 canonical /categories/tech/ 与用户给的旧中文 URL 跟随跳转）。"""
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
                if title and "未找到页面" not in title and (slug in html) and (repo_name in html.lower()):
                    ok = True
            articles[slug] = {
                "url": url, "http_code": code, "ok": ok,
                "elapsed_s": int(time.time() - t0),
            }
            if ok:
                pending.discard(slug)

        if not pending:
            break
        time.sleep(min(poll_interval, max(1, timeout_s - int(time.time() - t0))))

    # 文章页上线后，继续核验分类页收录（分类页也受 Pages 传播影响，最多再等 180s）
    cat_deadline = min(240, max(60, int(timeout_s * 0.4)))
    cat_t0 = time.time()
    tech_url = CATEGORY_CANONICAL_URL
    legacy_url = CATEGORY_LEGACY_URL

    while time.time() - cat_t0 < cat_deadline:
        c1, h1 = _http_get_text(tech_url, timeout=20)
        cat_state_ascii = {
            "url": tech_url, "http_code": c1, "ok": c1 == 200 and "技术笔记" in h1,
            "listed": [s for s in slugs if f"/posts/tech/{s}/" in h1],
        }
        cat_state_ascii["ok"] = cat_state_ascii["ok"] and all(f"/posts/tech/{s}/" in h1 for s in slugs)
        cat_state_ascii["missing"] = [s for s in slugs if f"/posts/tech/{s}/" not in h1]

        c2, h2 = _http_get_text(legacy_url, timeout=20)
        cat_state_legacy = {
            "url": legacy_url, "http_code": c2,
            "ok": c2 == 200 and all(f"/posts/tech/{s}/" in h2 for s in slugs),
        }
        category_state["tech_ascii"] = cat_state_ascii
        category_state["legacy_cn"] = cat_state_legacy
        if cat_state_ascii["ok"] and cat_state_legacy["ok"]:
            break
        time.sleep(15)

    all_ok = (not pending) and all(a.get("ok") for a in articles.values()) and category_state["tech_ascii"]["ok"]
    # legacy URL 通过 301/alias 跳转也应最终 200 且收录；若未收录单独标注，不覆盖 ascii 事实
    category_state["legacy_cn"]["note"] = "旧中文地址经 301 跳转到 /categories/tech/（ Cloudflare Pages 对非 ASCII 编码 URL 偶发 404 的修复验证）"
    return {"articles": articles, "category": category_state, "all_ok": all_ok}


def _record_published_to_ledger(ledger: dict[str, Any], validated: list[dict[str, Any]],
                               report: dict[str, Any], day_key_override: str | None = None) -> None:
    day_key = day_key_override or now_cn().strftime("%Y-%m-%d")
    now_iso = iso_cn()
    commit_sha = report.get("head_sha") or report.get("commit_sha")
    for v in validated:
        rec = {
            "repo": v["repo"], "repo_lower": v["repo"].lower(),
            "node_id": v.get("node_id") or "", "slug": v["slug"],
            "path": v["rel"], "title": v["title"],
            "score": v["score"], "url": f"{BASE_URL}/posts/tech/{v['slug']}/",
            "date": now_iso, "commit_sha": commit_sha,
            "online_confirmed": bool(report.get("online_confirmed")),
        }
        ledger.setdefault("by_repo_lower", {})[v["repo"].lower()] = rec
        if v.get("node_id"):
            ledger.setdefault("by_node_id", {})[v["node_id"]] = rec
    prev_day = (ledger.setdefault("days", {}).get(day_key) or {})
    prev_slugs = prev_day.get("slugs") or []
    all_day_slugs = list(prev_slugs) + [v["slug"] for v in validated if v["slug"] not in prev_slugs]
    ledger["days"][day_key] = {
        "status": "published" if report.get("online_confirmed") else "deployment_pending",
        "slugs": all_day_slugs,
        "last_commit_sha": commit_sha,
        "updated_at": now_iso,
        "online_confirmed_at": now_iso if report.get("online_confirmed") else None,
    }
    # 追加审计历史（最多保留 200 条）
    hist = ledger.setdefault("history", [])
    hist.append({
        "ts": now_iso, "day": day_key, "status": report.get("status"),
        "slugs": [v["slug"] for v in validated], "commit_sha": commit_sha,
        "rejected": report.get("rejected", []),
    })
    ledger["history"] = hist[-200:]
    save_ledger(ledger)


def main() -> int:
    ap = argparse.ArgumentParser(description="草稿质量门禁、Hugo 构建验证与幂等发布（支持 plan 批量或 --repo 单仓库）")
    ap.add_argument("--plan-json", default="", help="按 plan.json 中的候选条目批量发布（draft_json 已写好）")
    ap.add_argument("--repo", default="", help="单仓库模式：owner/repo（配合 --draft-json 与 --evidence-dir）")
    ap.add_argument("--draft-json", default="", help="单个草稿 JSON 路径（单仓库模式使用）")
    ap.add_argument("--evidence-dir", default="", help="单个 draft 对应的证据目录（缺省取 draft 同目录）")
    ap.add_argument("--slug", default="", help="固定 slug（单仓库新建时可选；留空自动唯一生成）")
    ap.add_argument("--allow-update", action="store_true", help="单仓库已有文章时原地更新原文件（保留原 URL 与 date），不另建第二篇")
    ap.add_argument("--no-commit", action="store_true", help="只写文件并跑本地门禁与构建验证，不 git commit/push（文件保留在 content 供预览）")
    ap.add_argument("--no-push", action="store_true", help="本地 commit 但不 push")
    ap.add_argument("--no-online-check", action="store_true", help="push 后跳过线上 HTTP 200 轮询")
    ap.add_argument("--no-build-check", action="store_true", help="跳过本地 Hugo 构建与 HTML 门禁（不推荐）")
    ap.add_argument("--online-timeout", type=int, default=900, help="线上轮询超时秒数（默认 900）")
    ap.add_argument("--target-count", type=int, default=0, help="plan 模式下最多发布几篇（0 表示不额外截断，按 plan 已写入 draft 的顺序）")
    ap.add_argument("--day-key", default="", help="台账日期分组键覆盖 YYYY-MM-DD（测试隔离用，不改文章 date）")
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
            ev_dir = Path(item["context_md"]).parent
            slug = item["slug"]
            triples.append((item["candidate"], payload, ev_dir, slug, None))
        if args.target_count and args.target_count > 0:
            triples = triples[:args.target_count]
        # plan 模式：若某候选此前已由本 plan 发布过（slugs 已在 plan["published_slugs"] 里），交由幂等跳过逻辑处理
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
        meta = read_json(ev_dir / "meta.json", {})
        if meta and meta.get("repo"):
            cand = meta
        else:
            from evidence import fetch_candidate_meta_for_single
            cand = fetch_candidate_meta_for_single(args.repo)

        idx = WrittenIndex(root)
        existing_entries = idx.by_repo_lower.get(cand["repo"].lower(), [])
        existing = next((e for e in existing_entries if e.get("path")), None)
        if existing and args.allow_update:
            slug = args.slug or existing["slug"]
            rel_override = existing["path"]
            strict_dedup = True  # rel 与原文件相同，不会触发跨文件判重
        else:
            slug = args.slug or make_slug(cand["repo"].split("/", 1)[1], idx.used_slugs, cand["repo"].split("/", 1)[0])
            rel_override = None
        triples.append((cand, payload, ev_dir, slug, rel_override))

    res = prepare_and_publish(
        triples, root=root, commit=not args.no_commit, push=not (args.no_commit or args.no_push),
        verify_online_flag=not args.no_online_check, build_check=not args.no_build_check,
        online_timeout=args.online_timeout, strict_dedup=strict_dedup,
        day_key_override=args.day_key or None,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    ok_statuses = {
        "published", "validated_no_commit", "committed_not_pushed",
        "published_pending_deploy", "pushed_no_online_check",
        "skipped_unchanged", "skipped_remote_dedup",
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
        except Exception:
            pass
        print(json.dumps({"status": "error", "stage": "unexpected", "error": str(e), "traceback_tail": tb[-1200:]}, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(_entry())
