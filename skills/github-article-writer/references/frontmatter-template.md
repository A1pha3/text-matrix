# Hugo Frontmatter 契约（v2.0：全部由脚本生成，禁止模型手写 YAML）

> **v2.0 核心变化**：模型只输出 `draft.json`（`title` / `description` / `tags` / `topics` / `shape` / `lead` / `body`）。
> Frontmatter 由 `scripts/publish.py` 的 `render_frontmatter()` 统一拼装并用 JSON 规则转义双引号字符串。
> 这样彻底消灭了手写 YAML 的内嵌裸引号（`yaml: did not find expected key`）、冒号解析漂移、漏填 `source_key` 等问题。

## 1. 最终落盘样例（通过全部门禁后）

```yaml
---
title: "示例项目：把配置覆盖顺序写进类型系统的运行时"
date: "2026-12-30T02:55:00+08:00"
slug: "example-runtime-config-precedence"
github_repo: "Acme/example-runtime"
github_repo_id: "R_kgDOExampleId"
source_key: "gh:Acme/example-runtime"
description: "这是一段 50 到 100 字之间的纯文本摘要，说明项目定位、核心机制与适合人群，不含任何 Markdown 格式符号。"
draft: false
categories: ["技术笔记"]
tags: ["Python", "配置管理", "运行时"]
---
```

若 `topics` 非空（只能是 `ai-agent` / `coding-agent` / `open-source-ai-tools` 之一，最多 1 个），脚本在 `categories` 后追加一行：
`topics: ["ai-agent"]`；若为空则**完全不输出 `topics` 键**（`footer.html` 会自动回退到分类入口，满足 `context_link_count == 1`）。

## 2. 字段契约对照表

| 字段 | 生成方 | 硬约束与原因 |
| --- | --- | --- |
| `title` | 模型给内容、脚本加引号 | 10~60 字符，含官方项目名（大小写一致），`<项目名>：<具体机制/命题>`，禁标题党词 |
| `date` | 脚本 | 首次写入时 = 当前北京时间 **-5 分钟**，格式 `"YYYY-MM-DDTHH:MM:SS+08:00"` 且**带双引号**；重试修订时保留首次 date；绝不为未来时间（否则 Hugo 不构建、`future-dates` 门禁失败） |
| `slug` | 脚本 | 小写英文连字符，全库唯一（含其他目录 slug、文件名、`static/_redirects` 历史 301 源），绝不等于 `index`；`plan.json` 固定后重试不改，保证文件名与 URL 恒定 |
| `github_repo` | 脚本（GraphQL `nameWithOwner`） | 大小写与 GitHub 当前规范名完全一致（自动跟随改名/迁移后的规范名）；`frontmatter_lint.py` 强制校验 |
| `github_repo_id` | 脚本（GraphQL `id` / node_id） | 形如 `R_kgDO...`，跨改名/跨 owner 迁移永久不变，去重的终极身份锚点 |
| `source_key` | 脚本 | 固定 `"gh:" + github_repo`；`frontmatter_lint.py` 校验与 `github_repo` 完全一致，不一致报 fatal |
| `description` | 模型给内容、脚本校验长度 | 50~100 字符，纯文本（无链接/加粗/反引号/换行），不以 `，` `、` `：` 等半句标点结尾 |
| `draft` | 脚本 | 正式发布一律 `false`（脚本在写盘前已完成静态质量门禁、AI 味门禁与五维评分 ≥95 预检，写盘后再过 Hugo 构建与 HTML 门禁；不合格直接回滚，不让半成品留在 `content/`） |
| `categories` | 脚本 | 恒为单行 `["技术笔记"]`，不多不少 |
| `tags` | 模型给候选、脚本过滤校验 | 2~5 个具体名词，单行内联数组；禁空泛词（技术、开源、工具、教程、指南、笔记、软件、开发 等） |
| `topics` | 模型可选 + 脚本关键词兜底 | 只从 `data/topics.yaml` 已登记的 `ai-agent` / `coding-agent` / `open-source-ai-tools` 取 0~1 个；填未登记值会让 `footer.html` `errorf` **卡死全站 Hugo 构建**，所以脚本强校验 |
| `weight` / `hiddenFromHomePage` | 不输出 | `weight` 会导致旧文霸榜（Hugo 排序 `weight > date > linktitle`）；`hiddenFromHomePage` 会挡住首页「最新技术笔记」策展 |

## 3. 模型最容易犯的、已被脚本根除的错误

- ❌ 自己写 `date: 2026-12-29T03:00:00+08:00`（未加引号，或手算成了未来时间）→ 脚本统一生成且带引号，写盘前二次校验 `< now`。
- ❌ `source_key: "gh:owner/lower-repo"` 与 `github_repo: "Owner/Repo"` 大小写不一致 → 脚本同源拼出。
- ❌ `body` 里又包一层 `---` frontmatter 或 `# H1` → `clean_body_markdown` 自动剥掉首层 frontmatter 与首行 H1，后续再出现 H1 直接打回。
- ❌ 手写 `[标题](#锚点)` 目录、锚点与 Hugo slug 算法对不上 → 目录由脚本生成，并在 Hugo 构建后用真实 `<h2 id=...>` 校准，同时 `LinkChecker` 检查全页 `#` 锚点零断链。
