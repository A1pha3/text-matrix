#!/usr/bin/env python3
"""morning-report 安全发布收口（替代互不兼容的旧「agent 自己 push」与「等 morning-fix.sh reconcile」）。

用法：
  # 标准：自检（含链接缓存终验）→ 刷新 date 为当前-5分钟 → lint → 只提交指定文件 → 安全 push → 轮询线上 200
  python3 skills/morning-report/scripts/publish.py --files content/posts/news/ai-morning-news-2026-12-29.md

  # 只生成并本地构建验证，不 commit 不 push（用户要求「只要草稿/先不发布」时）：
  python3 skills/morning-report/scripts/publish.py --files ... --no-commit --build-check

  # 本地 commit 不 push：
  python3 skills/morning-report/scripts/publish.py --files ... --no-push

安全不变量（代码强制，不靠模型自觉）：
1. 只允许提交 content/posts/news/<slug>.md（slug 属于白名单两类）；额外站点文件必须显式传 --extra-files。
2. 绝不执行 `git add -A` / `git add .` / `git commit -a`；只 `git add -- <显式文件>` 与 `git commit -m <msg> -- <显式文件>`。
   工作区里其他无关未提交修改（包括用户的脏文件）绝不会被卷入本次 commit。
3. 绝不使用 `--no-verify`：仓库 .githooks/pre-commit（frontmatter 补全 + lint）正常执行。
4. push 前 fetch + rebase（`git -c rebase.autoStash=true rebase origin/main`，autostash 保护用户未提交改动）；
   永不 `--force` push；遇到冲突立即 abort rebase 并报告，不破坏现场。
5. date 处理：若文章日期就是今天，提交前把 date 精确设为「当前北京时间 - 5 分钟」并加双引号；
   杜绝模型手算时间或误写「计划发布时间」导致 Hugo future-dates 排除页面。
6. push 后轮询 https://txtmix.com/posts/news/<slug>/ 直到 HTTP 200 且 HTML 含对应日期（Cloudflare Pages 构建需数分钟）；
   线上未确认前如实报告「已推送、部署确认中/未完成」，绝不谎报「已上线」。
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TZ_CN, curl_get, iso_cn, now_cn, parse_frontmatter_dict, repo_root, runtime_dir, split_frontmatter, update_frontmatter_date  # noqa: E402

ALLOWED_SLUG_RE = re.compile(r"^(ai-morning-news|financial-morning-news)-\d{4}-\d{2}-\d{2}$")


def run(cmd: list[str], cwd: Path, check: bool = False, timeout: int = 180, env: dict | None = None) -> subprocess.CompletedProcess:
    p = subprocess.run(
        cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, timeout=timeout, check=False, env=env,
    )
    if check and p.returncode != 0:
        raise RuntimeError(f"命令失败 ({p.returncode}): {' '.join(cmd)}\nSTDOUT:\n{p.stdout[-2000:]}\nSTDERR:\n{p.stderr[-2000:]}")
    return p


def git(cwd: Path, *args: str, check: bool = False, timeout: int = 120) -> subprocess.CompletedProcess:
    return run(["git", *args], cwd=cwd, check=check, timeout=timeout)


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
    raise RuntimeError("找不到 hugo 可执行文件（可在 PATH 或环境变量 HUGO_BIN 指定）")


def refresh_date_if_today(path: Path) -> str | None:
    text = path.read_text(encoding="utf-8")
    fm_raw, _ = split_frontmatter(text)
    fm = parse_frontmatter_dict(fm_raw)
    slug = str(fm.get("slug") or "")
    m = re.search(r"(\d{4}-\d{2}-\d{2})$", slug)
    if not m:
        return None
    today_str = now_cn().strftime("%Y-%m-%d")
    if m.group(1) != today_str:
        return None
    target_dt = now_cn().replace(second=0, microsecond=0)
    from datetime import timedelta
    new_dt = (target_dt - timedelta(minutes=5)).astimezone(TZ_CN)
    new_s = new_dt.strftime("%Y-%m-%dT%H:%M:%S+08:00")
    new_text = update_frontmatter_date(text, new_s)
    if new_text != text:
        path.write_text(new_text, encoding="utf-8")
    return new_s


def run_frontmatter_lint(root: Path, rel_files: list[str]) -> tuple[bool, str]:
    lint_py = root / "scripts" / "frontmatter_lint.py"
    if not lint_py.is_file():
        return True, "（无 frontmatter_lint.py，跳过）"
    uv = shutil.which("uv")
    if uv:
        cmd = [uv, "run", "--offline", "--with", "pyyaml", "python", "scripts/frontmatter_lint.py", "--root", "content", "--target", *rel_files]
    else:
        # 尝试带 yaml 的已知 python 环境
        cand = Path.home() / ".workbuddy/binaries/python/envs/default/bin/python"
        py = str(cand) if cand.is_file() else sys.executable
        cmd = [py, "scripts/frontmatter_lint.py", "--root", "content", "--target", *rel_files]
    p = run(cmd, cwd=root, timeout=90)
    return p.returncode == 0, (p.stdout + p.stderr).strip()


def find_local_hugo_url(slug: str) -> str:
    return f"/posts/news/{slug}/"


def build_and_verify_local(root: Path, slugs: list[str]) -> tuple[bool, str]:
    try:
        hugo = find_hugo_bin()
    except RuntimeError as e:
        return False, str(e)
    env = dict(__import__("os").environ, HUGO_BIN=hugo)
    t0 = time.time()
    p = run(["sh", "scripts/build_hugo.sh", "--gc", "--minify", "--environment", "production"], cwd=root, timeout=300, env=env)
    elapsed = time.time() - t0
    if p.returncode != 0:
        return False, f"Hugo 构建失败（{elapsed:.0f}s）:\n{p.stdout[-1500:]}\n{p.stderr[-1500:]}"

    lines = [f"Hugo production 构建成功（{elapsed:.1f}s）"]
    ok = True
    for slug in slugs:
        rel_html = f"public/posts/news/{slug}/index.html"
        hp = root / rel_html
        if not hp.is_file():
            ok = False
            lines.append(f"❌ 构建产物缺页（会被线上漏发）: {rel_html}")
            continue
        html = hp.read_text(encoding="utf-8", errors="replace")
        date_str = slug[-10:]
        if date_str not in html:
            ok = False
            lines.append(f"❌ 构建页 {rel_html} 未包含日期 {date_str}")
        else:
            lines.append(f"✅ 构建页存在且含日期: {rel_html}")
        # 检查该页底部系列导航 issue-nav 是否渲染
        if "issue-nav" in html:
            lines.append(f"✅ 系列上一期/下一期导航已渲染: {slug}")
        else:
            lines.append(f"⚠️ 未检测到 issue-nav（检查 series 字段与 _index.md）")

    # 校验分类页包含新链接
    cat_html = root / "public" / "categories" / "行业快讯" / "index.html"
    if cat_html.is_file():
        ctext = cat_html.read_text(encoding="utf-8", errors="replace")
        for slug in slugs:
            u = find_local_hugo_url(slug)
            if u in ctext:
                lines.append(f"✅ 「行业快讯」分类页已收录: {u}")
            else:
                # 分页可能导致最早上次分页，正常第一篇应在第一页
                lines.append(f"⚠️ 分类页第一页暂未发现 {u}（若分页排序异常需检查 date）")
    return ok, "\n".join(lines)


def commit_scoped(root: Path, rel_files: list[str], message: str) -> str:
    git(root, "add", "--", *rel_files, check=True)
    p = git(root, "commit", "-m", message, "--", *rel_files, timeout=120)
    if p.returncode != 0:
        raise RuntimeError(f"git commit 失败（pre-commit 钩子或提交校验拦截，未绕过钩子）:\n{p.stdout}\n{p.stderr}")
    head = git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    # 核对本次 commit 实际包含的文件集合 ⊆ 允许集合
    committed = git(root, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD", check=True).stdout.splitlines()
    extra_unexpected = [f for f in committed if f not in rel_files]
    if extra_unexpected:
        raise RuntimeError(f"检测到非预期文件混入 commit（已中止后续 push）: {extra_unexpected}")
    return head


def push_safely(root: Path) -> str:
    git(root, "fetch", "origin", "main", check=True, timeout=90)
    behind = int(git(root, "rev-list", "--count", "HEAD..origin/main", check=True).stdout.strip() or "0")
    if behind > 0:
        rb = git(root, "-c", "rebase.autoStash=true", "rebase", "origin/main", timeout=120)
        if rb.returncode != 0:
            git(root, "rebase", "--abort")
            raise RuntimeError(f"远端 main 领先 {behind} 个提交且 rebase 冲突，已 abort 保护现场:\n{rb.stdout}\n{rb.stderr}")

    for attempt in range(2):
        push = git(root, "push", "origin", "HEAD:main", timeout=120)
        if push.returncode == 0:
            break
        if attempt == 0 and ("non-fast-forward" in push.stderr or "fetch first" in push.stderr or "rejected" in push.stderr):
            git(root, "fetch", "origin", "main", check=True, timeout=90)
            rb = git(root, "-c", "rebase.autoStash=true", "rebase", "origin/main", timeout=120)
            if rb.returncode != 0:
                git(root, "rebase", "--abort")
                raise RuntimeError(f"push 被拒后二次 rebase 冲突，已 abort:\n{rb.stderr}")
            continue
        raise RuntimeError(f"git push 失败:\n{push.stdout}\n{push.stderr}")

    head = git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    remote = git(root, "ls-remote", "origin", "refs/heads/main", check=True, timeout=60).stdout.split()[0]
    # remote 必须等于本地 HEAD（刚 push 上去）
    if remote != head:
        raise RuntimeError(f"push 后远端 main ({remote[:8]}) 与本地 HEAD ({head[:8]}) 不一致")
    return head


def verify_online(slugs: list[str], timeout_s: int = 480, interval_s: int = 20) -> dict[str, dict]:
    t0 = time.time()
    pending = set(slugs)
    status: dict[str, dict] = {s: {"ok": False} for s in slugs}

    while time.time() - t0 < timeout_s and pending:
        for slug in list(pending):
            url = f"https://txtmix.com/posts/news/{slug}/"
            code, body = curl_get(url, timeout=15, retries=0)
            text = body.decode("utf-8", "ignore") if body else ""
            date_str = slug[-10:]
            # 必须 200 且页面是这篇文章（slug 与日期同时出现在 canonical/标题/正文中，排除软 404）
            tm = re.search(r"<title>(.*?)</title>", text)
            page_title = tm.group(1) if tm else ""
            ok = (code == 200 and slug in text and date_str in text and "404" not in page_title)
            status[slug] = {
                "ok": ok, "url": url, "http_code": code,
                "elapsed_s": int(time.time() - t0), "checked_at": iso_cn(now_cn()),
            }
            if ok:
                pending.discard(slug)
        if pending:
            time.sleep(min(interval_s, max(1, timeout_s - (time.time() - t0))))
    return status


def main() -> int:
    ap = argparse.ArgumentParser(description="早报安全发布收口（自检 → 刷新 date → 只提交指定文件 → 安全 push → 线上 200 确认）")
    ap.add_argument("--files", nargs="+", required=True, help="要发布的早报 Markdown 文件（1 或 2 个）")
    ap.add_argument("--message", default=None, help="commit message（默认按早报类型自动生成）")
    ap.add_argument("--extra-files", nargs="*", default=[], help="允许一并提交的非 news 文件（仅限显式列出的模板/skill 文件）")
    ap.add_argument("--no-commit", action="store_true", help="只做自检与 date 刷新，不写 git（用户只要草稿时）")
    ap.add_argument("--no-push", action="store_true", help="commit 但不 push")
    ap.add_argument("--no-verify-online", action="store_true", help="push 后不等待线上 200（默认等待最多 8 分钟并轮询确认）")
    ap.add_argument("--online-timeout", type=int, default=480, help="线上 200 轮询最长等待秒数（默认 480）")
    ap.add_argument("--build-check", action="store_true", help="提交/推送前先跑本地 Hugo production 构建并检查产物页面")
    ap.add_argument("--hours", type=float, default=24.0, help="链接时间窗复核小时数（默认 24）")
    ap.add_argument("--no-link-check", action="store_true", help="跳过链接在线终验（仅调试用，正式早报禁止跳）")
    args = ap.parse_args()

    root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel", check=True).stdout.strip())
    rel_files: list[str] = []
    slugs: list[str] = []

    for f in args.files:
        p = Path(f)
        if not p.is_absolute():
            p = (Path.cwd() / p).resolve()
        if not p.is_file():
            print(f"❌ 文件不存在: {p}", file=sys.stderr)
            return 2
        rel = p.relative_to(root).as_posix()
        m = re.fullmatch(r"content/posts/news/([^/]+)\.md", rel)
        if not m or not ALLOWED_SLUG_RE.fullmatch(m.group(1)):
            print(f"❌ 拒绝发布非白名单早报文件: {rel}（仅允许 content/posts/news/{{ai-morning-news|financial-morning-news}}-YYYY-MM-DD.md）", file=sys.stderr)
            return 2
        rel_files.append(rel)
        slugs.append(m.group(1))

    extra_rel = []
    for f in args.extra_files:
        p = Path(f)
        if not p.is_absolute():
            p = (Path.cwd() / p).resolve()
        rel = p.relative_to(root).as_posix()
        extra_rel.append(rel)

    print("== 1/5 刷新 date（今天文章设为当前北京时间 - 5 分钟） ==")
    for rel in rel_files:
        nd = refresh_date_if_today(root / rel)
        print(f"  {rel} -> date = {nd or '（非今日补稿，保留原 date）'}")

    print("\n== 2/5 终稿自检（结构/隐私/去重/frontmatter/链接在线终验） ==")
    target_dates = {s[-10:] for s in slugs}
    vcmd = [sys.executable, "skills/morning-report/scripts/verify_pages.py", "verify-md", "--files", *rel_files, "--hours", str(args.hours)]
    if len(target_dates) == 1:
        vcmd.extend(["--target-date", next(iter(target_dates))])
    if not args.no_link_check:
        vcmd.append("--check-links")
    vp = run(vcmd, cwd=root, timeout=300)
    print(vp.stdout)
    if vp.stderr.strip():
        print(vp.stderr[-1000:])
    if vp.returncode != 0:
        print("❌ 终稿自检未通过，已中止（未执行任何 git 写操作）")
        return 1

    lint_ok, lint_out = run_frontmatter_lint(root, rel_files + extra_rel)
    print(lint_out)
    if not lint_ok:
        print("❌ frontmatter_lint 存在 fatal 错误，已中止")
        return 1

    if args.no_commit:
        print("\n⏸ --no-commit：按用户要求不执行 git commit / push。")
        if args.build_check:
            ok, msg = build_and_verify_local(root, slugs)
            print(msg)
            return 0 if ok else 1
        return 0

    if args.build_check:
        print("\n== 本地 Hugo production 构建验证 ==")
        ok, msg = build_and_verify_local(root, slugs)
        print(msg)
        if not ok:
            print("❌ 本地构建验证失败，未 commit / push")
            return 1

    message = args.message
    if not message:
        kind_parts = []
        if any("ai-morning-news-" in s for s in slugs):
            kind_parts.append("AI新闻早报")
        if any("financial-morning-news-" in s for s in slugs):
            kind_parts.append("财经新闻早报")
        message = f"news: {'与'.join(kind_parts)} {slugs[0][-10:]}"

    print(f"\n== 3/5 只提交指定文件（不碰工作区其他脏文件，不绕过 pre-commit 钩子） ==")
    try:
        all_commit_files = rel_files + extra_rel
        head = commit_scoped(root, all_commit_files, message)
        print(f"  本地 commit: {head[:10]}  ({message})")
    except RuntimeError as e:
        print(f"❌ commit 中止: {e}")
        return 1

    if args.no_push:
        print("⏸ --no-push：已本地 commit，未 push。")
        return 0

    print("\n== 4/5 安全 push 到 origin/main ==")
    try:
        head = push_safely(root)
        print(f"  ✅ 已推送 origin/main = {head[:10]}")
    except RuntimeError as e:
        print(f"❌ push 失败: {e}")
        return 1

    if args.no_verify_online:
        print("ℹ️ 已按参数跳过线上 200 等待（仅确认 push 成功，尚未确认线上页面）")
        return 0

    print("\n== 5/5 轮询 txtmix.com 线上页面（Cloudflare Pages 构建通常需 2-6 分钟） ==")
    online = verify_online(slugs, timeout_s=args.online_timeout)
    all_online = all(v["ok"] for v in online.values())
    for slug, st in online.items():
        print(f"  {'✅' if st['ok'] else '⏳'} {st.get('url')} HTTP={st.get('http_code')} (耗时 {st.get('elapsed_s')}s)")
    if not all_online:
        print(f"⚠️ 已 push 成功，但 {args.online_timeout}s 内部分页面尚未在线上返回 200，请稍后检查 Cloudflare Pages 构建状态。")
        return 2
    print("🎉 全部早报已上线并返回 HTTP 200！")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
