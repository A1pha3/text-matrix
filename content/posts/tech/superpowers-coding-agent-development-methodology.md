---
title: "Superpowers：把工程纪律编译进 Coding Agent 决策链的技能框架"
date: "2026-05-20T15:52:00+08:00"
lastmod: "2026-10-06T00:00:00+08:00"
slug: "superpowers-coding-agent-development-methodology"
github_repo: "obra/superpowers"
source_key: "gh:obra/superpowers"
description: "Superpowers 是 Jesse Vincent 与 Prime Radiant 维护的技能框架加软件开发方法论，以插件形式装进 Claude Code、Codex、Cursor 等 16 种 Coding Agent：7 步工作流、15 个自动触发的技能，让 Agent 写代码前先问需求、拆小步、写可验证的测试。本文对照 2026-10-06 的 GitHub API 读数与仓库 README 逐条核查。"
draft: false
categories: ["技术笔记"]
topics: ["coding-agent"]
tags: ["AI Coding Agent", "Superpowers", "TDD", "Claude Code"]
relatedPosts: ["/posts/tech/superpowers-agentic-skills-framework/"]
---

# Superpowers：把工程纪律编译进 Coding Agent 决策链的技能框架

Superpowers 解决的不是「让 Agent 多写一点」，而是「让 Agent 在写代码之前先停下来」。它把一套完整的工程纪律——先问需求、再出设计、拆小步、每步验证、做完审查——编译进 Agent 的决策链：技能自动触发，流程没走完就不往下走。Claude Code、Codex、Cursor 等 16 种 harness（承载 Agent 的宿主工具）都能挂上它。

2025 年 10 月 9 日，Anthropic 发布 Claude Code 插件系统；同一天，Jesse Vincent 发了 Superpowers 的[发布说明](https://blog.fsck.com/2025/10/09/superpowers/)，GitHub 仓库也创建于当天。到 2026 年 10 月，这个仓库已有约 29.6 万 star、2.6 万 fork（GitHub API，2026-10-06 时点），MIT 许可，由 Jesse Vincent 和 Prime Radiant 团队维护。Claude Code、Codex、Grok 的官方插件市场都收录了它。

## 它解决什么问题：为什么直接写代码是错的

大多数 Coding Agent 的行为模式是一条直线：收到指令，开始写代码。一个没有约束的 Agent 会同时暴露三个问题。

**意图偏差。** 你说「帮我做一个用户认证系统」，Agent 的理解和你想要的可能完全不同，但它不会停下来确认——它已经在写了。等你发现方向不对时，Agent 已经写了上千行代码。

**零测试防护。** 每写一个功能，Agent 不会验证它是否破坏了已有功能。今天修好的 Bug，明天可能被另一个修改悄悄覆盖，而且没有任何测试会报警。

**架构漂移。** Agent 没有「设计」的概念，只在当前文件的上下文里做局部最优选择，而局部最优的叠加往往就是全局灾难。

Claude、GPT-5 在代码生成上的能力已经足够强，缺的是工程纪律——动手之前先停下来想一想。写一条提示词让 Agent「永远先写测试」，它会点头，然后继续直接写生产代码。提示词是请求，请求可以被忽略；要让流程真正被执行，得把它放到系统层面强制。

Superpowers 的做法，是把流程写成一组技能文件，通过插件机制在会话启动时注入引导指令，让 Agent 在每次任务开始前自动检查「当前任务命中了哪个技能」。

## 系统地图：7 步基本工作流

README 把这套流程定义为 7 个前后衔接的步骤，每步对应一个技能，由 Agent 自动检测并触发——用 README 自己的话说，「强制工作流，不是建议」（Mandatory workflows, not suggestions）。

| 步骤 | 技能 | 何时激活 | 做什么 |
|------|------|---------|--------|
| 1 | **brainstorming** | 写代码之前 | 通过提问收敛想法、探索备选方案，把设计分段呈现给你确认，保存设计文档 |
| 2 | **using-git-worktrees** | 设计批准之后 | 在新分支上创建隔离工作区，运行项目初始化，验证干净的测试基线 |
| 3 | **writing-plans** | 持有已批准设计 | 把工作拆成 2-5 分钟一个的任务，每个任务带精确文件路径、完整代码、验证步骤 |
| 4 | **subagent-driven-development** 或 **executing-plans** | 持有计划 | 每个任务派一个全新子代理独立实现、逐个审查（最彻底）；或在当前会话内逐个任务连续执行，最后对整个分支做一轮审查（最省） |
| 5 | **test-driven-development** | 实现期间 | 强制 RED-GREEN-REFACTOR 循环：先写失败测试、看它失败，再写最小实现、看它通过、提交；先写了生产代码就删掉重来 |
| 6 | **requesting-code-review** | 任务之间 | 对照计划审查，按严重程度报告问题，关键问题阻塞流程 |
| 7 | **finishing-a-development-branch** | 任务全部完成 | 验证测试，给出合并 / PR / 保留 / 丢弃选项，清理 worktree |

第 4 步是两种可切换的执行模式：`subagent-driven-development` 每个任务一个新子代理加一轮审查，最彻底；`executing-plans` 在当前会话里顺序执行，只在最后做一次全分支审查，成本最低。选哪种，取决于任务的风险和你愿意盯多紧。

RED-GREEN-REFACTOR 是 TDD 的标准循环：先写一个会失败的测试（红），写最小代码让它通过（绿），再在测试保护下重构。Superpowers 把「红 → 绿」的先后顺序设为硬约束——先写了生产代码，就删掉重来。

## 技能库：15 个技能，四类分工

7 步工作流是主线。仓库的 `skills/` 目录下现在维护着 15 个技能文件，README 按用途分成四类（2026-10-06 读数）：

| 分类 | 技能 | 职责 |
|------|------|------|
| 测试 | `test-driven-development` | RED-GREEN-REFACTOR 循环，附带测试反模式参考 |
| 调试 | `systematic-debugging` | 四阶段根因排查，内置根因追踪、纵深防御、条件等待等技巧 |
| 调试 | `verification-before-completion` | 确认问题真的修好了，而不是看起来修好了 |
| 调试 | `diagnosing-superpowers` | 会话行为异常时定位原因：读会话记录，给出带行号证据的报告，可打包脱敏材料提 issue |
| 协作 | `brainstorming` | 苏格拉底式设计收敛 |
| 协作 | `writing-plans` / `executing-plans` | 计划编写 / 会话内顺序执行 |
| 协作 | `dispatching-parallel-agents` | 并发子代理工作流 |
| 协作 | `requesting-code-review` / `receiving-code-review` | 审查前检查清单 / 回应审查反馈 |
| 协作 | `using-git-worktrees` / `finishing-a-development-branch` | 并行分支与收尾 |
| 协作 | `subagent-driven-development` | 两阶段审查（先规格符合、后代码质量）的快速迭代 |
| 元 | `writing-skills` | 按最佳实践写新技能（含测试方法论） |
| 元 | `using-superpowers` | 技能系统的使用入门，会话启动时注入的引导程序就是它 |

调试被拆成三个独立技能，是因为它们各自有完整的子流程，混进主工作流里容易被跳过。`writing-skills` 的存在让这套系统可以自我扩展：想给 Agent 加新技能时，先看它是怎么要求你写技能的。

## 为什么这套流程有效

人类开发者能在复杂项目里保持方向感，靠的不是智商，而是内化的工程纪律：先理解需求，再设计方案，拆成小步，每步验证，持续重构。

Coding Agent 没有这种肌肉记忆。它接到指令后的第一反应是直接响应——这是对话模型的设计特性，不是 bug。Superpowers 在决策链上装了一个「工程纪律层」，每次代码生成之前强制插入检查点。三个机制让它真正生效：

**技能自动触发。** 不用你手动喊「先做个计划」。Agent 每次任务前检查命中了哪个技能，命中就执行。README 的原话：「Agent 在任何任务前检查相关技能。强制工作流，不是建议。」

**上下文隔离。** 子代理模式下，每个任务都在一个全新的子代理上下文里完成，主会话不被拖长。对话越长越容易跑偏是 Claude Code 这类工具的通病，「每个任务一个新的子代理」绕开的正是它。

**验证前置。** 测试基线在动工前（worktree 建好之后）就确认干净，之后任何新增失败都能归因到当前改动；TDD 循环再把「验证」嵌进每个任务的收尾，而不是最后补一次。

README 把这套方法论的价值取向压缩成四条哲学：测试先行；系统化胜过临场发挥；把降低复杂度当作首要目标；证据先于声明——先验证，再宣布完成。效果上，README 的原话是你的 Agent「一次连续自主工作几个小时、不偏离你们一起定下的计划」并不罕见。这不是 Agent 变聪明了，是流程让它没有机会跑偏。

## 一次任务如何流过系统

下面用一次示意性的改动把 7 步串起来——给博客的文章详情页加「阅读时间估算」。这是演示路径，用来说明抽象机制怎么配合，不是官方示例。

**第 1 步：brainstorming。** 你告诉 Claude Code：「给文章详情页加上阅读时间显示。」Agent 没有直接写代码，而是先提问：估算按什么口径算（纯文本字数还是含代码块）？放页面上哪个位置？有没有现成的排版约定？你逐段确认后，设计文档保存下来，进入下一步。

**第 2 步：using-git-worktrees。** Agent 在 `feature/reading-time` 分支上建一个隔离的 worktree，跑一遍项目初始化，确认测试基线全绿。这一步的价值在后面才显出来：之后任何测试失败，都能确定是这次改动引入的。

**第 3 步：writing-plans。** 设计被拆成 3-4 个 2-5 分钟的小任务，每个任务写清楚改哪个文件、改成什么样、怎么验证。你批准计划，Agent 进入执行。

**第 4 步：subagent-driven-development。** 每个小任务派一个全新的子代理去实现。子代理写完跑测试，然后审查代理按计划核对：先查规格符合（有没有多写少写），再查代码质量（风格、性能、安全）。两轮都过，结果回到主线，继续下一个任务。想省成本也可以换 `executing-plans`，在同一个会话里顺序执行、最后统一审查。

**第 5-6 步：TDD 与 code review。** 子代理先写失败测试，再写最小实现让它通过、提交。任务之间，`requesting-code-review` 对照计划审查已有改动，按严重程度分级——关键问题当场阻塞，小问题记录在案。

**第 7 步：finishing-a-development-branch。** 全部任务完成后，Agent 跑完整测试套件，给你合并 / PR / 保留 / 丢弃四个选项，然后清理 worktree。

整条链路里你只做两件事：回答 brainstorming 阶段的问题，批准实施计划。

## 安装

Claude Code 的官方插件市场直接收录了 Superpowers：

```bash
/plugin install superpowers@claude-plugins-official
```

也可以用 Superpowers 自己维护的市场，那里除了本体还有几个相关插件：

```bash
/plugin marketplace add obra/superpowers-marketplace
/plugin install superpowers@superpowers-marketplace
```

其余 15 种 harness 的安装方式，README 逐一给了命令，下面是全表（命令逐字来自 README，2026-10-06）：

| Agent | 安装方式 |
|-------|---------|
| Antigravity | `agy plugin install https://github.com/obra/superpowers` |
| Codex App | 侧边栏点 Plugins，在 Coding 区找到 Superpowers 点 `+` 安装（OpenAI 官方插件市场） |
| Codex CLI | 打开 `/plugins`，搜索 `superpowers`，选 Install Plugin |
| Cursor | Agent 聊天里 `/add-plugin superpowers` |
| Devin CLI | `devin plugins install obra/superpowers` |
| Factory Droid | `droid plugin marketplace add https://github.com/obra/superpowers`，再 `droid plugin install superpowers@superpowers` |
| Gemini CLI | `gemini extensions install https://github.com/obra/superpowers` |
| GitHub Copilot CLI | `copilot plugin marketplace add obra/superpowers-marketplace`，再 `copilot plugin install superpowers@superpowers-marketplace` |
| Grok Build CLI | `grok plugin install superpowers@xai-official --trust`（xAI 官方市场） |
| Kimi Code | `/plugins` 进 Marketplace 装 Superpowers；或直接 `/plugins install https://github.com/obra/superpowers` |
| OpenCode | 让 Agent 打开并照做 [INSTALL.md](https://raw.githubusercontent.com/obra/superpowers/refs/heads/main/.opencode/INSTALL.md)；与其他 harness 互不相通，需单独安装 |
| Pi | `pi install git:github.com/obra/superpowers` |
| Qwen Code | `qwen extensions install obra/superpowers`，提示时选 `superpowers` |
| Hermes Agent | `hermes plugins install obra/superpowers --enable`，装完重启会话 |
| Muse | 本地检出仓库后 `muse plugins install ./`，再 `muse plugins approve superpowers` |

同时用多个 harness，就得分别安装——README 对此有明确提醒。更新「因 harness 而异，但通常是自动的」；部分工具提供显式更新命令，如 `gemini extensions update superpowers`、`qwen extensions update superpowers`、`muse plugins update superpowers`。

还有一个值得知道的细节：Superpowers 默认带一个很轻量的遥测。brainstorming 的可选可视化伴侣（visual companion）功能里，Prime Radiant 的 logo 图片从官方服务器加载，URL 带上当前版本号；官方声明它不含项目、提示词或 Agent 信息。不想让它出网，设环境变量 `SUPERPOWERS_DISABLE_TELEMETRY` 即可；Claude Code 的 `DISABLE_TELEMETRY` 和 `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` 同样对它生效。

## 装完之后：验证与排查

三个检查确认它真的在工作：

**检查 1：Agent 是否在写代码前先提问？** 提一个模糊的需求。README 给的验证原话是发一句「Let's make a react todo list」——能工作的安装会在写任何代码之前先触发 brainstorming。

**检查 2：是否创建了 Git worktree？** 批准设计后跑 `git worktree list`，看有没有新建的 worktree。

**检查 3：子 Agent 是否先写测试再写代码？** 观察输出。如果它先写生产代码再补测试，说明 TDD 技能没有真正执行。

行为异常——该触发的技能不触发、忽略计划、重复干活、token 消耗反常——时，直接对 Agent 说「figure out what went wrong with superpowers in this session」，它会调用 `diagnosing-superpowers` 技能：读会话记录，给出带行号证据的报告；要查历史会话，在句尾带上会话 id。想给上游提 bug，它还能打包一份脱敏材料。

两个已知的坑：Hermes Agent 没有 post-compaction hook，超长会话被压缩后启动引导会丢失，技能停止触发时新开一个会话就好；OpenCode 的插件体系与其他 harness 不互通，各自安装、互不共享。

## 维护与贡献

仓库由 Jesse Vincent 和 Prime Radiant 团队维护，社区支持走 [Discord](https://discord.gg/35wsABTejz)，问题走 GitHub Issues。贡献流程写在 README：fork 之后切到 `dev` 分支，改技能时遵循 `writing-skills` 技能；技能行为测试用 [superpowers-evals](https://github.com/prime-radiant-inc/superpowers-evals/) 的 drill 评测框架跑，插件基础设施测试在 `tests/` 目录。README 明确说了两条限制：一般不接收新技能贡献，且任何技能改动必须兼容全部支持的 harness。企业用户可以联系 sales@primeradiant.com 购买商业支持。

## 适用边界

**收益最大的场景：**

- 持续超过 30 分钟、涉及多个文件的复杂任务
- 有明确验收标准的功能开发
- 需要测试覆盖率的项目（库、API、后端服务）

**反而浪费时间的场景：**

- 30 秒能完成的单文件修改（改变量名、修一个 typo）
- 纯探索性任务——你还不确定要做什么，需要边试边看
- 一次性脚本或临时工具

**一个判断标准：** 如果你在开始一个任务之前，自己会先花 5 分钟做设计——那这个任务就应该交给 Superpowers。

采用顺序上，先在个人项目里装好，用一句模糊需求验证 brainstorming 会自动触发；再拿一个真实但不大的任务完整走一遍 7 步，看每步的产出你是否认可；都顺手了，才值得往团队推——把「装 Superpowers、先走 7 步再合并」写进团队的 AI Coding 规范，比在提示词里反复叮嘱有效得多。

Superpowers 的价值不在哪一项单项技能——TDD、worktree、计划拆分都是工程界的老手艺——而在于它把这些手艺放进了 Agent 必经的路径上，让「先想清楚再动手」从提示词里的请求，变成系统里的约束。它适合愿意被流程约束的团队和个人；想要 Agent 自由发挥的场景，它给出的会是束缚而不是纪律。

---

## 相关阅读

- [ponytail：给 AI 编程代理装上「最懒资深工程师」的七级阶梯](/posts/tech/ponytail-lazy-senior-dev-decision-ladder/)
- [12-factor-agents：构建生产级 LLM 应用的原则](/posts/tech/12-factor-agents-production-llm-guide/)
- [Claude Code Plugins 官方目录](/posts/tech/claude-plugins-official-anthropic-plugin-directory/)
