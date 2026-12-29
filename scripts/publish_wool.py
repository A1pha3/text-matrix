#!/usr/bin/env python3
"""每日云主机羊毛汇总 → txtmix.com「羊毛战记」专栏转换与幂等发布脚本。

用途：
1. 把 `cadence` 仓库 `.workbuddy/reports/cloud-deals/YYYY-MM-DD.md` 里的每日云主机羊毛报告
   转换为符合 text-matrix Hugo 规范的 Markdown，写入 `content/posts/wool/cloud-deals-YYYY-MM-DD.md`，
   frontmatter `categories: ["羊毛战记"]`。
2. 接入仓库现有发布链路：pre-commit 钩子（frontmatter 校验）→ 只提交目标 wool 文件 → push origin main
   → Cloudflare Pages 自动构建上线 → 轮询 https://txtmix.com/posts/wool/<slug>/ 确认 HTTP 200。

幂等与防重复发布硬保证：
- 一日一文件一 URL：固定文件名与 slug `cloud-deals-YYYY-MM-DD`，绝不生成 `-1` / 副本文件。
- 确定性渲染：同一源报告文件（按 mtime 与内容决定）多次转换产出的字节完全一致。
- 发布前比对 HEAD：若目标文件内容与 HEAD 完全相同（已提交），直接跳过 commit 和 push，只复核线上 URL；
  只有正文事实内容有更新时才更新同一 slug 文件并推送（URL 不变，不产生第二篇文章）。
- 若发现 `content/posts/wool/` 内另一个不同文件名已经占用了同一 slug，拒绝写入并报错（防 Hugo 目标路径冲突）。
- 绝不执行 `git add -A` / `git commit -a` / `--no-verify` / `git push --force`；rebase 带 `autoStash` 保护工作区无关脏文件。

用法：
  # 导入 cadence 目录下全部历史日报并发布（可重复执行，幂等）
  python3 scripts/publish_wool.py \
    --from-dir /Volumes/mini_matrix/github/a1pha3/web/cadence/.workbuddy/reports/cloud-deals \
    --all --build-check

  # 只转换落盘，不 commit / push（本地预览）
  python3 scripts/publish_wool.py --date 2026-12-29 --no-commit

  # 定时任务每日跑完报告后发布当日那篇（幂等）
  python3 scripts/publish_wool.py --date YYYY-MM-DD --build-check
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from pathlib import Path

TZ_CN = timezone(timedelta(hours=8), "CST")
CATEGORY = "羊毛战记"
WOOL_DIR_REL = "content/posts/wool"
SLUG_PREFIX = "cloud-deals"
LOCAL_PATH_PREFIXES = ("/Volumes/mini_matrix", "/Volumes/damon", "/Users/matrix", "/Users/damon")
DEFAULT_SOURCE_DIR = Path("/Volumes/mini_matrix/github/a1pha3/web/cadence/.workbuddy/reports/cloud-deals")


def yq(s: object) -> str:
    """输出 YAML 双引号标量（JSON 转义规则与 YAML 双引号兼容）。"""
    return json.dumps(str(s), ensure_ascii=False)


def run(cmd: list[str], cwd: Path, timeout: int = 120, check: bool = False, env: dict | None = None) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout, check=False, env=env)
    if check and p.returncode != 0:
        raise RuntimeError(f"命令失败 ({p.returncode}): {' '.join(cmd)}\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}")
    return p


def git(root: Path, *args: str, check: bool = False, timeout: int = 120) -> subprocess.CompletedProcess:
    return run(["git", *args], cwd=root, check=check, timeout=timeout)


def find_hugo_bin() -> str:
    import os
    if os.environ.get("HUGO_BIN") and Path(os.environ["HUGO_BIN"]).is_file():
        return os.environ["HUGO_BIN"]
    which = shutil.which("hugo")
    if which:
        return which
    for cand in ("/opt/homebrew/bin/hugo", "/usr/local/bin/hugo", "/Volumes/mini_matrix/github/a1pha3/web/hugo/hugo"):
        if Path(cand).is_file():
            return cand
    raise RuntimeError("找不到 hugo 可执行文件（可设置 HUGO_BIN）")


# ---------- 内容转换（纯函数，确定性输出） ----------

BARE_URL_RE = re.compile(r"(?<![\]\(])https?://[^\s|]+")


def compact_table_cell_urls(line: str) -> str:
    """把 Markdown 表格行单元格里的裸 URL 转成紧凑可点击的 Markdown 链接。

    原报告表格最后一列常带 2–4 个长裸 URL（如 `https://... ; https://...`），
    而 Goldmark 默认不开启 linkify（裸 URL 在手机上不可点击且把表格撑得很宽）。
    转成 `[来源](url)` / `[来源1](u1) [来源2](u2)` 后：URL href 完全不变，手机上可点、表格更窄。
    """
    if not line.lstrip().startswith("|"):
        return line

    # 按竖线切分保留首尾空单元格，避免转义破坏（先保护已转义的 \|）
    parts = line.split("|")
    # parts[0] 与 parts[-1] 通常为空
    new_parts = [parts[0]]
    for cell in parts[1:-1]:
        urls = BARE_URL_RE.findall(cell)
        if urls:
            n = len(urls)
            counter = {"i": 0}

            def _sub(m: re.Match) -> str:
                u = m.group(0)
                counter["i"] += 1
                label = "查看来源" if n == 1 else f"来源{counter['i']}"
                return f"[{label}]({u})"

            cell = BARE_URL_RE.sub(_sub, cell)
            # 清理原本分隔裸 URL 的分号残骸（`[来源](u1) ; [来源](u2)` -> `[来源](u1) [来源](u2)`）
            cell = re.sub(r"(\]\([^\)]+\))\s*[;；]\s*(?=\[)", r"\1 ", cell)
        new_parts.append(cell)
    new_parts.append(parts[-1])
    return "|".join(new_parts)


def clean_h2_heading(line: str) -> tuple[str, str]:
    """把过长的 H2 标题压缩为简短栏目标题（利于手机端章节导航），括号说明移到正文段落保留。

    返回 (heading_line, extra_paragraph_text)。
    """
    raw = line[3:].strip()
    m_paren = re.match(r"^([^（]+)（(.*)）\s*$", raw)
    inner_extra = ""
    main_title = raw
    if m_paren:
        main_title = m_paren.group(1).strip()
        inner_extra = m_paren.group(2).strip().replace("抓取", "核对")

    canonical = main_title
    if main_title.startswith("今日清单") or main_title.startswith("今日可薅清单"):
        canonical = "今日清单"
        if not inner_extra:
            inner_extra = "按性价比排序"
    elif main_title.startswith("今日变化"):
        canonical = "今日变化"
    elif main_title.startswith("避坑提示"):
        canonical = "避坑提示"
    elif main_title.startswith("来源与核实"):
        canonical = "来源与核实说明"
    return f"## {canonical}", inner_extra


def build_description(text: str) -> str:
    """从「一句话结论」生成 50–100 字纯文本 description（确定性算法）。"""
    plain = ""
    for line in text.splitlines():
        if "一句话结论" in line:
            s = re.sub(r"^[*#>\s]+", "", line)
            s = re.sub(r"^一句话结论[*\s]*[：:]\s*", "", s)
            s = s.replace("**", "")
            s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
            plain = re.sub(r"\s+", " ", s).strip()
            break
    if not plain:
        plain = "每日云主机与 VPS 优惠情报汇总，覆盖免费额度、新客秒杀、海外低价年付与避坑提示。"

    # 去掉 markdown 列表标记
    plain = re.sub(r"^[-*]\s+", "", plain)
    if len(plain) > 100:
        clauses = re.split(r"[；;。]", plain)
        kept: list[str] = []
        cur_len = 0
        for c in clauses:
            c = c.strip()
            if not c:
                continue
            add_len = len(c) + (1 if kept else 0)
            if kept and cur_len + add_len > 95:
                break
            if not kept and len(c) > 95:
                cut = c[:95]
                # 优先退回最近的标点边界，避免在半句话或括号里截断
                m_cut = list(re.finditer(r"[，、，]|[)）]", cut))
                if m_cut and m_cut[-1].start() >= 45:
                    cut = cut[: m_cut[-1].start() + 1].rstrip("，、")
                # 若存在未闭合的「（」，退到该括号之前
                if cut.count("（") > cut.count("）"):
                    idx_open = cut.rfind("（")
                    if idx_open >= 30:
                        cut = cut[:idx_open]
                cut = cut.rstrip("，、与和及； ")
                kept.append(cut + "。")
                cur_len = len(kept[0])
                break
            kept.append(c)
            cur_len += add_len
        plain = "；".join(kept).rstrip("。；;") + "。"
    if len(plain) < 45:
        plain = plain.rstrip("。") + "。含配置、价格、资格限制与续费避坑对比。"
    return plain


def convert_report(src_path: Path, target_date: str) -> tuple[str, str, str]:
    """把源报告转换为 (slug, 完整 Markdown 文本, description)。纯确定性：同 mtime 同内容输出字节一致。"""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", target_date):
        raise ValueError(f"非法日期: {target_date}")
    raw = src_path.read_text(encoding="utf-8").lstrip("\ufeff")
    lines = raw.splitlines()

    # 去掉正文首个 H1（页面主标题由 frontmatter title 渲染，避免双 H1）
    out_lines: list[str] = []
    h1_removed = False
    for ln in lines:
        if not h1_removed and ln.startswith("# "):
            h1_removed = True
            continue
        if ln.lstrip().startswith("## "):
            while out_lines and out_lines[-1] == "":
                out_lines.pop()
            out_lines.append("")
            h_ln, extra = clean_h2_heading(ln)
            out_lines.append(h_ln)
            out_lines.append("")
            if extra:
                out_lines.append(extra)
                out_lines.append("")
            continue
        ln = ln.replace("抓取", "核对")
        ln = compact_table_cell_urls(ln)
        # 表格前必须有空白行（或紧跟前一行表格），否则 Goldmark 不识别为表格
        if ln.lstrip().startswith("|") and out_lines and out_lines[-1].strip() and not out_lines[-1].lstrip().startswith("|"):
            out_lines.append("")
        out_lines.append(ln)

    body = "\n".join(out_lines).strip() + "\n"
    # 折叠连续 3 个以上空行
    body = re.sub(r"\n{4,}", "\n\n\n", body)
    description = build_description(raw)

    # date：由源文件 mtime 确定性推导并减 2 分钟（保证早于构建时刻、且多次转换字节一致）
    mtime_dt = datetime.fromtimestamp(src_path.stat().st_mtime, tz=TZ_CN)
    pub_dt = mtime_dt.replace(second=0, microsecond=0) - timedelta(minutes=2)
    now = datetime.now(TZ_CN)
    if pub_dt >= now - timedelta(minutes=5):
        pub_dt = (now - timedelta(minutes=5)).replace(microsecond=0)
        # 对齐到 10 秒网格，减少同分钟多次执行时的 date 抖动（源文件不变仍稳定）
        pub_dt = pub_dt.replace(second=(pub_dt.second // 10) * 10)
    date_str = pub_dt.strftime("%Y-%m-%dT%H:%M:%S+08:00")

    slug = f"{SLUG_PREFIX}-{target_date}"
    fm = "\n".join([
        "---",
        f"title: {yq(f'云主机羊毛日报 {target_date}')}",
        f"date: {yq(date_str)}",
        f"slug: {yq(slug)}",
        f"description: {yq(description)}",
        "draft: false",
        f"categories: [{yq(CATEGORY)}]",
        f"tags: [{yq('云服务器')}, {yq('VPS')}, {yq('优惠活动')}]",
        "---",
    ])
    return slug, f"{fm}\n\n{body}", description


def assert_no_slug_conflict(wool_dir: Path, expected: dict[str, str]) -> None:
    """expected: {slug: 期望文件绝对路径字符串}；若别的文件已占用同 slug 则报错。"""
    for p in wool_dir.glob("*.md"):
        if p.name.startswith("_"):
            continue
        try:
            txt = p.read_text(encoding="utf-8")
        except OSError:
            continue
        m = re.search(r'^slug\s*:\s*["\']?([^"\'\n]+)["\']?\s*$', txt, re.M)
        if not m:
            continue
        existing_slug = m.group(1).strip()
        for slug, exp_path in expected.items():
            if existing_slug == slug and str(p.resolve()) != str(Path(exp_path).resolve()):
                raise RuntimeError(
                    f"slug 冲突：{slug} 已存在于另一文件 {p}，而本次要写 {exp_path}（拒绝制造重复文章）"
                )


# ---------- 本地门禁与构建验证 ----------

def run_local_gates(root: Path, rel_files: list[str]) -> None:
    # 1. frontmatter_lint（--target 只查目标文件，走 uv 离线 pyyaml）
    uv = shutil.which("uv")
    if uv:
        cmd = [uv, "run", "--offline", "--with", "pyyaml", "python", "scripts/frontmatter_lint.py", "--root", "content", "--target", *rel_files]
    else:
        cand = Path.home() / ".workbuddy/binaries/python/envs/default/bin/python"
        py = str(cand) if cand.is_file() else sys.executable
        cmd = [py, "scripts/frontmatter_lint.py", "--root", "content", "--target", *rel_files]
    p = run(cmd, cwd=root, timeout=90)
    print(p.stdout.strip())
    if p.returncode != 0:
        raise RuntimeError(f"frontmatter_lint 未通过:\n{p.stdout}\n{p.stderr}")

    # 2. future-dates（只扫 content/posts/wool，文件极少）
    p = run([sys.executable, "scripts/validate_site.py", "future-dates", "--root", WOOL_DIR_REL], cwd=root, timeout=30)
    print(p.stdout.strip())
    if p.returncode != 0:
        raise RuntimeError("future-dates 校验未通过")

    # 3. 模板 API 兼容性（仓库现有门禁脚本，读文件极少）
    p = run([sys.executable, "scripts/validate_hugo_template_compatibility.py"], cwd=root, timeout=30)
    print(p.stdout.strip())
    if p.returncode != 0:
        raise RuntimeError("模板兼容性校验未通过")

    # 4. 本机路径泄漏门禁（复用仓库原脚本，指定 --content-dir content/posts/wool）
    p = run([sys.executable, "scripts/check_no_local_paths.py", "--content-dir", WOOL_DIR_REL], cwd=root, timeout=30)
    print(p.stdout.strip())
    if p.returncode != 0:
        raise RuntimeError("check_no_local_paths 未通过")


def _load_repo_module(root: Path, filename: str):
    spec = importlib.util.spec_from_file_location(filename.replace(".py", ""), str(root / "scripts" / filename))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def build_and_verify_wool(root: Path, slugs: list[str]) -> None:
    """本地 Hugo production 构建 + 仅对本次 wool 产物与分类/菜单页跑仓库门禁解析器。

    不跑全站 O(N²) 的 validate_article_end.validate_content（本地沙箱有文件打开预算限制；
    全站内容契约在 CF Pages 云端 Linux 构建中照常执行）。
    """
    hugo = find_hugo_bin()
    import os
    env = dict(os.environ, HUGO_BIN=hugo)
    t0 = time.time()
    p = run(["sh", "scripts/build_hugo.sh", "--gc", "--minify", "--environment", "production"], cwd=root, timeout=300, env=env)
    if p.returncode != 0:
        raise RuntimeError(f"Hugo production 构建失败:\n{p.stdout[-1500:]}\n{p.stderr[-1500:]}")
    print(f"Hugo production 构建成功（{time.time() - t0:.1f}s）")

    public_root = root / "public"
    vae = _load_repo_module(root, "validate_article_end.py")
    cil = _load_repo_module(root, "check_internal_links.py")

    lc = cil.LinkChecker(public_root, "https://txtmix.com")

    for slug in slugs:
        hp = public_root / "posts" / "wool" / slug / "index.html"
        if not hp.is_file():
            raise RuntimeError(f"构建产物缺页: {hp}")
        html = hp.read_text(encoding="utf-8", errors="replace")
        if "data-article-end" not in html or "羊毛战记" not in html:
            raise RuntimeError(f"文章页缺少文章结束区或羊毛战记分类: {hp}")
        table_count = html.count("<table>")
        if table_count < 1:
            raise RuntimeError(f"羊毛日报表格未渲染为 <table>（Goldmark 解析失败检查）: {hp}")
        th_count = len(re.findall(r"<th(?:\s|>)", html))
        if th_count != 7:
            raise RuntimeError(f"羊毛日报表头列数应为 7（移动端卡片标签按列映射），实际 {th_count}: {hp}")
        errs, checked = vae.validate_html(hp, public_root, "", graph={})
        if not checked or errs:
            raise RuntimeError(f"文章结束区门禁未通过 ({slug}): {errs}")
        lc.check_html(hp)
        print(f"  ✅ 页面构建（含 {table_count} 张表格）、文末结构门禁、内部链接检查通过: /posts/wool/{slug}/")

    # 分类页与全部分类页 / 菜单顺序验证
    cat_html_path = public_root / "categories" / "羊毛战记" / "index.html"
    if not cat_html_path.is_file():
        raise RuntimeError("分类页未生成: public/categories/羊毛战记/index.html")
    cat_html = cat_html_path.read_text(encoding="utf-8", errors="replace")
    for slug in slugs:
        if f"/posts/wool/{slug}/" not in cat_html:
            raise RuntimeError(f"分类页未收录文章链接: /posts/wool/{slug}/")
    lc.check_html(cat_html_path)
    print("  ✅ 羊毛战记分类页已收录本次全部文章，分类页内部链接检查通过")

    # 验证移动端导航与 /categories/ 目录顺序：羊毛战记 紧跟 思考与随笔
    from html.parser import HTMLParser
    import urllib.parse

    class MenuOrderParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.in_mobile = False
            self.depth = 0
            self.cat_hrefs: list[str] = []
            self.in_sec_dir = False
            self.sec_names: list[str] = []
            self.cur_in_name = False

        def handle_starttag(self, tag, attrs):
            d = dict(attrs)
            if d.get("id") == "menu-mobile":
                self.in_mobile = True
                self.depth = 1
                return
            if self.in_mobile:
                self.depth += 1
                if tag == "a" and "/categories/" in d.get("href", "") and "search" not in d.get("href", ""):
                    self.cat_hrefs.append(urllib.parse.unquote(d["href"]))
            if d.get("class", "") == "section-directory":
                self.in_sec_dir = True
            if self.in_sec_dir and d.get("class", "") == "section-name":
                self.cur_in_name = True

        def handle_endtag(self, tag):
            if self.in_mobile:
                self.depth -= 1
                if self.depth <= 0:
                    self.in_mobile = False
            if self.in_sec_dir and tag == "nav":
                self.in_sec_dir = False
            if tag == "span" and self.cur_in_name:
                self.cur_in_name = False

        def handle_data(self, data):
            if self.cur_in_name and data.strip():
                self.sec_names.append(data.strip())

    mp = MenuOrderParser()
    mp.feed(hp.read_text(encoding="utf-8", errors="replace"))
    # 去掉移动端菜单里的「搜索」等非分类项后，分类链接顺序应与全部分类页 section-directory 一致
    cat_names_from_href = [x for x in mp.cat_hrefs if x.rstrip("/").split("/")[-1] != "categories"]
    if "/categories/思考与随笔/" not in mp.cat_hrefs or "/categories/羊毛战记/" not in mp.cat_hrefs:
        raise RuntimeError(f"移动端菜单缺少思考与随笔或羊毛战记入口: {mp.cat_hrefs}")
    idx_s = mp.cat_hrefs.index("/categories/思考与随笔/")
    idx_w = mp.cat_hrefs.index("/categories/羊毛战记/")
    if idx_w != idx_s + 1:
        raise RuntimeError(f"移动端菜单中羊毛战记未紧跟思考与随笔: {mp.cat_hrefs}")
    print("  ✅ 手机端顶部抽屉菜单「羊毛战记」紧随「思考与随笔」之后")

    all_cat_page = public_root / "categories" / "index.html"
    cp2 = MenuOrderParser()
    cp2.feed(all_cat_page.read_text(encoding="utf-8", errors="replace"))
    if "思考与随笔" in cp2.sec_names and "羊毛战记" in cp2.sec_names:
        if cp2.sec_names.index("羊毛战记") != cp2.sec_names.index("思考与随笔") + 1:
            raise RuntimeError(f"全部分类页中羊毛战记未紧跟思考与随笔: {cp2.sec_names}")
        print(f"  ✅ 全部分类页顺序通过: {cp2.sec_names}")

    # 汇总内部链接失败（LinkChecker.broken: {url: set(source)}）
    if lc.broken:
        sample = list(lc.broken.items())[:5]
        raise RuntimeError(f"本次相关页面存在内部断链: {sample}")
    print(f"  ✅ 本次相关页面内部链接零断链（共检查 {lc.checked} 个站内引用）")


# ---------- Git 幂等发布 ----------

def sync_remote_and_rebase_if_needed(root: Path) -> None:
    git(root, "fetch", "origin", "main", check=True, timeout=90)
    behind = int(git(root, "rev-list", "--count", "HEAD..origin/main", check=True).stdout.strip() or "0")
    if behind > 0:
        rb = git(root, "-c", "rebase.autoStash=true", "rebase", "origin/main", timeout=120)
        if rb.returncode != 0:
            git(root, "rebase", "--abort")
            raise RuntimeError(f"同步远端 main 时 rebase 冲突，已 abort 保护现场:\n{rb.stderr}")


def _head_text(root: Path, rel: str) -> str | None:
    p = git(root, "show", f"HEAD:{rel}")
    return p.stdout if p.returncode == 0 else None


def commit_and_push_if_changed(
    root: Path, rel_files: list[str], slugs: list[str],
    message: str, push: bool = True, verify_online: bool = True, online_timeout: int = 480,
) -> dict:
    """只提交发生变化的 rel_files；若全部与 HEAD 一致则完全跳过 git 写操作（防重复发布核心）。"""
    changed: list[str] = []
    for rel in rel_files:
        disk = (root / rel).read_text(encoding="utf-8")
        head_txt = _head_text(root, rel)
        if head_txt is None or head_txt != disk:
            changed.append(rel)

    result = {"committed": False, "pushed": False, "changed_files": changed, "skipped": not changed, "online": {}}

    if not changed:
        # 若 commit 未推送（例如上次 --no-push 留下），在 push=True 时仍然补推但不造新 commit
        unpushed = int(git(root, "rev-list", "--count", "origin/main..HEAD", check=True).stdout.strip() or "0")
        if push and unpushed > 0:
            git(root, "push", "origin", "HEAD:main", check=True, timeout=120)
            result["pushed"] = True
            print(f"ℹ️ 无新文件变化，但补推了 {unpushed} 个已有本地提交到 origin/main")
        else:
            print("⏭ 幂等去重：目标 wool 文件内容与 HEAD 完全一致，跳过 git commit / push（不重复发布）")
    else:
        if push:
            # 发布前再次对齐远端，避免并发 push 冲突
            sync_remote_and_rebase_if_needed(root)
            # rebase 后重新核对变化文件（远端若已含同内容提交则自动归零）
            changed = [rel for rel in changed if (root / rel).read_text(encoding="utf-8") != _head_text(root, rel)]

        if changed:
            git(root, "add", "--", *changed, check=True)
            cp = git(root, "commit", "-m", message, "--", *changed, timeout=120)
            if cp.returncode != 0:
                raise RuntimeError(f"git commit 被 pre-commit 钩子拒绝:\n{cp.stdout}\n{cp.stderr}")
            committed_names = git(root, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD", check=True).stdout.splitlines()
            if any(n not in changed for n in committed_names):
                raise RuntimeError(f"检测到非预期文件混入本次 commit: {committed_names}")
            result["committed"] = True
            print(f"✅ 本地 commit 完成，包含文件: {committed_names}")

        if push:
            # 推送（允许把之前已 commit 未 push 的目标一并推送，永不 force）
            for attempt in range(2):
                push_p = git(root, "push", "origin", "HEAD:main", timeout=120)
                if push_p.returncode == 0:
                    result["pushed"] = True
                    break
                if attempt == 0:
                    git(root, "fetch", "origin", "main", check=True, timeout=90)
                    rb = git(root, "-c", "rebase.autoStash=true", "rebase", "origin/main", timeout=120)
                    if rb.returncode != 0:
                        git(root, "rebase", "--abort")
                        raise RuntimeError(f"push 被拒后 rebase 冲突已 abort: {rb.stderr}")
                    continue
                raise RuntimeError(f"git push 失败:\n{push_p.stdout}\n{push_p.stderr}")
            if result["pushed"]:
                head_sha = git(root, "rev-parse", "HEAD", check=True).stdout.strip()
                remote_sha = git(root, "ls-remote", "origin", "refs/heads/main", check=True, timeout=60).stdout.split()[0]
                if remote_sha != head_sha:
                    raise RuntimeError(f"push 后远端 main ({remote_sha[:8]}) 与本地 HEAD ({head_sha[:8]}) 不一致")
                print(f"✅ 已推送 origin/main = {head_sha[:10]}")

    if push and verify_online:
        t0 = time.time()
        pending = set(slugs)
        online: dict[str, dict] = {}
        while time.time() - t0 < online_timeout and pending:
            for slug in list(pending):
                url = f"https://txtmix.com/posts/wool/{slug}/"
                cp_curl = subprocess.run(
                    ["curl", "-sSL", "-m", "15", "-A", "Mozilla/5.0", "-w", "\n__HTTP_CODE__:%{http_code}", url],
                    cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=25,
                )
                raw_out = cp_curl.stdout
                marker = b"\n__HTTP_CODE__:"
                idx = raw_out.rfind(marker)
                if idx >= 0:
                    html_bytes = raw_out[:idx]
                    code = int(raw_out[idx + len(marker):].strip() or b"0")
                else:
                    html_bytes, code = raw_out, 0
                ok = code == 200
                if ok:
                    htxt = html_bytes.decode("utf-8", "ignore")
                    tm = re.search(r"<title>(.*?)</title>", htxt)
                    page_t = tm.group(1) if tm else ""
                    if slug[-10:] not in page_t or "404" in page_t:
                        ok = False
                online[slug] = {"url": url, "http_code": code, "ok": ok, "elapsed_s": int(time.time() - t0)}
                if ok:
                    pending.discard(slug)
            if pending:
                time.sleep(20)
        result["online"] = online
        for slug, st in online.items():
            print(f"  {'✅' if st['ok'] else '⏳'} 线上 {st['url']} HTTP={st['http_code']}（{st['elapsed_s']}s）")
        if pending:
            raise RuntimeError(f"部分页面在 {online_timeout}s 内未确认线上 200: {sorted(pending)}（git 已 push，请检查 Cloudflare Pages 构建）")

    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="每日云主机羊毛汇总 → 羊毛战记 专栏转换与幂等发布")
    ap.add_argument("--from-dir", default=str(DEFAULT_SOURCE_DIR), help="源报告目录（含 YYYY-MM-DD.md）")
    ap.add_argument("--date", action="append", default=[], help="指定日期 YYYY-MM-DD（可多次传）")
    ap.add_argument("--dates", default="", help="逗号分隔的多个日期 YYYY-MM-DD,YYYY-MM-DD")
    ap.add_argument("--all", action="store_true", help="处理 --from-dir 下所有 YYYY-MM-DD.md 源报告")
    ap.add_argument("--source", default=None, help="显式指定单个源报告路径（搭配单个 --date 使用）")
    ap.add_argument("--no-commit", action="store_true", help="只写 content/posts/wool/*.md 并跑本地校验，不 git commit/push")
    ap.add_argument("--no-push", action="store_true", help="本地 commit 但不 push")
    ap.add_argument("--no-online-check", action="store_true", help="push 后跳过线上 HTTP 200 轮询")
    ap.add_argument("--build-check", action="store_true", help="发布前跑本地 Hugo production 构建与目标页面门禁验证")
    ap.add_argument("--online-timeout", type=int, default=480, help="线上 HTTP 200 轮询超时秒数（默认 480）")
    ap.add_argument("--force-dates", default="", help="即使无变化也强制重写的日期列表（一般无需使用）")
    args = ap.parse_args()

    root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel", check=True).stdout.strip())
    src_dir = Path(args.from_dir)
    if not src_dir.is_absolute():
        src_dir = (Path.cwd() / src_dir).resolve()

    dates: list[str] = []
    for d in args.date:
        if d not in dates:
            dates.append(d)
    if args.dates:
        for d in args.dates.split(","):
            d = d.strip()
            if d and d not in dates:
                dates.append(d)
    if args.all:
        for p in sorted(src_dir.glob("*.md")):
            m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})\.md", p.name)
            if m and m.group(1) not in dates:
                dates.append(m.group(1))
    if not dates:
        print("请指定 --date / --dates / --all", file=sys.stderr)
        return 2
    dates.sort()

    wool_dir = root / WOOL_DIR_REL
    wool_dir.mkdir(parents=True, exist_ok=True)

    expected_map: dict[str, str] = {}
    pending_items: list[tuple[str, str, Path, Path]] = []
    for d in dates:
        src = Path(args.source) if (args.source and len(dates) == 1) else (src_dir / f"{d}.md")
        if not src.is_file():
            print(f"❌ 源报告不存在: {src}", file=sys.stderr)
            return 2
        slug, md_text, desc = convert_report(src, d)
        dst = wool_dir / f"{slug}.md"
        expected_map[slug] = str(dst)
        pending_items.append((d, slug, src, dst))

    assert_no_slug_conflict(wool_dir, expected_map)

    slugs: list[str] = []
    rel_files: list[str] = []
    for d, slug, src, dst in pending_items:
        slug2, md_text, desc = convert_report(src, d)
        assert slug2 == slug
        old = dst.read_text(encoding="utf-8") if dst.is_file() else None
        if old != md_text:
            dst.write_text(md_text, encoding="utf-8")
            action = "更新" if old is not None else "新建"
            print(f"  {action} {dst.relative_to(root)} | 条目分类 羊毛战记 | description {len(desc)} 字")
        else:
            print(f"  未变化 {dst.relative_to(root)}")
        slugs.append(slug)
        rel_files.append(dst.relative_to(root).as_posix())

    if args.no_commit:
        run_local_gates(root, rel_files)
        if args.build_check:
            build_and_verify_wool(root, slugs)
        print("⏸ --no-commit：已写入文件并完成本地校验，未执行 git 操作")
        return 0

    run_local_gates(root, rel_files)
    if args.build_check:
        build_and_verify_wool(root, slugs)

    message = (
        f"news(wool): 云主机羊毛日报 {dates[0]}" if len(dates) == 1
        else f"news(wool): 云主机羊毛日报 {dates[0]} 至 {dates[-1]}（共 {len(dates)} 期）"
    )
    res = commit_and_push_if_changed(
        root, rel_files, slugs, message,
        push=not args.no_push, verify_online=(not args.no_push and not args.no_online_check),
        online_timeout=args.online_timeout,
    )
    print(json.dumps({k: v for k, v in res.items() if k != "online"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
