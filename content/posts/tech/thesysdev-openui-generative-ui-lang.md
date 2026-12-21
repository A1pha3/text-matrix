---
title: "OpenUI Lang：把生成式 UI 写成一行一语句的小程序，省下的 token 换来流式渲染"
date: "2026-12-06T03:32:00+08:00"
slug: "thesysdev-openui-generative-ui-lang"
github_repo: "thesysdev/openui"
source_key: "gh:thesysdev/openui"
description: "OpenUI 用一门行式 DSL 取代 JSON 树来描述界面，1.0 规范把流式解析、错误降级、增量编辑写成了可测的字节级契约。本文拆解它的语言设计、67% token 节省是怎么测出来的，以及 21 个包铺开后哪些部分值得用、哪些是重复建设。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["TypeScript", "LLM", "dsl"]
---

模型生成界面这件事，难点不在「让它输出 HTML」——输出 HTML 太容易了，难在流式。token 是一块一块吐的，JSON 树要到最后一个 `}` 才闭合，而用户等的是三秒内看见东西。

OpenUI 的做法是换掉中间格式：不生成 JSON 树，也不生成 HTML，而是生成一门行式 DSL，一行一条语句，每个 token 到达后页面都能多出一块。

```openui-lang
root = Card([header, chart])
header = Header("Monthly Revenue", "Last 6 months")
chart = BarChart(labels, [series])
labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun"]
series = Series("Revenue", [12000, 15000, 14000, 18000, 21000, 25000])
```

第一行给了骨架，后面几行逐个填进去。这段程序一共 5 行，模型吐到第 1 行时页面就能渲染一个空卡片，吐到第 5 行时图表才有数据。

> 这篇文章想解决三件事：这门语言的设计约束为什么长这样；仓库自己公布的「比 JSON 省 67% token」是什么口径、能不能信；以及 21 个包目录铺开后，一个团队到底该用哪几个。

## 系统地图：三个角色，一条链路

规范把参与方分成三个角色，这套划分是理解全部设计的钥匙：

- **模型（generator）**：写 OpenUI Lang。
- **客户端（client）**：解析并渲染，React 里叫 `Renderer`。
- **宿主（host）**：你的应用，调模型、给工具、存消息。

```mermaid
flowchart LR
    U([用户]) -->|提问| App["你的应用 / host"]
    App -->|"system prompt（由组件库生成）+ 用户消息"| LLM["模型"]
    LLM -->|"openui-lang 流"| App
    App --> R["OpenUI 渲染器"]
    R -->|边流边画| U
    R -->|"query / mutation"| Tools["你的数据与工具"]
    Tools -->|活数据| R
    U -->|点击 / 提交表单| App
```

关键的一环在虚线那一段：**system prompt 不是手写的**，而是从组件库生成的。组件库是唯一的事实来源——你允许模型用哪些组件，它就只教模型用哪些组件，同时顺手生成对应的 JSON Schema 供运行时校验。

```tsx
import { generateSystemPrompt } from "@openuidev/lang-core";
import { openuiLibrary, openuiPromptOptions } from "@openuidev/react-ui";

const systemPrompt = generateSystemPrompt({
  library: openuiLibrary.toSpec(),
  promptOptions: openuiPromptOptions,
});
```

组件签名通过 Zod 定义，`toSpec()` 把它们转成 JSON Schema，prompt 生成器和运行时校验读的是同一份定义。改了组件签名，模型被教会的和运行时检查的会同时跟着变，两边不会漂移。

## 语法为什么长这样

`spec/language.md` 有 43 KB，用的是 RFC 2119 的措辞（MUST / MUST NOT / SHOULD），并给每个规范小节都挂了对应的 conformance fixture。这份严格程度在同类项目里少见，它意味着「行为」不是 README 里的描述，而是可被第三方实现验证的契约。

几个约束值得单独看。

**首字母大小写决定语义。** 标识符匹配 `[a-zA-Z_][a-zA-Z0-9_]*`，大写开头是组件调用，小写开头是引用：

```openui-lang
btn = Button("Save changes", saveAction, "primary")
```

渲染器收到的是 `{ label: "Save changes", action: saveAction, variant: "primary" }`。参数是位置参数，顺序由组件库定义；`null` 可以跳过中间的可选参数。这比 JSON 的具名键省字，但代价是顺序耦合——组件库调整 props 顺序，已有的 prompt 和历史消息里的程序就都变了。

**前向引用合法。** 名字可以在定义之前使用，模型可以先写布局再写数据：

```openui-lang
root = Card([title, kpis, refreshBtn])
title = Header("Support Overview")
kpis = Stack([openCount, closedCount])
```

引用一个还不存在的名字不算错误，叫「未解析」。规范说得很明确：这意味着「还没到」，不是「错了」。流式渲染时 `Stack` 先显示一个指标，等 `closedCount` 到达再补上第二个。

**`$` 是状态，`@` 是函数和动作。** 规范把这两类前缀写进了保留名表，客户端不得赋予它们别的含义。`$status = "open"` 是状态变量，`@Count(tickets.rows)` 是内置函数，`@ToAssistant("Hi")` 是动作。`Query` 和 `Mutation` 是两种语句形态，`Action` 是表达式形态。

**语句边界的三条规则。** 换行只在三种情况下不结束语句：括号未闭合、字符串未闭合、三元表达式未写完。

```openui-lang
status = $count > 0
  ? "Has items"
  : "Empty"
```

规范特别强调：批量解析器、流式解析器、增量合并器在这三条边界上必须逐字节一致。这是整个设计里最容易被实现者忽略、也最难测的一条。

## 流式：为什么每个 chunk 之后都能渲染

规范第 4 节把流式拆成七条规则，其中三条是核心机制。

**待定尾巴（pending tail）。** 最后一个完整语句之后的文本，每个 chunk 到达时都重新解析一次：未闭合的字符串隐式补上结尾（如果文本停在转义符中间，先补一个 `\`），未闭合的括号按逆序补齐，不匹配的闭合括号被跳过且不动括号栈。补齐后仍解析失败的待定语句不产出。

**待定不覆盖已完成。** 一个靠隐式补齐才成立的名字，如果已经有了一个完整的同名语句，这个待定语句被丢弃。

**流式等于批量。** 规范的原话是：流结束时，结果必须等于对全文做一次批量解析的结果——语句、入口、错误、状态默认值全都一样。这条把「流式渲染」和「完整解析」绑成了一个可测命题，而不是两套各说各话的实现。

还有两条限制值得注意。**Query 和 Mutation 在流式期间不得运行**，只有状态声明会随到达初始化。**语言里没有结束标记**，由宿主来终止（React 里就是 `isStreaming` 变成 false）；存储的消息用 `]]>openui:end` 记录。

## 错误：丢掉最小的一块

规范第 8 节的标题就是规则：*A mistake removes the smallest possible unit, and everything else renders.* 一次错误只移除尽可能小的单元，其余部分照常渲染，而且每一次移除都会被报告。

错误的形状是固定的，可以直接贴回模型对话：

```json
{
  "source": "parser",
  "code": "missing-required",
  "statementId": "chart",
  "component": "BarChart",
  "path": "/labels",
  "message": "missing required field \"/labels\"",
  "hint": "Signature: BarChart(labels*, series*, variant). * marks required"
}
```

错误码分两层。`fatal` 意味着什么都不渲染，只有 `parse-failed`（有文本但解析不出语句）、`parse-exception`（解析器自己崩了）和没有兜底入口时的 `no-root` 三个。其余全部是「局部降级」：

| 错误码 | 降级行为 |
|---|---|
| `unknown-component` | 丢掉该组件 |
| `missing-required` / `null-required` | 有 schema 默认值就填默认值，否则丢组件 |
| `type-mismatch` | 有默认值用默认值；可选参数或数组项被移除；必填参数丢组件 |
| `excess-args` | 丢掉多余参数，组件照常渲染 |
| `unknown-function` | 调用求值为 null，语句保留 |
| `query-cycle` | 环内的 query 不运行，保持默认值 |
| `tool-not-found` | query 保持默认值，hint 里列出可用工具 |

这套降级规则是「生成式 UI」能落地的技术前提。模型写错一个 prop 的类型，如果整个页面就白了，用户不会第二次再来。

## 数据与动作：Query / Mutation / Action

界面上那些「点了会变」的部分，靠三个原语驱动。

`Query(tool, args, defaults, refreshSeconds?)` 是读。参数依次是工具名、参数对象、数据到达前先显示的结果，以及可选的刷新间隔。

```openui-lang
$status = "open"
tickets = Query("listTickets", { status: $status }, { rows: [] })
openCount = @Count(tickets.rows)
```

Query 的生命周期有几条值得记：

- Query 在流式结束时才运行，以后只要它的 `args` 里读到的 `$variable` 变化就重跑。
- Query 的工具名或 `args` 如果读了另一个 query 的结果，它会等那个 query 有结果后再跑。**互相读结果的 query 永远无法先跑**——客户端报 `query-cycle`，环内的 query 都不运行，保持默认值。
- 换参数重新取数时，旧结果在请求飞行期间继续显示；过期参数的结果被丢弃。
- 三个保留键 `__openui_loading` / `__openui_refetching` / `__openui_errors` 向宿主暴露取数状态，但表达式读不到它们。

`Mutation(tool, args)` 是写，而且**只在 `@Run` 时执行，绝不在加载时执行**。它的 `args` 在执行时求值，引用解析为 `{ status, data, error }`，`status` 是 `idle` / `loading` / `success` / `error`。`loading` 期间第二次运行会被拒绝。

Action 是 `@` 形式的调用。内置的有 `@Set($var, value)`（写状态）、`@Reset($a, $b)`（恢复默认值）、`@Run(ref)`（跑 mutation 或重取 query）、`@ToAssistant(message, context?)`（把消息发回对话）、`@OpenUrl(url)`。

三个细节容易踩坑：

**一个 action 不需要包装。** `Button("Save", @ToAssistant("Save"))` 等于 `Button("Save", Action([@ToAssistant("Save")]))`。多个 action 才需要 `Action([...])`。

**但一个裸数组不是 Action。** `[@Set($saved, true), @ToAssistant("Saved")]` 是普通数据——一个 action 对象的列表，不报错，但组件拿到的是原样。

**mutation 失败会中断剩余 action；query 取数失败不会。** `@Run` 作用在 query 上时不中断后续动作。

这些规则看起来琐碎，但它们决定了一个界面在真实数据下能不能用。

## 增量编辑：只回传改动的语句

编辑态下模型不重写整个程序，只回传一个补丁，宿主按名字合并：补丁里出现的名字替换原语句，新名字追加，没出现的保留；顶层的 `name = null` 表示删除该语句。

```openui-lang
root = Card([title, chart])
title = Header("Monthly Revenue")
chart = BarChart(labels, [series])
```

模型只要把 `title` 那一行改了，其余四行原样不动。这对 token 和对用户的视觉连续性都是好事——页面不会因为一次小改动而整体重建。

规范也规定了合并时机：补丁流完才合并一次。中途合并会删掉「半个 `root` 还够不到的语句」。

## 那 67% 是什么口径

仓库的 benchmarks 目录给出了完整的方法学和可复现步骤，这是本文最看重的一部分——因为 token 效率这类数字最容易被选择性呈现。

方法链条是这样的：固定 7 个 UI 场景的 prompt，用 `gpt-5.2`、`temperature: 0`、流式补全各生成一次 OpenUI Lang；用 `createParser(schema)` 解析成 AST，位置参数按 `schema.json` 映射成具名 props；再把**同一个 AST** 投影成另外三种格式——Thesys C1 JSON（规范化组件树）、Vercel JSON-Render（RFC 6902 patch 流）、YAML；最后用 `tiktoken` 的 `encoding_for_model("gpt-5")` 数所有产物里的 token。

测的是「同一份 UI 的四种编码表示，token 数差多少」。不是测「生成速度」，也不是测「渲染性能」。

| 场景 | YAML | Vercel JSON-Render | Thesys C1 JSON | OpenUI Lang | vs Vercel | vs C1 |
|---|---:|---:|---:|---:|---:|---:|
| simple-table | 316 | 340 | 357 | 148 | -56.5% | -58.5% |
| chart-with-data | 464 | 520 | 516 | 231 | -55.6% | -55.2% |
| contact-form | 762 | 893 | 849 | 294 | -67.1% | -65.4% |
| dashboard | 2128 | 2247 | 2261 | 1226 | -45.4% | -45.8% |
| pricing-page | 2230 | 2487 | 2379 | 1195 | -52.0% | -49.8% |
| settings-panel | 1077 | 1244 | 1205 | 540 | -56.6% | -55.2% |
| e-commerce-product | 2145 | 2449 | 2381 | 1166 | -52.4% | -51.0% |
| **合计** | **9122** | **10180** | **9948** | **4800** | **-52.8%** | **-51.7%** |

README 说的「up to 67% fewer tokens than JSON」指的是 contact-form 这一行相对 Vercel JSON-Render 的 -67.1%，是七个场景里的最好情况，不是平均值。整体口径是 45%–67%，七个场景相对 Vercel JSON-Render 的中位数是 55.6%。

这个 benchmark 能推出什么、不能推出什么需要说清楚：

- **能推出**：在同样的组件库约束下，用位置参数 + 行式语句表达界面，比嵌套 JSON 树省 token，省的原因是重复的键名和不必要的结构字符。
- **不能推出**：端到端延迟一定更低。token 数少不等于首字节更快——解码速度、模型侧的开销、网络传输都要算。仓库的方法学里也提到会记录 TTFT 和 TPS，但 README 的主表只列 token 数。
- **不能推出**：对所有 UI 都成立。7 个场景都是「结构清晰、表单和图表为主」的界面，复杂的嵌套交互界面会是什么样，没测。
- **不能推出**：与任何具体模型的比较。tiktoken 的 gpt-5 编码器只是一个统一的计数尺度。

另外注意 benchmark 的一个设计细节：三种对照格式都是从**同一个 AST** 投影出来的，不是让三个模型分别生成。这避免了「模型更擅长写 JSON」带来的混淆——变量只有编码方式一个。这是这份 benchmark 做得扎实的地方。

## 21 个包：怎么挑

`packages/` 下的目录有 21 个，按用途分成几类：

**核心（框架无关）**
- `lang-core`：解析器、prompt 生成、运行时求值、类型层，不依赖任何前端框架。
- `server`：服务端工具，包括 OpenUI Gateway。
- `openui-cli`：脚手架和 prompt / JSON Schema 生成。

**前端运行时**
- `react-lang`：定义组件库、生成 prompt、在 React 里渲染。
- `react-headless`：自带聊天 UI 的场景，提供无头聊天状态和流式适配。
- `react-ui`：预置聊天布局、UI 原语和两套组件库。
- `react-components`：React 组件库。
- `vue-lang` / `svelte-lang` / `angular-lang` / `swift-lang`：对应框架的绑定。
- `browser-bundle`：CDN / iframe / 无构建场景的浏览器包。

**组件库**
- `libraries`：内置组件库集合，含 `dashboard`、`intelligent-ui`、`intelligent-ui-swift` 三套。
- `channels`：多渠道接入。

**集成**
- `langchain`：LangChain / LangGraph 的 agent transformer 和 server 辅助，通过 AG-UI 流式传输。
- `a2ui`：A2UI v1.0 协议客户端，可选 React 渲染器。
- `assistant-ui`：assistant-ui 的 tool UI 渲染器。
- `react-email`：模型生成邮件。
- `devtools`：开发期的 OpenUI Inspect 组件。
- `observability` / `observability-cloud`：事件总线和云端汇聚。

值得注意的是仓库近期还在往两端扩：2026 年 12 月 5 日的两次提交分别加了 `swift-lang` 和 `intelligent-ui-swift`（SwiftUI 渲染器），`packages/` 里已经有 `swift-lang` 目录，而 `libraries/` 下也已经多了 `intelligent-ui-swift`。同时 `a2ui` 包把 OpenUI Lang 的组件载荷接到 A2UI v1.0 协议上，`context7.json` 说明项目接了 Context7。

版本节奏也说明项目在活跃期：`@openuidev/lang-core@1.2.1` 和 `react-lang@1.2.1` 都在 12 月 4 日发布，`react-ui@0.20.3` 是 12 月 3 日，`devtools@0.3.2` 是 12 月 4 日。`lang-core` 和 `react-lang` 到 1.x，`react-ui` 还在 0.20，UI 层的 API 仍可能变。

## 什么时候该用它

**适合**：

- 你的产品需要模型直接产出界面元素（图表、表单、表格、看板），且这些元素有明确的组件约束。
- 流式体验是硬要求——用户在等首屏。
- 你愿意为「受控的组件集合」付出设计成本：模型只能用它允许的组件，这是安全边界也是效果边界。

**不适合**：

- 只有一个固定流程的 chatbot，没有需要动态生成的界面。
- 界面本身需要模型生成任意 HTML/CSS——那不是这门语言的目标，它做的是「从你的组件库里选」。
- 你还没有想清楚组件库。prompt 从组件库生成，组件库没定下来，整条链路就是空的。

**落地顺序建议**：先用 `lang-core` + `react-lang` + `react-ui` 跑通最小闭环——定义 3 到 5 个组件，生成 prompt，把模型输出丢给 `Renderer`。这一步能验证你的组件定义是否足够表达模型想表达的东西。跑通之后再考虑 `langchain` / `a2ui` 这类集成包，而不是反过来。

## 语言规范那一页最值得读

如果只读这个仓库的一份文件，读 `spec/language.md`。它 43 KB，规定了词法、语句边界、求值、错误码、流式七条规则、增量编辑、状态与表单的完整语义，每个小节末尾都挂着 fixture 名。`spec/fixtures/1.0/` 里是纯文本的用例和期望 JSON 结果，任何语言的实现者都可以拿来验证自己的解析器、流式行为、求值和动作执行是否一致。

这比 README 里的任何数字都更能说明这个项目的成色：它不只是在做一个库，它在定义一门语言，并且愿意为这门语言的可互操作性付出写规范和写测试用例的成本。

截至 2026 年 12 月 6 日，这个仓库有 18035 stars、1311 forks，主要语言 TypeScript，MIT 许可，2024 年 12 月创建，12 月 5 日仍在提交；开放 issue 225 个，订阅者 56 人。GitHub API 读取的元数据与文中所有规范细节均取自 `spec/` 三个文档、`benchmarks/README.md` 与 `packages/` 目录列表。
