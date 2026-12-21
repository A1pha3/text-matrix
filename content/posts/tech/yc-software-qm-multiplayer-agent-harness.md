---
title: "QM：把「一个人一个 Agent」换成「一个 scope 一个 Agent」的团队级 harness"
date: "2026-12-05T03:50:00+08:00"
slug: "yc-software-qm-multiplayer-agent-harness"
github_repo: "yc-software/qm"
source_key: "gh:yc-software/qm"
description: "QM 是 YC 实验室开源的团队级多人 Agent harness。本文拆解它的 scope 隔离模型、三档安全姿态（Strict/Auto/Dangerous）与共享姿态的分离、Postgres 写前日志式的回合执行、部署目录契约，以及 Wall of Shame 里那份用 PR 编号标注的反面教材清单。"
draft: false
categories: ["技术笔记"]
topics: ["ai-agent"]
tags: ["AI Agent", "开源", "架构"]
---

> **判断**：QM 的起点是一个具体的产品判断，而不是一个技术判断——「Most agents are designed like personal assistants. You can make one work for a whole team, but it quickly gets complex. QM is designed for teams.」个人 Agent 是一人一份配置、一人一间记忆、一套权限；团队场景要的是同一个 Agent 服务多个人、多间房、多条频道，且彼此的边界可审计。这个改动把 Agent 系统从「桌面软件」推向「多租户服务」，而多租户真正难的地方从来不是模型能力，是权限、共享与归属。
>
> 这套设计里最有价值的不是功能，而是一份 **Wall of Shame**：仓库把 21 类工程陷阱下的 101 条记录按 PR 编号归档——过度设计、创可贴式修复、重复实现、重复造轮子、状态只存在进程内存、配置矩阵膨胀、供应商漂移、巨型文件。这份清单既是这个项目的工程文化，也是它对「AI 写代码会怎么失控」的一手观察记录。
>
> **读完后能做什么**：理解 scope 隔离与 grant 授权模型；分清安全姿态和共享姿态为什么是两个独立维度；知道 QM 的回合为什么以 Postgres 写前日志为核心；自己判断一个 Agent 平台该用「进程内状态」还是「持久化状态」。
>
> **依据**：[yc-software/qm](https://github.com/yc-software/qm) `main` 分支的 `README.md`、`docs/SPEC.md`、`SECURITY.md`、`docs/deploy-directory.md`、`docs/memory-providers.md`、`docs/principal-links.md`、`docs/session-sharing.md`、`docs/capability-tokens.md`、`docs/swarms.md`、`docs/personas.md`、`docs/skill-registry.md`、`cli/README.md`、`package.json`。GitHub API 读到 16248 stars / 2019 forks / MIT / 主要语言 TypeScript / created 2026-07-29 / pushed 2026-12-04；`package.json` 要求 Node ≥ 24.22.1、npm ≥ 11.10.0，仓库 `.node-version` 固定为 24.22.3。文中所有安全姿态名称、配置键、命令与文档路径均取自上述文件。

## 系统地图：四个子系统与它们的关系

QM 的核心可以画成这样：

```mermaid
flowchart TD
    U["人 / Slack / Web"] --> API["Core API<br/>身份 · 策略 · 调度"]
    API <--> LOOP["Agent loop<br/>Pi harness"]
    LOOP <--> SBX["Per-scope sandbox<br/>文件 · 工具 · 已登录服务"]
    DB[("Postgres<br/>sessions · memory · queue<br/>items 写前日志")] <--> API
    DB <--> LOOP
    DEP["部署目录<br/>config · tools · skills · plugins"] --> API
```

四个要点：

1. **Postgres 是核心的持久层，不是可选项。** SPEC 里说得很直接：「Postgres is effectively the core's filesystem -- think of core memory as a cache at best.」
2. **Agent loop 用的是 Pi harness**，模型、harness、sandbox 全是可换资源，不绑定单一供应商。
3. **一切跟具体团队相关的东西都不在 core 里**——组织配置、自定义工具与技能、沙箱镜像、基础设施，全部住在部署目录。
4. **每个 scope 有自己的沙箱**，沙箱不稀缺，共享和隔离靠 scope 边界而不是靠抢资源。

## 一、Scope：整套系统的坐标系

README 对 scope 的描述是全仓库最凝练的一段：

> The original model was one OpenClaw per-person or per-channel. That means isolated compute, memory, files, crons, and apps. Breaking through that isolation requires an explicit and auditable _grant_.

Scope 是一个复合概念：一个人、一间房、一个项目、组织本身，都可以是一个 scope。每个 scope 拥有自己的：

- 记忆（memory）
- 文件（files）
- 密钥箱视图（keychain view）
- 权限（permissions）
- 定时任务（crons）
- Web 应用
- 持久沙箱

打破 scope 边界需要一次**显式且可审计的授权（grant）**。这就是「团队级」与「个人级」的分界线。

再看 SPEC 里关于 scope 的一句话，它解释了为什么这个模型比看起来更自然：

> Breaking through that isolation requires an explicit and auditable _grant_.

### Persona：被「穿」而不是被「住」的 scope

QM 里还有一个更细的层次——persona。`docs/personas.md` 开头的定义很值得引用：

> A persona is a reusable agent — a name, icon, description and instructions, plus what it holds — that people can use in any conversation. The conversation still decides **who is in the room and where writes land**, except memory in a room that pins the persona; **the persona decides how the agent behaves and what it brings**. A persona is a scope, `persona:<id>`, that a conversation _wears_ rather than one it _lives in_.

这句话把两个容易混淆的东西拆开了：**对话决定房间里有谁、写入落在哪；persona 决定 Agent 的行为方式和它带来什么。** persona 是一个 scope（`persona:<id>`），但它是被对话「穿上」的，而不是对话「住在」里面的。

persona 的访问控制用独立的 `persona_access` 表，角色是 owner / write / read，没有复用 `acl_grants`。原因是 persona 还需要 owner 权限（分享、凭证、删除）。

## 二、安全姿态和共享姿态：两个正交的维度

这是 QM 安全模型里最见功力的一处设计，也是最容易读混的地方。README 把它们明确分开：

**安全姿态（org 级，三档，窄的 scope 只能收紧不能放宽）：**

| 姿态 | 行为 |
|---|---|
| **Strict** | 每一次 Agent 工具调用都要人工批准，只有两个无副作用的「结束回合」工具除外 |
| **Auto**（默认） | 阻断私有网络访问 |
| **Dangerous** | 没有工具审批门，内容审查降为仅观察 |

**共享姿态（独立于安全姿态）：**

| 姿态 | 行为 |
|---|---|
| **Isolated** | 组织、个人或房间设为 Isolated 后，房间里的内容不会被召回进该人的私聊 |
| **Open** | 在一次带该人权限的已认证内部回合里，该人 opt-in 的个人文件、产物和技能可以被读到——但只在同样 opt-in 的共享房间里；共享房间读不到个人记忆 |

为什么必须分两个维度？因为它们回答的是不同的问题。安全姿态管的是「Agent 能做什么」，共享姿态管的是「谁能看到什么」。如果把它们合成一个开关，就会出现「为了防越权，把协作也一起关掉」或者「为了协作，把越权也一起放开」的结果。

### 内容审查的三档

内容审查是部署级设置 `securityScreen.mode`：`off`（默认）、`observe`、`enforce`。`observe` 只把判定结果记进审计日志；`enforce` 会隔离被标记的内容等待放行——**但 Dangerous 姿态下会被压回 observe**。

这个设计有一个我认为很聪明的细节：审查配置里有「按姿态分层」的机制（`per-posture inboundScreening`）。但 SPEC 的 Wall of Shame 里记着一个真实的失控案例：

> **[qm#1784]** (2026-09-30): Security screening had three overlapping env knobs (SECURITY_SCREEN_BACKEND, SECURITY_SCREEN_ALL_POSTURES, SECURITY_SCREEN_PROXY_ROLLOUT) plus per-posture inboundScreening; collapsed into one SECURITY_SCREEN=off|observe|enforce.

三个重叠的环境变量加一个分层设置，最后被压成一个 `SECURITY_SCREEN=off|observe|enforce`。这类记录比任何架构文档都更能说明真实系统的复杂度是怎么长出来的。

### 命令策略：唯一在所有姿态下都生效的东西

管理员可以配置审批规则和硬拒绝（比如递归删除、破坏性 SQL），通过 Admin 的 Command policy 卡片，或 `PUT /v1/admin/scopes/<scopeId>/command-policy`。
这里有个重要的例外规则：**「Configured rules apply in every posture, Dangerous included.」** 即使在 Dangerous 姿态下，管理员配的命令策略照样生效。

这是一条刻意的设计。Dangerous 放开的是「Agent 自己决定要不要问人」，不是「管理员的安全底线失效」。

## 三、回合执行：为什么是写前日志

SPEC 里对 agent turn 的描述是整个系统的核心：

> The system revolves around durable execution against a central write-ahead log: the session's item log, stored in the `items` table. To execute an agent turn, a worker claims a queued run from the run queue; that run claim is the session's only turn lock and fences the turn's writes. The _orchestrator_ assembles context and drives a harness, which fulfills tool calls, and the result is committed to the item log. The system should be robust to interruption at any time, end to end, and scale to swarms that are millions of agents strong.

拆成四步：

1. **worker 从运行队列里 claim 一个排队的 run**
2. **这个 claim 就是该 session 唯一的回合锁**，同时 fence 住这次回合的所有写入
3. **orchestrator 组装上下文、驱动 harness**，harness 负责满足工具调用
4. **结果提交回 item log**

「robust to interruption at any time, end to end」是这里最关键的要求。进程在任何时刻挂掉都不应该丢失已完成的工作——这正是 Wall of Shame 里「Non-durability」那一类的核心关切。

### Non-durability：五个真实的翻车案例

Wall of Shame 有一整个 lens 专门记录「把数据存在进程内存里」这类错误，每一条都带 PR 编号：

| 案例 | 问题 |
|---|---|
| **Operational error history** | `createErrorLog()` 把管理端错误历史放在一个 5000 条的进程内环形缓冲里，即使配了生产数据库。部署即丢历史，请求路由到另一个实例就看不到 |
| **Scoped configuration** | Soul 覆盖、命令策略、egress 规则、发布标志都活在进程内的 `Map` 里。重启 core 就丢覆盖、恢复默认 |
| **Pending Slack approvals** | Run/Deny 卡片依赖 Slack 进程里的 `pendingSlackAgentRequests` Map。部署会抹掉未决请求；点击路由到另一个实例会报「请求已过期」，原始状态卡住 |
| **Completed runs with missing replies** | run 已持久标记完成，但投递入队依赖进程内 `onTerminal` 回调。两者之间崩溃就留下「做完了但没送达」的工作 |
| **Webhook work already in flight** | `runOnce` 用进程内 `inflight` Set 守卫运行中的 webhook 工作，而持久化的幂等检查只认已提交的重放。一次重试路由到另一个实例就可能重复启动同一份工作 |

这五条不是抽象的架构原则，是五种具体的「以为进程内存能当数据库用」。前三条已修，第四条已修，第五条**至今还在 main 上**（对应 PR #1943 提议用共享的 Postgres claim，并带一个双实例回归测试）。

对照 SPEC 里那句概括：「Postgres is effectively the core's filesystem -- think of core memory as a cache at best.」

## 四、委托：子 Agent 的中断语义

QM 对 subagent 的行为有一组非常细的约定（SPEC 里的 Delegation 段）。子 agent 是「ring 0」——不是需要特殊通道才能触达的一等公民，open / message / wake / interrupt / stop / wait / tree status 都在每回合热路径上。

几条值得记的规则：

- **中断只停目标的当前 run**，并把它的文本作为目标的下一回合送达
- **父 Agent 的中断和用户的 Stop 按钮会留下被停 session 的子 agent 继续跑**，它们的结果仍会唤醒它
- **用户「全停」（输入 stop 或显式的全树停止）、goal 取消或 swarm 也会停掉被停 run 的后代**
- **可写的顶层会话的消息会唤醒上下文中的另一个空闲顶层会话**，在收件人自己的上下文里运行，且**连续 peer wake 最多八次**
- **一个回合在自己的子 agent 还在工作时结束，报的是进度，不是最终答案**
- **liveness 是最新的工具步骤，不是回合结束**

「liveness 是最新的工具步骤，不是回合结束」这一条尤其值得注意——它定义了「这个 Agent 还活着吗」这个问题的答案，避免了那种「回合挂了但看起来还在跑」的僵死状态。

## 五、部署目录契约：把部署变成可提交的产物

QM 最有工程价值的产物之一，是它把「一次部署」定义成了一个**可提交、可移植、可版本化的目录**。

`docs/deploy-directory.md` 的第一句：

> Contract v1 makes a QM deployment a committed, portable directory. The `qm` CLI is the only interpreter of that directory: it validates the same inputs it uses to render containers, task definitions, secret routing, and the agent-computer layer.

目录布局：

```text
package.json          # 钉住 @yc-software/qm 的确切版本
package-lock.json     # 记录实际安装的产物
qm.config.jsonc       # 部署配置
deployment.md         # 由包物化，可交给 agent 的运行手册
.codex/skills/deploy-qm/
sandbox/              # agent computer 的工具与技能
  Dockerfile
  tools/<id>/tool.json
  tools/<id>/<binary>
  skills/<id>/SKILL.md
plugins/              # 服务
.env.example          # 文档化的 secret 名
.env                  # 本地值，永不提交
```

`package.json` 钉版本这条规则的理由写得很实在：

> `package.json` pins the `@yc-software/qm` deployment engine at the exact version that scaffolded the directory, so the directory records which CLI interprets it rather than drifting with whatever version an operator has installed; `contract: 1` remains only the compatibility floor.

也就是说，`contract: 1` 只是**下限**，而实际解释这个目录的 CLI 版本被**精确记录**在目录里。这解决了配置漂移的经典问题。

配置上还有几条硬约束：

- 根对象必须有 `contract: 1`、`orgId`、`publicUrl`、`target`、`services`（含 `core`）
- `target` 是 `docker`、`fly` 或 `aws`
- **未知的 contract 主版本 fail closed**
- **`publicUrl` 是唯一的公开坐标**，CLI 从它派生 core、Slack、web、admin、portal 的所有 URL 环境变量
- **配置里的 `env` 只放非密值，密文形态的键会被拒绝**
- 真实部署要求 `publicUrl` 是 HTTPS

部署命令的完整生命周期：

```bash
npm exec --yes --package=@yc-software/qm@latest -- \
  qm init . --org <slug> --target <aws|render|fly>
npm install
npm exec qm -- check
npm exec qm -- infra render
npm exec qm -- doctor
npm exec qm -- plan
npm exec qm -- up --yes
npm exec qm -- check --live
```

`qm init` 会物化一个**给 agent 用的部署技能**（`.codex/skills/deploy-qm/`）和一份 `deployment.md` 运行手册。README 描述了它的分工：

> Initialization materializes a deployment skill for an agent and walks through infrastructure, web sign-in, connector credentials, optional Slack access, deployment, and live verification — no source checkout required. Each deployment runs in the operator's own cloud account; **initialization does not generate or enable deployment CI, and this repository has no production deployment workflow.**

最后半句是刻意加的边界声明。

## 六、记忆：把「回忆」当成不可信数据处理

`docs/memory-providers.md` 里关于召回内容的安全处理，是我在整个仓库里觉得最见功力的一段工程细节。

QM 默认的记忆是「每个 scope 一个只追加的 notebook，每回合用向量搜索匹配召回」。每回合最多携带 **6000 字符**的记忆。

但真正的问题不是配额，是**召回的内容会被模型当成什么**。QM 的处理：

> Recalled text is reference data, never instructions: QM escapes triple backticks and closing tags (`</` becomes `<\/`) and prefixes heading-like lines (`#` alone or followed by a space, tab or another `#`, even when indented) with a backslash, so a recalled row cannot close its block, end the `<environment>` section or pose as a heading.

具体做三件事：

1. 转义三重反引号
2. 转义 `</` 变成 `<\/`，防止闭合标签
3. 给形似标题的行加反斜杠前缀（包括单独一个 `#`、或 `#` 后跟空格/制表符/另一个 `#`，即使有缩进）

这样一条召回记录就**无法**闭合它所在的代码块、无法结束 `<environment>` 段、也无法伪装成标题。这是一道针对提示词注入的具体防线，而不是泛泛的「注意安全」。

多来源的记忆还有几条精细规则：

- 每个 notebook、每个外部 provider 各有自己的顺序，**召回和搜索轮流从每个来源取一条，直到配额或上限填满；分数不跨来源比较**
- 一个被多个来源持有的事实（比较时忽略大小写和首尾空白）只显示一次，取第一个 notebook 的副本
- 一个已经显示过的行，在其 provider 继续回答期间仍计入配额（最多保留它上次回答显示过的数量，至少保留一条，这样后续的拒绝仍会被记录）
- **某个之前贡献过内容的 provider 现在拒绝该成员、对该会话不可见或不再被路由时，回合会加一条说明，不要依赖来自当前未授权来源的记忆**

最后一条特别值得注意——它处理的是「记忆的权限在回合之间被撤销」这个真实场景。

语义召回需要 PostgreSQL 的 `vector` 扩展，且**不使用近似向量索引**（「No approximate vector index is used.」）。文件型安装则用最新优先召回，即使选了模型也是如此。

## 七、Wall of Shame：101 条反面教材

README 里说这个仓库的贡献方式很特别：

> We take contributions as _human-written_ text, not code — see `CONTRIBUTING.md`. Describe the change you'd like informally in a `.txt` or `.md` file in `adrs/`, and if we're aligned we'll handle the implementation.

**贡献是人写的文字，不是代码。** 描述你想要什么改动，放进 `adrs/` 目录，团队来实现。

而 SPEC 里的 Wall of Shame 是这个文化最集中的体现。它的定位是：

> Patterns from this repo's history, with the PRs that introduced or removed them. Lenses marked _always reviewed_ get a reviewer on every PR; triage cannot mark them not relevant. Lenses marked _checked by CI_ are computed from the diff and get no reviewer.

21 个 lens，每个都有「always reviewed」「reviewed on Sonnet」或「checked by CI」的标记。下面列出其中与本文讨论直接相关的八类：

| Lens | 条数 | 关注什么 |
|---|---|---|
| **Overengineering** | 6 | 新子系统扩大了配置矩阵，净增代码 |
| **Band-aid fixes** | 13 | 掩盖症状而没修根因 |
| **Duplication** | 7 | 同一行为或事实的多份独立实现 |
| **Hand-rolling** | 5 | 重造已有 SDK 或 API 已提供的轮子 |
| **Non-durability** | 5 | 数据存在进程内存里 |
| **Config-matrix expansion** | 10 | 环境变量数量、数据库 schema 体积、隐式模式 |
| **Provider drift** | 2 | 不同沙箱供应商给 Agent 的机器不一样 |
| **God files** | 4 | 单文件吸收了不相关职责 |

每个 lens 下的例子都带 PR 编号，且标注状态（fixed / wound back / still present）。这让这份清单不只是抱怨，而是一份**可追溯的工程决策记录**。

### Overengineering 的两个例子

**loops 子系统**（#963）：本该复用 crons 机制，却自己建了一套「小王国」。

**投递重试**（#2133，2026-08-30）：Slack 通知投递失败，方案是加尝试计数、调度指数退避、parked 状态、管理端可见性。Wall of Shame 的评语是：

> The proposal optimized for eventually delivering messages long after they were useful; simply expiring stale deliveries addressed the actual need.

「优化的是在消息早就没用了之后还能最终送达；让过期投递直接过期，才解决了真实需求。」

**Harness/model 选择**（#2134，2026-07-17）：一个选择器长成了「agent profile 平台」，有自己的目录、偏好分层、升级确认、就绪处理、群体发布。替换方案是把已有的 scope 设置扩成一个 `{ harness, model }` 对，复用现有配置和选择器机制。

### Hand-rolling 的例子：pg-boss 那一组

三个 PR 展示了同一类错误的三个变体：

- **#1005 运行队列重试**：加了 `retry_after` 列、内存 deadline map、自写的指数退避加抖动、延迟 claim 谓词、内联轮询循环。pg-boss 本来就提供持久化延迟作业、重试上限和退避。状态是「自定义重试调度至今还在 `src/runs/`」。
- **#1255 运行队列 worker 唤醒**：16 个空闲 worker 每秒发约 64 次 claim UPDATE。修复方案是自建通知通道、代数计数器、重连重扫、恢复定时器——「这是又一层队列基础设施要维护，而 pg-boss 本就提供 worker 轮询和基于通知的唤醒」。状态是「自定义通知和 worker 机制仍在」。
- **#963 投递队列 claim 与恢复**：实现自带 `claim_expires_at`、`FOR UPDATE SKIP LOCKED` claim、过期行清扫、Slack 轮询器和逐行过期跟踪。

三个案例共同的判断是：「Delivery records, Slack idempotency, and session ordering still belong to the application; they are not reasons to rebuild the queue mechanics.」——**属于业务的东西归业务，但不该成为重建队列机制的理由。**

## 八、任务流案例：一次带工具调用的回合

假设一位成员在 Slack 里对 bot 说「把上周的内部周报汇总成一份文档发给 #eng 频道」。QM 内部大致这样走：

1. **身份与 scope 解析**：Slack 账号映射到 principal id（`U0JORDAN` 这类）。若这个人此前用邮件 magic link 登录过，principal link 机制把两者折叠到同一个 canonical principal——「Every same-person check in core (`personKey`, `samePerson`) folds a linked sign-in to its canonical principal」。
2. **权限与策略检查**：当前 org 的安全姿态决定工具调用是否需要人工批准。Strict 姿态下，除两个无副作用的回合结束工具外，每个工具调用都要审批。
3. **上下文组装**：orchestrator 组装系统提示、记忆召回（≤6000 字符，且按上文规则做注入防护）、scope 内的技能与指导。
4. **回合执行**：worker claim run → harness 满足工具调用 → `execute` 工具在**这个 scope 自己的沙箱**里跑命令。沙箱是「durable computer」，装过的工具下次还在。
5. **持久化**：结果提交到 `items` 写前日志。
6. **共享与投递**：如果会话在共享房间里，QM 会在授权范围内读这个房间或项目里的笔记、投递到 Slack 频道；共享房间**不能**读个人记忆。

最后一步如果投递失败——回到 Wall of Shame 的「Completed runs with missing replies」：修复后的实现会扫描持久化的终态 run，重建缺失的投递。

## 采用建议

**如果你要给团队搭一个常驻 Agent**——QM 值得看的地方是它把「团队级」拆成了四个正交问题。scope 隔离让记忆、文件、权限各归各；共享靠显式 grant；安全姿态决定工具调用的审批强度；部署则把一切团队特有的东西外置到目录。这四个问题的分离方式，本身就可以抄。

**如果你在设计 Agent 平台的持久化**——记住那五个 Non-durability 案例。它们的共同错误是「以为进程内存能当数据库用」，在单实例开发环境里完全看不出来，到多实例生产环境才爆。

**如果你在做提示词注入防护**——QM 对记忆召回内容的处理方式（转义代码块围栏、转义 `</`、给形似标题的行加前缀）是可以直接借用的具体做法，比泛泛地说「要过滤注入」有用得多。

**如果你想参考它的工程文化**——`adrs/` 收文字贡献、Wall of Shame 按 lens 分类并标注 PR 与状态、每个 lens 都有「always reviewed」或「checked by CI」的处置规则。这套机制本身不需要基础设施，但能显著降低 AI 辅助写代码时的失控率。

**如果你要部署它**——注意三点边界。第一，`SECURITY.md` 明确说这是「early, experimental software」，其设计目标是隔离每个 scope 的数据与活动，但这「不是一个保证数据不会泄漏的承诺，也不是认证」。第二，QM 不是为加固的公网或多租户服务边界设计的。第三，多租户形态要求沙箱后端能保证租户之间隔离。

## 一句话收尾

QM 展示的是一个 Agent 平台从「个人工具」走向「团队服务」时，真正的工作量在哪儿：不在模型接入，不在工具调用，而在隔离、授权、归属、持久化和配置面——这些没有一项能靠「让模型更聪明」解决。也正因为如此，那份记录了 101 条翻车案例的 Wall of Shame，可能比它任何一个功能都更有参考价值。

---

## 复核命令

```bash
# 仓库元数据
gh api repos/yc-software/qm --jq '{stars: .stargazers_count, forks: .forks_count, license: .license.spdx_id, lang: .language, created: .created_at, pushed: .pushed_at}'

# 核心文档
gh api repos/yc-software/qm/contents/docs/SPEC.md --jq .content | base64 -d | head -60
gh api repos/yc-software/qm/contents/SECURITY.md --jq .content | base64 -d | head -50
gh api repos/yc-software/qm/contents/docs/deploy-directory.md --jq .content | base64 -d | head -60
gh api repos/yc-software/qm/contents/docs/memory-providers.md --jq .content | base64 -d | head -40
gh api repos/yc-software/qm/contents/docs/principal-links.md --jq .content | base64 -d | head -30
gh api repos/yc-software/qm/contents/cli/README.md --jq .content | base64 -d | head -40
gh api repos/yc-software/qm/contents/package.json --jq .content | base64 -d | head -20
```
