---
title: "Claude Code Action：把 Claude 变成 GitHub 仓库的自动化协作者"
date: 2026-10-01T03:20:00+08:00
lastmod: 2026-12-17T02:00:00+08:00
slug: "claude-code-action-github-actions-automation-guide"
github_repo: "anthropics/claude-code-action"
source_key: "gh:anthropics/claude-code-action"
description: "Claude Code Action 是 Anthropic 官方的 GitHub Action，把 Claude Code 接入 PR 与 Issue 工作流：自动代码审查、问题回复、简单修复与新功能实现。本文讲解工作原理、最小配置、触发方式、权限边界与典型自动化场景。"
draft: false
categories: ["技术笔记"]
topics: ["coding-agent"]
tags: ["Claude Code", "GitHub Actions", "CI/CD", "AI 编程", "代码审查"]
---

# Claude Code Action：把 Claude 变成 GitHub 仓库的自动化协作者

Claude Code 在终端里很强大，但它默认只在开发者主动召唤时工作。Claude Code Action 要解决的问题是：**当 PR 更新、Issue 被指派、有人在评论区 @ 机器人时，让 Claude 自动出现在 GitHub 工作流里**——审代码、回答问题、甚至直接改代码提交 PR。

这个项目是 Anthropic 官方维护的 GitHub Action（TypeScript 实现，MIT 许可，约 1.03 万 stars），底层是官方的 `claude-code-base-action`，通过 Claude Agent SDK（`@anthropic-ai/claude-agent-sdk`）驱动 Claude Code。它不是把终端工具搬上网页，而是把"AI 编程助手"变成"仓库的常驻协作者"。本文基于仓库 README、官方文档与 v1.0 源码，讲清楚它能做什么、怎么接入、边界在哪。

目录

- [一、学习目标](#一学习目标)
- [二、它解决什么问题](#二它解决什么问题)
- [三、最小接入](#三最小接入)
- [四、两种执行模式，三种能力](#四两种执行模式三种能力)
- [五、典型自动化场景](#五典型自动化场景)
- [六、为什么把权限边界设计得这么细](#六为什么把权限边界设计得这么细)
- [七、安全边界：它不能做什么](#七安全边界它不能做什么)
- [八、认证方式与适用判断](#八认证方式与适用判断)
- [九、常见问题 FAQ](#九常见问题-faq)
- [十、常见错误排查](#十常见错误排查)
- [十一、自测题](#十一自测题)
- [十二、进阶方向](#十二进阶方向)
- [十三、快速决策表](#十三快速决策表)
- [参考资料](#参考资料)

## 一、学习目标

读完本文，你应该能够：

- 说清楚 Claude Code Action 的触发机制，以及 tag 模式与 agent 模式的区别。
- 用最短的 workflow 把 Claude 接进 PR 与 Issue 流程，并知道每个权限位为什么需要。
- 判断自己的仓库适不适合接入，识别它刻意不做的事（正式 review、批准 PR、跨仓库推送）。
- 配置结构化输出、进度跟踪与内联评论分类，避开常见的保存与权限坑。

## 二、它解决什么问题

终端里的 Claude Code 是"人驱动"的：你敲命令，它执行。仓库协作场景则反过来——事件驱动：`issue_comment` 创建了、PR 更新了、Issue 被指派了，AI 应该自己判断要不要介入。

Claude Code Action 的核心机制是**智能模式检测**：不需要配置"这个事件走 review 模式、那个事件走 implement 模式"，Action 根据工作流上下文自动选择执行方式。评论里被 @ 就响应提问，Issue 被指派就去实现需求，workflow 里给了 `prompt` 就按指令执行自动化任务。

这套设计把"谁来调用 AI"从开发者手里转交给 GitHub 事件总线。你需要决定的不再是"什么时候打开终端"，而是"哪些事件值得让 AI 介入、给它多大权限"——后者才是工程上真正需要审慎的部分。

## 三、最小接入

最省事的安装方式不是手写 workflow，而是在终端里打开 Claude Code 执行：

```bash
claude
# 然后运行
/install-github-app
```

该命令会引导你完成 GitHub App 安装与 secrets 配置（需要仓库管理员权限）。这种方式只覆盖 Anthropic 直连 API 用户；用 Bedrock、Vertex AI、Foundry 的团队走 `docs/cloud-providers.md` 的云厂商路径。

手写 workflow 同样简单。新建 `.github/workflows/claude.yml`：

```yaml
name: Claude Assistant
on:
  issue_comment:
    types: [created]
  pull_request_review_comment:
    types: [created]
  issues:
    types: [opened, assigned, labeled]
  pull_request_review:
    types: [submitted]

jobs:
  claude-response:
    runs-on: ubuntu-latest
    steps:
      - uses: anthropics/claude-code-action@v1
        with:
          anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}
```

这一段就够让 Claude 在评论触发时（默认触发词 `@claude`）回答问题、审查代码。官方 `examples/claude.yml` 的完整版多两样东西：一个 `if` 条件（评论内容包含触发词才运行 job，省掉无关评论的 runner 开销）和显式的 `permissions:` 块（`contents`/`pull-requests`/`issues` 的 `write` 加 `id-token: write`）——上生产建议照完整版抄。

几个关键输入（`action.yml` 目前共 41 个，完整清单见"参考资料"）：

| 输入 | 作用 |
|------|------|
| `anthropic_api_key` | Anthropic 直连 API 密钥（或换 OAuth token / 工作负载身份联邦） |
| `prompt` | 自动化任务的指令模板，可用 `${{ github.event.* }}` 注入上下文 |
| `claude_args` | 透传给 Claude CLI 的参数，如 `--max-turns 10 --model opus` |
| `trigger_phrase` | 评论触发词，默认 `@claude` |
| `assignee_trigger` / `label_trigger` | Issue 被指派给特定用户、或被打上特定 label 时触发 |
| `track_progress` | 默认 `false`。置为 `true` 强制 tag 模式，生成带勾选清单的跟踪评论 |
| `additional_permissions` | 额外权限，如 `actions: read` 让 Claude 读 CI 运行结果 |
| `use_bedrock` / `use_vertex` / `use_foundry` | 切换云厂商认证（OIDC，无需静态密钥） |

模型用别名还是全名，值得单独说一句。`--model opus` 这类别名会随时间指向该厂商最新的 Opus 版本，省去跟进版本号；要锁死版本可写全名，例如 `--model claude-opus-4-1-20250805`。官方示例里还常见 `claude-4-0-sonnet-20250805` 这样的旧全名，照抄前先确认它是否仍在你账户的可用模型列表里——别名是更稳的默认选择。

## 四、两种执行模式，三种能力

v1.0 废弃了旧的 `mode` 参数，改为自动检测。源码里（`src/modes/detector.ts`）模式只有两档：

- **tag 模式**：评论或 Issue 里出现触发词（或触发 label、指派）时进入。Claude 用一条置顶评论交付结果，边干边更新进度勾选清单——这是跟用户对话的形态。
- **agent 模式**：workflow 里显式给了 `prompt` 时进入，为自动化任务设计。默认不建跟踪评论（官方说是为了降噪），要进度可视化就开 `track_progress`。

两档之上是三种能力：**交互问答**（回答代码、架构、编程问题）、**代码审查**（分析 PR 变更、给改进建议、支持内联评论，还能生成"Fix this"链接让开发者一键把问题带回终端修复）、**代码实现**（简单修复、重构，甚至新功能）。

README 还单独列出一项**结构化输出**：在 `claude_args` 里给 `--json-schema`，Claude 的回复会变成校验过的 JSON，并通过 Action 的 `structured_output` 输出暴露给后续步骤（`fromJSON(steps.<id>.outputs.structured_output).field_name`）。做自动化编排时，这比解析自然语言可靠得多。

分支处理有明确规则：从 Issue 触发永远新建分支；从打开的 PR 触发直接推送到该 PR 分支；从已关闭的 PR 触发则新建分支（原分支已不可推送）。分支名默认形如 `claude/issue-<编号>-<时间戳>`，可用 `branch_prefix` 改前缀、用 `branch_name_template` 改整体模板（支持 `{{prefix}}`、`{{entityNumber}}`、`{{timestamp}}`、`{{sha}}`、`{{label}}`、`{{description}}` 等变量）。实现完成后回链一个预填好的 PR 创建页。

## 五、典型自动化场景

仓库官方 Solutions Guide 提供了 9 类可直接套用的模式，最实用的几个：

**自动 PR 审查**——PR 打开或更新时触发，Claude 分析代码质量、潜在 bug、安全隐患与性能问题，用 `gh pr comment` 输出总评，用 `mcp__github_inline_comment__create_inline_comment` 标注具体代码行：

```yaml
on:
  pull_request:
    types: [opened, synchronize]
jobs:
  review:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pull-requests: write
      id-token: write
    steps:
      - uses: actions/checkout@v6
        with: { fetch-depth: 1 }
      - uses: anthropics/claude-code-action@v1
        with:
          anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}
          prompt: |
            REPO: ${{ github.repository }}
            PR NUMBER: ${{ github.event.pull_request.number }}
            请审查此 PR：代码质量、潜在 bug、安全隐患、性能。
            用 gh pr comment 输出总评，用 inline comment（confirmed: true）标注具体问题。
            只发 GitHub 评论，不要把审查结论当消息输出。
          claude_args: |
            --allowedTools "mcp__github_inline_comment__create_inline_comment,Bash(gh pr comment:*),Bash(gh pr diff:*),Bash(gh pr view:*)"
```

这个例子基本照搬官方 `docs/solutions.md` 的基础版。`confirmed: true` 不是装饰：`classify_inline_comments`（默认 `true`）会把不带它的内联评论先缓存，等会话结束后分类，滤掉子代理跑出来的测试性评论再决定发不发。想让所有内联评论立即上屏，把它设为 `'false'`。

**Issue 自动分类打标**——新 Issue 打开时按内容自动打 label、指派负责人，省掉人工 triage。

**定时仓库巡检**——用 `schedule` 触发，让 Claude 定期检查依赖、README 与 CI 健康度，把发现写成 Issue。想让它看懂 CI 挂没挂，记得加 `additional_permissions: "actions: read"`。

**文档同步**——API 变更后自动更新对应文档段落。

**路径限定审查**——只在关键目录（如 `src/core/`）变更时触发，避免无关 PR 消耗 token。官方 Solutions Guide 里还有外部贡献者审查、自定义审查清单、OWASP 导向的安全审查与 DIY 进度跟踪等模式。

## 六、为什么把权限边界设计得这么细

第一次读限制清单容易觉得束手束脚：不能提交正式 review、不能批准 PR、默认权限模式还带一层安全审查。这些不是功能缺失，而是把"AI 生成内容"与"人类承担责任的操作"做了切分。

PR review 对象和批准按钮在 GitHub 语义里带有身份与法律效力——它们代表某个有写权限的人正式表态。让机器人代按，等于把责任主体模糊化。所以 Action 只允许 Claude 发评论：评论是建议，不是裁决；人依然要在 UI 上点 Approve。

git 写操作同理。推送 commit 是"把改动交给 CI 和同事"，尚可接受；merge、rebase 会改写共享历史，一旦自动化出错，恢复成本远高于收益。官方把这些禁令写进系统提示词，即使你在 `--allowedTools` 里放行了对应工具，Claude 也会拒绝执行并解释原因。

权限模式也体现了这层考虑。Action 默认跑在 **auto 模式**：工作区内的读取与文件编辑无需询问，未被 allow 规则覆盖的调用走一遍安全审查；窄规则（如 `Bash(npm test)`）会跳过审查，宽规则（`Bash(*)`、包管理器命令）在该模式下反而被忽略。要回到"早期默认"的保守行为，用 `claude_args: --permission-mode acceptEdits`——编辑放行，其余未覆盖的调用直接拒绝。

## 七、安全边界：它不能做什么

官方 Capabilities & Limitations 文档明确列出了能力上限，这些限制本身就是安全设计：

- **不能提交正式的 PR Review**（GitHub 的 review 对象），只能发评论
- **不能批准 PR**——这是刻意的安全约束
- **只能更新自己的初始评论**，不能到处发多条评论（要单条聚合可用 `use_sticky_comment`）
- **不能无审查地执行任意 Bash 命令**——auto 模式下未覆盖的调用需过安全审查；用 `--permission-mode acceptEdits` 则直接拒绝
- **不能做 merge、rebase 等 git 写操作**——这条禁令写死在系统提示词里，哪怕你用 `--allowedTools "Bash(git rebase:*)"` 放行了工具，Claude 也会拒绝执行并解释原因
- **不能改动 workflow 与受保护配置**——GitHub App 没有 workflow 写权限；对 PR 里的 `settings`、`plugin_marketplaces`、`--mcp-config` 等配置文件，Action 会从基线分支取回可信版本，Claude 无法编辑这些路径
- **作用域被限制在触发它的仓库内**——App token 沙箱在当前仓库，不能推别的仓库（公开仓库可以配置只读访问）

触发侧同样有门槛：只有对仓库有 **write 权限**的用户能触发 Claude；bot 默认全部禁止，`allowed_bots` 控制放行谁（公开仓库若设 `'*'`，外部 App 可能借机调用——官方安全文档专门警告过这一点）；`allowed_non_write_users` 可以豁免无写权限的用户，官方在输入表里直接标了 **RISKY**：它只在提供自定义 `github_token` 时生效，且官方要求配 workflow 自动生成的 `${{ secrets.GITHUB_TOKEN }}`（随 job 过期），不要用长期有效的 PAT——并提示此时 Claude 会对子进程环境做尽力而为的密钥清除，Linux 上有 bubblewrap 时还会加 PID 命名空间隔离。风险降低了，但没有消除。

还有两条 2026 年的新默认值得注意：

- **`allow_fork_prs` 默认已改为 `false`**。依赖浮动标签（`@v1`、`@main`）的工作流会自动吃到新默认：来自 fork 的 PR 被跳过，且跳过时步骤仍算成功——这意味着一个"必需检查"可能在 Claude 根本没跑的情况下通过。确实需要审查 fork PR 的团队要显式设 `allow_fork_prs: "true"`。
- **未信任 PR 的命令限制默认开启**：当 PR 作者无写权限时，Action 拒绝执行包管理器、测试运行器、解释器与 shell 等会运行仓库代码的命令，即使 `claude_args` 放行了也不行。`restrict_untrusted_prs: false` 可关闭，但那等于让来自外部的代码在持有密钥的 job 里执行。

## 八、认证方式与适用判断

认证按团队基础设施选：Anthropic 直连 API 用密钥，或者用 **Workload Identity Federation（WIF）**——拿 GitHub OIDC token 换短时效的 Anthropic access token，免创建、存储、轮换静态密钥；工作流必须给 `id-token: write`，OIDC audience 默认是 `https://api.anthropic.com`。AWS 团队用 Bedrock + OIDC；Google 团队用 Vertex AI + OIDC；微软生态用 Foundry。

**适合接入的场景**：团队 PR 审查流程明确、Issue triage 人力成本高、希望把"改个小问题"这类机械任务交给 AI 的仓库。

**暂不适合的场景**：对审查结论有强合规要求的项目（AI 不产生正式 review 对象）；需要 AI 操作多仓库或复杂 git 流程的编排；以及——官方文档明确标注它仍在 beta，功能和 API 可能变动，生产环境要盯 release 节奏（截至 2026-12-16 最新为 v1.0.298，发布于 12-12，项目基本保持每日发版）。

## 九、常见问题 FAQ

**Q：Claude 没有响应我的 @claude 评论？**
先确认评论者对仓库有写权限、评论确实包含触发词（默认 `@claude`），以及 workflow 的 `if` 条件是否把该事件过滤掉了。bot 触发的话还要检查 `allowed_bots`。

**Q：它能像同事一样点 Approve 吗？**
不能，这是刻意的安全约束。它只能发评论和内联标注，批准仍需人来做。

**Q：默认模型是什么，怎么换？**
默认由账户与 provider 决定，用 `claude_args: --model opus`（或 `sonnet`、`haiku`）切换别名，写全名可锁定版本。

**Q：怎么在自动化里拿到结构化结果？**
在 `claude_args` 传 `--json-schema`，然后从 `steps.<id>.outputs.structured_output` 用 `fromJSON()` 解析。

**Q：为什么 fork PR 上没有跑 Claude，检查还显示通过？**
`allow_fork_prs` 默认 `false`，跳过时 Action 步骤仍返回成功。需要覆盖 fork PR 就显式开 `true`，并留意 `pr-N` 分支上会带入贡献者的提交。

**Q：能让它读 CI 失败日志吗？**
加 `additional_permissions: "actions: read"`，Claude 就能查看 PR 上的 workflow run、job 日志与测试结果。

## 十、常见错误排查

1. **保存草稿/工作流报权限不足**：检查 `permissions:` 块是否给了 `contents`、`pull-requests`、`issues` 的 `write`，以及 `id-token: write`。缺 `id-token: write` 会让 OIDC 与联邦认证直接失败。
2. **PR 审查没有内联标注**：内联评论必须带 `confirmed: true`，否则会被 `classify_inline_comments` 缓存分类；同时确认 `--allowedTools` 里放行了 `mcp__github_inline_comment__create_inline_comment`。
3. **Bash 命令被拒**：auto 模式下宽规则被忽略。改用窄规则（如 `Bash(gh pr view:*)`），或显式切到 `--permission-mode acceptEdits` / `bypassPermissions`（后者会打印警告）。
4. **fork PR 行为异常**：先看 `allow_fork_prs` 是否为 `true`；涉及凭据的 `pull_request_target`、`workflow_run` 事件要格外小心 checkout 的是哪一份代码。
5. **模型报不支持**：别名指向的版本可能要求较新的 Claude Code；写全名锁定版本，或更新到官方支持的模型 ID。

## 十一、自测题

不看前文，试着回答：

1. tag 模式与 agent 模式分别由什么触发？默认哪一个会建跟踪评论？
2. 为什么 Action 不允许 Claude 批准 PR？
3. 想让 Claude 读取 CI 结果，需要加哪个输入和哪个权限位？
4. `allowed_non_write_users` 为什么被标为 RISKY？必须用什么样的 token？
5. 如何在自动化流程里拿到可解析的 JSON 输出？

参考答案：（1）评论/指派/label 进 tag 模式，workflow 给 `prompt` 进 agent 模式；默认 agent 模式不建跟踪评论。（2）review 与批准带身份和责任语义，刻意留给人。（3）`additional_permissions: "actions: read"` 加 `id-token: write`。（4）它绕过写权限门槛，只在提供 `github_token` 时生效且要求随 job 过期的 `GITHUB_TOKEN`，不可用静态 PAT。（5）`claude_args` 传 `--json-schema`，读 `structured_output` 输出。

## 十二、进阶方向

- **工作负载身份联邦**：完全去掉静态 API key，用 GitHub OIDC 换短时效 Anthropic token，见 `docs/setup.md`。
- **自定义 GitHub App**：需要更细的 token 作用域或私有部署时，走 `docs/setup.md` 的手动配置路径。
- **MCP 服务器与自定义工具**：通过 `settings` 与 `claude_args: --mcp-config` 接入团队内部系统，见 `docs/configuration.md`。
- **提交签名**：`use_commit_signing` 配合 `ssh_signing_key` 给 Claude 的提交加签名，满足审计要求。
- **插件与规则集**：`plugins` / `plugin_marketplaces` 输入可加载团队共享的 Claude Code 插件。

## 十三、快速决策表

| 问题 | 答案 |
|------|------|
| 用什么触发 | 评论 @ 机器人 / Issue 指派 / label / 定时 / 自动化 prompt |
| 最小改动接入 | `claude` 里跑 `/install-github-app`，或贴一段 20 行 workflow |
| 审查结论以什么形式落 | 评论 + 内联标注，不是正式 review |
| 想要进度可视化 | `track_progress: true`，置顶评论带勾选清单 |
| 密钥怎么管 | 直连 API 密钥，或 OIDC 联邦免静态密钥 |
| 官方定位 | 通用型 Action，beta 阶段，文档齐全，发版频繁 |

一句话判断：如果你的仓库已经接受"AI 辅助代码审查"这个工作方式，Claude Code Action 是当前把 Claude Code 接进 GitHub 协作流的最短路径——官方维护、事件驱动、权限边界清楚。如果团队连人工 review 流程都还没跑顺，先别急着上 AI 审查，它放大的是已有流程，而不是替代流程。

## 参考资料

- 仓库与 README：https://github.com/anthropics/claude-code-action
- 输入与输出完整清单（action.yml）：https://github.com/anthropics/claude-code-action/blob/main/action.yml
- 解决方案与用例：https://github.com/anthropics/claude-code-action/blob/main/docs/solutions.md
- 能力与限制：https://github.com/anthropics/claude-code-action/blob/main/docs/capabilities-and-limitations.md
- 安全与权限：https://github.com/anthropics/claude-code-action/blob/main/docs/security.md
- 认证与联邦：https://github.com/anthropics/claude-code-action/blob/main/docs/setup.md
- 权限模式：https://github.com/anthropics/claude-code-action/blob/main/docs/usage.md
- Claude Code 模型配置：https://code.claude.com/docs/en/model-config
