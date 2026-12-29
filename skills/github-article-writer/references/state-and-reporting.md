# 运行状态、台账与日志说明（替代旧飞书索引模板）

所有运行态产物都放在 `<仓库根>/state/github-article-writer/` 下。`state/` 已在仓库 `.gitignore` 中忽略，**不会进 git commit，也不会泄漏到线上页面**。

## 1. 目录结构

```text
state/github-article-writer/
├── ledger.json                         # 全局权威台账（防重复核心）
├── locks/
│   ├── run.lock                        # 跨阶段租约锁（O_EXCL 创建，expires_epoch 租约到期时间保护写稿窗口，到期自动可接管）
│   └── finish.flock                    # finish 临界区 flock 内核互斥锁（串行化 finish 流程；Hugo 构建与预检在临时 `git worktree` 中进行，不碰真实 `content/` 与 `public/`；进程退出自动释放）
├── runs/
│   └── YYYY-MM-DD/
│       ├── plan.json                   # 当日候选计划（固定 slug / draft_json 路径 / 已发布列表）
│       ├── discovery.json              # 完整选题池、每个候选的 score_breakdown、被丢弃原因清单
│       ├── latest_result.json          # 最近一次 prepare / finish 的结构化结果
│       └── report.md                   # 人类可读的当日简报（标题、链接、分数、未过门禁原因）
├── evidence/
│   ├── _trending/YYYY-MM-DD/*.html     # 当日抓取的原始 Trending HTML（DOM 变更排障证据）
│   └── run-YYYY-MM-DD/<owner>__<repo>/ # 每个候选独立证据目录
│       ├── meta.json                   # GraphQL 实时元数据 + 选题得分 + slug
│       ├── readme.md                   # README 原文
│       ├── tree.txt                    # 裁剪目录树与文件数分布
│       ├── manifests.json              # pyproject / package.json / Cargo.toml / go.mod 内容
│       ├── releases.json / commits.json / docs.json
│       ├── context.md                  # 自包含给模型的一次性阅读包（含写作契约 + 全部证据）
│       └── draft.json                  # 模型写入的草稿 JSON（唯一输入）
└── logs/
    ├── events.jsonl                    # 结构化事件流水（每条含时间戳）
    ├── runs.jsonl                      # 每次 prepare/finish 的一行式摘要（快速 tail 查看）
    └── crash-<epoch>.log / publish-crash-*.log # 未预期异常完整 traceback（正常路径永不产生）
```

## 2. `ledger.json` 核心字段

- `by_repo_lower`: `{ "<owner>/<repo 小写>": { repo, node_id, slug, path, title, score, url, commit_sha, date, online_confirmed } }`
- `by_node_id`: `{ "<node_id>": 同上 }`（跨改名快速命中）
- `days`: `{ "YYYY-MM-DD": { status: "published" | "deployment_pending" | "committed_not_pushed", slugs: [...], last_commit_sha, updated_at, online_confirmed_at } }`
  - `committed_not_pushed`：本地 commit 已生成但未推上远端，此时**不会**写入 `by_repo_lower` 已发布去重集合；下次 `prepare`/`finish` 会自动调用 `ensure_pushed_and_verify` 补推同一提交（绝不新造 commit），推上后再写身份集合。
  - `plan.json` 的 `pending_push`：显式 `--no-push` 留下的本地提交列表，后续正常 `finish`/`prepare` 自动补推。
- `history`: 最近 200 次发布记录（含 `rejected` 摘要，便于复盘选题与质量趋势）。

## 3. 日常查询与排障命令

```bash
# 1. 一句话看当前状态（无副作用，不访问外网）：今日状态、锁占用、累计去重库规模、最近 5 次运行
python3 skills/github-article-writer/scripts/run_daily.py status

# 2. 看今日人类可读简报
cat state/github-article-writer/runs/$(date +%F)/report.md

# 3. 看最近 5 次运行流水
tail -n 5 state/github-article-writer/logs/runs.jsonl

# 4. 单独做仓库去重查询（默认恒 exit 0，看 JSON 结果）
python3 skills/github-article-writer/scripts/dedup.py owner1/repo1 owner2/repo2

# 5. 手动接管「部署挂起」批次并继续等线上 200（不会写新文章）
python3 skills/github-article-writer/scripts/run_daily.py finish --online-timeout 900
```

## 4. 清理策略

- `evidence/` 和 `drafts/` 下的日期子目录在每次成功 `prepare` 时自动清理超过 14 天的旧目录。
- `ledger.json` 永久保留（`history` 只保留最近 200 条防膨胀），它是跨天防重复发布的权威记忆之一（与 `content/` frontmatter 扫描互补）。
