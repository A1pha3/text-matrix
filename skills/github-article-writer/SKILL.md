---
name: github-article-writer
description: "面向 GitHub 开源仓库与 GitHub Trending 趋势榜的中文技术文章工作流。两大场景：① 每日从 GitHub 趋势榜筛选排名靠前、受广泛关注的项目，去重取证后写高质量中文技术文章并自动发布到 txtmix.com「技术笔记」专栏；② 用户给出任意 GitHub 仓库链接、仓库内页面链接或 owner/repo 要求写技术笔记/架构分析/源码解读/Hugo 文章。内置多锚点去重（含改名 node_id）、证据反幻觉、100 分质量门禁、Hugo 隔离构建、保护脏文件的显式提交与线上 200 及分类页收录核验。"
version: 2.1.0
tags: ["github", "github-trending", "article", "hugo", "technical-writing", "automation", "text-matrix"]
---

# GitHub 技术文章工作流（v2.0）

把 GitHub 仓库写成**准确、专业、优雅、有品味**的中文技术笔记，发布到 text-matrix「技术笔记」专栏。

v2.1 起在隔离 `git worktree` 中预跑 Hugo 构建（免疫工作区 02:00 脏改稿与其它未提交文件影响、失败零残留）；rebase 前做脏文件与未跟踪文件重叠预检；commit 失败精确回滚文件与 index、push 失败保留本地提交供下次自动补推。

v2.0 起本 skill **自带全部可执行脚本**（`skills/github-article-writer/scripts/`，纯 Python 标准库 + 系统 `curl` / 已认证的 `gh` CLI + 仓库 `hugo`），不再依赖任何 OpenClaw 路径、飞书投递、`mcp__zread` 或 agent 手工 git 拼命令。

## 0. 先判断模式

| 模式 | 触发信号 | 核心命令 |
| --- | --- | --- |
| **每日 Trending 自动更新** | 定时任务触发、「GitHub 趋势榜写文章」「技术笔记专栏每日更新」「从 trending 选题发布」 | `run_daily.py prepare` → 写 draft JSON → `run_daily.py finish` |
| **单仓库写作/发布** | 用户给出 `https://github.com/owner/repo`、子页面链接、`owner/repo` 并要求写文章/分析仓库 | `run_daily.py prepare --repo <owner/repo>` → 写 draft JSON → `run_daily.py finish` |
| **只分析不写 / 只要摘要** | 用户明确说「只看看值不值得写」「只做摘要别发布」 | 只跑取证脚本或用 `gh repo view` 读取后输出分析，**绝不写 content、绝不 git 操作** |
| **状态查询** | 「上次技术笔记发得怎样」「今天自动写作状态」 | `python3 skills/github-article-writer/scripts/run_daily.py status` |

**路径约定**：所有命令的工作目录都是当前仓库根目录（`git rev-parse --show-toplevel` 或包含 `hugo.toml` 与 `content/posts/tech` 的目录）。脚本内部自动定位仓库根，任何机器路径都不会写死。

---

## 1. 每日 Trending 模式（每天 03:00 定时任务的标准流程）

### 一句话原则
**模型只做两件事：读证据包写 `draft.json`、按 `finish` 返回的 `next_action` 行动。选题、去重、取证元数据、frontmatter、目录、门禁、Hugo 构建、git commit/push、线上核验、写台账全部由脚本确定性执行。**

### Step 1：运行 `prepare`

```bash
python3 skills/github-article-writer/scripts/run_daily.py prepare --count 2 --online-timeout 120
```

- 默认目标每天 **2 篇**（`--count 2`）。脚本会自动准备 `target_count + 3` 个未写候选的完整取证包作为正选 + 候补池。
- `prepare` 自动完成：并发锁 → 当日幂等检查（已发则直接返回跳过）→ `git fetch origin main` 与 autoStash rebase → 三榜 + 防枯竭补充源抓取 → GraphQL 批量元数据 → 多锚点去重 → 透明评分 → 并发抓取每个候选 README / 目录 / 清单 / Release / 文档生成 `context.md`。
- **看返回 JSON 的 `status` 与 `next_action`**：
  - `skipped_already_published` / `skipped_locked` / `skipped_*` → 当日已发或有并发实例在跑，**直接报告并结束（`next_action=done`），绝不改用其他方式强行再发**。
  - `resumed_*` → 上次已推送但线上未确认，脚本已自动续验原批次；按返回的 `next_action`（`done` 结束，或 `wait_and_rerun_verify` 稍候再跑同一条 `finish`）处理。
  - `no_fresh_candidates` → 候选池枯竭（所有高关注候选都已写过）。如实报告今日池枯竭，**严禁写榜单汇总水文或重复仓库充数**（退出码 4）。
  - `ready`（`next_action == "write_or_resume_drafts"`）→ 进入 Step 2，按返回 JSON 里的 `instructions_next_step` 执行。

### Step 2：按 `context.md` 写 `draft.json`（只写 JSON，不写 `content/`）

对 `candidates` 列表中优先级最高的前 `target_count + 1` 个候选（先写前 `target_count` 篇，再写 1 篇候补防第一篇门禁不过）依次执行：

1. 用 **Read** 完整读取该候选的 `context_md`（默认约 6~8 万字符、1300 行内，一次 Read 可读完）。
   - `context.md` 前半部分已包含完整的《写给作者的任务契约》（draft JSON 字段格式、字数、结构、禁词、链接/版本白名单、事实边界、形态主线建议）。
   - 后半部分是 GitHub 实时元数据、同 owner 已写篇防撞提示、README 原文、目录树、包清单（CLI 入口真实来源）、近 5 个 Release、最近 10 次提交与补充文档。
2. 用 **Write** 把单个合法 JSON 写入该候选的 `draft_json` 路径。
   - **不要**用 markdown 代码围栏包裹整个 JSON 文件内容。
   - **不要**直接把文章写进 `content/posts/tech/`。
   - 字段：`title`（`<项目名>：<具体命题>`，含项目名）、`description`（50~100 字纯文本）、`tags`（2~5 个具体名词，避开空泛词）、`topics`（可选，`ai-agent`/`coding-agent`/`open-source-ai-tools` 之一或 `[]`）、`shape`（5 种形态之一，单主形态）、`lead`（2~3 段核心判断导语）、`body`（正文 Markdown，无 H1、无目录、≥1200 中文字、≥5 个 `##`、≥2 个带语言标签的非 mermaid 代码块、≥1 张 Markdown 表格、末尾 `## 参考资料` 用证据包内真实 URL）。
3. 若 `context.md` 里列出了「同 owner 已发布文章」，确保本文主叙事不与它们重叠。

### Step 3：运行 `finish` 发布并严格按 `next_action` 闭环

```bash
python3 skills/github-article-writer/scripts/run_daily.py finish --online-timeout 900
```

`finish` 内部依次执行：

（线上确认以文章页 HTTP 200 与 `category_online.tech_ascii.ok` 为最终判定标准；返回里的 `category_online.legacy_cn` 只是旧中文编码地址的辅助观测，Cloudflare Pages 边缘旧部署缓存过渡期内可能局部 404，不影响 `done` 结论，汇报时以 `/categories/tech/` 为专栏地址即可。）

1. 读取 `plan.json` 与已写好的 `draft.json`，**自动跳过当日已发布篇**，优先用无静态错误的草稿填满当日剩余额度（不足再用候补补位）。
2. 每篇静态质量门禁：结构/字数/关键词/禁词/链接白名单/版本白名单/git clone 目标/本机路径 → `check_ai_tone.py` AI 味门禁 → 仓库五维评分器（要求 ≥95，正常构造即 100/100）。
3. 仓库门禁：`frontmatter_lint.py` → `future-dates` → `check_no_local_paths.py`。
4. Hugo production 构建 + 真实 `<h2 id>` 自动校准目录 → 目标页 HTML 检查（`<h1>` 唯一、表格/代码块渲染数、全页 `#` 锚点零断链、`validate_article_end.validate_html` 文末门禁、分类页收录、`LinkChecker` 内部链接检查）。
   - 任何单篇在任何阶段失败：**只回滚该篇**（新文件删除、原文件恢复字节），继续尝试其它候选，绝不让坏文章留在 `content/` 或卡死同批好文章。
5. 所有通过篇目合成**一次原子 commit + push**（只 `git add` / `git commit --` 显式文件，正常走 pre-commit，push 前 `diff-tree` 范围闸 + 跨机远端去重复查 + 保护用户未推提交），随后轮询线上 URL。

### `finish` 输出的 `next_action` 处理表（严格遵守）

| `next_action` | 含义 | 你要做什么 |
| --- | --- | --- |
| `done` | 当日目标篇数已全部确认线上 200 并收录进分类页（或当日此前已发、本次幂等复核通过） | 汇报标题/URL/分数/commit，**立即结束**，不要再改稿或重跑 |
| `fix_and_rerun` | 草稿有未通过门禁项（`fix_targets` 给出具体 `draft_json` 与 `errors`） | 只修改对应 `draft_json` 修正列出的问题后**重跑同一条 `finish` 命令**；最多修订 **2 轮**。改不动可改做 `unwritten_backup_candidates` 里尚未写稿的候补 |
| `write_more_drafts_or_fix` | 当日已部分上线，还差篇数才到目标 | 为 `unwritten_backup_candidates` 里的候补写 `draft.json`（或修 `fix_targets`）后重跑 `finish` |
| `write_drafts_first` | `finish` 时磁盘上还没有任何 draft JSON | 回到 Step 2 按列出的候选写稿后再跑 `finish` |
| `wait_and_rerun_verify` | 本地已提交但尚未推送成功（`committed_not_pushed`），或已 push 未确认线上（`deployment_pending`） | 等约 30~90 秒后重跑同一条 `finish`（脚本先补推同一本地提交、或只续验原 slug，绝不新写文章或另造 commit） |
| `run_prepare_first` / `report_error_stop` | 找不到 plan 或发生 git 重叠保护/基础设施异常（`error` 里有 stage） | 前者先跑 `prepare`；后者如实汇报错误并停止，绝不手工绕过门禁或强推 |

### 退出码速查（`run_daily.py`）

- `0`：就绪（`ready`）、成功发布（`published`）、各类幂等正常跳过（`skipped_*`）、续验恢复（`resumed_*`）、已 push 待传播确认（`published_pending_deploy`）、状态查询。
- `2`：前置条件未满足（`no_plan_found` / `no_drafts_written`）→ 按提示先 `prepare` 或先写 draft。
- `3`：草稿全部未通过质量门禁（`rejected_*`）→ 按 `fix_targets` 修订或换候补后重跑 `finish`。
- `4`：候选池枯竭或证据不足（`no_fresh_candidates` / `evidence_insufficient` / `blocked_already_written`）→ 如实报告，不强写。
- `1`：基础设施/网络/Git/Hugo 异常 → 读取 JSON 里的 `stage`、`error` 与 `crash_log` 如实报告，**不要自己用 `git push --force` 或手工改 git 状态绕过**。

---

## 2. 单仓库模式（用户给一个 GitHub 链接要求写文章）

支持直接粘贴的链接形式：`https://github.com/owner/repo`、带 `tree/...` / `blob/...` / `issues` / `releases` 子路径链接（脚本传 `owner/repo` 即可），或纯 `owner/repo`。

```bash
# 1) 准备取证包与计划（若仓库已写过会安全拦截并告知已有文件路径）
python3 skills/github-article-writer/scripts/run_daily.py prepare --repo owner/repo

# 若该仓库已写过，而用户明确要求「重写/更新这篇」：加 --allow-update 原地更新原文件（URL 不变，绝不新建第二篇）
python3 skills/github-article-writer/scripts/run_daily.py prepare --repo owner/repo --allow-update --force
```

然后同每日模式 Step 2 / Step 3：读 `context_md` → 写 `draft_json` → 运行 `finish --date <prepare 返回的 run_date>`。

- 如果用户只要**本地草稿不想上线**：在 `finish` 上加 `--no-commit`（只做门禁与 Hugo 构建验证，文件留在 `content/` 供审阅，不做任何 git 操作）。
- 如果用户只要**文章正文输出在对话里**、不入库：读 `context.md` 后直接在回复里输出正文，不执行写 `content/` 或 git 操作。

---

## 3. 内容质量与文风契约（自动门禁保证底线，模型负责灵魂）

### 四维文风
**准确、专业、优雅、有品味**（与 `hugo-writer` 一致）：

1. **准确**：每个机制、参数、命令、文件路径、版本 tag 都能在证据包中指出来源。模型**不写 stars/forks 数字**（脚本用 API 实时数据生成带核对日期的「项目速览」表）；benchmark 必须说明「官方自报数据 + 测试条件 + 不能推出什么」，不吹成第三方实测。
2. **专业**：工程语言讲清「输入 → 处理 → 输出」与设计取舍；术语首次出现可用「中文（English）」；LICENSE 有限制（如 AGPL-3.0、SSPL、CC BY-NC 非商用）时必须在适用边界里提醒读者。
3. **优雅**：段落长短有节奏（每段 3~8 行），用表格做分层/对比，用真实代码块做最小示例，允许最多 1 张简单 mermaid 图（节点标签全用双引号）。标题直接给判断或机制名（如 `## 为什么把调度器和执行器拆开`），不用机械的「优势」「劣势」凑结构。
4. **有品味**：不逐条翻译 README feature list，不写「随着 AI 快速发展」开头，不写空泛的「未来可期」「能力闭环」。敢于写「什么时候**别**用它」——明确的适用边界比吹捧更有价值。

### 文章形态路由
先选 1 个主形态（`原理拆解` / `快速上手` / `源码分析` / `项目导读` / `实验性评估`），主线规则详见 [references/article-shapes.md](references/article-shapes.md)；深度架构与 benchmark 类文章可参考 [../cn-doc-writer/references/blog-deep-dive.md](../cn-doc-writer/references/blog-deep-dive.md)（相对本 SKILL 所在目录的路径）。

### 与 02:00 公众号草稿自动化的无缝衔接
每天 02:00 已有独立定时任务从 `content/posts/tech/` 按 `date` 倒序挑选未发文章做事实复核并发微信公众号草稿。本 skill 产出的文章天然适配它：
- `date` 为真实发布时间（-5 分钟）且当天排在最新，`draft: false`，无 `hiddenFromHomePage`（能上首页「最新技术笔记」）；
- 正文**零 Hugo shortcode（`{{<`）**（02:00 任务会跳过含 shortcode 的文章）；
- 目录锚点经构建后 HTML `id` 实测零断链；`description` 50~100 字（远低于公众号 120 字上限，无需再压缩）。

---

## 4. 绝对禁止（红线）

- 禁止直接手工改 `content/posts/tech/` 来绕过 `finish` 的质量门禁或幂等台账（每日/单仓自动任务中）。
- 禁止 `git add -A`、`git add .`、`git commit -a`、`git commit --no-verify`、`git push --force`、`git reset --hard`、`git checkout -- <非本次文件>`。
- 禁止清理或提交工作区里与本任务无关的未提交改动（02:00 公众号自动化的改稿、`prompts/01-cover.md`、用户正在写的文章等）。
- 禁止伪造 stars/forks、版本号、安装命令、CLI 参数、配置文件键名、benchmark 结论或文档链接（证据包里查不到的 URL 一律不写）。
- 禁止把内部运行痕迹写进正文：本机路径、`state/`、`ledger`、`source_key`、评分分数、`context.md`、「由定时任务生成」「AI 撰写说明」。
- 禁止在 `finish` 报 `deployment_pending` / 超时时手动另选 repo 重跑 `prepare --force` 或手工新建文章。

---

## 5. 参考文件与排障索引

| 需求 | 位置 |
| --- | --- |
| 文章形态路由细则 | [references/article-shapes.md](references/article-shapes.md) |
| Frontmatter 字段与样例（解释脚本生成逻辑） | [references/frontmatter-template.md](references/frontmatter-template.md) |
| Trending 选题、去重、防重复铁律（含已废止旧规则清单） | [references/trending-iron-laws.md](references/trending-iron-laws.md) |
| 状态、台账 `ledger.json`、日志与排障命令 | [references/state-and-reporting.md](references/state-and-reporting.md) |
| 中文写作与 AI 味检查器 | `../cn-doc-writer/SKILL.md`、`../cn-doc-writer/scripts/check_ai_tone.py` |
| Hugo 站点元数据规范 | `../hugo-writer/SKILL.md` |
| 全部离线单元测试（35 个用例） | `python3 skills/github-article-writer/scripts/test_github_writer.py` |
