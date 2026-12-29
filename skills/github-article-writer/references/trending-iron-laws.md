# Trending 与防重复铁律（v2.0 现行标准 · 替代 OpenClaw 旧铁律）

**最后更新**：2026-12-29（v2.0.0 全量重构）
**适用范围**：text-matrix 仓库 `skills/github-article-writer` 的所有每日趋势榜与单仓库任务
**运行载体**：WorkBuddy 原生自动化（每天 03:00）+ 本 skill 自带 Python 脚本（不再依赖 OpenClaw cron）

---

## 0. 已正式废止的旧铁律（历史教训，别再照旧文档执行）

以下规则全部来自已废弃的 OpenClaw cron 时代，v2.0 已用代码机制替代或证伪：

1. ❌ **固定路径 `/Users/damon/.openclaw/workspace/github/text-matrix` / `~/.openclaw/workspace/.cache/...`** → 本机 OpenClaw 早已不存在。现统一通过 `common.repo_root()` 自动定位当前仓库，运行态写 `<repo>/state/github-article-writer/`（`.gitignore` 已忽略）。
2. ❌ **飞书推送报告 / 飞书文档索引 `docs/memory/publish-index.md`** → 本环境无飞书投递通道，失败重试反而拖垮写作。现统一写本地 `state/.../ledger.json`、`runs/<date>/report.md`、`logs/runs.jsonl`，并在任务最终回复里输出简洁中文报告。
3. ❌ **`trending-dedup-check.sh` 返回 exit 1 不代表失败、不要 abort** → 退出码语义反直觉是反复出事故的源头。新脚本 `dedup.py` 默认查询正常恒 `exit 0`，去重结果看 JSON 的 `written` 字段。
4. ❌ **「`--cache` 必须写 `--cache=` 等号形式」迷信** → `argparse` 标准 `--opt value` 与 `--opt=value` 本就等价，那是旧 wrapper 的转义假象。新工具链不要求模型手拼缓存参数。
5. ❌ **「禁止自己 grep 复核去重，只能信脚本末尾 🔒」** → 旧脚本漏扫目录外文章（`ai-tech/`、`ai-coding/`、`video-reading/` 共 8 篇）与空 `github_repo` 字段文件，导致同一仓库最多被写了 3 次（存量实测 152 个仓库有 >1 篇文章）。现在由统一 `WrittenIndex` 在脚本内部做多锚点比对，模型既不手工 grep 也不手工覆盖脚本结论。
6. ❌ **三档 cron 合并、Token 预算、openclaw heartbeat 1535 等历史背景** → 与现行调度无关，已移除。

---

## 1. 现行硬铁律（脚本强制为主，模型遵守为辅）

### 铁律 1：模型绝不直接写 `content/posts/tech/*.md`（自动模式）
- 模型唯一写权限是给每个候选写它的 `draft.json`（路径由 `plan.json` 指定）。
- 组装、落盘、Hugo 构建、回滚、git 操作全部由 `run_daily.py finish` 完成。
- 手工单仓库写作模式同样先写 `draft.json` 再调 `run_daily.py finish`（本地预览不发布可加 `--no-commit`）。

### 铁律 2：一日计划只补未完成额度，已发布篇绝不重写
- `ledger.json` 中 `days[date].status == "published"` 且未加 `--force` → 直接返回 `skipped_already_published`，只复核线上 URL。
- 并发互斥分两层：`run.lock` 用显式租约到期时间（lease TTL）保护 `prepare` 结束到 `finish` 之间的模型写稿窗口（不靠已退出的 `prepare` PID 判活）；`finish` 全程在 `fcntl.flock`（`finish.flock`）内核互斥下执行，重叠的 `finish` 自动排队，进入临界区后因文件与 `HEAD` 一致而幂等跳过，杜绝两个进程同时写 `public/` 或并发 git。
- `status == "deployment_pending"`（上次已 push、线上轮询超时）→ **只对原批次 slug 继续轮询**，绝不另选新仓库写第二批文章。Cloudflare Pages 全球传播可能超过 10 分钟（2026-12-29 实测非 ASCII 页面在传播窗口出现间歇 404，传播完成后恢复 200），慢构建绝不能变成重复发文。
- 当日部分成功后补剩余额度：`plan.json` 记录 `published` 列表，`finish` 只从尚未发布的候选中挑稿补足到 `target_count`。

### 铁律 3：一个 GitHub 仓库（node_id）在公开站点至多一篇主文章
- 去重锚点优先级：`github_repo_id`（GraphQL `node_id`）> 规范后 `github_repo`（GraphQL 返回的最新 `nameWithOwner`）> `source_key` > ledger > `draft: true` 草稿占用。
- **改名/迁移识别**：只在本轮候选 `repo 名段` 与某个已写 `repo 名段` 相同时，批量用 GraphQL 解析存量 `github_repo` 的当前 `nameWithOwner` 与 `node_id` 再比对（GitHub 改名如 `facebook/astryx` → `meta/astryx` 后 `node_id` 不变）。新写的文章都把 `github_repo_id` 写进 frontmatter，未来零网络即可命中。
- **fork 与分叉延续降权/过滤**：`isFork == true` 硬过滤（不解读 fork 副本）；描述含 `continuation of` / `community fork` 扣分 20 分；`repo 名段` 与已写不同 owner 仓库撞名扣分 18 分。
- 用户指定链接写某仓库但该仓库已有文章：默认 `prepare` 返回 `blocked_already_written` 提示已有路径；只有显式 `--allow-update` 才**原地改写原文件**（保持原 `slug`、`date`、路径和 URL 不变，写前留内存快照，构建失败原样恢复）。

### 铁律 4：只提交本次目标内容文件，绝不动工作区其它改动
- 工作区常年有 02:00「技术笔记每日发公众号草稿」自动化留下的未提交改稿（`content/posts/tech/*.md`、`prompts/01-cover.md` 等）。这是**正常预期现象**，绝不能 `git checkout` 丢弃、`git reset --hard` 清空或顺手一起 commit。
- 发布脚本只用 `git add -- <显式文件>` 与 `git commit -F <消息文件> -- <显式文件>`，正常走 `.githooks/pre-commit`（绝不 `--no-verify`）。
- commit 后立即 `git diff-tree` 校验 commit 文件集合 ⊆ 目标集合，发现多余文件立刻中止 push。
- 若本地存在运行前未推送提交且涉及目标以外文件 → 写文件前就拒绝并报告，绝不代推别人的半成品。
- rebase 前强制「本地未提交/已暂存/未跟踪非忽略文件 ∩ 远端变更文件」重叠预检（有重叠直接拒绝、零改动，因为 Apple Git 2.50.1 实测 autostash pop 冲突时 rebase 返回码可能仍为 0 并留下 UU 标记）；rebase 后复查无未合并项与残留 autostash。永不 `push --force`。预发布 Hugo 构建一律在隔离临时 `git worktree` 中执行，构建通过后才把文件写回真实工作区。

### 铁律 5：选题质量与候选池防枯竭
- **主三榜** `daily` / `weekly` / `monthly` 合并去重；若新鲜候选不足自动补 `python / typescript / go / rust / java` 语言周榜和 GitHub Search API（近 45 天新创高星、近 14 天活跃高星）。
- **硬过滤**：`archived`（实测今日榜 `p-e-w/heretic` 已归档，旧流程会入选！）、`is_fork`、无有效 description、`stars < 1000`、超过 60 天无代码提交、`stars>=20000` 且 `fork/star < 0.8%`（疑似刷量收藏号）、证据文档过少（README <500 字且补充证据 <2600 字）。
- **评分权重公开透明**（`score_breakdown` 全部落盘）：跨榜在榜广度（三榜同在 +26）、榜内名次、期间 star 增长动能（日均折算对数）、社区规模、fork/star 真实使用比、open issue/PR 活跃度、维护新鲜度、Release 节奏、许可证清晰度；扣分项为 awesome 清单类、同名撞车、接续 fork。同批次同一 owner 分散降权（-25 有效分），避免一天两篇同一组织产品。

### 铁律 6：线上确认必须「文章页 + 分类页收录」双达成
- 文章页：`https://txtmix.com/posts/tech/<slug>/` 返回 HTTP 200，含 `data-article-end`、`<title>` 非 404、正文含 slug 与项目名。
- 分类页：canonical ASCII 地址 `https://txtmix.com/categories/tech/` HTTP 200 且时间线包含新文章链接；同时记录用户常用的旧中文地址 `https://txtmix.com/categories/%E6%8A%80%E6%9C%AC%E7%AC%94%E8%AE%B0/`（301 跳转后）状态供参考。
- 只有 git push 成功而轮询超时：如实报 `published_pending_deploy` 并写明 commit SHA，绝不说成「已上线」。
