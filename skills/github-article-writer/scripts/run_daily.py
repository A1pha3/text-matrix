#!/usr/bin/env python3
"""github-article-writer 每日自动更新统一调度器（v2.1 对抗审查加固版）。

子命令（定时任务与人工排障统一入口）：
  python3 skills/github-article-writer/scripts/run_daily.py prepare [--count 2] [--date YYYY-MM-DD] [--force]
  python3 skills/github-article-writer/scripts/run_daily.py prepare --repo owner/repo [--allow-update]
  python3 skills/github-article-writer/scripts/run_daily.py finish [--date YYYY-MM-DD] [--no-commit] [--no-push]
  python3 skills/github-article-writer/scripts/run_daily.py status [--date YYYY-MM-DD]

防重复与断点恢复状态机（ledger.days[date].status）：
  published            → 全部已推上线并确认 200：prepare / finish 重复运行只复核线上，绝不写文件或造新 commit。
  deployment_pending   → 已 push 到 origin/main 但线上尚未全部确认 200：只对原 slug 续验，绝不另选新仓库。
  committed_not_pushed → 本地 commit 已生成但 push 未成功：通过 ensure_pushed_and_verify 补推同一提交再核验，
                         绝不丢弃、绝不重造第二篇（by_repo_lower 已发布集合此时也不写入，杜绝误判锁死）。
  (plan.pending_push)  → 显式 --no-push 留下的本地提交：后续不带 --no-push 的 finish / prepare 自动补推。
所有路径（含未捕获异常、pre-commit 拒绝、git 同步重叠拒绝）统一在出口写 report.md / latest_result.json / runs.jsonl。
"""
from __future__ import annotations

import contextlib
import argparse
import fcntl
import json
import os
import re
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    PipelineError, iso_cn, log_event, now_cn, prune_old_files, read_json,
    repo_root, state_dir, write_json, write_text_atomic,
)
from dedup import WrittenIndex, load_ledger, make_slug, save_ledger  # noqa: E402
from discover import discover_candidates  # noqa: E402
from evidence import build_context_md, fetch_candidate_meta_for_single, prepare_for_candidate  # noqa: E402
from publish import (  # noqa: E402
    ensure_pushed_and_verify, prepare_and_publish, record_committed_batch,
    sync_remote_and_rebase_if_needed, validate_payload, verify_online,
)

STALE_LOCK_SECONDS = 2 * 3600  # 兼容旧格式锁的心跳兜底
LEASE_SECONDS = 3600


# ---------------------------------------------------------------------------
# 锁：跨阶段租约锁 + finish 内核级 flock 互斥
# ---------------------------------------------------------------------------

def _lock_path() -> Path:
    return state_dir() / "locks" / "run.lock"


def read_lock() -> dict[str, Any] | None:
    return read_json(_lock_path(), default=None)


def lock_is_live(lock: dict[str, Any] | None) -> bool:
    """租约是否仍在有效期内（不依赖 prepare 短进程 PID，防 prepare 退出后锁假死）。"""
    if not lock:
        return False
    if lock.get("expires_epoch") is not None:
        try:
            return time.time() < float(lock["expires_epoch"])
        except (TypeError, ValueError):
            return False
    hb = float(lock.get("heartbeat_epoch") or lock.get("created_epoch") or 0)
    return (time.time() - hb) < STALE_LOCK_SECONDS


def acquire_lock(run_date: str, mode: str, lease_s: int = LEASE_SECONDS) -> tuple[bool, dict[str, Any] | None]:
    lp = _lock_path()
    now_ts = time.time()
    payload = {
        "pid": os.getpid(), "host": socket.gethostname(), "run_date": run_date, "mode": mode,
        "created_at": iso_cn(), "heartbeat_at": iso_cn(),
        "created_epoch": now_ts, "heartbeat_epoch": now_ts, "expires_epoch": now_ts + lease_s,
    }
    for _ in range(2):
        try:
            fd = os.open(str(lp), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(json.dumps(payload, ensure_ascii=False, indent=2))
            return True, payload
        except FileExistsError:
            cur = read_lock()
            if lock_is_live(cur):
                return False, cur
            try:
                lp.unlink()
            except OSError:
                return False, cur
    return False, read_lock()


def refresh_lock_lease(run_date: str, lease_s: int = LEASE_SECONDS) -> None:
    cur = read_lock()
    if cur and lock_is_live(cur) and cur.get("run_date") != run_date:
        return
    now_ts = time.time()
    payload = dict(cur or {})
    payload.update({
        "run_date": run_date, "heartbeat_at": iso_cn(), "heartbeat_epoch": now_ts,
        "expires_epoch": now_ts + lease_s, "pid": os.getpid(),
    })
    try:
        write_json(_lock_path(), payload)
    except OSError:
        pass


def release_lock() -> None:
    lp = _lock_path()
    try:
        if lp.is_file():
            lp.unlink()
    except OSError:
        pass


@contextlib.contextmanager
def finish_mutex(timeout_s: float = 900):
    """finish 临界区内核互斥锁：重叠 finish 在此排队，进入后由幂等逻辑保证只处理未完成项。"""
    lock_file = state_dir() / "locks" / "finish.flock"
    fh = open(lock_file, "a+")
    t0 = time.time()
    got = False
    try:
        while time.time() - t0 < timeout_s:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                got = True
                break
            except BlockingIOError:
                time.sleep(1.0)
        if not got:
            raise PipelineError(f"另一个 finish 正持有临界区锁（等待 {int(timeout_s)}s 超时），可稍后重跑 finish 续验。", "finish_mutex")
        yield fh
    finally:
        if got:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        fh.close()


# ---------------------------------------------------------------------------
# 报告与日志（统一出口，保证成功/失败都有完整记录）
# ---------------------------------------------------------------------------

def _run_dir(run_date: str) -> Path:
    d = state_dir() / "runs" / run_date
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write_run_report(run_date: str, data: dict[str, Any]) -> None:
    rd = _run_dir(run_date)
    write_json(rd / "latest_result.json", data)
    log_line = {
        "ts": iso_cn(), "run_date": run_date, "cmd": data.get("cmd"),
        "status": data.get("status"), "stage": data.get("stage"),
        "published_slugs": data.get("published_slugs") or [],
        "commit_sha": data.get("commit_sha") or data.get("head_sha"),
        "next_action": data.get("next_action"),
    }
    with open(state_dir() / "logs" / "runs.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(log_line, ensure_ascii=False) + "\n")
    log_event("run_daily", **log_line)

    lines = [
        f"# GitHub 技术笔记每日发布报告 — {run_date}", "",
        f"- 更新时间：{iso_cn()}",
        f"- 命令：{data.get('cmd', '')} / 状态：**{data.get('status', '')}**",
        f"- 下一步动作：`{data.get('next_action', '')}`",
    ]
    if data.get("published") or data.get("published_slugs"):
        pubs = data.get("published") or []
        if pubs:
            lines.append("\n## 文章清单")
            for p in pubs:
                lines.append(f"- 《{p.get('title', '')}》 | `{p.get('repo', '')}` | 分数 {p.get('score', '')} | {p.get('url', '')}（slug: `{p.get('slug')}`）")
        else:
            lines.append("\n## slug\n" + ", ".join(f"`{s}`" for s in data.get("published_slugs", [])))
    if data.get("rejected"):
        lines.append("\n## 未通过门禁 / 未执行项（附原因）")
        for r in data["rejected"][:12]:
            lines.append(f"- `{r.get('repo', '')}`（stage={r.get('stage', '')}）：")
            for e in (r.get("errors") or [])[:5]:
                lines.append(f"  - {e}")
    if data.get("skipped_reason") or data.get("error") or data.get("push_error"):
        lines.append(f"\n说明：{data.get('skipped_reason') or data.get('error') or data.get('push_error')}")
    write_text_atomic(rd / "report.md", "\n".join(lines) + "\n")


def _sync_git_remote(root: Path, offline: bool = False) -> dict[str, Any]:
    if offline:
        return {"fetched": False, "offline": True}
    return sync_remote_and_rebase_if_needed(root)


# ---------------------------------------------------------------------------
# 未推送/部署挂起恢复核心（prepare 与 finish 共用）
# ---------------------------------------------------------------------------

def _lookup_slug_info(root: Path, plan: dict[str, Any] | None, ledger: dict[str, Any], slug: str) -> dict[str, Any]:
    rel = f"content/posts/tech/{slug}.md"
    repo, title, score, nid = "", slug, None, ""
    if plan:
        for p in plan.get("published", []) + plan.get("pending_push", []):
            if p.get("slug") == slug:
                rel = p.get("rel") or rel
                repo = p.get("repo") or repo
                title = p.get("title") or title
                score = p.get("score")
                nid = p.get("node_id") or ""
                break
        for c in plan.get("candidates", []):
            if c.get("slug") == slug:
                rel = c.get("rel_override") or rel
                cand = c.get("candidate") or {}
                repo = c.get("repo") or cand.get("repo") or repo
                nid = nid or (cand.get("node_id") or "")
                break
    rec = next((v for v in (ledger.get("by_repo_lower") or {}).values() if v.get("slug") == slug), None)
    if rec:
        repo = repo or rec.get("repo", "")
        title = rec.get("title") or title
        score = rec.get("score", score)
        nid = nid or rec.get("node_id", "")
        rel = rec.get("path") or rel
    return {"slug": slug, "rel": rel, "repo": repo, "title": title, "score": score, "node_id": nid}


def _resume_inflight_day(
    root: Path, run_date: str, plan: dict[str, Any] | None, ledger: dict[str, Any],
    *, online_timeout: int,
) -> dict[str, Any]:
    """处理 committed_not_pushed / deployment_pending / pending_push：补推同一提交并续验，绝不写新文章。

    返回 dict（含 new_ledger_status, slugs_on_remote, all_confirmed, result）供调用方决定继续或结束。
    """
    day_rec = (ledger.get("days") or {}).get(run_date) or {}
    pending_push_slugs = list((plan or {}).get("pending_push") or [])
    status = day_rec.get("status") or ""

    if pending_push_slugs and status not in ("committed_not_pushed",):
        slugs_to_push = list(dict.fromkeys(pending_push_slugs))
    elif status in ("committed_not_pushed", "deployment_pending"):
        slugs_to_push = list(dict.fromkeys((day_rec.get("slugs") or []) + pending_push_slugs))
    else:
        # 无挂起提交：不调用 push，只做纯线上复核
        slugs = list(day_rec.get("slugs") or [])
        return {"inflight": False, "ledger_status": status or "published", "slugs": slugs, "published_slugs": slugs}

    info = [_lookup_slug_info(root, plan, ledger, s) for s in slugs_to_push]
    rel_files = [i["rel"] for i in info]
    repos_map = {i["slug"]: i["repo"] for i in info}
    res = ensure_pushed_and_verify(root, slugs_to_push, rel_files, repos_map, online_timeout=online_timeout)

    st = res.get("status", "deployment_pending")
    online_ok = bool(res.get("online_confirmed"))
    # record_committed_batch 在 published/deployment_pending 时写入 by_repo_lower 身份锚点；committed_not_pushed 只记 days 状态
    rec_items = [
        {
            "repo": i["repo"], "node_id": i.get("node_id") or "", "slug": i["slug"],
            "rel": i["rel"], "title": i.get("title") or i["slug"], "score": i.get("score") or 0,
        }
        for i in info if i.get("repo")
    ]
    if rec_items:
        record_committed_batch(ledger, rec_items, status=st, commit_sha=res.get("commit_sha"), online_ok=online_ok, day_key=run_date)
    else:
        ledger["days"][run_date] = {**day_rec, "status": st, "slugs": slugs_to_push, "updated_at": iso_cn()}
        save_ledger(ledger)

    # 同步 plan 的 published / pending_push
    if plan is not None and res.get("pushed"):
        pub_list = list(plan.get("published") or [])
        known = {p["slug"] for p in pub_list}
        for i in info:
            if i["slug"] not in known:
                pub_list.append({"slug": i["slug"], "title": i.get("title"), "score": i.get("score"), "rel": i["rel"], "repo": i.get("repo")})
        plan["published"] = pub_list
        pushed_set = set(slugs_to_push)
        plan["pending_push"] = [s for s in (plan.get("pending_push") or []) if s not in pushed_set]
        plan["updated_at"] = iso_cn()
        write_json(_run_dir(run_date) / "plan.json", plan)

    refreshed_ledger = load_ledger()
    day_slugs = list((refreshed_ledger.get("days", {}).get(run_date) or {}).get("slugs") or slugs_to_push)
    all_slugs = list(dict.fromkeys(slugs_to_push + day_slugs))
    return {
        "inflight": True, "ledger_status": st, "slugs": all_slugs, "published_slugs": all_slugs,
        "online": res.get("online"), "commit_sha": res.get("commit_sha"),
        "pushed": res.get("pushed"), "push_error": res.get("push_error") or res.get("error"),
    }


# ---------------------------------------------------------------------------
# prepare
# ---------------------------------------------------------------------------

def cmd_prepare(args: argparse.Namespace) -> dict[str, Any]:
    res = _cmd_prepare_impl(args)
    _write_run_report(res.get("run_date") or (args.date or now_cn().strftime("%Y-%m-%d")), res)
    return res


def _cmd_prepare_impl(args: argparse.Namespace) -> dict[str, Any]:
    root = repo_root()
    run_date = args.date or now_cn().strftime("%Y-%m-%d")
    mode = "single" if args.repo else "daily"
    ledger = load_ledger()
    plan = read_json(_run_dir(run_date) / "plan.json", None)

    # 1) 幂等与断点恢复（非 force 的每日模式；幂等台账检查不受 --no-git-sync 影响）
    if not args.force and mode == "daily":
        day_rec = (ledger.get("days") or {}).get(run_date) or {}
        day_status = day_rec.get("status") or ""
        pend_push = (plan or {}).get("pending_push") or []

        if day_status in ("committed_not_pushed", "deployment_pending") or pend_push:
            rb = _resume_inflight_day(root, run_date, plan, ledger, online_timeout=max(90, min(int(args.online_timeout), 300)))
            st = rb.get("ledger_status")
            slugs = rb.get("slugs") or []
            target_count = int((plan or {}).get("target_count") or max(1, args.count))
            if st == "published":
                if len(slugs) >= target_count:
                    release_lock()
                    return {
                        "cmd": "prepare", "run_date": run_date, "status": "resumed_published",
                        "published_slugs": slugs, "online": rb.get("online"), "next_action": "done",
                        "skipped_reason": "补推/续验后当日目标篇数已全部确认上线（200 + 分类页收录），本次未新写文章。",
                    }
                # 部分额度已上线，复用原 plan 继续补剩余草稿
                refresh_lock_lease(run_date)
                if plan and plan.get("candidates"):
                    return {
                        "cmd": "prepare", "run_date": run_date, "status": "resumed_existing_plan",
                        "plan_json": str(_run_dir(run_date) / "plan.json"), "target_count": target_count,
                        "published_slugs": slugs, "candidates": [_brief_cand(c) for c in plan["candidates"]],
                        "next_action": "write_or_resume_drafts", "instructions_next_step": _agent_step_instruction(run_date, plan),
                    }
            return {
                "cmd": "prepare", "run_date": run_date,
                "status": "published_pending_deploy" if st == "deployment_pending" else "committed_not_pushed",
                "published_slugs": slugs, "commit_sha": rb.get("commit_sha"),
                "push_error": rb.get("push_error"), "online": rb.get("online"),
                "next_action": "wait_and_rerun_verify",
                "skipped_reason": "存在尚未完成推送/线上确认的提交，本次只补推与续验原 slug，未新写文章。",
            }

        if day_status == "published" and day_rec.get("slugs"):
            slugs = day_rec["slugs"]
            repos_map = {}
            for s in slugs:
                info = _lookup_slug_info(root, plan, ledger, s)
                repos_map[s] = info.get("repo") or ""
            online = verify_online(slugs, repos_map, timeout_s=min(120, args.online_timeout), poll_interval=15)
            release_lock()
            return {
                "cmd": "prepare", "run_date": run_date,
                "status": "skipped_already_published" if online["all_ok"] else "published_recheck_pending",
                "already_published": True, "online": online, "published_slugs": slugs,
                "next_action": "done",
                "skipped_reason": f"{run_date} 已记录发布成功，重复运行仅复核线上，未选题、未写文件（如需额外加写须显式 --force）。",
            }

    # 2) 并发租约检查
    existing_lock = read_lock()
    if lock_is_live(existing_lock):
        existing_plan = read_json(_run_dir(run_date) / "plan.json", None)
        if existing_plan and existing_plan.get("mode") == mode and not args.repo and not args.force:
            refresh_lock_lease(run_date)
            return {
                "cmd": "prepare", "run_date": run_date, "status": "resumed_existing_plan",
                "plan_json": str(_run_dir(run_date) / "plan.json"),
                "target_count": existing_plan["target_count"], "mode": mode,
                "candidates": [_brief_cand(c) for c in existing_plan["candidates"]],
                "next_action": "write_or_resume_drafts",
                "instructions_next_step": _agent_step_instruction(run_date, existing_plan),
            }
        return {
            "cmd": "prepare", "run_date": run_date, "status": "skipped_locked",
            "skipped_reason": f"已有活跃租约持有运行（run_date={existing_lock.get('run_date')}，到期 {existing_lock.get('expires_epoch', 0):.0f}），并发重复安全跳过。",
            "next_action": "done",
        }

    ok_lock, lock_info = acquire_lock(run_date, mode)
    if not ok_lock:
        return {"cmd": "prepare", "run_date": run_date, "status": "skipped_locked", "lock": lock_info, "next_action": "done"}

    try:
        offline = bool(args.offline_html or args.no_git_sync)
        sync_info = _sync_git_remote(root, offline=offline)
        ledger = load_ledger()

        target_count = 1 if mode == "single" else max(1, args.count)
        idx = WrittenIndex(root, ledger=ledger)
        used_slugs = set(idx.used_slugs)

        # ---- 单仓库模式 ----
        if mode == "single":
            cand = fetch_candidate_meta_for_single(args.repo)
            resolved = idx.resolve_colliding_written_repos([cand["repo"]])
            dup = idx.lookup(cand["repo"], args.repo, cand.get("node_id", ""), resolved)
            rel_override = None
            if dup.get("written"):
                ex = dup.get("existing") or {}
                ex_path, ex_slug = ex.get("path", ""), ex.get("slug", "")
                if not args.allow_update and not args.force:
                    release_lock()
                    return {
                        "cmd": "prepare", "run_date": run_date, "status": "blocked_already_written",
                        "repo": cand["repo"], "existing_article": ex, "next_action": "done",
                        "skipped_reason": f"仓库 {cand['repo']} 已有已提交文章 `{ex_path}`（slug `{ex_slug}`），绝不另建第二篇。如需原地更新原文请加 `--allow-update` 重跑 prepare。",
                    }
                slug, rel_override = ex_slug, ex_path
            else:
                slug = _slug_from_repo(cand["repo"], used_slugs)
                used_slugs.add(slug)

            cand["score"] = cand.get("score") or 0
            cand["score_breakdown"] = cand.get("score_breakdown") or {}
            out_base = state_dir() / "evidence" / f"single-{run_date}"
            ev_dir = out_base / cand["repo"].replace("/", "__")
            draft_json = str(ev_dir / "draft.json")
            ev_res = prepare_for_candidate(cand, out_base, slug, draft_json)

            plan_cands = [{
                "repo": cand["repo"], "slug": slug, "draft_json": draft_json,
                "context_md": str(ev_dir / "context.md"), "evidence_dir": str(ev_dir),
                "shape_hint": ev_res["shape_hint"], "rel_override": rel_override,
                "evidence_usable": ev_res["usable"], "evidence_note": ev_res.get("reason", ""),
                "candidate": cand,
            }]
            plan = {
                "run_date": run_date, "created_at": iso_cn(), "mode": "single", "repo_arg": args.repo,
                "target_count": 1, "allow_update": bool(args.allow_update or args.force),
                "candidates": plan_cands, "published": [], "pending_push": [], "sync": sync_info,
            }
            plan_path = _run_dir(run_date) / "plan.json"
            write_json(plan_path, plan)
            if not ev_res["usable"]:
                release_lock()
            return {
                "cmd": "prepare", "run_date": run_date,
                "status": "ready" if ev_res["usable"] else "evidence_insufficient",
                "mode": "single", "plan_json": str(plan_path), "target_count": 1,
                "candidates": [_brief_cand(c) for c in plan_cands], "sync": sync_info,
                "evidence_usable": ev_res["usable"], "evidence_note": ev_res.get("reason", ""),
                "next_action": "write_or_resume_drafts" if ev_res["usable"] else "done",
                "instructions_next_step": _agent_step_instruction(run_date, plan),
            }

        # ---- 每日 Trending 模式 ----
        pool_size = max(target_count * 2 + 3, 7)
        disc = discover_candidates(
            pool_size=pool_size, min_stars=args.min_stars, active_days=args.active_days,
            offline_html_dir=args.offline_html, idx=idx,
        )
        write_json(_run_dir(run_date) / "discovery.json", disc)
        selected_pool = disc["selected_pool"]
        want_usable = min(len(selected_pool), target_count + 3)
        out_base = state_dir() / "evidence" / f"run-{run_date}"

        cand_jobs: list[tuple[int, dict[str, Any], str, str]] = []
        for cand in selected_pool[:max(pool_size, want_usable)]:
            slug = _slug_from_repo(cand["repo"], used_slugs)
            used_slugs.add(slug)
            ev_dir = out_base / cand["repo"].replace("/", "__")
            cand_jobs.append((len(cand_jobs), cand, slug, str(ev_dir / "draft.json")))

        ev_results: dict[int, dict[str, Any]] = {}
        with ThreadPoolExecutor(max_workers=3) as ex:
            futs = {ex.submit(prepare_for_candidate, cand, out_base, slug, dj): j for j, cand, slug, dj in cand_jobs}
            for fut in as_completed(futs):
                j = futs[fut]
                try:
                    ev_results[j] = fut.result(timeout=240)
                except Exception as e:  # noqa: BLE001
                    ev_results[j] = {"usable": False, "reason": f"取证异常: {e}", "shape_hint": "项目导读"}

        usable_cands: list[dict[str, Any]] = []
        skipped_evidence: list[dict[str, Any]] = []
        for j, cand, slug, draft_json in cand_jobs:
            r = ev_results.get(j, {"usable": False, "reason": "未返回结果", "shape_hint": "项目导读"})
            ev_dir = out_base / cand["repo"].replace("/", "__")
            ctx_file = ev_dir / "context.md"
            mj = read_json(ev_dir / "meta.json", dict(cand))
            mj["draft_json_path"] = draft_json
            mj["slug"] = slug
            mj["shape_hint"] = r.get("shape_hint") or mj.get("shape_hint") or "项目导读"
            write_json(ev_dir / "meta.json", mj)
            if ctx_file.is_file():
                write_text_atomic(ctx_file, build_context_md(mj, ev_dir))

            entry = {
                "repo": cand["repo"], "slug": slug, "draft_json": draft_json,
                "context_md": str(ctx_file), "evidence_dir": str(ev_dir),
                "shape_hint": mj["shape_hint"], "rel_override": None,
                "evidence_usable": bool(r.get("usable")), "evidence_note": r.get("reason", ""),
                "candidate": cand,
            }
            if entry["evidence_usable"]:
                usable_cands.append(entry)
            else:
                skipped_evidence.append({"repo": cand["repo"], "reason": r.get("reason", "")})

        plan = {
            "run_date": run_date, "created_at": iso_cn(), "mode": "daily",
            "target_count": target_count, "candidates": usable_cands,
            "published": [], "pending_push": [], "skipped_unusable_evidence": skipped_evidence,
            "stats": {k: v for k, v in disc["stats"].items() if k != "fetch"}, "sync": sync_info,
        }
        plan_path = _run_dir(run_date) / "plan.json"
        write_json(plan_path, plan)
        prune_old_files(state_dir() / "evidence", keep_days=14)
        prune_old_files(state_dir() / "drafts", keep_days=14)

        enough = len(usable_cands) > 0
        if not enough:
            release_lock()
        res = {
            "cmd": "prepare", "run_date": run_date, "status": "ready" if enough else "no_fresh_candidates",
            "mode": "daily", "plan_json": str(plan_path), "target_count": target_count,
            "candidate_pool_size": len(usable_cands),
            "candidates": [_brief_cand(c) for c in usable_cands],
            "skipped_unusable_evidence": skipped_evidence,
            "stats": plan["stats"], "sync": sync_info,
            "next_action": "write_or_resume_drafts" if enough else "report_pool_exhausted",
        }
        if enough:
            res["instructions_next_step"] = _agent_step_instruction(run_date, plan)
        else:
            res["skipped_reason"] = "主三榜与补充候选池经过去重与质量过滤后今日无可用新候选，如实报告池枯竭，绝不硬编充数。"
        return res
    except Exception:
        release_lock()
        raise


GENERIC_COMMON_WORDS = {
    "cli", "api", "sdk", "core", "server", "app", "web", "docs", "skills", "plugins",
    "agent", "ai", "llm", "py", "go", "rust", "ml", "lib", "main", "data",
    "horizon", "atlas", "nexus", "spark", "forge", "flow", "pulse", "echo", "prism",
    "flare", "orbit", "quest", "haven", "basalt", "nova", "lumen", "flux", "drift", "delta",
}


def _slug_from_repo(canonical_full: str, used_slugs: set[str]) -> str:
    owner, repo_name = canonical_full.split("/", 1)
    base = re.sub(r"[^a-z0-9]+", "-", repo_name.lower()).strip("-")
    if len(base) < 4 or base in GENERIC_COMMON_WORDS or not base[0].isalnum():
        base = f"{owner}-{repo_name}"
    return make_slug(base, used_slugs, owner)


def _brief_cand(c: dict[str, Any]) -> dict[str, Any]:
    cand = c.get("candidate") or {}
    return {
        "repo": c["repo"], "slug": c["slug"], "score": cand.get("score"),
        "stars": cand.get("stars"), "language": cand.get("language"),
        "shape_hint": c.get("shape_hint"), "context_md": c["context_md"],
        "draft_json": c["draft_json"], "evidence_usable": c.get("evidence_usable", True),
        "already_draft_written": Path(c["draft_json"]).is_file(),
    }


def _agent_step_instruction(run_date: str, plan: dict[str, Any]) -> str:
    tc = plan.get("target_count", 1)
    cmd = f"python3 skills/github-article-writer/scripts/run_daily.py finish --date {run_date} --online-timeout 900"
    return (
        f"1. 按候选优先级为前 {min(len(plan['candidates']), tc + 1)} 个尚未发布且 evidence_usable 的候选依次写 draft.json"
        f"（前 {tc} 篇正选 + 1 篇候补；先读每个候选的 context_md，若 Read 超 token 限制用较小 limit 分页读完）。\n"
        "2. 只写 JSON 到指定 draft_json 路径（不要直接写 content/ 下的 .md）。\n"
        f"3. 运行：`{cmd}`（只启动一次；若 Bash 转入后台用 TaskOutput 等同一任务结束）。\n"
        "4. 按 finish 输出 JSON 的 next_action 行动：done 结束；fix_and_rerun / write_more_drafts_or_fix 修 draft 或写候补后再跑同一条 finish（最多 2 轮修订）；"
        "wait_and_rerun_verify 稍候重跑 finish 只续推/续验原 slug；report_error_stop / run_prepare_first 按字面含义处理。"
    )


# ---------------------------------------------------------------------------
# finish
# ---------------------------------------------------------------------------

def cmd_finish(args: argparse.Namespace) -> dict[str, Any]:
    run_date = args.date or now_cn().strftime("%Y-%m-%d")
    timeout_s = float(max(180, min(int(getattr(args, "online_timeout", 900)) + 300, 1500)))
    try:
        with finish_mutex(timeout_s=timeout_s):
            res = _cmd_finish_impl(args)
    except Exception as e:
        # 任何异常（含 git 重叠保护、worktree 失败、flock 超时）都落盘记录到报告与 runs.jsonl
        stage = e.stage if isinstance(e, PipelineError) else "unexpected"
        res = {
            "cmd": "finish", "run_date": run_date, "status": "error", "stage": stage,
            "error": str(e), "next_action": "report_error_stop",
            "published_slugs": [],
        }
        if not isinstance(e, PipelineError):
            import traceback
            res["traceback_tail"] = traceback.format_exc()[-1500:]
    _write_run_report(run_date, res)
    return res


def _cmd_finish_impl(args: argparse.Namespace) -> dict[str, Any]:
    root = repo_root()
    run_date = args.date or now_cn().strftime("%Y-%m-%d")
    plan_path = _run_dir(run_date) / "plan.json"
    plan = read_json(plan_path, None)
    ledger = load_ledger()
    refresh_lock_lease(run_date, lease_s=max(3600, int(getattr(args, "online_timeout", 900)) + 900))

    cur_lock = read_lock()
    if cur_lock and lock_is_live(cur_lock) and cur_lock.get("run_date") != run_date:
        return {
            "cmd": "finish", "run_date": run_date, "status": "skipped_locked", "next_action": "done",
            "skipped_reason": f"另一日期任务持有租约锁: run_date={cur_lock.get('run_date')}",
        }

    target_count_for_resume = 1 if (plan or {}).get("mode") == "single" else int((plan or {}).get("target_count") or 2)
    resume_published_slugs: list[str] = []

    # 1) 挂起补推 / 部署续验（非 force 且非纯本地预览模式）
    if not args.force and not (args.no_push or args.no_commit):
        day_rec = (ledger.get("days") or {}).get(run_date) or {}
        day_status = day_rec.get("status") or ""
        pend_push = (plan or {}).get("pending_push") or []

        if day_status in ("committed_not_pushed", "deployment_pending") or pend_push:
            rb = _resume_inflight_day(root, run_date, plan, ledger, online_timeout=int(args.online_timeout))
            ledger = load_ledger()
            plan = read_json(plan_path, None) or plan
            st = rb.get("ledger_status")
            slugs = rb.get("slugs") or []
            if st != "published":
                refresh_lock_lease(run_date)
                return {
                    "cmd": "finish", "run_date": run_date,
                    "status": "published_pending_deploy" if st == "deployment_pending" else "committed_not_pushed",
                    "published_slugs": slugs, "commit_sha": rb.get("commit_sha"),
                    "pushed": rb.get("pushed"), "push_error": rb.get("push_error"),
                    "next_action": "wait_and_rerun_verify",
                    "skipped_reason": "上一批提交尚未完成推送或线上 200 确认，本次只补推/续验原 slug，绝不另写重复文章。",
                }
            # 该批已确认上线：计入已发布，若额度已满直接结束，否则继续补足剩余篇数
            resume_published_slugs = slugs
            if len(slugs) >= target_count_for_resume:
                release_lock()
                return {
                    "cmd": "finish", "run_date": run_date, "status": "published",
                    "resumed_verification": True, "published_slugs": slugs, "online": rb.get("online"),
                    "committed": False, "pushed": False, "next_action": "done",
                    "skipped_reason": "补推/续验确认原批次全部上线（HTTP 200 + 分类页收录），未产生新 commit。",
                }
            plan = read_json(plan_path, None)
            ledger = load_ledger()

        elif day_status == "published" and day_rec.get("slugs"):
            slugs = day_rec["slugs"]
            repos_map = {s: _lookup_slug_info(root, plan, ledger, s).get("repo") or "" for s in slugs}
            online = verify_online(slugs, repos_map, timeout_s=min(120, int(args.online_timeout)), poll_interval=15)
            release_lock()
            return {
                "cmd": "finish", "run_date": run_date,
                "status": "skipped_already_published" if online["all_ok"] else "published_pending_deploy",
                "already_published": True, "published_slugs": slugs, "online": online,
                "category_online": online.get("category"), "committed": False, "pushed": False,
                "next_action": "done" if online["all_ok"] else "wait_and_rerun_verify",
                "skipped_reason": "当日已记录发布成功，重复运行只复核线上状态，未写文件、未产生新 commit。",
            }

    if not plan or not plan.get("candidates"):
        release_lock()
        return {
            "cmd": "finish", "run_date": run_date, "status": "no_plan_found",
            "next_action": "run_prepare_first", "error": f"找不到 {run_date} 的 plan.json 或候选为空，请先运行 run_daily.py prepare。",
        }

    target_count = int(plan.get("target_count") or 1)
    ledger = load_ledger()
    day_rec = (ledger.get("days") or {}).get(run_date) or {}

    # 已在本地提交过的 slug（含已上线、已推未上线、pending_push），绝不重复写入
    plan_pub = {p["slug"]: p for p in (plan.get("published") or [])}
    plan_pend = set(plan.get("pending_push") or [])
    day_slugs = list(day_rec.get("slugs") or []) if day_rec.get("status") in ("published", "deployment_pending") else []
    committed_local_slugs = list(dict.fromkeys(list(plan_pub.keys()) + list(plan_pend) + day_slugs + resume_published_slugs))
    committed_set = set(committed_local_slugs)
    remaining_need = max(0, target_count - len(committed_set))

    if remaining_need == 0:
        release_lock()
        return {
            "cmd": "finish", "run_date": run_date, "status": "skipped_already_published",
            "already_published": True, "published_slugs": committed_local_slugs,
            "committed": False, "pushed": False, "next_action": "done",
            "skipped_reason": f"当日计划 {target_count} 篇均已在本地提交/台账中（{committed_local_slugs}），幂等跳过，未写文件。",
        }

    # 预筛选候选 draft：优先选静态预检干净的未提交稿填满 remaining_need，不够再用伤稿凑诊断
    clean_triples: list[tuple] = []
    dirty_triples: list[tuple] = []
    unselected_written: list[dict[str, Any]] = []
    unwritten_backup: list[dict[str, Any]] = []

    for item in plan["candidates"]:
        if item["slug"] in committed_set:
            continue
        dp = Path(item["draft_json"])
        if not dp.is_file():
            if item.get("evidence_usable"):
                unwritten_backup.append({
                    "repo": item["repo"], "context_md": item["context_md"],
                    "draft_json": item["draft_json"], "slug": item["slug"],
                })
            continue
        payload = read_json(dp, None)
        ev_dir = Path(item["evidence_dir"]) if item.get("evidence_dir") else dp.parent
        if not isinstance(payload, dict):
            dirty_triples.append((item["candidate"], {"_bad_json": str(dp)}, ev_dir, item["slug"], item.get("rel_override")))
            unselected_written.append({"repo": item["repo"], "draft_json": str(dp), "slug": item["slug"], "quick_errors": ["draft.json 不是合法 JSON 对象"]})
            continue
        _, quick_errs = validate_payload(payload, item["candidate"], ev_dir)
        tup = (item["candidate"], payload, ev_dir, item["slug"], item.get("rel_override"))
        if quick_errs:
            dirty_triples.append(tup)
            unselected_written.append({"repo": item["repo"], "draft_json": str(dp), "slug": item["slug"], "quick_errors": quick_errs})
        else:
            clean_triples.append(tup)
            unselected_written.append({"repo": item["repo"], "draft_json": str(dp), "slug": item["slug"], "quick_errors": []})

    ordered = clean_triples + dirty_triples
    triples = ordered[:remaining_need]
    chosen_slugs = {t[3] for t in triples}
    unselected_written = [u for u in unselected_written if u["slug"] not in chosen_slugs]

    if not triples:
        return {
            "cmd": "finish", "run_date": run_date, "status": "no_drafts_written",
            "error": "尚未找到任何未提交候选的 draft.json，请先按 context_md 撰写草稿。",
            "unwritten_backup_candidates": unwritten_backup[:max(3, target_count + 1)],
            "next_action": "write_drafts_first",
        }

    strict_dedup = not (plan.get("mode") == "single" and plan.get("allow_update"))
    res = prepare_and_publish(
        triples, root=root,
        commit=not args.no_commit, push=not (args.no_commit or args.no_push),
        verify_online_flag=not args.no_online_check, build_check=True,
        online_timeout=args.online_timeout, strict_dedup=strict_dedup,
        day_key_override=run_date if args.date else None,
    )

    status = res.get("status") or "unknown"
    rejected_now = res.get("rejected") or []
    committed_items_this_round = list(res.get("validated") or []) if (
        status in ("published", "published_pending_deploy", "pushed_no_online_check", "committed_not_pushed")
        and not res.get("commit_failed")
    ) else []

    if not args.no_commit:
        pub_list = list(plan.get("published") or [])
        pend_list = list(plan.get("pending_push") or [])
        known_pub = {p["slug"] for p in pub_list}
        pend_set = set(pend_list)
        for v in committed_items_this_round:
            pushed_ok = status in ("published", "published_pending_deploy", "pushed_no_online_check")
            rec = {
                "slug": v["slug"], "title": v["title"], "score": v.get("score"),
                "rel": v["rel"], "repo": v.get("repo"), "url": f"https://txtmix.com/posts/tech/{v['slug']}/",
            }
            if pushed_ok:
                if v["slug"] not in known_pub:
                    pub_list.append(rec)
                    known_pub.add(v["slug"])
                if v["slug"] in pend_set:
                    pend_list = [s for s in pend_list if s != v["slug"]]
                    pend_set.discard(v["slug"])
            else:
                if v["slug"] not in pend_set and v["slug"] not in known_pub:
                    pend_list.append(v["slug"])
                    pend_set.add(v["slug"])
        plan["published"] = pub_list
        plan["pending_push"] = pend_list
        plan["updated_at"] = iso_cn()
        write_json(plan_path, plan)

    all_committed_day = list(dict.fromkeys(committed_local_slugs + [v["slug"] for v in committed_items_this_round]))
    if args.no_push or args.no_commit:
        next_action = "done"
        release_lock()
    elif status in ("published", "pushed_no_online_check"):
        if len(all_committed_day) >= (1 if plan.get("mode") == "single" else target_count):
            next_action = "done"
            release_lock()
        elif rejected_now or unwritten_backup:
            next_action = "write_more_drafts_or_fix"
        else:
            next_action = "done"
            release_lock()
    elif status in ("published_pending_deploy", "committed_not_pushed"):
        next_action = "wait_and_rerun_verify"
    elif status == "blocked_unpushed_foreign" or status in ("error_git_sync", "error_git", "rejected_build_infra"):
        next_action = "report_error_stop"
    elif status in ("validated_no_commit", "skipped_local_unchanged", "skipped_remote_dedup"):
        next_action = "done"
        release_lock()
    else:
        next_action = "fix_and_rerun" if (rejected_now or unwritten_backup) else "done"
        if next_action == "done":
            release_lock()

    fix_targets = [
        {"repo": r.get("repo"), "draft_json": r.get("draft_path"), "slug": r.get("slug"), "errors": r.get("errors")}
        for r in rejected_now
    ]
    return {
        "cmd": "finish", "run_date": run_date, "status": status,
        "stage": res.get("stage"), "error": res.get("error"),
        "target_count": target_count, "published_count_for_day": len(all_committed_day),
        "published_slugs": all_committed_day,
        "published_this_round": res.get("published") or [],
        "committed": res.get("committed"), "pushed": res.get("pushed"), "skipped_commit": res.get("skipped"),
        "commit_sha": res.get("head_sha"), "push_error": res.get("push_error") or res.get("commit_error"),
        "online": res.get("online"), "category_online": res.get("category_online"),
        "rejected": rejected_now, "next_action": next_action,
        "fix_targets": fix_targets, "unwritten_backup_candidates": unwritten_backup[:3],
        "unselected_written_drafts": unselected_written,
        "rolled_back": res.get("rolled_back", False),
        "report_md": str(_run_dir(run_date) / "report.md"),
    }


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------

def cmd_status(args: argparse.Namespace) -> dict[str, Any]:
    ledger = load_ledger()
    run_date = args.date or now_cn().strftime("%Y-%m-%d")
    lock = read_lock()
    day_rec = (ledger.get("days") or {}).get(run_date)
    plan = read_json(_run_dir(run_date) / "plan.json", None)
    recent_results = []
    runs_root = state_dir() / "runs"
    if runs_root.is_dir():
        dirs = sorted([p for p in runs_root.iterdir() if p.is_dir()], key=lambda p: p.name, reverse=True)[:5]
        for d in dirs:
            lr = read_json(d / "latest_result.json", None)
            if lr:
                recent_results.append({
                    "run_date": d.name, "status": lr.get("status"), "next_action": lr.get("next_action"),
                    "published_slugs": lr.get("published_slugs"), "ts": lr.get("finished_at") or lr.get("started_at"),
                    "report_md": str(d / "report.md"),
                })
    return {
        "now": iso_cn(), "run_date": run_date,
        "lock": ({"held": lock_is_live(lock), "expires_epoch": lock.get("expires_epoch"), "run_date": lock.get("run_date"), "since": lock.get("created_at")} if lock else {"held": False}),
        "today_ledger": day_rec,
        "today_plan": ({"mode": plan.get("mode"), "target_count": plan.get("target_count"), "published": plan.get("published"), "pending_push": plan.get("pending_push"), "candidate_count": len(plan.get("candidates") or [])} if plan else None),
        "ledger_repo_count": len(ledger.get("by_repo_lower") or {}),
        "ledger_node_id_count": len(ledger.get("by_node_id") or {}),
        "recent_days": dict(list(sorted((ledger.get("days") or {}).items(), reverse=True))[:7]),
        "recent_runs": recent_results,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="github-article-writer 统一调度器（prepare / finish / status）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_pre = sub.add_parser("prepare", help="准备选题、去重、取证包与 plan.json")
    p_pre.add_argument("--count", type=int, default=2)
    p_pre.add_argument("--date", default="")
    p_pre.add_argument("--force", action="store_true")
    p_pre.add_argument("--repo", default="")
    p_pre.add_argument("--allow-update", action="store_true")
    p_pre.add_argument("--min-stars", type=int, default=1000)
    p_pre.add_argument("--active-days", type=int, default=60)
    p_pre.add_argument("--offline-html", default="")
    p_pre.add_argument("--no-git-sync", action="store_true")
    p_pre.add_argument("--online-timeout", type=int, default=120)

    p_fin = sub.add_parser("finish", help="执行门禁、worktree 隔离构建、发布与线上核验")
    p_fin.add_argument("--date", default="")
    p_fin.add_argument("--force", action="store_true")
    p_fin.add_argument("--no-commit", action="store_true")
    p_fin.add_argument("--no-push", action="store_true")
    p_fin.add_argument("--no-online-check", action="store_true")
    p_fin.add_argument("--online-timeout", type=int, default=900)

    p_st = sub.add_parser("status", help="查询运行状态（无副作用）")
    p_st.add_argument("--date", default="")

    args = ap.parse_args()
    if args.cmd == "status":
        print(json.dumps(cmd_status(args), ensure_ascii=False, indent=2))
        return 0

    run_date = args.date or now_cn().strftime("%Y-%m-%d")
    try:
        res = cmd_prepare(args) if args.cmd == "prepare" else cmd_finish(args)
    except PipelineError as e:
        if args.cmd == "prepare":
            release_lock()
        res = {
            "cmd": args.cmd, "run_date": run_date, "status": "error", "stage": e.stage,
            "error": str(e), "next_action": "report_error_stop",
        }
        _write_run_report(run_date, res)

    print(json.dumps(res, ensure_ascii=False, indent=2))
    st = res.get("status", "")
    if st in ("ready", "published", "validated_no_commit", "committed_not_pushed", "resumed_published"):
        # 注意：committed_not_pushed 且 next_action=wait_and_rerun_verify 表示推送待续，也算正常流程内挂起（exit 0 看 next_action）
        return 0
    if st in ("skipped_already_published", "resumed_existing_plan", "published_pending_deploy", "published_recheck_pending") or st.startswith("skipped_"):
        return 0
    if st in ("no_plan_found", "no_drafts_written"):
        return 2
    if st in ("rejected_all_static", "rejected_repo_gates", "rejected_html_gates", "rejected_hugo_build", "rejected_git_commit", "rejected_build_infra"):
        return 3
    if st in ("no_fresh_candidates", "evidence_insufficient", "blocked_already_written"):
        return 4
    if st == "blocked_unpushed_foreign":
        return 5
    return 1


def _entry() -> int:
    try:
        return main()
    except KeyboardInterrupt:
        print(json.dumps({"status": "interrupted", "error": "收到中断信号（租约到期自动释放）", "next_action": "done"}, ensure_ascii=False))
        return 130
    except Exception as e:  # noqa: BLE001
        import traceback
        tb = traceback.format_exc()
        log_path = state_dir() / "logs" / f"crash-{int(time.time())}.log"
        try:
            write_text_atomic(log_path, tb)
        except OSError:
            pass
        print(json.dumps({"status": "error", "stage": "unexpected", "error": str(e), "traceback_tail": tb[-1500:], "crash_log": str(log_path), "next_action": "report_error_stop"}, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(_entry())
