---
title: "Embabel：Spring 创造者打造的 JVM Agent 框架，用 OODA 循环做运行时规划"
date: 2026-08-07T03:24:02+08:00
lastmod: 2026-10-06T12:00:00+08:00
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["Agent框架", "Kotlin", "LLM"]
description: "Embabel 是 Spring 创造者 Rod Johnson 主导的 JVM Agent 框架：强类型领域模型支撑 Action、Goal、Condition，默认用 GOAP 在运行时生成计划、每个 Action 完成后重规划，本文对照 README 与官方发布数据拆解它的规划机制、三种执行模式和工程化配套，并给出选型判断。"
slug: embabel-agent-framework
github_repo: "embabel/embabel-agent"
source_key: "gh:embabel/embabel-agent"
---

判断 Embabel 值不值得进你的技术栈，先看三个容易被忽略的事实。**它的规划器默认是 GOAP**——一个来自游戏 AI 的经典规划算法，不是"让 LLM 每步选工具"；**同一个 Agent 有三种执行模式**，从代码点名调用到平台自主组装，开放度和确定性逐级变化；**测试是它的一等公民**，README 把"易于测试"列为目标，Action 可以像普通 Spring Bean 一样被 mock 和断言。

这三点合起来指向一个判断：Embabel 做的不是"Java 版 LangChain"，而是把 Spring 沿用二十年的控制反转搬到 Agent 场景——开发者用普通的 Kotlin/Java 类定义能力与目标，流程由框架在运行时规划。这套思路的原班人马（Spring 创造者 Rod Johnson）正在把它复刻到 Agent 世界。

本文的依据只有两类：仓库 `embabel/embabel-agent` 的 README 与文档（main 分支，2026-10-06 取），以及 Maven Central 与 GitHub API 的公开数据。README 没有写的内容会显式标注，不推测。

## 项目坐标

| 项 | 值 | 出处 |
|------|------|------|
| 定位 | JVM 上的 Agent 框架，把 LLM 提示交互与代码、领域模型无缝混排，支持面向目标的智能寻路 | README 首段 |
| 主导者 | Rod Johnson（Spring 框架创造者），GitHub 账号 `johnsonr`，1,826 次提交居首 | README "From the creator of Spring"、contributors 接口 |
| 语言与许可 | Kotlin 编写（对 Java 提供自然的使用方式），Apache 2.0 | README、GitHub 仓库接口 |
| 规模与活跃度 | 4,489 星 / 441 复刻 / 67 名贡献者；仓库 2025-04-10 创建，2026-10-05（数据取数前一天）仍有推送 | GitHub 仓库接口，2026-10-06 取 |
| 版本线 | 最新 v1.5.3（2026-10-05 发布）；v1.0.0 于 2026-07-20 发布 | Releases 页、Maven Central |
| Maven 坐标 | `com.embabel.agent:embabel-agent-starter`（0.2.0 起发布到 Maven Central） | README、maven-metadata |
| 文档 | [docs.embabel.com](https://docs.embabel.com/embabel-agent/guide/1.5.0-SNAPSHOT/)；[hub.embabel.com](https://hub.embabel.com) 是一个用 Embabel 自身构建的、能用自然语言回答框架问题的 Agent | README 徽章与 "Talk to the Docs" 一节 |
| 名称由来 | Em-BAY-bel /ɛmˈbeɪbəl/。"babel" 取自巴别塔（也致敬道格拉斯·亚当斯的巴别鱼），寓意把人类意图翻译成 JVM 代码与 AI 模型；谐音 "enable" | README "Why the name Embabel?" |

一个反映项目风格的细节：官方文档站本身就是 Embabel Agent——项目自称践行"极限吃自己的狗粮"，用 AI Agent 辅助编码、文档与社区运营，同时要求"提交者对合并进来的 Agent 贡献负全责，代码必须人类可读"（README Dog Food Policy）。

## 目录

- [项目坐标](#项目坐标)
- [核心概念：四个名词与一个产物](#核心概念四个名词与一个产物)
- [关键机制一：GOAP 规划器，规划是可插拔的](#关键机制一goap-规划器规划是可插拔的)
- [关键机制二：三种执行模式，开放度逐级递增](#关键机制二三种执行模式开放度逐级递增)
- [关键机制三：强类型领域模型](#关键机制三强类型领域模型)
- [关键机制四：可观测性与可测试性](#关键机制四可观测性与可测试性)
- [一次完整执行：星座新闻 Agent](#一次完整执行星座新闻-agent)
- [与 LangChain / LangGraph / Spring AI 的关系](#与-langchain--langgraph--spring-ai-的关系)
- [快速上手](#快速上手)
- [适用边界：适合谁，不适合谁](#适用边界适合谁不适合谁)
- [常见问题](#常见问题)
- [维护指引与事实边界](#维护指引与事实边界)
- [参考资料](#参考资料)

## 核心概念：四个名词与一个产物

Embabel 对 Agent 流程的建模只有四个概念，外加一个运行时产物（README "Key Concepts" 原文语义）：

- **Action（动作）**：Agent 执行的步骤。
- **Goal（目标）**：Agent 想达成什么。
- **Condition（条件）**：执行某个 Action 前、或判定目标达成前要评估的谓词；每个 Action 执行完后会重新评估。
- **Domain Model（领域模型）**：支撑整个流程的对象模型，向 Action、Goal、Condition 供数。
- **Plan（计划）**：达成目标的一串 Action 序列——由系统在运行时动态生成，不是程序员排好的；每个 Action 完成后系统重新规划，以适应新信息、观察上一步的效果。

README 对这套机制的概括是一句话："This is effectively an OODA loop"（这实质上是一个 OODA 循环）。OODA（Observe–Orient–Decide–Act，观察—调整—决策—行动）原是军事战略概念：读领域模型是观察，条件重估是调整，规划器算出下一步是决策，执行 Action 是行动，然后回到观察。

还有一个容易读漏的旁注：应用开发者通常不必直接操纵这些概念——大多数 Condition 由代码里定义的数据流推断出来，框架自动推导前置与后置条件。日常写 Embabel 应用，体验接近写普通 Spring 服务。

先画一张地图，把四概念、Plan 和 LLM 的位置摆对：

```mermaid
graph TB
    DM[Domain Model<br/>领域模型]:::dm
    A[Action<br/>动作]:::a
    C[Condition<br/>条件]:::c
    G[Goal<br/>目标]:::g
    P[Plan<br/>运行时产物]:::p

    A -->|读写| DM
    C -->|评估| DM
    A -->|"@AchievesGoal 宣告达成"| G
    P -->|编排执行| A
    A -->|完成后：条件重估 + 重新规划| P
    P -.->|服务于| G

    classDef dm fill:#fef3c7,stroke:#d97706
    classDef a fill:#dcfce7,stroke:#16a34a
    classDef c fill:#fae8ff,stroke:#a855f7
    classDef g fill:#dbeafe,stroke:#2563eb
    classDef p fill:#fee2e2,stroke:#dc2626
```

注意读写关系：**写领域模型的只有 Action**（以及初始化它的用户代码），Condition 只读不写。规划器读的是 Action 的前置/后置条件签名，由此推导计划。

## 关键机制一：GOAP 规划器，规划是可插拔的

"超越有限状态机"不是宣传话术，README 给出了具体算法。规划步骤是可插拔的（"The planning step is pluggable"），默认实现是 **GOAP**（Goal Oriented Action Planning，面向目标的行为规划）——游戏 AI 里常用的一类规划算法，从目标反向推导所需的动作链，按世界状态和前置/后置条件做动态决策与动作选择。这解释了 Embabel 的一个差异化能力：给系统增加新的领域对象、Action、Goal 和 Condition，就能扩展系统能力，而不用改任何流程定义或既有代码——新组合是规划器自己找出来的。

README 同时明确：Goals、Actions 和 Plans 本身不绑定 GOAP。框架开箱即用地支持 **Utility AI**（效用驱动 AI）——同样那批 Action，改按（可能动态变化的）效用分数选择动作，而不是严格的前后置条件。适用面是探索式、开放性任务：不追求某个具体目标，而是让整体收益最大化。

对"要不要每步都问 LLM"这个流行设计，Embabel 给出的是否定答案：LLM 负责单步内的转换（后面会看到 `Ai` 接口的用法），**步与步之间的流程由规划算法决定**。代价是开发者要放弃一部分流程控制权——你需要把领域建模好、把 Action 的输入输出类型设计对，规划器才有足够信息做对决策。README 说系统"能执行它没有被显式编程的任务，办法是把已知步骤按新顺序组合"，这个能力的上限取决于建模质量。

## 关键机制二：三种执行模式，开放度逐级递增

框架经 `AgentPlatform` 执行，README 定义了三种模式，差别在于"谁来决定跑哪个流程"：

| 模式 | 触发方式 | 流程边界 | 适合 |
|------|----------|----------|------|
| **Focused（聚焦）** | 用户代码点名调用某个 Agent 并传入输入 | 完全确定，代码说了算 | 事件驱动的代码流程：收到一条消息、一个 webhook，跑指定 Agent |
| **Closed（封闭）** | 用户意图被分类，从平台已知的 Agent 里选一个 | 选择是动态的，但只执行该 Agent 内定义的 Action | 入口统一、能力固定的助手类应用 |
| **Open（开放）** | 评估意图后，平台动用**全部**已知 Goal 与 Action，现场组装一个定制 Agent | 平台只在"确信某个 Goal 适用"时才行动；`GoalChoiceApprover` 接口可进一步收紧 | 能力池大、任务不可预知的场景 |

README 对 Open 模式的两句定性值得原样引用："Open mode is the most powerful, but least deterministic."（最强大，但确定性最差）；"Even in open mode, the platform will only perform individual steps that have been specified."（即使在 Open 模式下，平台也只会执行被明确定义过的单个步骤）。第二句是 Embabel 安全模型的底座——自由度在"选择与组装"这一层，不在"步骤内容"这一层。（若步骤本身是 LLM 转换，提示词由用户代码控制，输出仍是非确定的——框架的边界在流程，不在模型。）

Roadmap 上还有两种未来模式：Evolving（同一进程内动态追加 Goal）与联邦（跨 Embabel 系统及第三方框架纳入远程 Action 与 Goal）。这两项 README 明说尚未落地，选型时不要当作现有能力。

## 关键机制三：强类型领域模型

Embabel 的强类型要解决的不是"少写 bug"，而是提示词与代码的交界处没有类型检查这个老问题。README 的原话是："Everything is strongly typed and prompts and manually authored code interact cleanly. No more magic maps. Enjoy full refactoring support."（一切皆强类型，提示词与手写代码干净交互；告别什么都往 Map 里塞的写法，享受完整的重构支持。）

写法是普通 Kotlin/Java：Action 是标注了 `@Action` 的方法，参数类型就是它需要的数据，返回类型就是它产出的数据；目标用 `@AchievesGoal` 标注在最后一个 Action 上。下面摘录 README "Show Me The Code" 官方示例（Kotlin 版，星座新闻查找器）的主干：

```kotlin
@Agent(description = "Find news based on a person's star sign")
class StarNewsFinder(
    // HoroscopeService 之类的服务由 Spring 注入
    private val horoscopeService: HoroscopeService,
    // 可由 Spring 外部化配置
    @param:Value("\${star-news-finder.story.count:5}")
    private val storyCount: Int = 5,
) {

    @Action
    fun extractPerson(
        userInput: UserInput,
        ai: Ai
    ): StarPerson =
        // 所有提示词都是类型安全的
        ai.withDefaultLlm()
            .createObject("Create a person from this user input, extracting their name and star sign: $userInput")

    // 这个 Action 不用 LLM——Embabel 让 LLM 调用与普通代码自然混排
    @Action
    fun retrieveHoroscope(starPerson: StarPerson) =
        Horoscope(horoscopeService.dailyHoroscope(starPerson.sign))
}
```

这个类还有两个 Action，上面的摘录没有包含。`findNewsStories` 的写法是 `@Action(toolGroups = [ToolGroup.WEB])`——`toolGroups` 声明本 Action 运行所需的工具组（这里是联网），方法体是一段带占位符的英文提示词，让 LLM 携带搜索工具生成查询并汇总新闻；`writeup` 则叠加 `@AchievesGoal(description = "Write an amusing writeup for the target person based on their horoscope and current news stories")`，表示完成这个 Action 即视为目标达成、流程可以结束，方法体用高温参数的 LLM 生成最终稿件。完整实现见 README 的 "Show Me The Code" 一节。

配套的领域类型同样是普通 data class，Jackson 注解负责给 LLM 描述字段含义：

```kotlin
@JsonClassDescription("Person with astrology details")
data class StarPerson(
    override val name: String,
    @get:JsonPropertyDescription("Star sign")
    val sign: String,
) : Person

data class Horoscope(val summary: String)

data class RelevantNewsStories(val items: List<NewsStory>)
```

注意 `extractPerson` 的返回值：LLM 的自由文本输出被约束成 `StarPerson` 类型，下游方法签名直接消费它——类型在这里同时充当了"提示词产出契约"和"编译期依赖声明"。规划器也正是读这些类型签名来推导 Action 之间的先后关系的。

另一个 README 明确支持的能力：领域对象可以带行为。在领域类的方法上标注 Spring AI 的 `@Tool` 注解，对象进入作用域时这些工具会自动暴露给 LLM。README 顺带警告：确认工具是安全的再暴露，再好的 LLM 也可能手滑——能改数据、删数据的方法，更适合写成普通的非工具方法，由代码 Action 显式调用。

## 关键机制四：可观测性与可测试性

**可观测性**走 OpenTelemetry：加入 `embabel-agent-starter-observability` 依赖并选配导出器（Zipkin 最简单，无需账号；Langfuse 面向 LLM 场景，官方文档给的是第三方 `com.quantpulsar:opentelemetry-exporter-langfuse` 依赖），再加几行 YAML。"零代码变更"的准确含义是**不改业务代码**——依赖与配置还是要加的。自动追踪的范围（README 原文列表）：Agent 生命周期、每个 Action 的子 span、带 token 用量的 LLM 调用、带输入输出的工具调用、规划与重规划迭代、状态迁移。

自己的方法要进调用链，用 `@Tracked` 注解（可以指定 `TrackType` 与描述），在 Agent 执行内被调用时会自动嵌到当前 Action 之下：

```java
@Tracked(value = "callPaymentApi", type = TrackType.EXTERNAL_CALL, description = "Payment gateway call")
public PaymentResult processPayment(Order order) {
    // Your logic here
}
```

**可测试性**的地位更高——README 把它与 Spring 类比："正如 Spring 让早期企业 Java 应用变得可测，这个框架让 AI 应用变得可测"。所有 Agent 都是普通 Bean，单测里直接构造、mock 依赖、调用单个 Action 方法；`FakeOperationContext` 可以预定 LLM 返回、事后断言收到的提示词内容。官方测试示例断言三件事：提示词里包含了人物与新闻摘要、LLM 调用没有带任何工具组——提示词本身成了被测对象。

Agent 系统的调试难，难在中间状态不可见。Embabel 的对策是把领域模型、规划迭代都纳入可观测与可测试范围，调试手段因此是常规工程手段而不是"看运气重跑"。

## 一次完整执行：星座新闻 Agent

把机制串起来。场景：用户在 Spring Shell 里输入 `execute "Lynda is a Scorpio, find news for her"`（README 的示例命令，`-p` 记录提示词、`-r` 记录 LLM 响应）。

```text
用户输入
   │
   ├─ 1. 平台选 Agent        Closed 模式：意图分类命中 StarNewsFinder
   │                         （选择动态，但只执行该 Agent 内定义的 Action）
   ├─ 2. GOAP 规划           从 writeup 的 @AchievesGoal 反推：
   │                         writeup 需要 StarPerson + RelevantNewsStories + Horoscope，
   │                         三者只有 UserInput 是现成的，其余由前置 Action 产出
   ├─ 3. extractPerson       LLM 把自由文本转成 StarPerson（"Lynda", "Scorpio"）
   ├─ 4. 条件重估 + 重规划    领域模型已有 StarPerson，Horoscope 可产出
   ├─ 5. retrieveHoroscope   普通方法调用占星服务，零 token
   ├─ 6. 条件重估 + 重规划    StarPerson + Horoscope 就绪，WEB 工具可用
   ├─ 7. findNewsStories     LLM 携带搜索工具生成查询、抓取并汇总新闻
   ├─ 8. 条件重估 + 重规划    Writeup 的全部输入就绪
   └─ 9. writeup             创意档 LLM（示例用高温参数）产出稿件
                             → @AchievesGoal 命中，流程结束
```

三件事值得注意。第一，第 5 步完全不花 token：Embabel 刻意让 LLM 调用与普通代码混排，README 的方法论是把 LLM 交互拆小——单次交互更聚焦，能复用，也常常能换更便宜的模型。第二，规划发生在运行时但不是"每步问 LLM"：第 4、6、8 步的重规划是算法在跑，输入是领域模型的当前状态与 Action 的类型签名。第三，流程没有硬编码"先 A 后 B"——如果换个查询只需要星座不需要新闻，同一条类型链允许规划器推出更短的计划。

## 与 LangChain / LangGraph / Spring AI 的关系

Embabel 与 Python 系框架是平行赛道。README 论证过为什么 JVM 需要 Agent 框架：关键的互补资产不是 LLM（一次 HTTP 调用而已），而是**既有的代码与基础设施**——它们在 JVM 上的价值高于在 Python 上。

| 维度 | LangChain / LangGraph | Embabel |
|---|---|---|
| 语言 | Python 优先（也有 JS） | JVM（Kotlin / Java） |
| 流程决定者 | LLM 每步选工具（ReAct 式循环，Reasoning + Acting）或 LangGraph 显式图 | 规划算法（默认 GOAP）在运行时推导 |
| 状态 | 显式 state 对象 / 图状态 | 强类型领域模型 |
| 类型边界 | Pydantic（运行时校验） | 编译期类型，完整重构支持 |
| 生态 | 巨大：向量库、Loader、Retriever 现成 | 早期，v1.5.x 阶段 |
| 可观测性 | LangSmith（商业） | Zipkin / Langfuse（开源可自托管） |
| 测试 | LangSmith 测试集（商业）或自建 | 框架内建（mock LLM、断言提示词） |
| 平台依赖 | 无 | 构建在 Spring 与 Spring AI 之上 |

Spring AI 的位置需要单独说清，README 有一句精确的类比："Spring AI 相当于 Servlet API 这一层，Embabel 更像 Spring MVC"。Embabel 构建在 Spring AI 之上并拥抱 Spring 组件模型，但主张多数应用应该用更高层的 API——复杂需求在 Embabel 里更易表达、更易测试。两者不是竞品；选型纠结通常只发生在"要不要为流程管理引入更高层抽象"这一点上。

对 Python 生态，README 还预告了路线图：概念框架不绑定 JVM，站稳后计划推出 TypeScript 与 Python 项目。

## 快速上手

最快路径不是装依赖，而是用官方模板建仓：GitHub 上有 [java-agent-template](https://github.com/embabel/java-agent-template) 与 [kotlin-agent-template](https://github.com/embabel/kotlin-agent-template)，点 "Use this template" 后，配好 `OPENAI_API_KEY` 和 Maven——README 的承诺是五分钟内 Agent 跑起来，环境现成的话一分钟以内。示例与教程在 [embabel-agent-examples](https://github.com/embabel/embabel-agent-examples)；更完整的真实应用可看 [Tripper](https://github.com/embabel/tripper) 旅行规划 Agent。

手动集成时，Maven Central 上的 `embabel-agent-starter` 最新为 1.5.3（2026-10-06 查；README 的 Quick Start 示例仍写着 0.3.0，属于文档滞后，以下以 `${embabel-agent.version}` 占位）：

```xml
<dependency>
    <groupId>com.embabel.agent</groupId>
    <artifactId>embabel-agent-starter</artifactId>
    <version>${embabel-agent.version}</version>
</dependency>
```

Gradle 用户注意：Embabel 的 BOM 依赖了实验性的 Spring 组件（`mcp-bom`，仅发布在 Spring Milestones 仓库），Gradle 不继承父 POM/BOM 的仓库声明，需要显式添加 `repo.spring.io/milestone`——这是 README 特别强调的一个坑。

模型接入按 starter 选择：OpenAI 是默认路径；`embabel-agent-starter-ollama` 自动发现本地 Ollama 端点并挂载全部本地模型；Docker Models 与 LMStudio 各有对应支持；OCI Generative AI 有独立 starter。环境变量沿用通用惯例而非 Spring AI 惯例（`OPENAI_API_KEY` 而不是 `SPRING_AI_OPENAI_API_KEY`）。README 建议同时配置 OpenAI 与 Anthropic 两把钥匙——部分示例两者都要，而且"为给定任务找最合适的模型"本来就是 Embabel 的设计立场。

跑起来之后，Spring Shell 是开发期的主交互面：`help` 看命令，`execute "..."`（或 `x "..."`）执行 Agent，`chat` 进入交互对话，`!!` 重复上一条命令（历史跨重启保留）。要联动外部工具，Docker Desktop 的 MCP 目录（Brave Search、Fetch、Puppeteer、Wikipedia 等）是推荐路径——MCP（Model Context Protocol，模型上下文协议）客户端配置走 Spring AI 约定；反过来，Embabel 平台自身也能作为 MCP Server 通过 SSE（Server-Sent Events，服务器单向推送）暴露给 Claude Desktop 这类客户端。此外框架集成 A2A（Agent-to-Agent，Agent 互操作协议），启用 `a2a` profile 即可与外部 A2A Agent 互联。

## 适用边界：适合谁，不适合谁

**适合**：

- 现有 Spring/JVM 资产要加 Agent 能力，不想为此引入第二技术栈——这是 README 给出的最强理由：邻近价值在既有代码与基础设施，不在 LLM。
- 业务有清晰的领域模型（金融、电信、ERP、供应链），步骤可枚举但组合方式多——GOAP 的用武之地：加能力不改流程。
- 对流程确定性有要求：要能单测提示词、要能追溯"为什么走了这条路径"、要在 Open 模式下保留 Goal 否决权（`GoalChoiceApprover`）。
- 想精细控制模型成本：单步任务用本地小模型，重活给大模型，混排是框架设计目标而非补丁。

**不适合**：

- Python/Node 团队：学习曲线（Kotlin + Spring + 领域建模）大概率超过收益，除非有迁移 JVM 的计划。
- 快速原型与重 RAG 应用：LangChain 的向量库、Loader、Retriever 生态成熟得多；Embabel 生态还在 v1.5.x 的早期阶段。
- 极简流程：三五个工具调用、一条直线流程，任何框架都是过度设计，直接调 SDK 更快。
- 需要"LLM 自主规划"的场景：如果产品逻辑就是让模型自己决定下一步（探索式对话、开放任务），ReAct 式循环或 Embabel 的 Utility AI 模式更贴合——纯 GOAP 的强约束反而碍事。

**采用顺序建议**：先用官方模板跑通一个最小 Agent，感受注解模型与 Spring 的融合度；再把手头一个真实流程用 Action/Goal 建模，用 `FakeOperationContext` 写提示词单测；确认建模成本可接受后，才考虑 Open 模式与 MCP/A2A 这类平台化能力。跳过前两步直接上 Open 模式，通常会在领域建模欠账上摔跤。

## 常见问题

**Q：必须用 Kotlin 吗？**

不必须。框架用 Kotlin 写，但对 Java 提供自然的使用方式（README 原话："Written in Kotlin but offers a natural usage model from Java"），官方维护 java-agent-template，README 的 Java 示例与 Kotlin 示例并列给出。Kotlin 的 data class 与扩展函数在领域建模上更省字，Java 团队用 record + Jackson 注解也能达到同样效果。

**Q：规划器能换成自己的算法吗？**

README 明说 "The planning step is pluggable"（规划步骤可插拔），并给了两个现成选项：默认 GOAP、开箱即用的 Utility AI。自定义规划器的具体扩展点，以 docs.embabel.com 上对应版本的 API 文档为准——README 没有给出接口签名，本文不代拟。

**Q：怎么调试 Agent 行为？**

三层递进。开发期用 Spring Shell 的 `-p` / `-r` 开关直接打印提示词与 LLM 响应；单测里用 `FakeOperationContext` 断言提示词内容与工具组；生产接 Zipkin 或 Langfuse 看 trace，规划与重规划迭代是自动埋点的。

**Q：和 Spring AI 什么关系？**

Embabel 构建在 Spring AI 之上，用 Spring AI 做模型调用层；自己提供 Agent 层的流程抽象。类比是 Servlet API 与 Spring MVC：前者是必要的底座，多数应用不该直接对着它写。

**Q：项目活跃度与成熟度如何？**

v1.0.0 于 2026-07-20 发布，此后保持高频发布：v1.5.0（08-11）、v1.5.1（08-24）、v1.5.2（09-16）、v1.5.3（10-05）。67 名贡献者，Rod Johnson 本人提交量居首。仓库创建于 2025-04，约一年半从 0 走到 1.5.x——节奏快，意味着 API 边界仍在移动，生产采用建议锁版本、跟 Release notes 升级。

**Q：License 是？**

Apache 2.0，企业友好。

## 维护指引与事实边界

本文事实均有出处，维护时按下表复算：

| 事实 | 复算方式 | 会漂移的点 |
|------|----------|------------|
| 星标 / 复刻 / 贡献者 / 创建时间 | GitHub 仓库接口，2026-10-06 取 | 周级漂移，引用时重新取数 |
| 最新版本与发布节奏 | Releases 页与 `repo1.maven.org` 的 maven-metadata | README 的 Quick Start 示例版本号滞后于实际发布，以 Maven Central 为准 |
| 核心概念、执行模式、GOAP/Utility AI | README "Key Concepts"、"Why Is Embabel Needed?" 各节 | 大改前先看 Release notes 与 docs.embabel.com 版本切换 |
| 代码示例 | README "Show Me The Code" 与 "Testing" 节原文 | 跟随版本演化，摘录时核对当前 README |
| 生态支持（模型 starter、MCP、A2A） | README Getting Started 与 MCP/A2A 各节 | 新 starter 与新协议集成会持续增加 |

三块内容本文未覆盖、不做断言：Open 模式与 `GoalChoiceApprover` 的运行时细节（README 只给行为描述，源码级分析需读 `embabel-agent-api` 模块）；Utility AI 的配置方式（README 只说"开箱即用"）；性能数字（官方未公布基准，本文不引用任何吞吐/延迟数据）。

## 参考资料

- 仓库与源码：[embabel/embabel-agent](https://github.com/embabel/embabel-agent)（本文读取 main 分支 README，2026-10-06 取）
- 官方文档：[docs.embabel.com](https://docs.embabel.com/embabel-agent/guide/1.5.0-SNAPSHOT/)；对话式文档 [hub.embabel.com](https://hub.embabel.com)
- 示例与模板：[embabel-agent-examples](https://github.com/embabel/embabel-agent-examples)、[Tripper 旅行规划](https://github.com/embabel/tripper)、[java-agent-template](https://github.com/embabel/java-agent-template)、[kotlin-agent-template](https://github.com/embabel/kotlin-agent-template)
- 概念溯源：[OODA Loop](https://en.wikipedia.org/wiki/OODA_loop)（Wikipedia）；[Goal Oriented Action Planning](https://medium.com/@vedantchaudhari/goal-oriented-action-planning-34035ed40d0b)（README 引用的 GOAP 入门）；[Utility AI](https://en.wikipedia.org/wiki/Utility_system)（Wikipedia）
- Maven Central：[com.embabel.agent](https://central.sonatype.com/artifact/com.embabel.agent/embabel-agent-api)（版本数据 2026-10-06 取）
