---
title: "Elephant-Goldfish Model：让 AI 评审自己的设计，靠的是清空上下文"
date: "2026-12-06T03:34:00+08:00"
slug: "google-elephant-goldfish-model-review-protocol"
github_repo: "google/elephant-goldfish-model"
source_key: "gh:google/elephant-goldfish-model"
description: "Google 的 Elephant-Goldfish Model 把「谁写设计、谁评审设计」拆成两个角色：大象持有上下文起草规格，金鱼在全新上下文里带着不同 persona 评审。本文拆解这套协议的十个 persona、五阶段评审流水线、语义切分机制，以及它对「同一上下文自我评审」的诊断。"
draft: false
categories: ["技术笔记"]
topics: ["ai-agent"]
tags: ["AI Agent", "代码评审", "上下文工程"]
---

AI 编码代理有一个结构性的弱点：写代码的模型和检查代码的模型共享同一段对话历史。这段历史里装着模型的假设、模型的措辞、模型刚刚说服自己的那些论断。让你评审一份刚写完的设计，它大概率会说「这份设计很清晰」。

Google 的 Elephant-Goldfish Model（EGM）给出了一个具体解法：评审者在一个**全新的上下文**里读文档，看不到起草时的推理过程。

> 这篇文章拆解 EGM 的角色划分、十个 persona 各自盯什么、五阶段评审流水线怎么走，以及它的 FAQ 里承认的代价。

## 目录

- [学习目标](#学习目标)
- [两个角色，一句话职责](#两个角色一句话职责)
- [十个 persona，各盯一个面](#十个-persona各盯一个面)
- [五阶段流水线](#五阶段流水线)
- [语义切分：先找边界，再分工](#语义切分先找边界再分工)
- [交互门：每阶段都要问一次](#交互门每阶段都要问一次)
- [支持哪些宿主](#支持哪些宿主)
- [打包：不只是复制文件](#打包不只是复制文件)
- [FAQ 里的诚实](#faq-里的诚实)
- [什么时候用](#什么时候用)
- [常见错误排查](#常见错误排查)
- [自测题](#自测题)
- [进阶方向](#进阶方向)
- [它真正在解决的问题](#它真正在解决的问题)

## 学习目标

读完你应该能回答四个问题：

1. 为什么「在同一个上下文里自我评审」不算真正的评审，EGM 用什么机制强制执行上下文隔离？
2. 十个 persona 分别盯什么，Stage 5 到 9 各自把哪种文档范围交给谁？
3. 语义切分线是怎么机器划定的，为什么 Stage 6 拿不到 `GoldfishContext`？
4. 一次完整评审要启动多少评审者，什么情况下这套流程并不划算？

## 两个角色，一句话职责

README 的副标题是整套方法的浓缩：

> Design with an elephant. Review with a goldfish.

| 角色 | 上下文 | 职责 |
|---|---|---|
| 大象（Elephant） | 持有项目上下文 | 起草规格、推进流程、做架构取舍、最终由人审批 |
| 金鱼（Goldfish） | 全新上下文，无对话历史 | 带着特定 persona 评审，找出未言明的假设和盲区 |

关键在「全新上下文」这四个字。`resources/execution_instructions.md` 里的措辞是：

> A Goldfish runs in a fresh context with no conversation history.

而且这不是软建议，是硬约束，同一份文件里还有一条 fallback 规则：宿主如果没有子代理工具，`egm-review`、`egm-brainstorm` 和 `egm-review-loop` **必须停下并告诉用户**，在同一个上下文里做的评审不算 Goldfish 评审。

这条设计是整套 EGM 的技术核心。评审的价值来自「不知道写的人当时怎么想的」——如果评审者继承了起草者的推理链，它会不自觉地替起草者找补。隔离上下文是唯一能强制执行这件事的机制。

## 十个 persona，各盯一个面

`agents/` 目录下有十个人格文件，每个都是一份带 frontmatter 的独立指令：

| 文件 | frontmatter name | 盯什么 |
|---|---|---|
| `zoom_out.md` | `egm-zoom-out` | altitude、简洁性、YAGNI、是否重复造轮子 |
| `inventive_catalyst.md` | `egm-inventive-catalyst` | 寻找被忽略的替代方案 |
| `comprehension.md` | `egm-comprehension` | 新人能不能读懂——自我包含性 |
| `design_critic.md` | `egm-design` | 架构、扩展性、基础设施成本、未缓解的风险 |
| `structural.md` | `egm-structural` | 结构组织 |
| `style.md` | `egm-style` | 表达风格 |
| `implementation_readiness.md` | `egm-implementation-readiness` | 实施就绪度 |
| `codebase_details.md` | `egm-codebase-details` | 与代码库事实的一致性 |
| `synthesizer.md` | `egm-synthesizer` | 汇总多个评审者的结果 |
| `bootstrap_orchestrator.md` | `egm-bootstrap-orchestrator` | 冷启动阶段编排 |

每个 persona 文件开头都有一段「Core Mandates（Universal Goldfish Context）」，三条铁律：

1. **严格只读**——没有修改工作区、写文件或编译代码的工具，禁止尝试修复或重构代码。
2. **无状态心智**——以零对话历史、零外部假设来评估，扮演刚加入项目的新成员或全新读者。
3. **不说废话**——不寒暄、不叙述工具使用。

第二条是关键设计。`comprehension.md` 里写得更具体：它扮演一个 naive reader，没有历史上下文，也不假设未言明的项目知识；遇到含糊描述就标记，不接受「系统会自动处理」这类空话。

每个评审者还绑定一份「document standard」——`resources/document_standards/` 下有五份：`feature-spec-standard.md`、`implementation-readiness-standard.md`、`zoom-out-standard.md`、`re-implementation-standard.md`、`heilmeier-standard.md`。

标准文件定义了「通过」的门槛。比如 `feature-spec-standard.md` 里有一条 **Alternatives Rule**：

> The specification must include a mandatory evaluation of alternatives. It fails this standard if it proposes a single path without proving that other viable designs were considered and rejected for specific, documented reasons.

并且要求「拒绝某个方案的理由必须说明具体的技术或范围权衡，不能因为某个维护者这么说就拒绝，除非附上他的 issue、讨论或 PR 链接」。这一条把「我考虑过其他方案」这种空话挡在外面了。

## 五阶段流水线

`egm-review` 的核心是五个编号为 5 到 9 的阶段。每个阶段把文档切成不同范围，派不同的评审者，写出独立的报告文件。

```mermaid
flowchart TD
    I["Step 1-3：读文档<br/>发现语义切分线"] --> S5
    S5["Stage 5：初次 Zoom Out<br/>egm-zoom-out + egm-inventive-catalyst"] --> R5["zoom_out_report.md"]
    R5 --> S6
    S6["Stage 6：理解测试<br/>egm-comprehension 单独读"] --> R6["comprehension_report.md"]
    R6 --> S7
    S7["Stage 7：批评评审<br/>egm-design + egm-structural + egm-style"] --> R7["critic_report.md"]
    R7 --> S8
    S8["Stage 8：中间 Zoom Out<br/>审计前面阶段的补充"] --> R8["intermediate_zoom_out_report.md"]
    R8 --> S9
    S9["Stage 9：实施就绪度<br/>egm-implementation-readiness + egm-codebase-details + egm-style"] --> R9["implementation_readiness_report.md"]
```

几个设计上的讲究：

**Stage 6 单独读文档，不给上下文。** 规范里特意标注：Stage 6 拿不到 `GoldfishContext`——这是刻意的。它测试的是文档的自包含性，如果给了上下文，评审者就能靠外部知识补全文档没写的东西，那正是要测的能力的反面。

**Stage 6 不经过 synthesizer。** SKILL.md 明确写「never `egm-synthesizer`, which drops the paraphrase」。理解测试要求评审者先写出文档的**逐字改写**（verbatim paraphrase）——如果连改写都写不出来，说明文档根本讲不清这件事。synthesizer 会把这一步丢掉。

**Stage 8 会审计 Stage 6 和 Stage 7 的补充。** 中间 Zoom Out 不只是再看一遍文档，它拿前两轮的报告当输入，检查这些新发现是不是真的成立。

**每个阶段产出独立文件。** SKILL.md 里的 Artifact-First 规则是强制的：

> You are STRICTLY FORBIDDEN from presenting large proposals, drafts, summaries, or review reports directly in the chat pane.

评审报告写进工作目录，只在聊天里给出路径。理由不复杂——一份完整的五阶段报告有几千行，贴进对话窗口会把上下文吃掉。

## 语义切分：先找边界，再分工

评审一份设计文档时，「设计意图」和「实施细节」需要不同的评审者。Stage 6 的理解测试只针对前者，因为让它读实施细节会引入代码层面的要求。

EGM 用一个规则找到这条边界线：扫描文档里的 `## Detailed Implementation Plan`（或同义词 `## Implementation Plan`、`## Work Breakdown`、`## Implementation Steps`），这一行的位置就是切分点。

- **标准布局**：找到唯一候选行，直接切分并输出「Discovered semantic boundary at line L. FeatureRange: 1..(L-1). DetailedRange: L..End.」，不额外确认。
- **多个候选**：弹一个单选门，把最可能的那行放在选项 0。
- **没有实施计划**：整个文档都是 FeatureRange，`DetailedRange` 为空，只跑 Stage 5 到 8。

这套机制的价值在于：**评审者拿到的范围是机器划定的，不是对话里临时商量的。** 每次评审的范围一致，报告之间可以比较。

## 交互门：每阶段都要问一次

EGM 用一种特定的模式控制人机交接。每个阶段结束后，代理必须在聊天里呈现一个单选门，而且有几个硬约束写在 SKILL.md 里：

- 每个门**严格只含一个问题**（`len(questions) == 1`）。
- 必须是 `is_multi_select: false`，理由是「protecting the `5 -> 6 -> 7 -> 8 -> 9` stage order」——多选会让阶段顺序失控。
- 主要动作放在 Option 0，且选项前不许加 `(Recommended)` 标记。
- 必须先发出可见的聊天文本，然后该门是这一轮里唯一的工具调用。

Stage 7 和 Stage 9 完成后，还可以选择把发现交给 `egm-resolve` 处理——它把每条发现分类为 `PROPOSE FIX`、`CONTEST`、`ESCALATE`、`DECLINE`，写进 `goldfish_review_report.md`，并应用被批准的修改。这个分类设计值得注意：它允许评审者提出的意见被反驳，而不是只能接受或忽略。

## 支持哪些宿主

仓库为每个宿主提供适配，但不做分叉：

| 宿主 | 安装方式 |
|---|---|
| Claude Code | `claude plugin marketplace add google/elephant-goldfish-model` 然后 `claude plugin install egm@egm` |
| Codex CLI | `codex plugin marketplace add` 然后 `codex plugin add egm@egm` |
| Antigravity CLI | `agy plugin install https://github.com/google/elephant-goldfish-model` |
| ChatGPT / Codex 桌面版 | 安装已发布的插件 |
| Claude Cowork | 从 claude.ai/plugins 或插件面板 |
| omp / Muse / ZCode | 见 `docs/harnesses.md` |

`docs/harnesses.md` 里有一条容易被忽略的警告：

> Install the whole plugin. Skill-only installers that copy `skills/` alone break EGM, because the skills read `agents/` and `resources/document_standards/` at run time.

只复制 `skills/` 目录会坏掉——因为 skill 在运行时还要读 `agents/` 和 `resources/document_standards/`。这不是配置细节，是架构约束。

宿主支持也不齐整。文档标注 Antigravity IDE（独立版）不支持，原因是拿不到创建全新上下文子代理的 `invoke_subagent` 工具——而这恰恰是 Goldfish 评审的前提。同一份文档还记录了一个具体的版本问题：agy CLI 1.4.10 会把不带前缀的命令名补全成带前缀，1.4.8 不会。

## 打包：不只是复制文件

`docs/directory.md` 描述了打包流程，用纯 Python 标准库构建运行时目录和 ZIP：

```sh
python3 scripts/pack_plugin.py --target claude --output /tmp/egm-release
```

这份文档里有几条约束值得注意，因为它们都是踩过坑之后写下来的：

- ZIP 条目顺序、时间戳和权限被固定，相同输入在相同 Python/zlib 运行时下产出相同归档。
- 允许清单包括 skill 指令、参考文档、persona、标准、运行时指南、manifest 和图标；排除站点、测试、工作流、marketplace 目录、钩子和构建工具。
- **Claude 保留原生 agent 适配器，OpenAI 排除 Claude 组件。**
- 运行时文件不可执行；符号链接的运行时路径和逃逸出 manifest 的引用会被拒绝。
- 运行时文档链接到仓库副本。

最后一条还有个坑的记录：不要把生成的运行时或 ZIP 提交到 `main`——Claude 的 marketplace catalog 是从仓库根安装的，多一份副本就会产生嵌套的 Claude manifest，而 Cowork 会拒绝它。

这些细节说明这个仓库有真实的发布流程，而不是「把 markdown 丢上去就行」。

## FAQ 里的诚实

`docs/faq.md` 有几段回答直接承认了代价，值得原样摘出来：

**「会不会让 SWE 变得多余？」** 不会。但代码生成会越来越多地委托给自动化代理，人类的工程重心会转向治理意图和评审架构决策。

**「文档量增加会不会造成人工评审瓶颈？」** 可能会。评审设计是有成本的，文档过多会变成瓶颈。建议先做优先级排序——用 EGM 回答「现在什么重要」，而不是什么都做，避免压垮评审和发布流水线。

**「这会不会拖慢开发速度？」** 取决于具体情况。对小而清楚的设计，评审耗时可能不划算；对不确定或有后果的变更，它可能通过提前暴露未决问题来减少返工。文档建议：对比总时间、有效发现数量和返工量；只完成 EGM 工作流本身，并不能证明生产力提升。

**「一次评审要多少成本、多长时间？」** FAQ 里的数字很具体。带实施计划的设计走「consolidated report」预设时，5 个阶段各跑一次，共 10 个评审者子代理；没有实施计划的只跑 Stage 5-8，7 个评审者。交互式预设每个阶段都会暂停，每个阶段的评审循环最多启动 3 个评审者，连续两轮干净才结束，5 轮时会停下来问，还要额外跑几轮取决于用户选择。所以交互式一次评审启动的评审者可能远超 10 个。

**「有替代方案吗？」** 有，而且不止一个。FAQ 的原话是 EGM 不是唯一的方式，它只是其中之一，「不管你选哪个工具，请记住：结果归你负责。」

**「零上下文的 agent，真能读出足够完整的设计吗？」** 有时能，有时不能。FAQ 承认 LLM 仍然非确定性，要求你像带一个新工程师那样判断：小错就调整，方向偏了就回去改设计。工具不替你做判断。

**「能公开分享评审案例吗？」** 可以，但 EGM 只在本地写文件、不外发数据（见 `docs/privacy.md`）；分享前要删掉密钥、个人名、内部路径和私有数据，因为报告可能复述输入原文，也不要贴原始会话记录。

FAQ 里还有两次实测记录值得单独拎出来当示例，因为它们把「一次评审到底多贵」从猜测变成数字（仓库明确声明这是单次运行，不是平均值，不能当基准值）：

| 运行 | 场景 | 评审者 | 耗时与 token |
|---|---|---|---|
| Antigravity CLI 1.4.5（2026-10-22） | brainstorm + draft + review，无中断、每阶段一遍、评审者直连 | 9 个（当时 Stage 5 还没加入 `egm-inventive-catalyst`） | 全流程 1398.7 秒 / 309,915 token；五个评审阶段 17 分 56 秒 |
| Claude Code 2.1.325（2026-11-15） | 169 行、无实施计划的设计，无中断、每阶段一遍 | 6 个（Stage 5-8，同一版本尚未加入 catalyst） | 每评审者 20,196–38,044 token，共 176,520；单人 27–44 秒；后续 Stage 7 复审再花 84,505 token |

这两次测量的口径并不干净——仓库自己列出了缺失项：Antigravity 那次没记录模型名和设计大小，token 是否含评审者自身会话未知；Claude Code 那次没记主会话 token 和总时长；两次都没测交互式评审，也没有换算成钱。所以正确的用法是把它们当**数量级参考**，而不是基准值。FAQ 还提醒：订阅制套餐可能在评审跑完前先触到用量上限——有一次 Claude Cowork 的 brainstorm+draft+review 就在 Stage 8 撞上上限，此时可以用 `egm-review` 的 `Step` 输入（阶段号 5–9）分阶段补跑。

这份 FAQ 的语气本身也是 EGM 设计的一部分——一个要求评审者「永远不要默认同意」的框架，它自己的文档也得诚实。

## 什么时候用

**适合**：

- 变更不确定、有后果，或者跨多个组件——这类变更里，未言明的假设最贵。
- 团队里有人会读设计文档，而不只是执行它。
- 你愿意接受「文档先行的成本」。

**先别用**：

- 小而清楚的修复。FAQ 自己说了，这种情况下评审成本可能不划算。
- 想靠它证明「我们的开发流程变快了」。FAQ 明确说不行。
- 评审者没有全新上下文可用（比如某些 IDE 集成）。那样跑出来的不是 Goldfish 评审，别骗自己。

**落地顺序建议**：先拿一份真实的设计文档跑一次 `egm-review` 的 consolidated 预设（非交互），数一下 10 个评审者实际找出了几条有效发现——这个数字比任何宣传都更能说明它对你团队有没有用。如果有效，再考虑把它接到日常流程里；一开始就上交互式预设会消耗大量对话轮次。

## 常见错误排查

| 症状 | 根因 | 处理 |
|---|---|---|
| 评审报告说「这份设计很清晰」，没有真发现 | 评审跑在同一个上下文里，根子没被隔离 | 换到支持子代理的宿主；没有 `invoke_subagent` 就别把同上下文输出当成 Goldfish 评审 |
| 子代理启动时报找不到 persona 或 standard 文件 | 只复制了 `skills/`，没带 `agents/` 和 `resources/document_standards/` | 按整包方式安装插件，这些目录是运行时依赖 |
| 实施计划写了却没进 Stage 9 | 语义切分线没被识别，`DetailedRange` 为空 | 用 `## Detailed Implementation Plan` 或同义标题做切分点，必要时按单选门手工指定 |
| 理解测试报告没有逐字改写 | 报告经过了 synthesizer，把 paraphrase 丢了 | Stage 6 必须直连 `egm-comprehension`，不经 `egm-synthesizer` |
| 报告只贴了行号引用，找不到证据 | Uninterrupted 流程要求 Blocker / Major 带可核对引用或标注 `unverified` | 补上目标文件路径 + 章节标题或短引文，否则标 `unverified` |
| 评审跑到一半停住 | 订阅套餐触到用量上限 | 用 `egm-review` 的 `Step` 输入从阶段 5–9 里挑未完成的阶段单独补跑 |

## 自测题

1. 为什么 Stage 6 刻意不传 `GoldfishContext`？如果传了，会破坏它想测的哪一项能力？
2. 一份带 `## Work Breakdown` 的设计文档，语义切分后 `FeatureRange` 和 `DetailedRange` 分别覆盖哪些内容？
3. consolidated 预设下，有实施计划和无实施计划的评审各启动多少评审者？为什么交互式预设会远超这个数字？
4. `egm-resolve` 把发现分成哪四类？为什么「允许评审意见被反驳」是重要设计？
5. 你的宿主是 Antigravity IDE 独立版，能装 EGM 吗？依据是什么？

<details>
<summary>参考答案</summary>

1. Stage 6 测的是文档自包含性——一个零上下文的 naive reader 能否读懂。给了 `GoldfishContext`，评审者就能靠外部资料补全文档没写的东西，恰好把要测的能力掩掉。
2. `Work Breakdown` 是实施计划同义标题，该行是切分线：`FeatureRange = 1..(L-1)`（设计意图），`DetailedRange = L..End`（实施细节）。Stage 6 只看前者，Stage 9 只看后者。
3. 有实施计划 10 个评审者（Stage 5–9 各一次），无实施计划 7 个（只跑 Stage 5–8）。交互式预设在 Stage 7/9 走 `egm-review-loop`，每轮重启 3 个评审者、连续两轮干净才结束，5 轮还会停下来问用户，加上 synthesizer 可能复制评审者、失败重试，数量远超 10。
4. `PROPOSE FIX`、`CONTEST`、`ESCALATE`、`DECLINE`。允许反驳意味着评审结论不是必须照做的命令，起草方可以带着理由拒绝，避免评审者变成新的权威瓶颈。
5. 不支持。文档标注 Antigravity IDE 独立版拿不到创建全新上下文子代理的 `invoke_subagent` 工具，而这正是 Goldfish 评审的前提；没有该工具时 `egm-review` 等技能会停下并告知用户。

</details>

## 进阶方向

- **从数字判断值不值**：照 FAQ 的口径，在自己的真实任务上对比总耗时、有效发现数、返工量，而不是只看「跑完了 EGM」。
- **先读一手仓库**：`skills/egm-review/SKILL.md` 定义了阶段和门，`resources/execution_instructions.md` 定义了隔离与 Artifact-First 规则，`docs/harnesses.md` 定义了宿主差异；协议仍在 0.x 快速变动，本文细节以这些文件为准。
- **小改动走 EGM Lite**：FAQ 明确建议小而清楚的变化用 `/egm-lite` 或常规流程，把完整评审留给不确定或有后果的设计。

## 它真正在解决的问题

EGM 的技术动作是「开一个没上下文的新会话，让它按预设人格读你的文档」。真正值得琢磨的是它对「AI 自我评审」这个问题的诊断。

代码代理写设计文档的过程里，模型的推理、假设、取舍都留在上下文里。让同一个模型在同一个上下文里评审这份文档，等于让它评判自己三分钟前的输出——它会记得为什么选了这个方案，然后不自觉地为这个方案辩护。哪怕评审标准写得很严格，只要上下文没隔离，评审就退化成了复述。

清空上下文是一个粗暴但有效的强制手段。它不指望模型克服自己的偏见，而是从机制上消除偏见产生的条件。代价是评审者失去了起草时的上下文——所以 EGM 才需要 `GoldfishContext` 这个机制：把评审确实需要的项目背景，作为文件显式传进去，而不是靠继承对话历史。

这个取舍是整个方法最有价值的部分：**隔离是默认状态，上下文是显式补充**。和「让模型自己写完再自己检查」相比，它多花了一次子代理调用的成本，换来的是评审结论不再被起草时的推理污染。

值得留意的是，这个仓库 2026 年 9 月 13 日才创建，到 12 月 20 日大约三个月，已经有约 27,634 stars、2,059 forks，Apache-2.0 许可，主要语言 Python，开放 issue 129 个（以上为 2026-12-20 从 GitHub API 读取的快照，会持续增长）。v0.2.0 版本发布于 12 月 4 日（v0.1.0 是 10 月 27 日，v0.1.1 是 11 月 6 日）。发布三个多月就有 2.7 万星说明关注度高，但版本号诚实地停在了 0.2——技能协议和评审规则仍在快速变动期。文中所有流程细节均取自 `skills/egm-review/SKILL.md`、`resources/execution_instructions.md`、`resources/document_standards/` 下的标准文件、`agents/` 下的十份 persona、`docs/harnesses.md`、`docs/faq.md`、`docs/directory.md` 与 `README.md`。
