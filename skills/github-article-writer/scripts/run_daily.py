#!/usr/bin/env python3
"""github-article-writer 每日自动更新统一调度器（也支持单仓库指定模式与状态查询）。

子命令（定时任务与人工排障都只看这一个入口）：
  # 1. 每日准备：加锁、同步远端、选题去重、生成前 N 个候选的取证包与 plan.json
  python3 skills/github-article-writer/scripts/run_daily.py prepare [--count 2] [--date YYYY-MM-DD] [--force] [--offline-html DIR]

  # 1b. 单仓库准备（用户给一个 GitHub 链接要求写文章并发布）：已有同仓库文章默认阻止新建，提示原地更新方式
  python3 skills/github-article-writer/scripts/run_daily.py prepare --repo owner/repo [--force] [--no-commit]

  # 2. 完成发布：读取 plan.json 与已写好的 draft.json → 质量门禁 → Hugo 隔离构建 → 提交推送 → 线上 200 + 分类页收录核验 → 台账与报告
  python3 skills/github-article-writer/scripts/run_daily.py finish [--date YYYY-MM-DD] [--count N] [--no-commit] [--no-push] [--online-timeout 900]

  # 3. 状态查询（随时可跑，无副作用）：查看最近运行、今日状态、已写仓库索引规模、线上 URL
  python3 skills/github-article-writer/scripts/run_daily.py status [--date YYYY-MM-DD]

防重复发布的四道闸门（层层独立兜底）：
  ① 当日台账闸门：ledger.days[date].status == "published" → 直接幂等跳过（仅复核线上 URL）；
  ② 部署挂起续验闸门：status == "deployment_pending"（上次已 push 但轮询超时）→ 只对同一批 slug 继续轮询线上，
     绝不另选新仓库重写，避免 Cloudflare Pages 构建慢时一天堆出两批重复文章；
  ③ 仓库身份闸门：content 全库 github_repo / source_key / github_repo_id(node_id) + ledger + 改名后 GraphQL node_id
     交叉去重 + `draft: true` 占用 + 其他活跃 plan 预留；push 前对齐 origin/main 再查一次远端去重；
  ④ 文件/URL 闸门：slug 固定且全库唯一，目标文件与 HEAD 字节一致则跳过 commit，只 push/核验。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    PipelineError, git, iso_cn, log_event, now_cn, prune_old_files, read_json,
    repo_root, state_dir, write_json, write_text_atomic,
)
from dedup import WrittenIndex, load_ledger, make_slug, save_ledger  # noqa: E402
from discover import discover_candidates  # noqa: E402
from evidence import fetch_candidate_meta_for_single, prepare_for_candidate  # noqa: E402
from publish import prepare_and_publish, verify_online  # noqa: E402

STALE_LOCK_SECONDS = 2 * 3600  # 兼容旧格式锁的心跳超时兜底
LEASE_SECONDS = 3600           # 跨阶段租约：prepare 进程退出后仍保护模型写草稿窗口


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _lock_path() -> Path:
    return state_dir() / "locks" / "run.lock"


def read_lock() -> dict[str, Any] | None:
    return read_json(_lock_path(), default=None)


def lock_is_live(lock: dict[str, Any] | None) -> bool:
    """租约是否仍在有效期内。

    为什么不能只看 creator PID：prepare 跑完就退出，而草稿由随后的 agent 写好再调 finish，
    中间相隔几分钟到十几分钟。若按 prepare 的 PID 判活，prepare 一退出锁就「假死」，并发 prepare 会覆盖 plan。
    改用显式到期时间 expires_epoch（租约 TTL）；finish 在 flock 保护下刷新租约，结束时主动释放。
    """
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
            # 陈旧锁清理后重试一次原子创建
            try:
                lp.unlink()
            except OSError:
                return False, cur
    return False, read_lock()


def refresh_lock_lease(run_date: str, lease_s: int = LEASE_SECONDS) -> None:
    """在写稿/构建窗口延长本计划租约；不抢占其它日期的活租约。"""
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


import contextlib  # noqa: E402
import fcntl  # noqa: E402


@contextlib.contextmanager
def finish_mutex(timeout_s: float = 900):
    """finish 临界区（写 content、Hugo 构建到 public/、git add/commit/push）的内核级互斥。

    用 fcntl.flock 加在独立 open 的文件描述符上：进程退出/崩溃时内核自动释放，绝不会留下死锁文件。
    重复或重叠的 finish 会在此排队，前一批结束后下一批再进临界区（届时目标文件已与 HEAD 一致，幂等跳过）。
    """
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
            raise PipelineError(
                f"另一个 finish 正在持有临界区锁（等待 {int(timeout_s)}s 超时），为避免并发写 public/ 与 git 主动退出，可稍后重跑 finish 续验。",
                "finish_mutex",
            )
        yield fh
    finally:
        if got:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        fh.close()


def _sync_git_remote(root: Path, offline: bool = False) -> dict[str, Any]:
    """抓取 origin/main 并安全 rebase（autoStash 保护 02:00 公众号自动化留下的未提交改稿）。"""
    if offline:
        return {"fetched": False, "offline": True}
    f = git(root, "fetch", "origin", "main", timeout=90)
    if f.returncode != 0:
        raise PipelineError(f"git fetch origin main 失败：{f.stderr[-400:]}", "git_fetch")
    behind = int(git(root, "rev-list", "--count", "HEAD..origin/main", check=True).stdout.strip() or "0")
    rebased = False
    if behind > 0:
        rb = git(root, "-c", "rebase.autoStash=true", "rebase", "origin/main", timeout=180)
        if rb.returncode != 0:
            git(root, "rebase", "--abort")
            raise PipelineError(f"同步远端 main rebase 冲突已 abort：{rb.stderr[-400:]}", "git_rebase")
        rebased = True
    return {"fetched": True, "behind_before": behind, "rebased": rebased}


def _run_dir(run_date: str) -> Path:
    d = state_dir() / "runs" / run_date
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write_run_report(run_date: str, data: dict[str, Any]) -> None:
    """写结构化 result 文件 + JSONL 汇总日志 + 人类可读 Markdown 简报。"""
    rd = _run_dir(run_date)
    write_json(rd / "latest_result.json", data)
    log_line = {
        "ts": iso_cn(), "run_date": run_date, "stage": data.get("stage") or data.get("cmd"),
        "status": data.get("status"), "published_slugs": data.get("published_slugs") or [],
        "commit_sha": data.get("head_sha") or data.get("commit_sha"),
        "next_action": data.get("next_action"),
    }
    log_file = state_dir() / "logs" / "runs.jsonl"
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(log_line, ensure_ascii=False) + "\n")
    log_event("run_daily", **log_line)

    lines = [
        f"# GitHub 技术笔记每日发布报告 — {run_date}",
        "",
        f"- 更新时间：{iso_cn()}",
        f"- 阶段：{data.get('cmd', '')} / 状态：**{data.get('status', '')}**",
        f"- 下一步动作：`{data.get('next_action', '')}`",
    ]
    if data.get("published") or data.get("published_slugs"):
        pubs = data.get("published") or []
        if pubs:
            lines.append("\n## 已上线 / 已发布文章")
            for p in pubs:
                lines.append(f"- 《{p.get('title', '')}》 | `{p.get('repo', '')}` | 分数 {p.get('score', '')} | {p.get('url', '')}（slug: `{p.get('slug')}`）")
        else:
            lines.append("\n## 发布 slug\n" + ", ".join(f"`{s}`" for s in data.get("published_slugs", [])))
    if data.get("rejected"):
        lines.append("\n## 本轮未通过门禁的候选（附可修正原因）")
        for r in data["rejected"][:10]:
            lines.append(f"- `{r.get('repo', '')}`（stage={r.get('stage', '')}）：")
            for e in (r.get("errors") or [])[:5]:
                lines.append(f"  - {e}")
    if data.get("skipped_reason") or data.get("error"):
        lines.append(f"\n说明：{data.get('skipped_reason') or data.get('error')}")
    write_text_atomic(rd / "report.md", "\n".join(lines) + "\n")


# ---------------------------------------------------------------------------
# prepare：准备计划与候选取证包
# ---------------------------------------------------------------------------

def cmd_prepare(args: argparse.Namespace) -> dict[str, Any]:
    root = repo_root()
    today_str = now_cn().strftime("%Y-%m-%d")
    run_date = args.date or today_str
    ledger = load_ledger()
    mode = "single" if args.repo else "daily"

    # 1) 幂等/并发检查（非 force 时）
    day_rec = (ledger.get("days") or {}).get(run_date) or {}
    if not args.force and mode == "daily" and day_rec.get("status") == "published" and day_rec.get("slugs"):
        slugs = day_rec["slugs"]
        repos_map = {s: "" for s in slugs}
        # 用 ledger 里的 repo 名补全（便于校验页面标题含 repo）
        for s in slugs:
            rec = next((v for v in (ledger.get("by_repo_lower") or {}).values() if v.get("slug") == s), {})
            if rec.get("repo"):
                repos_map[s] = rec["repo"]
        online = verify_online(slugs, repos_map, timeout_s=min(120, args.online_timeout), poll_interval=15)
        res = {
            "cmd": "prepare", "run_date": run_date, "status": "skipped_already_published" if online["all_ok"] else "already_published_online_checking",
            "already_published": True, "online": online, "next_action": "done",
            "published_slugs": slugs, "skipped_reason": f"{run_date} 已在台账中记录发布成功，重复运行直接幂等跳过（不重新选题、不新建文章）。如需强制新增请显式 --force。",
        }
        _write_run_report(run_date, res)
        return res

    # 2) 并发锁检查
    existing_lock = read_lock()
    if lock_is_live(existing_lock):
        # 同一 run_date 的重复 prepare：若已有 plan.json 直接复用（幂等续跑），否则返回 locked 跳过
        existing_plan = read_json(_run_dir(run_date) / "plan.json", None)
        if existing_plan and existing_plan.get("mode") == mode and not args.repo:
            refresh_lock_lease(run_date)
            res = {
                "cmd": "prepare", "run_date": run_date, "status": "resumed_existing_plan",
                "already_published": False, "plan_json": str(_run_dir(run_date) / "plan.json"),
                "target_count": existing_plan["target_count"], "mode": mode,
                "candidates": [_brief_cand(c) for c in existing_plan["candidates"]],
                "next_action": "write_or_resume_drafts",
                "instructions_next_step": _agent_step_instruction(run_date, existing_plan),
            }
            return res
        res = {
            "cmd": "prepare", "run_date": run_date, "status": "skipped_locked",
            "skipped_reason": f"已有活跃运行持有锁（pid={existing_lock.get('pid')}, run_date={existing_lock.get('run_date')}），并发重复运行安全跳过。",
            "next_action": "done", "online": None,
        }
        return res

    ok_lock, lock_info = acquire_lock(run_date, mode)
    if not ok_lock:
        return {"cmd": "prepare", "run_date": run_date, "status": "skipped_locked", "lock": lock_info, "next_action": "done"}

    try:
        # 3) 同步远端（保证跨机内容去重与最新代码）
        sync_info = _sync_git_remote(root, offline=bool(args.offline_html or args.no_git_sync))
        ledger = load_ledger()  # fetch 后重读

        # 部署挂起保护：上次已 push 未确认线上 200 时，先只续验那一批，不另起新批
        if not args.force and mode == "daily" and day_rec.get("status") == "deployment_pending" and day_rec.get("slugs"):
            slugs = day_rec["slugs"]
            repos_map = {}
            for s in slugs:
                rec = next((v for v in (ledger.get("by_repo_lower") or {}).values() if v.get("slug") == s), {})
                repos_map[s] = rec.get("repo", "")
            online = verify_online(slugs, repos_map, timeout_s=args.online_timeout)
            new_status = "published" if online["all_ok"] else "deployment_pending"
            ledger["days"][run_date]["status"] = new_status
            if online["all_ok"]:
                ledger["days"][run_date]["online_confirmed_at"] = iso_cn()
            save_ledger(ledger)
            if online["all_ok"]:
                release_lock()
            res = {
                "cmd": "prepare", "run_date": run_date, "status": f"resumed_verification_{new_status}",
                "published_slugs": slugs, "online": online, "next_action": "done" if online["all_ok"] else "wait_and_rerun_verify",
                "skipped_reason": "检测到上次推送后线上尚未确认 200（deployment_pending），本次只继续核验原批次 URL，绝不另写重复文章。",
            }
            _write_run_report(run_date, res)
            return res

        # 4) 选题或单仓库模式
        target_count = 1 if mode == "single" else max(1, args.count)
        idx = WrittenIndex(root, ledger=ledger)
        used_slugs = set(idx.used_slugs)

        if mode == "single":
            cand = fetch_candidate_meta_for_single(args.repo)
            # 检查是否已有同仓库文章（含 node_id / 改名）
            resolved = idx.resolve_colliding_written_repos([cand["repo"]])
            dup = idx.lookup(cand["repo"], args.repo, cand.get("node_id", ""), resolved)
            rel_override = None
            if dup.get("written"):
                ex_path = (dup.get("existing") or {}).get("path", "")
                ex_slug = (dup.get("existing") or {}).get("slug", "")
                if not args.allow_update and not args.force:
                    release_lock()
                    res = {
                        "cmd": "prepare", "run_date": run_date, "status": "blocked_already_written",
                        "repo": cand["repo"], "existing_article": dup.get("existing"),
                        "skipped_reason": f"仓库 {cand['repo']} 已有文章 `{ex_path}`（slug `{ex_slug}`）。绝不另建第二篇。若要原地重写并更新原文，请加 `--allow-update` 重新运行 prepare --repo。",
                        "next_action": "done",
                    }
                    _write_run_report(run_date, res)
                    return res
                slug = ex_slug
                rel_override = ex_path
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
                "candidates": plan_cands, "published": [], "sync": sync_info,
            }
            plan_path = _run_dir(run_date) / "plan.json"
            write_json(plan_path, plan)
            res = {
                "cmd": "prepare", "run_date": run_date, "status": "ready" if ev_res["usable"] else "evidence_insufficient",
                "mode": "single", "plan_json": str(plan_path), "target_count": 1,
                "candidates": [_brief_cand(c) for c in plan_cands], "sync": sync_info,
                "evidence_usable": ev_res["usable"], "evidence_note": ev_res.get("reason", ""),
                "next_action": "write_or_resume_drafts" if ev_res["usable"] else "done",
                "instructions_next_step": _agent_step_instruction(run_date, plan),
            }
            _write_run_report(run_date, res)
            return res

        # ---- 每日 Trending 模式 ----
        pool_size = max(target_count * 2 + 3, 7)
        disc = discover_candidates(
            pool_size=pool_size, min_stars=args.min_stars, active_days=args.active_days,
            offline_html_dir=args.offline_html, idx=idx,
        )
        disc_out = _run_dir(run_date) / "discovery.json"
        write_json(disc_out, disc)
        selected_pool = disc["selected_pool"]
        want_usable = min(len(selected_pool), target_count + 3)
        out_base = state_dir() / "evidence" / f"run-{run_date}"

        # 预先为入选候选分配唯一 slug（确定性顺序，不受并发完成先后影响）
        cand_jobs: list[tuple[int, dict[str, Any], str, str]] = []
        for cand in selected_pool[:max(pool_size, want_usable)]:
            slug = _slug_from_repo(cand["repo"], used_slugs)
            used_slugs.add(slug)
            ev_dir = out_base / cand["repo"].replace("/", "__")
            draft_json = str(ev_dir / "draft.json")
            cand_jobs.append((len(cand_jobs), cand, slug, draft_json))

        ev_results: dict[int, dict[str, Any]] = {}
        # 并发准备证据（最多同时 3 个仓库，每个内部再并发 5~6 个 HTTP 拉取）
        with ThreadPoolExecutor(max_workers=3) as ex:
            futs = {
                ex.submit(prepare_for_candidate, cand, out_base, slug, draft_json): idx_j
                for idx_j, cand, slug, draft_json in cand_jobs
            }
            for fut in as_completed(futs):
                j = futs[fut]
                try:
                    ev_results[j] = fut.result(timeout=180)
                except Exception as e:  # noqa: BLE001
                    ev_results[j] = {"usable": False, "reason": f"取证异常: {e}", "slug": cand_jobs[j][2], "repo": cand_jobs[j][1]["repo"]}

        usable_cands: list[dict[str, Any]] = []
        skipped_evidence: list[dict[str, Any]] = []
        # 按优先级顺序收集 usable 的，凑够 want_usable 即可（其余证据目录保留，若前面全失败可作后备）
        for j, cand, slug, draft_json in cand_jobs:
            r = ev_results.get(j, {"usable": False, "reason": "未返回结果"})
            ev_dir = out_base / cand["repo"].replace("/", "__")
            ctx_file = ev_dir / "context.md"
            # 确保 meta.json 中 draft_json_path / slug 与 plan 完全一致
            mj = read_json(ev_dir / "meta.json", dict(cand))
            mj["draft_json_path"] = draft_json
            mj["slug"] = slug
            write_json(ev_dir / "meta.json", mj)
            if ctx_file.is_file():
                from evidence import build_context_md
                write_text_atomic(ctx_file, build_context_md(mj, ev_dir))

            entry = {
                "repo": cand["repo"], "slug": slug, "draft_json": draft_json,
                "context_md": str(ctx_file), "evidence_dir": str(ev_dir),
                "shape_hint": r.get("shape_hint") or "项目导读", "rel_override": None,
                "evidence_usable": bool(r.get("usable")), "evidence_note": r.get("reason", ""),
                "candidate": cand,
            }
            if entry["evidence_usable"] and len(usable_cands) < want_usable:
                usable_cands.append(entry)
            elif entry["evidence_usable"]:
                # 作为后备池也写进 candidates 后面（优先消耗主池，不够时可用后备）
                usable_cands.append(entry)
            else:
                skipped_evidence.append({"repo": cand["repo"], "reason": r.get("reason", "")})

        plan = {
            "run_date": run_date, "created_at": iso_cn(), "mode": "daily",
            "target_count": target_count, "candidates": usable_cands,
            "published": [], "skipped_unusable_evidence": skipped_evidence,
            "stats": {k: v for k, v in disc["stats"].items() if k != "fetch"}, "sync": sync_info,
        }
        plan_path = _run_dir(run_date) / "plan.json"
        write_json(plan_path, plan)
        # 清理超过 14 天的历史证据目录与草稿目录，防磁盘膨胀
        prune_old_files(state_dir() / "evidence", keep_days=14)
        prune_old_files(state_dir() / "drafts", keep_days=14)

        enough = len([c for c in usable_cands if c["evidence_usable"]]) > 0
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
            res["skipped_reason"] = "Trending 与补充候选池经过去重和硬门槛后无可用候选（全部已写或文档不足），今日如实报告池枯竭，绝不硬编文章。"
        _write_run_report(run_date, res)
        return res
    except Exception:
        release_lock()
        raise


def _slug_from_repo(canonical_full: str, used_slugs: set[str]) -> str:
    owner, repo_name = canonical_full.split("/", 1)
    generic_names = {
        "cli", "api", "sdk", "core", "server", "app", "web", "docs", "skills", "plugins",
        "agent", "ai", "llm", "py", "go", "rust", "ml", "lib", "lib.rs", "main", "data",
    }
    base = re.sub(r"[^a-z0-9]+", "-", repo_name.lower()).strip("-")
    if len(base) < 4 or base in generic_names or not base[0].isalnum():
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
    mode = plan.get("mode", "daily")
    tc = plan.get("target_count", 1)
    if mode == "single":
        return (
            f"1. 用 Read 读取候选的 `context_md`（其中已含完整写作契约、元数据与 README/代码/Release 证据）。\n"
            f"2. 严格按其中「draft JSON 字段」要求，用 Write 把 JSON 写到对应的 `draft_json` 路径（不要直接写 content/ 下的 md，不要包 markdown 外层围栏）。\n"
            f"3. 写完后运行：`python3 skills/github-article-writer/scripts/run_daily.py finish --date {run_date} --online-timeout 900`。\n"
            f"4. 若 finish 返回 status 为 rejected_* 且 next_action=fix_and_rerun，按返回 JSON 里 `rejected[].errors` 的具体意见修改同一个 `draft_json`，再次运行 finish（最多修订 2 轮）。若 next_action=done，直接汇报结果结束。"
        )
    write_n = min(len(plan["candidates"]), tc + 1)  # 多准备 1 篇备份稿以防首稿质量门禁不过
    return (
        f"1. 目标：本轮成功上线 {tc} 篇技术笔记。候选已按优先级排序，证据包已全部就绪在本地。\n"
        f"2. 先为优先级最高的前 {write_n} 个可用候选依次写稿（先写前 {tc} 篇，再写第 {tc + 1} 篇作为候补）：\n"
        f"   - 对每个候选：用 Read 读取它的 `context_md`（内含完整写作契约、已核实元数据、README/目录/清单/Release 证据）；\n"
        f"   - 严格按其中「draft JSON 字段」要求，用 Write 把合法 JSON 写到该候选指定的 `draft_json` 路径（只写 draft JSON，不要直接写 content/ 下的 .md）。\n"
        f"3. 全部写完后运行：`python3 skills/github-article-writer/scripts/run_daily.py finish --date {run_date} --online-timeout 900`。\n"
        f"4. 看 finish 输出的 JSON 顶层 `next_action` 行事：\n"
        f"   - `done`：已发布并通过线上/分类页核验（或当日已幂等发布），汇报后结束，不要再改稿重发。\n"
        f"   - `fix_and_rerun`：按 `rejected[].errors` 修改对应 `draft_json` 后重跑同一条 finish 命令（最多 2 轮修订）。若某篇怎么改都不行或不想改，可为下一个尚未写稿的候补候选补写 draft.json 后重跑 finish（脚本自动优先用未发布稿补足当日篇数，已发布篇绝不重复写）。\n"
        f"   - `wait_and_rerun_verify`：文章已 push 但 Cloudflare Pages 仍在构建传播，稍等 1~2 分钟后重跑同一条 finish 命令继续核验线上 200（切勿新建文章或改 slug）。"
    )


# ---------------------------------------------------------------------------
# finish：完成质量门禁、发布、线上核验与状态更新
# ---------------------------------------------------------------------------

def cmd_finish(args: argparse.Namespace) -> dict[str, Any]:
    timeout_s = float(max(180, min(int(getattr(args, "online_timeout", 900)) + 300, 1500)))
    with finish_mutex(timeout_s=timeout_s):
        return _cmd_finish_impl(args)


def _cmd_finish_impl(args: argparse.Namespace) -> dict[str, Any]:
    root = repo_root()
    today_str = now_cn().strftime("%Y-%m-%d")
    run_date = args.date or today_str
    plan_path = _run_dir(run_date) / "plan.json"
    plan = read_json(plan_path, None)
    ledger = load_ledger()
    refresh_lock_lease(run_date, lease_s=max(3600, int(getattr(args, "online_timeout", 900)) + 900))

    # 若锁已被其它活跃进程持有且不是本计划，不强行竞争
    cur_lock = read_lock()
    if cur_lock and lock_is_live(cur_lock) and cur_lock.get("run_date") not in (run_date,):
        return {"cmd": "finish", "run_date": run_date, "status": "skipped_locked", "next_action": "done", "skipped_reason": f"另一日期任务持有锁: {cur_lock}"}

    # 当日已完成台账幂等短路（非 force）：只复核线上，绝不生成新文件
    day_rec = (ledger.get("days") or {}).get(run_date) or {}
    if not args.force and day_rec.get("status") == "published" and day_rec.get("slugs") and not plan:
        slugs = day_rec["slugs"]
        online = verify_online(slugs, {s: "" for s in slugs}, timeout_s=min(120, args.online_timeout))
        res = {
            "cmd": "finish", "run_date": run_date, "status": "skipped_already_published",
            "already_published": True, "published_slugs": slugs, "online": online,
            "next_action": "done", "skipped_reason": f"{run_date} 已发布上线 {slugs}，重复运行仅复核线上状态，未产生任何新 commit 或文章。",
        }
        _write_run_report(run_date, res)
        return res

    # deployment_pending 挂起恢复：只续验已 push 的 slug，不重新选稿
    target_count_for_resume = 1 if (plan or {}).get("mode") == "single" else int((plan or {}).get("target_count") or 2)
    if not args.force and day_rec.get("status") == "deployment_pending" and day_rec.get("slugs") and not (args.no_push or args.no_commit):
        slugs = day_rec["slugs"]
        repos_map = {}
        for s in slugs:
            rec = next((v for v in (ledger.get("by_repo_lower") or {}).values() if v.get("slug") == s), {})
            repos_map[s] = rec.get("repo", "")
        online = verify_online(slugs, repos_map, timeout_s=args.online_timeout)
        all_day_done = online["all_ok"]
        quota_met = all_day_done and len(slugs) >= target_count_for_resume
        ledger["days"][run_date]["status"] = "published" if all_day_done else "deployment_pending"
        if all_day_done:
            ledger["days"][run_date]["online_confirmed_at"] = iso_cn()
        save_ledger(ledger)
        if quota_met or not all_day_done:
            if quota_met:
                release_lock()
        res = {
            "cmd": "finish", "run_date": run_date,
            "status": "published" if all_day_done else "published_pending_deploy",
            "published_slugs": slugs, "online": online, "commit_sha": day_rec.get("last_commit_sha"),
            "next_action": ("done" if quota_met else ("write_more_drafts_or_fix" if all_day_done else "wait_and_rerun_verify")),
            "resumed_verification": True,
        }
        _write_run_report(run_date, res)
        return res

    if not plan or not plan.get("candidates"):
        release_lock()
        return {
            "cmd": "finish", "run_date": run_date, "status": "no_plan_found",
            "next_action": "run_prepare_first", "error": f"找不到 {run_date} 的 plan.json，请先运行 run_daily.py prepare。",
        }

    target_count = int(plan.get("target_count") or 1)
    already_pub = [p for p in (plan.get("published") or [])]
    # 同时核对磁盘：plan["published"] 里哪些 slug 的文件已经在 content/posts/tech 下存在（跨进程可靠）
    still_on_disk = []
    for p in already_pub:
        rel = f"content/posts/tech/{p['slug']}.md"
        if (root / rel).is_file() or (root / (p.get("rel") or "")).is_file():
            still_on_disk.append(p)
    already_pub = still_on_disk

    # 台账当天已发布状态（例如上一轮部分成功后重启进程丢失 plan["published"] 的兜底）
    day_slugs = list(day_rec.get("slugs") or [])
    if day_rec.get("status") in ("published", "deployment_pending") and day_slugs:
        for s in day_slugs:
            if not any(p["slug"] == s for p in already_pub):
                already_pub.append({"slug": s, "title": s, "score": None, "rel": f"content/posts/tech/{s}.md"})

    # 当日目标额度已满足（无论来自 plan["published"] 还是台账 day_slugs）：只做线上复核，绝不写文件或造 commit
    all_done_slugs = list(dict.fromkeys([p["slug"] for p in already_pub] + day_slugs))
    if not args.force and len(all_done_slugs) >= target_count and not (args.no_commit or args.no_push):
        repos_map = {}
        for s in all_done_slugs:
            rec = next((v for v in (ledger.get("by_repo_lower") or {}).values() if v.get("slug") == s), {})
            repos_map[s] = rec.get("repo", "")
        online = verify_online(all_done_slugs, repos_map, timeout_s=min(int(args.online_timeout), 120), poll_interval=15)
        if online["all_ok"]:
            ledger["days"][run_date] = {
                **(ledger.get("days", {}).get(run_date) or {}),
                "status": "published", "slugs": all_done_slugs,
            }
            save_ledger(ledger)
        release_lock()
        res = {
            "cmd": "finish", "run_date": run_date,
            "status": "skipped_already_published" if online["all_ok"] else "published_pending_deploy",
            "already_published": True, "target_count": target_count,
            "published_count_for_day": len(all_done_slugs), "published_slugs": all_done_slugs,
            "committed": False, "pushed": False, "skipped_commit": True,
            "online": online, "category_online": online.get("category"),
            "next_action": "done" if online["all_ok"] else "wait_and_rerun_verify",
            "skipped_reason": f"当日目标 {target_count} 篇已全部在库（{all_done_slugs}），重复运行仅复核线上状态，未写文件、未产生新 commit。",
        }
        _write_run_report(run_date, res)
        return res

    # 只选「尚未发布」的候选，优先级按 plan.candidates 原顺序
    already_slugs_set = {p["slug"] for p in already_pub}
    remaining_need = max(0, target_count - len(already_slugs_set))

    # 预筛选：优先把「静态预检无错」的未发布稿按优先级填满 remaining_need；
    # 不够时再从有静态错误的草稿里补位，交给正式门禁给出精确诊断或隔离回滚。
    from publish import validate_payload
    clean_triples: list[tuple] = []
    dirty_triples: list[tuple] = []
    for item in plan["candidates"]:
        if item["slug"] in already_slugs_set:
            continue
        dp = Path(item["draft_json"])
        if not dp.is_file():
            continue
        payload = read_json(dp, None)
        if not isinstance(payload, dict):
            dirty_triples.append((
                item["candidate"], {"_bad_json": str(dp)}, dp.parent, item["slug"], item.get("rel_override"),
            ))
            continue
        ev_dir = Path(item["evidence_dir"]) if item.get("evidence_dir") else dp.parent
        _, quick_errs = validate_payload(payload, item["candidate"], ev_dir)
        tup = (item["candidate"], payload, ev_dir, item["slug"], item.get("rel_override"))
        if quick_errs:
            dirty_triples.append(tup)
        else:
            clean_triples.append(tup)

    triples = (clean_triples + dirty_triples)[:max(0, remaining_need)]

    if not triples and not plan_all_pub_ready(plan, day_slugs, target_count):
        unwritten_info = [
            {"repo": c["repo"], "context_md": c["context_md"], "draft_json": c["draft_json"], "slug": c["slug"]}
            for c in plan["candidates"] if c.get("evidence_usable")
        ][:max(3, target_count + 1)]
        return {
            "cmd": "finish", "run_date": run_date, "status": "no_drafts_written",
            "error": "尚未在 plan 的 draft_json 路径找到任何已写草稿，请先按 plan 中的 context_md 撰写 draft.json。",
            "unwritten_backup_candidates": unwritten_info,
            "next_action": "write_drafts_first",
        }

    # 本地预览模式（--no-commit）：不更新每日 published 台账，也不释放当日计划状态
    strict_dedup = not (plan.get("mode") == "single" and plan.get("allow_update"))
    res = prepare_and_publish(
        triples, root=root,
        commit=not args.no_commit,
        push=not (args.no_commit or args.no_push),
        verify_online_flag=not args.no_online_check,
        build_check=True,
        online_timeout=args.online_timeout,
        strict_dedup=strict_dedup,
        day_key_override=run_date if args.date else None,
    )

    published_this_round = list(res.get("published") or [])
    if not args.no_commit and (res.get("committed") or res.get("pushed") or (res.get("skipped") and not res.get("remote_dedup_skipped"))):
        # 成功落库（commit/push 成功或幂等命中 HEAD）的篇目并入 plan["published"]
        slugs_now = list(plan.get("published") or [])
        known = {p["slug"] for p in slugs_now}
        for v in (res.get("validated") or []):
            if v["slug"] not in known and not any(r["slug"] == v["slug"] for r in (res.get("remote_dedup_skipped") or [])):
                slugs_now.append({
                    "slug": v["slug"], "title": v["title"], "score": v["score"],
                    "rel": v["rel"], "url": f"https://txtmix.com/posts/tech/{v['slug']}/",
                })
                known.add(v["slug"])
        plan["published"] = slugs_now
        plan["updated_at"] = iso_cn()
        write_json(plan_path, plan)

    plan_all_pub = list(plan.get("published") or [])
    all_day_slugs = list(dict.fromkeys([p["slug"] for p in plan_all_pub] + list(day_slugs)))

    # 决定 next_action
    status = res.get("status")
    rejected_now = res.get("rejected") or []
    unpublished_in_plan = [c for c in plan["candidates"] if c["slug"] not in {p["slug"] for p in plan_all_pub} and Path(c["draft_json"]).is_file()]
    unwritten_backup = [c for c in plan["candidates"] if not Path(c["draft_json"]).is_file() and c.get("evidence_usable")]

    if status == "published" and len(all_day_slugs) >= (1 if plan["mode"] == "single" else target_count):
        next_action = "done"
        release_lock()
    elif status == "published_pending_deploy":
        next_action = "wait_and_rerun_verify"
        # 保持 deployment_pending 台账记录（_record_published_to_ledger 已写 status=deployment_pending），下次 finish 只续验
    elif status in ("validated_no_commit", "committed_not_pushed", "skipped_local_unchanged", "skipped_unchanged"):
        next_action = "done"
        release_lock()
    elif status in ("published", "skipped_remote_dedup") and len(all_day_slugs) < target_count:
        if rejected_now or unpublished_in_plan or unwritten_backup:
            next_action = "write_more_drafts_or_fix"
        else:
            next_action = "done"
            release_lock()
    else:
        # rejected_all_static / rejected_html_gates 等
        next_action = "fix_and_rerun" if (unpublished_in_plan or rejected_now) else "no_more_candidates"

    # 将下一次可写的具体候补信息放进返回 JSON（agent 直接照单执行即可）
    fix_targets = [
        {"repo": r.get("repo"), "draft_json": r.get("draft_path"), "slug": r.get("slug"), "errors": r.get("errors")}
        for r in rejected_now
    ]
    unwritten_info = [
        {"repo": c["repo"], "context_md": c["context_md"], "draft_json": c["draft_json"], "slug": c["slug"]}
        for c in unwritten_backup[:3]
    ]

    out = {
        "cmd": "finish", "run_date": run_date, "status": status,
        "target_count": target_count, "published_count_for_day": len(all_day_slugs),
        "published_slugs": all_day_slugs, "published_this_round": published_this_round,
        "already_published_slugs": [p["slug"] for p in already_pub],
        "committed": res.get("committed"), "pushed": res.get("pushed"), "skipped_commit": res.get("skipped"),
        "commit_sha": res.get("head_sha"), "online": res.get("online"), "category_online": res.get("category_online"),
        "rejected": rejected_now, "next_action": next_action,
        "fix_targets": fix_targets, "unwritten_backup_candidates": unwritten_info,
        "report_md": str(_run_dir(run_date) / "report.md"),
    }
    _write_run_report(run_date, out)
    return out


# ---------------------------------------------------------------------------
# status：随时可执行的状态与审计查询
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
        "now": iso_cn(),
        "run_date": run_date,
        "lock": ({"held": lock_is_live(lock), "pid": lock.get("pid"), "run_date": lock.get("run_date"), "since": lock.get("created_at")} if lock else {"held": False}),
        "today_ledger": day_rec,
        "today_plan": ({"mode": plan.get("mode"), "target_count": plan.get("target_count"), "published": plan.get("published"), "candidate_count": len(plan.get("candidates") or [])} if plan else None),
        "ledger_repo_count": len(ledger.get("by_repo_lower") or {}),
        "ledger_node_id_count": len(ledger.get("by_node_id") or {}),
        "recent_days": dict(list(sorted((ledger.get("days") or {}).items(), reverse=True))[:7]),
        "recent_runs": recent_results,
    }


def plan_all_pub_ready(plan: dict[str, Any], day_slugs: list[str], target_count: int) -> bool:
    slugs = {p["slug"] for p in (plan.get("published") or [])} | set(day_slugs or [])
    return len(slugs) >= target_count


def main() -> int:
    ap = argparse.ArgumentParser(description="github-article-writer 统一调度器（prepare / finish / status）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_pre = sub.add_parser("prepare", help="准备选题、去重、取证包与 plan.json")
    p_pre.add_argument("--count", type=int, default=2, help="每日目标发布篇数（默认 2）")
    p_pre.add_argument("--date", default="", help="计划日期键 YYYY-MM-DD（默认今天北京时间）")
    p_pre.add_argument("--force", action="store_true", help="即使当日已发布也重新选题（仍受全库仓库去重约束，绝不重发同仓库）")
    p_pre.add_argument("--repo", default="", help="单仓库模式：指定 owner/repo 或 GitHub URL")
    p_pre.add_argument("--allow-update", action="store_true", help="单仓库已写时原地更新原文章文件（保持 URL 不变）")
    p_pre.add_argument("--min-stars", type=int, default=1000, help="Trending 候选最低 stars 门槛（默认 1000）")
    p_pre.add_argument("--active-days", type=int, default=60, help="最近多少天内有提交（默认 60）")
    p_pre.add_argument("--offline-html", default="", help="测试/回放：从目录读取 daily/weekly/monthly.html（不同步 git）")
    p_pre.add_argument("--no-git-sync", action="store_true", help="prepare 前跳过 git fetch/rebase（默认会安全同步远端）")
    p_pre.add_argument("--online-timeout", type=int, default=120, help="幂等复核线上 URL 时的超时秒数（默认 120）")

    p_fin = sub.add_parser("finish", help="对 plan 下已写好的 draft.json 执行门禁、构建、发布与线上核验")
    p_fin.add_argument("--date", default="", help="计划日期键 YYYY-MM-DD（默认今天北京时间）")
    p_fin.add_argument("--force", action="store_true", help="忽略当日已发布短路继续补发未写候选（绝不重发已写 repo）")
    p_fin.add_argument("--no-commit", action="store_true", help="只做静态/Hugo 构建验证，文件写入 content 但不 commit（测试用）")
    p_fin.add_argument("--no-push", action="store_true", help="本地 commit 不 push")
    p_fin.add_argument("--no-online-check", action="store_true", help="push 后不做线上轮询")
    p_fin.add_argument("--online-timeout", type=int, default=900, help="线上 200 轮询超时秒数（默认 900）")

    p_st = sub.add_parser("status", help="查询运行状态、锁、台账与最近结果（无副作用）")
    p_st.add_argument("--date", default="", help="日期键 YYYY-MM-DD（默认今天北京时间）")

    args = ap.parse_args()
    if args.cmd == "prepare":
        res = cmd_prepare(args)
    elif args.cmd == "finish":
        res = cmd_finish(args)
    else:
        res = cmd_status(args)
    print(json.dumps(res, ensure_ascii=False, indent=2))

    # 退出码语义（稳定且文档化）：
    # 0 = 成功就绪 / 成功发布 / 幂等正常跳过 / 状态查询成功 / 已推送待部署（如实看 JSON status）
    # 2 = 参数或前置条件不满足（如无 plan）
    # 3 = 草稿全部未通过质量门禁（可修订后重跑 finish）
    # 4 = 候选池枯竭或证据不足（当日无可用新选题）
    # 1 = 基础设施/Git/构建异常
    if args.cmd == "status":
        return 0
    st = res.get("status", "")
    if st in ("ready", "published", "validated_no_commit", "committed_not_pushed", "skipped_local_unchanged", "skipped_unchanged"):
        return 0
    if st.startswith("skipped_") or st.startswith("already_published") or st.startswith("resumed_") or st.startswith("published_pending_deploy") or st == "resumed_verification_published":
        return 0
    if st in ("no_plan_found", "no_drafts_written"):
        return 2
    if st in ("rejected_all_static", "rejected_repo_gates", "rejected_html_gates", "rejected_hugo_build"):
        return 3
    if st in ("no_fresh_candidates", "evidence_insufficient", "blocked_already_written"):
        return 4
    return 0


def _entry() -> int:
    try:
        return main()
    except PipelineError as e:
        print(json.dumps({"status": "error", "stage": e.stage, "error": str(e), "next_action": "report_error_stop"}, ensure_ascii=False, indent=2))
        return 1
    except KeyboardInterrupt:
        print(json.dumps({"status": "interrupted", "error": "收到中断信号（锁将在 2 小时无心跳后自动过期）", "next_action": "done"}, ensure_ascii=False))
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
