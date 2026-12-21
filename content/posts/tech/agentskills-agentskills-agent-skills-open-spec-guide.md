---
title: "agentskills/agentskills 原理拆解：Agent Skills 开放规范是怎么设计的"
date: "2026-07-02T21:02:26+08:00"
lastmod: "2026-09-21T20:30:00+08:00"
draft: false
categories: ["技术笔记"]
topics: ["ai-agent"]
tags: ["AI Agent", "LLM", "Prompt Engineering"]
description: "拆解 Agent Skills 开放规范的核心设计：SKILL.md frontmatter 字段语义、渐进披露三阶段、客户端生态、参考实现 skills-ref 的取舍。"
author: text-matrix
slug: agentskills-agentskills-agent-skills-open-spec-guide
github_repo: "agentskills/agentskills"
source_key: "gh:agentskills/agentskills"
relatedPosts: ["/posts/tech/agent-skills-ai-agent-open-specification-guide/"]
---

# agentskills/agentskills 原理拆解：Agent Skills 开放规范是怎么设计的

## 学习目标

读完本文后，你应该能够：

- 理解 Agent Skills 规范的四层结构和渐进披露三阶段
- 区分六个 frontmatter 字段的设计意图和使用边界
- 解释 scripts/、references/、assets/ 三个可选目录的角色差异
- 写出一个符合规范的最小 skill 目录并验证它
- 判断你的团队是否应该采用 Agent Skills 规范，以及从哪层开始

## 目录

- [核心判断：三段式加载是整个规范的设计原点](#核心判断三段式加载是整个规范的设计原点)
- [系统地图：规范的四层结构](#系统地图规范的四层结构)
- [Frontmatter 字段语义](#frontmatter-字段语义)
- [渐进披露三阶段](#渐进披露三阶段)
- [文件引用规则](#文件引用规则)
- [Scripts/、references/、assets/ 的角色差异](#scriptsreferencesassets-的角色差异)
- [客户端生态意味着什么](#客户端生态意味着什么)
- [参考实现：skills-ref 库](#参考实现skills-ref-库)
- [写一个 skill 的最小闭环](#写一个-skill-的最小闭环)
- [它不是什么](#它不是什么)
- [与几个相邻概念的区别](#与几个相邻概念的区别)
- [Metadata 与 allowed-tools 的扩展使用](#metadata-与-allowed-tools-的扩展使用)
- [多 skill 组合与冲突处理](#多-skill-组合与冲突处理)
- [Description 的优化是一个独立课题](#description-的优化是一个独立课题)
- [仓库结构与文档站的运作方式](#仓库结构与文档站的运作方式)
- [适用边界与采用顺序](#适用边界与采用顺序)
- [常见问题（FAQ）](#常见问题faq)
- [自测题](#自测题)
- [练习](#练习)
- [进阶路径](#进阶路径)
- [资料口径说明](#资料口径说明)

## 核心判断

把它当成 LLM 工具链的"VS Code 扩展目录"会更容易理解：一个 skill 是一个带元数据的文件夹，agent 在启动时只看 `name` 与 `description`（≈100 tokens），匹配任务时才把完整 `SKILL.md` 读进上下文（<5000 tokens 推荐），需要时再去翻 `scripts/`、`references/`、`assets/`。这种三段式加载（progressive disclosure）是整个规范的设计核心——它决定了 frontmatter 字段为什么是 6 个而不是 30 个，也决定了为什么 `SKILL.md` 推荐 500 行以内。

需要先说清一件事：这套规范并不归某一家公司私有。它由 Anthropic 率先设计并开放为一个生态标准，规范的权威文本托管在 agentskills.io，规范源码与参考实现则维护在 `agentskills/agentskills` 仓库——本文拆解的就是这个仓库。正因为标准是公开的，Claude Code、GitHub Copilot、Codex、Cursor、Gemini CLI 等竞品才愿意在同一份 `SKILL.md` 格式上对齐，而不是各自另造一套。

## 系统地图：规范的四层结构

Agent Skills 规范一共由四个层次组成，按"必选到可选"的顺序排：

| 层次 | 位置 | 是否必选 | 角色 |
| --- | --- | --- | --- |
| 1. 元数据 | `SKILL.md` 的 YAML frontmatter | 必选（name/description），其余可选 | agent 启动时只读这一层（约 100 tokens） |
| 2. 指令正文 | `SKILL.md` 的 Markdown body | 必选（与 frontmatter 一起） | skill 激活后整段加载 |
| 3. 可选目录 | `scripts/`、`references/`、`assets/` | 可选 | 按需加载的执行代码、参考资料、静态资源 |
| 4. 验证工具 | `skills-ref` 库 | 独立工具链 | 本地校验 `SKILL.md` 字段合规 |

对应到 quickstart 里的"roll-dice"示例，目录就是：

```
my-skill/
├── SKILL.md          # 必选
├── scripts/          # 可选
├── references/       # 可选
├── assets/           # 可选
└── ...               # 任何额外内容
```

整个规范刻意保持"目录即接口"的形态：没有 JSON Schema、没有中央注册表，必选元数据只有 `name` 与 `description` 两个字段。它走的是文件系统约定这条最朴素的路子。

## Frontmatter 字段语义

`docs/specification.mdx` 列出了六个字段，其中 `name` 与 `description` 是必选，其余四个可选。下面逐个拆它的设计意图。

### `name`（必选，1-64 字符）

约束相当硬：

- 只能是小写字母、数字、连字符
- 不能以连字符开头或结尾
- 不能有连续连字符 `--`
- 必须匹配父目录名

为什么这么严？因为 agent 在文件系统里找 skill 时，是按目录名加载的。如果目录名和 frontmatter 里写的 `name` 不一致，agent 不知道该信谁；同时 `name` 还会出现在用户可见的"skill 列表"里，约束成小写+连字符能让它直接当 slug 用。

### `description`（必选，1-1024 字符）

这是规范里最被强调的字段。规范在字段定义里直接写明：description 要"既说做什么也说何时用"，并且要塞进 agent 能识别的关键词。

对比一下官方给的例子：

```yaml
# 不及格
description: Helps with PDFs.
```

```yaml
# 及格
description: Extracts text and tables from PDF files, fills PDF forms, and
merges multiple PDFs. Use when working with PDF documents or when the user
mentions PDFs, forms, or document extraction.
```

"及格"版多出来的内容不是凑字数：前半句让 agent 知道 skill 的能力边界（不能处理扫描件就别指望），后半句给 agent 提供触发关键词（用户提到 PDF/forms/extraction 时应该激活）。discovery 阶段进 agent 上下文的元数据只有 `name` 与 `description` 两个（合计约 100 tokens），而触发判断几乎全压在 `description` 上——它的命中率决定了这个 skill 能不能被"看见"。

### `license`、`compatibility`、`metadata`、`allowed-tools`（可选）

四个可选字段的设计逻辑可以一句话概括："尽量不增加实现者的负担"。

- `license`：把 license 写进 frontmatter 只是顺手；具体条款可以指向 bundled 的 LICENSE 文件。
- `compatibility`：上限 500 字符，写明"这个 skill 需要 Python 3.14+ 或 docker"这类环境前提。规范明确说"大多数 skill 不需要这个字段"。
- `metadata`：任意 key-value map，给实现者留扩展位。规范建议 key 名取得独特一点，避免与未来规范字段冲突。
- `allowed-tools`：实验性字段，标注该 skill 已被授权运行的工具（`Bash(git:*) Bash(jq:*) Read`）。这是规范里唯一一处对工具调用做约束的地方，并且明示"在不同 agent 上支持度可能不一致"。

`CONTRIBUTING.md` 里那句"it is much easier to add things to a specification than to remove them"映射到字段表上，就是这四个字段目前都还挂在"可选"位置上的原因。

另外要区分"标准字段"和"客户端扩展"。开放标准只规定上面六个字段，但各客户端会在其基础上叠加自己的字段。以实现最成熟的 Claude Code 为例，它明确遵循 agentskills.io 开放标准，同时又支持几个标准之外的前置元数据：

- `disable-model-invocation`：设为 `true` 后，模型不会自动加载该 skill，只能由用户通过 `/skill-name` 手动触发；
- `user-invocable`：设为 `false` 后，skill 从 `/` 菜单里隐藏，仅供模型在相关场景自动加载；
- `model`：指定该 skill 激活时所用的模型，仅覆盖当前这一轮，下一条消息恢复会话模型；
- `context: fork`：在独立的子上下文（子代理）里运行该 skill，避免占用主会话上下文；
- `argument-hint`：在 `/skill-name` 后面给出参数补全提示。

这份清单还在变长——Claude Code 文档里另有 `disallowed-tools`（skill 激活期间移出可用工具池）、`agent`（配合 `context: fork` 指定子代理类型）、`background`（fork 运行是否阻塞等待结果）等字段。这些扩展不属于规范本体，却恰好解释了"标准为什么能保持得这么小"：核心只承诺六个字段的跨客户端兼容，厂商需要的差异化能力全部挂在标准之外的外围字段上，既不污染规范，也不破坏向后兼容。

## 渐进披露三阶段

`docs/specification.mdx` 用一段话讲清了 agent 怎么读 skill：

1. **Discovery（启动时）**：扫描默认目录，只读每个 skill 的 `name` 与 `description`，对应 ~100 tokens 的元数据。这步完全是在 agent 启动时一次性完成的。
2. **Activation（任务匹配时）**：当用户请求匹配到某 skill 的 description，agent 把整个 `SKILL.md` 加载进上下文。规范建议 `<5000 tokens`、`<500 行`。
3. **Execution（执行时按需）**：agent 按指令正文执行；指令里如果引用 `scripts/extract.py` 或 `references/api-errors.md`，agent 才去加载这些文件。

quickstart 的"roll a d20"任务流恰好把三阶段都走了一遍：

1. 用户在 VS Code 打开 Copilot Chat 的 Agent 模式，agent 启动时扫了 `.agents/skills/` 目录，发现 `roll-dice`。
2. 用户说"Roll a d20"，agent 把请求和 `roll-dice` 的 description 做匹配——"Roll dice using a random number generator"显然命中。
3. agent 把 `SKILL.md` 的整段 body 读进上下文，按里面的指令执行 `echo $((RANDOM % 20 + 1))`。

每一步都是按需读取，没有一步把仓库全量灌进上下文。

## 文件引用规则

规范对 `SKILL.md` 里如何引用其他文件有明确要求：

- 用相对路径，从 skill 根目录算起，例如 `references/REFERENCE.md`。
- 引用深度建议只有一层（`SKILL.md` → `references/xxx.md`），不要做 `references/a.md → references/a/b.md` 这种链式引用。

为什么限制深度？因为链式引用会让 agent 在加载时多走几次 IO、还要在上下文里维护"我已读了哪些文件"的状态。一层引用让 agent 一眼看清"什么时候该读什么"。

## scripts/、references/、assets/ 的角色差异

这三个可选目录不是同质的，规范里给了相对清晰的分工：

- `scripts/`：可执行代码，agent 真的会跑它。规范建议脚本自带依赖声明、错误信息友好、处理边界情况。
- `references/`：纯文档，agent 只读不跑。规范建议按领域分文件（如 `finance.md`、`legal.md`），保持单文件聚焦。
- `assets/`：静态资源（模板、图片、查表），agent 按指令引用。

这三类边界很微妙但很重要：脚本执行有副作用（写文件、调用 API），references 是只读的扩展阅读材料，assets 是被引用而不是被解读的素材。混淆这三者会让 agent 在 progressive disclosure 时做错决策。

## 客户端生态意味着什么

文档站的 Client Showcase（源码在 `docs/snippets/clients.jsx`）列出已经接入 Agent Skills 格式的 agent 产品——README 里的说法是 "a large number of AI tools and agentic clients"：本文写作时（2026 年 7 月初）是 43 个，到 2026 年 9 月下旬增加到 46 个。接入仍在持续，这个数字只是一份随时间增长的快照，下文以 2026 年 9 月的 46 个为口径。从里面挑几个有代表性的：

- **Claude Code** 与 **Claude**：Anthropic 自家主力，是规范的原始实现方。
- **GitHub Copilot** 与 **VS Code**：仓库自身的 quickstart 教程就是用 VS Code Copilot 的 Agent 模式。
- **ChatGPT & Codex** 与 **OpenCode**：另一家主流 LLM 厂商的代码 agent（showcase 里该条目 2026 年 8 月前叫 "OpenAI Codex"）。
- **Cursor**、**Amp**、**Roo Code**、**Qodo**：独立 AI 编辑器/agent 产品。
- **Junie**：JetBrains 出品，跑在 IntelliJ 平台上。
- **Gemini CLI**、**Databricks Genie Code**、**Snowflake Cortex Code**：终端/平台型 agent。
- **Letta**：带状态记忆的 agent 平台。
- **Firebender**：Android-native 编码 agent。

这些客户端分别落在 IDE、终端、平台、云端、移动端。规范能跨到这种程度，是因为它刻意把"必备字段"压到了最小（`name` + `description`），把"可选扩展"挂在了 metadata/allowed-tools 这种不破坏向后兼容的位置。任何一个客户端只要实现"读 frontmatter + 按需加载"这一对操作，就算兼容了 Skills 格式。

## 参考实现：skills-ref 库

`CONTRIBUTING.md` 写到 "We're still determining the direction for the reference library and are not accepting code contributions to it at this time"。但仓库里 `skills-ref/` 目录确实存在，`docs/specification.mdx` 也提到了它的用法：

```bash
skills-ref validate ./my-skill
```

实际可用的命令有三个：`validate` 校验 frontmatter 合规性与命名约定；`read-properties` 读取 skill 属性并输出 JSON；`to-prompt` 把若干 skill 汇总成一段 `<available_skills>` XML 块，用于注入 agent 的系统提示词——这个格式是给 Anthropic 模型的建议格式，其他客户端可以自行排版。Python 侧同样暴露这三个函数（`from skills_ref import validate, read_properties, to_prompt`）。

对它的定位要引用 README 的原话："This library is intended for demonstration purposes only. It is not meant to be used in production." 把它当成"写完 skill 后的本地 lint"和"客户端实现 discovery 阶段的参考答案"比较合适——比提交到 CI 跑一遍再让产品报错更省时间，但别直接把它当生产依赖。

## 写一个 skill 的最小闭环

把 quickstart 展开成更细的步骤，可以照着写：

```bash
mkdir -p .agents/skills/roll-dice
```

`.agents/skills/` 是 VS Code Copilot 的默认扫描路径；其他客户端扫描位置不同（仓库 README 链接的 `agentskills.io` 文档站里有各客户端的扫描路径说明）。

写 `SKILL.md`：

````markdown
---
name: roll-dice
description: Roll dice using a random number generator. Use when asked to
roll a die (d6, d20, etc.), roll dice, or generate a random dice roll.
---

To roll a die, use the following command that generates a random number from 1
to the given number of sides:

```bash
echo $((RANDOM % <sides> + 1))
```

```powershell
Get-Random -Minimum 1 -Maximum (<sides> + 1)
```

Replace `<sides>` with the number of sides on the die.
````

跑一次 `skills-ref validate .agents/skills/roll-dice`，确认 frontmatter 合法。在 agent 里说"Roll a d20"，观察 agent 是否走 shell 命令还是试图自己回答。

best-practices 建议在真实任务上跑一遍再修订；quickstart 则在结尾的 Note 里特别提示："Tool-use reliability varies across models — some follow skill instructions and run commands consistently, while others may attempt to answer on their own." 所以验证步骤不是一次性的，而是要在不同模型上各跑一遍。

## 它不是什么

写到这里值得把边界划清楚：

- **不是产品**。仓库没有 release artifact（GitHub 上零 release、零 tag），没有 CLI 提供给终端用户，没有"skill 市场"。
- **不是给 skill 作者的 SDK**。写 skill 不需要安装任何包——一个文件夹加一个 `SKILL.md` 就够了。`skills-ref` 虽然是个可以 `pip install -e .` 的 Python 库，但它的角色是参考实现与校验工具，不是写 skill 的依赖。
- **不是 agent 配置**。Skill 应该是跨 agent 可移植的；如果一个 skill 只能在某个 agent 上工作，说明它带了私有约定。
- **不是 prompt 模板**。Prompt 模板是单段文字，skill 是个目录，里面可以有脚本和参考资料。
- **不是中央注册表**。`CONTRIBUTING.md` 明示不维护社区 skill 目录，skill 放在哪里、用什么版本控制，完全由作者决定。

## 与几个相邻概念的区别

open-standards 设计中常见的混淆在这里值得一提，因为它直接决定要不要引入 Skills：

- **vs. System prompt**：系统 prompt 是单段文字，运行时占用上下文，没有"按需加载"机制。Skill 是有元数据与可选目录的文件夹，启动时只读元数据。它俩可以并存——系统 prompt 设全局基调，Skill 提供具体领域知识。
- **vs. MCP（Model Context Protocol）**：MCP 解决的是"agent 怎么调用外部工具"，重点在工具调用协议与服务发现。Skill 解决的是"agent 怎么获得领域知识"，重点在指令文本与可选脚本。一个 agent 通常同时用 MCP 与 Skills：前者负责"做事"，后者负责"知道怎么做"。
- **vs. Function calling / Tool use**：function calling 是模型能力，描述模型怎么输出结构化调用。Skill 内部可以用 function calling 来执行 scripts/，但 function calling 本身不是 Skills 的替代品。
- **vs. RAG / 向量检索**：RAG 用相似度检索把上下文塞进 prompt。Skills 是显式触发（description 匹配任务），不是相似度召回。两者可以互补——RAG 提供"事实召回"，Skills 提供"程序知识"。
- **vs. `.cursorrules` / `.github/copilot-instructions.md` 等私有配置**：这些是单文件的 agent 私有指令，没有规范化的元数据约束，也没有 progressive disclosure。Skills 的优势是格式公开、客户端兼容、字段有校验。

## `metadata` 与 `allowed-tools` 的扩展使用

按规范说法，`metadata` 是"任意 key-value map"，规范自带的示例给出了两个 key：`author` 与 `version`。这两个 key 实际承担了"作者归属"与"版本语义"，是私域扩展位最常见的填充方式。建议团队内部约定类似 `internal:team`、`internal:owner` 这样的命名空间前缀，避免与未来规范字段冲突。

`allowed-tools` 是规范里唯一触及"权限"概念的字段。`Bash(git:*) Bash(jq:*) Read` 这种写法让 skill 自我声明它需要的工具子集。规范标了"Experimental"，并且明说"支持度可能不一致"。落地语义由各客户端决定：在 Claude Code 里，它的含义是"skill 激活的这一轮内这些工具免权限直接用"，下一条消息即失效，授权始终经过正常权限流。实务上建议：宁可先不写，等目标客户端稳定支持再加——它一旦写错，skill 在某些 agent 上激活反而会被拒绝执行。

## 多 skill 组合与冲突处理

规范没有规定多 skill 同时激活时的合并策略。以下两条是文档留白处的实务推演，不是规范条文，供设计时参考：

1. **按 description 独立激活**：激活判断只看各自的 description，规范没有任何跨 skill 的协调机制。如果两个 skill 的 description 重叠，agent 可能会同时激活两者；这时 `SKILL.md` 的指令要足够清晰，避免歧义。
2. **共享 references 文件要谨慎**：如果两个 skill 都引用 `references/api-errors.md`，修改这个文件会影响两边。设计上更稳妥的做法是把 references 复制到各自的 skill 目录里，或者放在公共位置并在指令正文里注明出处。

粒度问题 best-practices 有一段原话："Deciding what a skill should cover is like deciding what a function should do: you want it to encapsulate a coherent unit of work that composes well with other skills. Skills scoped too narrowly force multiple skills to load for a single task, risking overhead and conflicting instructions. Skills scoped too broadly become hard to activate precisely." 粒度太细会引发冲突与加载开销，粒度太粗又难以精准激活——文中给的分界例子是："查数据库并格式化结果"是一条内聚的 skill，再捎带数据库管理就越界了。

## description 的优化是一个独立课题

仓库的 `docs/skill-creation/optimizing-descriptions.mdx` 把 description 单独拎出来讲。写法上给了四条原则：

- 用祈使句写："Use this skill when..."，而不是 "This skill does..."——agent 在决定是否行动，就直接告诉它何时行动。
- 描述用户意图，而不是实现机制：agent 拿用户原话来匹配，匹配的是用户想达成什么。
- 宁可强势一点：明确列出适用场景，包括用户没有点名领域的场合（"即使用户没提 CSV 或分析"）。
- 保持简短：几句话到一小段为宜——规范给 description 的硬上限是 1024 字符，太长的描述会在 discovery 阶段挤占多个 skill 合计的上下文预算。

测试方法这篇文档给得很具体：准备约 20 条带标注的评测请求，应触发与不应触发各 8-10 条；最有价值的不应触发样本是"近似命中"——共享关键词但实际需要别的东西，它们检验的是 description 准不准，而不只是宽不宽。每条请求跑多次（3 次是合理起点）统计触发率：应触发的以高于 0.5 为通过，不应触发的以低于 0.5 为通过；再按训练/验证集切分防止过拟合——文档特别提醒，别把失败查询里的具体关键词直接抄进 description，那是对着评测集背答案。

best-practices 里给了一个细节："Read agent execution traces, not just final outputs"——如果 agent 走了不必要的步骤、或者根本没激活 skill，问题大概率出在 description，不在 body。

## 仓库结构与文档站的运作方式

仓库本身并不大，主要由四块组成：

- `docs/`：Mintlify 文档站源文件，部署到 `agentskills.io`。`docs.json` 里的 `navigation.pages` 数组决定侧边栏顺序。
- `skills-ref/`：参考实现库，见上一节。
- `package.json`：仓库根只有一份、一个脚本——`npm run dev`，进 docs 目录起 Mintlify 开发服务器。
- `CLAUDE.md`、`AGENTS.md` 与 `.claude/`：仓库自身用 Claude 维护的指引、hook 与设置。

本地预览按 `docs/README.md` 的说法，在 docs 目录跑 `npx mint dev`，打开 `http://localhost:3000`；文档站部署是自动的，推到 main 即上线。许可证分两层：代码 Apache 2.0，文档站内容 CC-BY-4.0。

## 适用边界与采用顺序

按当前规范的状态，建议这样判断要不要采用：

- **个人 / 小团队**：从 quickstart 起步，把 1-2 个真正高频的领域知识（团队代码规范、内部 API 文档）做成 skill，比堆 20 个空架子有用。
- **企业内部**：用 metadata 字段加公司/团队前缀，避免 skill 跨部门重名。借助 references/ 目录把内部 runbook 装进去。
- **开源项目作者**：把"如何贡献代码"的规则做成 skill，比塞进 README 的"贡献指南"更可能被 agent 真的读完并遵守。
- **平台方 / agent 提供方**：接入 Skills 格式的边际成本低（实现 discovery + activation 两个阶段即可），但要先在文档里说清默认扫描目录、允许的 allowed-tools 子集。

最后一点：所有 `CONTRIBUTING.md` 没明示的设计变更（例如增加强制字段、改 description 字符上限），都不要指望被快速接受。规范的高门槛是有意为之——这是它能成为"开放标准"而不是"另一个配置 DSL"的前提。

---

## 常见问题（FAQ）

### Q1: Agent Skills 和 MCP 有什么区别？

MCP 解决的是"agent 怎么调用外部工具"，重点是工具调用协议与服务发现。Agent Skills 解决的是"agent 怎么获得领域知识"，重点是指令文本与可选脚本。一个 agent 通常同时用 MCP 与 Skills：前者负责"做事"，后者负责"知道怎么做"。

### Q2: 不写 allowed-tools 会怎样？

skill 在某些 agent 上仍然可以正常执行。allowed-tools 是实验性字段，只对支持该特性的 agent 做工具调用约束。规范建议：宁可先不写，等目标客户端稳定支持再加。

### Q3: 一个 skill 目录应该有多大？

规范建议 `SKILL.md` 不超过 500 行、5000 tokens。scripts/、references/、assets/ 里的文件按需加载，不设硬性上限。如果单文件超过这个量，说明可能应该拆成多个 skill。

### Q4: description 写多长合适？

1-1024 字符之间。关键不是长短，而是"既说做什么也说何时用"，并塞进用户最可能提到的关键词。太长会挤占 discovery 阶段的上下文，太短又容易被 agent 忽略。

### Q5: 我怎么知道 agent 有没有看到我的 skill？

检查 agent 的执行 trace。如果 agent 走了不必要的步骤或者根本没激活 skill，问题大概率出在 description 上。

---

## 自测题

1. Agent Skills 规范的渐进披露三阶段是哪三个阶段？每个阶段各读了多少数据？
2. frontmatter 中 `name` 字段为什么要求匹配父目录名？
3. scripts/、references/、assets/ 三个目录的角色区别是什么？混淆它们会有什么后果？
4. description 被强调为"最重要"的字段，为什么？
5. Skill 和 system prompt、MCP、RAG 的核心区别分别是什么？

<details>
<summary>参考答案</summary>

**题 1**：Discovery（启动时，只读 name + description，约 100 tokens）→ Activation（任务匹配时，加载整段 SKILL.md，<5000 tokens）→ Execution（执行时按需，加载 scripts/、references/、assets/ 中的文件）。

**题 2**：agent 按目录名加载 skill，如果目录名和 frontmatter 的 name 不一致，agent 不知道该信谁。同时 name 会出现在用户可见的 skill 列表里，小写+连字符格式让它可直接当 slug 用。

**题 3**：scripts/ 是可执行代码（有副作用），references/ 是只读扩展阅读，assets/ 是模板/图片等静态资源。混淆三者会让 agent 在 progressive disclosure 时做错决策（例如把脚本当文档读，或试图执行纯文本）。

**题 4**：discovery 阶段 agent 只读 `name` 与 `description` 两个字段，其中 description 承担了几乎全部触发判断——它的命中率决定了 skill 能不能被"看见"。一个写不好的 description 等于 skill 不存在。

**题 5**：System prompt 是单段文字没有按需加载；MCP 负责工具调用协议；RAG 用相似度检索而非显式匹配。Skills 是格式公开的目录约定，支持渐进披露和跨 agent 可移植。

</details>

---

## 练习

### 练习 1：为一个已有项目创建 "code-review" skill

按 quickstart 步骤，在项目的 `.agents/skills/` 下创建一个 code-review skill。要求：
- name 符合命名约束（小写+连字符）
- description 既说"做什么"也说"何时用"
- 在 SKILL.md 里描述代码审查的标准流程
- 用 skills-ref validate 验证 frontmatter 合规

### 练习 2：对比两个不同粒度的 skill 设计

设计两个 skill：一个非常细粒度（比如"只检查 import 顺序"），一个非常粗粒度（比如"负责所有代码质量"）。分析它们在 discovery、activation、execution 三个阶段各自的优劣。

### 练习 3：为一个 description 写出"及格"和"优秀"两个版本

选一个你熟悉的技术领域（Docker 部署、数据库迁移、API 测试等），先写一个不及格的 description，再按规范改写为及格版。对比看多出来的内容是如何让 agent 更容易命中的。

---

## 进阶路径

1. **[Agent Skills 官方仓库](https://github.com/agentskills/agentskills)**（必读）。这里有完整的规范定义、best-practices 和 quickstart。先读 `docs/specification.mdx` 建立整体认知。
2. **[Optimizing Descriptions 文档](https://github.com/agentskills/agentskills/blob/main/docs/skill-creation/optimizing-descriptions.mdx)**（必读）。当你开始认真写 description 时，这一篇直接决定了你的 skill 会不会被 agent "看见"。
3. **[Thariq 的《Lessons from Building Claude Code: How We Use Skills》](https://x.com/trq212/status/2033949937936085378)**（推荐）。Anthropic Claude Code 团队工程师 Thariq Shihipar（@trq212）2026 年 3 月发的长文，讲 Anthropic 内部如何在 Claude Code 里大量使用 skills，里面有判断 skill 粒度的实际经验。
4. **[skills-ref 参考实现](https://github.com/agentskills/agentskills/tree/main/skills-ref)**（可选）。如果你想在 CI 或本地做自动化校验，可以了解这个工具。

---

## 资料口径说明

1. **版本口径**：本文以 [agentskills/agentskills](https://github.com/agentskills/agentskills) 仓库 main 分支 2026-09-21 读取时点为口径（仓库最后推送为 2026-08-09，此后无变更）；规范原文 `docs/specification.mdx`、`docs/skill-creation/` 各篇、`CONTRIBUTING.md`、skills-ref README 均逐段对照。
2. **客户端数量**：Client Showcase（`docs/snippets/clients.jsx`）在本文初稿发布时（2026-07-02）为 43 个，2026-09-21 实测 46 个（最后一条为 2026-08-09 加入的 OpenClaw）；该数字随接入持续增长，请以 showcase 页面实时数据为准。showcase 条目 "ChatGPT & Codex" 于 2026-08-03 由 "OpenAI Codex" 改名。
3. **skills-ref 定位**：按官方 README 声明"仅供演示，不用于生产"；文中 CLI 子命令与 Python API 以 skills-ref README（2026-09-21 版）为口径。
4. **Claude Code 扩展字段**：`disable-model-invocation`、`user-invocable`、`model`、`context: fork`、`argument-hint`、`disallowed-tools`、`agent`、`background` 均出自 Claude Code 官方文档（code.claude.com/docs，2026-09-21 读取），属客户端扩展而非规范本体，可能随版本变化。
5. **文档站运行方式**：`npm run dev`/`npx mint dev`、`http://localhost:3000` 以现行 `package.json`、`docs/README.md` 与 `CONTRIBUTING.md` 为准；仓库早期提供的 `docs/CLAUDE.md` 已于 2026-08-03 并入根 `CLAUDE.md` 并删除。
6. **许可证**：仓库代码 Apache 2.0，`docs/` 文档内容 CC-BY-4.0（README"License"节）。
7. **同主题姊妹篇**：[《agent-skills 开放规范指南》](/posts/tech/agent-skills-ai-agent-open-specification-guide/)侧重规范文档站的字段与生态全景；本文侧重仓库本体（规范源码组织、skills-ref 参考实现、客户端接入方式），两篇可对照阅读。

