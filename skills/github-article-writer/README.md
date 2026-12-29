# github-article-writer

> 面向 GitHub 趋势榜与单个开源仓库的中文技术文章工作流 — **v2.0.0**

## 一句话介绍

每天自动从 GitHub Trending（daily / weekly / monthly，候选不足时补语言榜与 Search API）筛选排名靠前、社区热度真实、未写过的开源项目，基于仓库一手证据写成高质量中文技术文章，经严格门禁与 Hugo 隔离构建后幂等发布到 **txtmix.com「技术笔记」** 专栏。

同时支持用户丢来一个 GitHub 链接（或 `owner/repo`）随时写一篇技术笔记；该仓库已有文章时绝不另建重复页，可显式选择原地更新原文。

## v2.0 的核心变化（相对 v1.2 的大幅升级）

v1.2 时代 skill 只有 Markdown 文档，执行完全绑定在已废弃的 OpenClaw cron（`/Users/damon/...`）、飞书投递与手工脚本拼接上，造成 12 月长期停更、152 个仓库重复发文（最多一仓 3 篇）等问题。

v2.0 把**所有机械步骤收归脚本**，模型只负责读证据写文章、按 `next_action` 闭环：

| 维度 | v2.0 实现 |
| --- | --- |
| 运行载体 | WorkBuddy 原生定时任务（每天 03:00）+ `scripts/run_daily.py` 自包含管线 |
| 选题筛选 | 三榜 DOM 解析（HTMLParser，不依赖 `Box-row` class）+ 防枯竭补充源 + GraphQL 批量实时元数据；硬过滤归档/fork/低星/不活跃/疑似刷量；跨榜广度 + 增长动能 + fork 真实使用比 + 维护新鲜度评分，同批次 owner 分散 |
| 防重复 | 五层锚点：`node_id`（跨改名/迁移永久不变）+ 规范后 `github_repo` + `source_key` + `ledger.json` + 全库多目录扫描与空字段正文兜底 + 草稿/活跃 plan 预留；`push` 前对齐 `origin/main` 再查一次远端去重 |
| 幂等与并发 | 当日台账已发布直接跳过；`deployment_pending`（已 push 线上未确认）只续验原 slug 绝不重发；原子锁（`O_EXCL` + PID 存活 + 心跳过期）；slug 与文件名在 `plan.json` 固定，重试不漂移；与 `HEAD` 字节一致跳过 commit |
| 文章质量 | 5 种文章主形态路由；`context.md` 自包含证据包（元数据 + README + 目录树 + 包清单 + Release + 提交 + 文档 + 写作契约）；反幻觉门禁（外链必须在证据 URL 内、版本 tag 必须在证据中、`git clone` 必须匹配）；AI 味门禁 + 五维评分 ≥95（构造目标 100） |
| 发布安全 | frontmatter 全由脚本生成；目录自动生成并用构建后 HTML `id` 校准；只回滚失败单篇；`git commit` 严格限定显式文件 + `diff-tree` 范围复核 + pre-commit 正常执行（保护 02:00 公众号自动化的脏改稿）；线上轮询「文章页 HTTP 200 + 分类页收录」双确认 |
| 可观测性 | 全程 JSON 输出与明确 `next_action`；`status` 子命令随时查看；`state/github-article-writer/` 下记录 `ledger.json`、`discovery.json`（含每个得分拆解和丢弃原因）、`report.md`、`events.jsonl`、`runs.jsonl` |

## 快速上手

### 每日 Trending（定时任务与手动补跑同一条命令）

```bash
python3 skills/github-article-writer/scripts/run_daily.py prepare --count 2
# 按返回的 candidates 依次读 context_md，把草稿 JSON 写到各自 draft_json
python3 skills/github-article-writer/scripts/run_daily.py finish
```

### 单仓库

```bash
python3 skills/github-article-writer/scripts/run_daily.py prepare --repo owner/repo
# 读生成的 context_md，写 draft.json
python3 skills/github-article-writer/scripts/run_daily.py finish --date <run_date>
```

### 状态查询与测试

```bash
python3 skills/github-article-writer/scripts/run_daily.py status
python3 skills/github-article-writer/scripts/test_github_writer.py
```

完整工作流、`next_action` 状态机与排障表见 [SKILL.md](SKILL.md)。

## 文件结构

```text
github-article-writer/
├── SKILL.md                           # 主工作流（v2.0）
├── README.md                          # 本说明
├── CHANGELOG.md                       # 变更记录
├── skill.json                         # Skill 元数据
├── scripts/                           # 自包含执行脚本（纯 stdlib 运行时 + gh/curl/hugo）
│   ├── common.py                      # 路径/时间/curl/gh GraphQL/JSON 原子写/轻量 FM 解析
│   ├── contract.py                    # 写作契约单一事实源（门禁与 context.md 共用）
│   ├── dedup.py                       # 多锚点去重索引（全库 + ledger + node_id + slug）
│   ├── discover.py                    # 多源 Trending 发现、硬过滤、评分、多样性选择
│   ├── evidence.py                    # 深度取证包与 context.md 生成、单仓库元数据获取
│   ├── publish.py                     # 质量门禁、组装、Hugo 隔离验证、安全 git 与线上核验
│   ├── run_daily.py                   # 统一调度器（prepare / finish / status + 锁与幂等）
│   └── test_github_writer.py          # 22 个离线单元测试
└── references/
    ├── article-shapes.md              # 文章主形态路由规则
    ├── frontmatter-template.md        # v2.0 Frontmatter 契约（脚本生成）
    ├── trending-iron-laws.md          # v2.0 选题/去重/防重复铁律（含旧规则废止说明）
    └── state-and-reporting.md         # 状态、台账与日志说明
```

## 许可证

内部使用。
