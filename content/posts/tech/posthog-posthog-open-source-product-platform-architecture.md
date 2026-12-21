---
title: 'PostHog/posthog 架构拆解：98 个产品切片的 monorepo，和一条从信号到 PR 的 self-driving 管线'
date: 2026-07-17T02:57:12+08:00
lastmod: 2026-10-09T00:00:00+08:00
draft: false
categories: ["技术笔记"]
topics: ["ai-agent"]
tags: ["React", "Monorepo", "AI Agent"]
description: "PostHog 是开源产品分析平台，40.2k stars。README 宣传 7 组 22 项产品能力，monorepo 的 products/ 下实际有 98 个垂直切片目录——每个产品自带 Django backend、React frontend、MCP 工具定义和 agent skills。本文拆解它的垂直切片架构、信号到 PR 的 self-driving 管线（Signals + Tasks），以及 self-hosting 与 steering 两条使用主线，读数截至 2026-10-08。"
slug: "posthog-posthog-open-source-product-platform-architecture"
github_repo: "PostHog/posthog"
source_key: "gh:PostHog/posthog"
author: text-matrix
---

## 一句话判断

**PostHog（[PostHog/posthog](https://github.com/PostHog/posthog)）已经不是"一个分析工具加几个周边"，而是一层产品数据的 context layer，外加一条把信号变成 PR 的 self-driving 管线**。40.2k stars 的 Django + React monorepo 里，`products/` 下有 98 个垂直切片目录，每个产品自带 backend / frontend / MCP 工具定义 / agent skills；README 宣传的能力清单分 7 组共 22 项，从产品分析、Session Replay、Feature Flags 一直到错误追踪、日志、AI 可观测性和 Self-driving。它的定位语几个月换一次——7 月还是 "the open source platform for building self-driving products"，10 月已经改口为 "your product's context layer"——但方向始终一致：把产品信号（错误、rage clicks、失败 query）自动聚合成带研究的报告和 pull request，交给人在 Inbox 里 review 和 merge。

如果你在选型"一个开源、可自托管、能覆盖产品 + 工程 + AI 可观测性"的平台，这篇文章值得读完整。

---

## 系统地图

```
┌─────────────────────────────────────────────────────────────────────┐
│                          PostHog monorepo                            │
│                                                                      │
│  ┌────────────────────────────────────────────────────────────────┐  │
│  │  products/<p>/                ← 98 个垂直切片目录                │  │
│  │   ├─ backend/   Django app    models/logic/api/tasks/tests      │  │
│  │   ├─ frontend/  React         scenes/components/logics          │  │
│  │   ├─ mcp/       MCP 工具定义  tools.yaml + UI app（多数产品）    │  │
│  │   ├─ skills/    agent skills  SKILL.md（很多产品有）             │  │
│  │   └─ manifest.tsx             路由 / scenes / URL               │  │
│  └────────────────────────────────────────────────────────────────┘  │
│                                                                      │
│  ┌──────────────┐  ┌──────────────────┐  ┌────────────────────────┐  │
│  │ ee/          │  │ services/ 8 个   │  │ packages/ 5 个         │  │
│  │ enterprise   │  │ llm-gateway      │  │ quill（共享编辑器）    │  │
│  │ features     │  │ mcp/             │  │ agent（agent runtime） │  │
│  │ (迁出中)     │  │ oauth-proxy 等   │  │ owners-yaml 等         │  │
│  └──────────────┘  └──────────────────┘  └────────────────────────┘  │
│                                                                      │
│  ┌──────────────┐  ┌──────────────┐  ┌────────────────────────────┐  │
│  │ posthog/     │  │ common/ 11 个│  │ tools/ 10 个               │  │
│  │ legacy       │  │ hogql_parser │  │ hogli 开发者 CLI           │  │
│  │ monolith     │  │ hogvm 等     │  │ (PyPI-publishable)         │  │
│  │ (api/models/ │  │ (holding pen)│  │                            │  │
│  │  queries)    │  │              │  │                            │  │
│  └──────────────┘  └──────────────┘  └────────────────────────────┘  │
│                                                                      │
│                              ↓ 部署                                   │
│   ┌────────────────────────────────────────────────────────────┐     │
│   │  PostHog Cloud US/EU (托管)   |   hobby deploy (自托管)      │     │
│   │  + LLM Gateway + MCP server   |   约 100k events/月          │     │
│   │  + Stripe / HubSpot / DW 接入 |   推荐 4GB 内存 docker        │     │
│   └────────────────────────────────────────────────────────────┘     │
└─────────────────────────────────────────────────────────────────────┘
                          ▼
                Slack / Web / Desktop / MCP（Claude Code、Cursor、Codex、VS Code、Zed）
                          ▼
        Signals 管线: 信号 → 分组成报告 → 研究 →（可选）自动开 Tasks 编码任务
                          ▼
                  Inbox 里人 review + merge
```

这张图最重要的一条路径：**`products/<p>/{backend,frontend,mcp,skills}` 是 PostHog 的"垂直产品单元"**——每个产品自带 Django app + React scenes + MCP 工具定义 + agent skill，谁拥有谁负责。这是它和"一个大 Django 顶层包把几十个 feature 塞一起"传统形态的本质区别。

还要注意一个口径差异：README 宣传清单（22 项）和目录实况（98 个）从来不是同一个数字。前者是给用户看的产品面，后者是工程组织的切片面——`demo`、`games`、`legal_documents`、`wizard` 这类支撑性目录也在 `products/` 下。看 PostHog 的规模，两个数字都值得知道，别拿任何一个当"产品总数"。

---

## 边界与角色划分

PostHog 的代码边界可以按"谁拥有 / 谁共享 / 谁不允许"分四类：

| 层级 | 路径 | 所有权 | 跨产品访问 |
|------|------|--------|----------|
| 产品垂直切片 | `products/<p>/` | 单一产品独占 | 不互相 import 内部，走 facade |
| 跨产品共享包 | `packages/quill/` 等 | 全 monorepo 共享 | 任意 import |
| 独立服务 | `services/llm-gateway/`、`services/mcp/` | 不属于单一产品 | HTTP |
| 共享底座 | `common/hogql_parser/` 等 | 临时中转 | 任意引用，但目标是收缩 |

不变项之外，**PostHog 明确不做**的事：

- **不**在 `products/<a>/` 里直接 import `products/<b>/` 的内部代码。需要跨产品调用时走对方产品暴露的 **facade**（`products/<b>/backend/facade/` 下的 frozen dataclass 接口），tach 工具在 CI 上静态扫描 import 边界，越界直接 fail。
- **不**把 enterprise 功能塞进 `ee/` 就结束。官方 monorepo 文档原话：`ee/` 里的功能 "being migrated to products/ and posthog/"——正按垂直切片迁出，迁完即弃用。
- **不**把 `common/` 当永久目的地。文档写得很明确：`common/` 是 "holding pen, NOT a destination (goal: shrink it)"，还补了一句理由："A catch-all 'common' reliably rots into a junk drawer"——共享代码一旦有了名字合适的家（`packages/` 或所属产品），就从 `common/` 毕业搬走。

这三条"不做"恰好决定了 PostHog 的设计取舍——下面拆开看。

---

## 关键机制：98 个切片是怎么装进一个仓库的

### 1. 垂直切片：每个产品自带 backend / frontend / MCP / skills

`docs/internal/monorepo-layout.md` 把"垂直切片"写成了强制规则：

```text
products/<product>/
  backend/    Django app（models、logic、api/、presentation/、tasks/、tests/、facade/）
  frontend/   React（scenes、components、logics）
  manifest.tsx  路由、scenes、URL
  services/   可选：本产品部署的服务
  packages/   可选：本产品自有的库/CLI
  mcp/        MCP 工具定义（tools.yaml）+ UI app（多数产品有）
  skills/     agent skills（很多产品有）
```

一个产品的例子是 Feature Flags：它有自己的 `feature_flags/backend/models.py`、`feature_flags/backend/api/`、`feature_flags/frontend/scenes/`，但不 import Experiments 的内部模块——需要读实验数据时，调用 Experiments 暴露的 facade 接口。这条规则由两层执行：

- **tach**（Rust 写的 import 边界检查工具）跑在 CI 上，跨产品的 import 会直接 fail。仓库根的 `tach.toml` 就是它的配置。
- **CODEOWNERS** 用 `products/<product>/**` 路径做 owner 分配，而不是 `<product>-*` 文件名前缀。

文档的措辞非常直接："A prefix doing a folder's job is the signal to nest."——文件名前缀做到文件夹能做的事了，就该嵌套。新产品用 `bin/hogli product:bootstrap <name>` 一条命令生成整套骨架。

两个例外值得知道：`products/desktop/` 是 Electron 桌面应用，自带独立 pnpm workspace、锁文件和 Node 版本，故意不进根 workspace；`packages/agent/` 是桌面应用捆绑的 agent runtime（`@posthog/agent` 加四个子包，外加 Go 写的沙箱观察器），因为云端任务沙箱要在没有桌面的环境里启动同一个 agent。

### 2. pnpm workspace 与 package 命名的解耦

JS/TS 端的拓扑比较有意思：**包的位置不是访问控制**。`pnpm-workspace.yaml` 的 glob 是显式声明的（`products/*`、`packages/quill` 等），pnpm 按 `name` 解析，不按路径。文档把这条讲得很清楚：location 是 "ownership signal, not access control"。所以这套规则：

- 包被单一产品拥有 → 默认放 `products/<p>/packages/<name>/`
- 被两个以上产品真正使用 → 升级到顶层 `packages/<name>/`（例：`packages/quill/`）
- 升级时机："Promote nested → root only when a second consumer actually depends on it — on real usage, not intent"——等到第二个真实使用者出现再升级，不要按意图预先升级。

好处是路径调整几乎零成本：`packages/<name>/` → `products/<p>/packages/<name>/` 是一次 path rename，import 不需要改（因为 pnpm 按 name 解析）。

Python 和 Rust 不一样——它们的 location 和 import name 直接绑定（一个顶层 Python 包甚至能 shadow 标准库模块，所以没有顶层 `platform/`），所以另有一套 uv workspace 规则：`packages/<name>/` 下的 Python 包是"分发单元"而非普通模块，必须是干净叶子（不许 import `posthog/`、Django），由 importlinter 而非 tach 守边界。

### 3. MCP 与 agent skills：每个产品自带"agent 接口面"

这是 PostHog 在 2026 年长出来的关键能力。官方 monorepo 文档原话：

> Most products are a Django app plus React scenes — and most already carry more: an `mcp/` directory of MCP tool definitions, often a `skills/` directory of agent skills. A product can own anything attributable to it, runtime and tooling alike.

具体落到机制上有三层，比"有个 MCP server"要细：

- **工具显式注册**。`services/mcp/definitions/` 下的 YAML 文件（core、docs、health_issues、proxy-records、query-wrappers 等）逐个声明暴露哪些工具，注释第一句就是 "Tools are opt-in: an operation is exposed only when it has an entry here"。当前注册了 26 个操作类工具，外加 12 个 query 包装工具（`query-trends`、`query-funnel`、`query-retention` 等，直接吃前端的查询 schema）。
- **产品级工具走同一套定义格式**。比如 `products/web_analytics/mcp/tools.yaml` 里有 `heatmaps-list`、`heatmaps-saved-create`、`web-analytics-bot-rules-create`——命名跟着产品操作走，而不是一个大前缀包打天下。
- **skills 是带触发条件的 SKILL.md**。`products/web_analytics/skills/` 下有 5 个 skill（`assessing-heatmaps`、`exploring-live-traffic` 等），frontmatter 的 description 里写明 TRIGGER / DO NOT TRIGGER 条件，让 agent 知道什么时候该用哪个。

接入方式：`npx @posthog/wizard mcp add` 一条命令装进 Claude Code、Cursor、Codex、VS Code、Zed；远程服务地址是 `https://mcp.posthog.com/mcp`，用个人 API key 做 Bearer 认证。README 原话："You can steer it all from Slack, web, desktop, or your own editor via the MCP."——这一条是 self-driving 管线的物理基础。

### 4. self-driving：信号 → 报告 → PR，交付到 Inbox

7 月时 README 的定位句还是 "the open source platform for building self-driving products"，10 月改成了 "PostHog is your product's context layer"，仓库 description 则说自己是 "the leading platform for building self-driving products"。措辞在摇摆，机制没变。README 对 Self-driving 的描述：

> Turn signals in your product data (errors, rage clicks, failed queries, and more) into researched reports and pull requests, delivered to your Inbox for you to review and merge.

这条管线在仓库里有一个专门的产品承载：`products/signals/`，其 ARCHITECTURE.md（1800 余行）交代了全部实现：

1. **信号接入**：session replay、AI observability、error tracking、GitHub、Linear、Zendesk 等来源向共享的 ClickHouse embeddings 表发射信号；还有一个 headless 的 Signals agent 定时做侦察（scout），每 30 分钟一轮。
2. **分组**：Temporal（工作流引擎）跑三段管线（emitter → buffer → grouping v2），把信号按 embedding 相似度加 LLM 匹配聚合成 SignalReports。v2 管线把大 payload 刷进对象存储，workflow 之间只传轻量 key——这是 v1 在高信号量下撑不住后重做的。
3. **研究**：报告生成不再是"拿 LLM 总结一下"——先过 report 级 safety judge，再选仓库，然后在沙箱里做多轮研究，产出 findings、actionability、priority、建议 reviewers。
4. **行动**：立即可执行的报告可以经 autonomy 系统自动启动一次 Tasks 编码任务，产出 commit 和 PR。
5. **人收尾**：报告是"活文档"——判断、研究结论、commit、任务运行记录全部作为 append-only 的 `SignalReportArtefact` 挂在报告上，人在 Inbox 里 review、merge。

README 里 MCP server 那页有一句话概括这个设计的位置："it reads your data and ships changes with you, never without you."——自动化的边界被划在"人 review"这一步之前。

### 5. AI observability 与 LLM Gateway

`services/llm-gateway/` 是一个独立微服务，README 一句话定位："proxying LLM requests to Anthropic, OpenAI, OpenRouter, and Fireworks AI APIs"。消费侧的 AI observability 产品捕获你自己应用里 LLM 调用的 traces、generations、latency 和 cost，还能跑 LLM-as-a-judge 评测抓回归——前提是你在应用里接了它的 SDK 或走了它的网关，数据不会凭空出现。生产侧和消费侧合起来的意思是：PostHog 既帮你观测自家产品里的 LLM 行为，也用同一套设施观测自己的 agent。

---

## 任务流案例：从"产品里有 rage click"到"一份报告和一个 PR"

把上面的零件拼起来跑一次完整的 self-driving 流程。

**Step 1：部署 PostHog**

最快路径是 Cloud（US/EU 注册即用）；要自托管，Linux + Docker 一行命令（官方推荐 4GB 内存）：

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/posthog/posthog/HEAD/bin/deploy-hobby)"
```

官方口径：开源部署大约撑到每月 10 万 events，之后建议迁往 Cloud，且开源部署"不提供客户支持，也不做任何保证"。

**Step 2：接 SDK**

官方现在推荐用 setup wizard 装配：

```bash
npx -y @posthog/wizard@latest
```

wizard 会检测框架、装 SDK、写初始化代码。手写的话，Web 端是官方 snippet（从 posthog.com 安装文档逐字取，注意 `defaults` 是官方的默认配置版本号）：

```html
<script>
  !function(t,e){var o,n,p,r;e.__SV||(window.posthog&&window.posthog.__loaded)||(window.posthog=e,e._i=[],e.init=function(i,s,a){function g(t,e){var o=e.split(".");2==o.length&&(t=t[o[0]],e=o[1]),t[e]=function(){t.push([e].concat(Array.prototype.slice.call(arguments,0)))}}p||((p=t.createElement("script")).type="text/javascript",p.crossOrigin="anonymous",p.async=!0,p.src=s.api_host.replace(".i.posthog.com","-assets.i.posthog.com")+"/static/array.js",p.onerror=function(){p=null},(r=t.getElementsByTagName("script")[0]).parentNode.insertBefore(p,r));var u=e;for(void 0!==a?u=e[a]=[]:a="posthog",u.people=u.people||[],Object.defineProperty(u,"toString",{configurable:!0,enumerable:!0,writable:!0,value:function(t){var e="posthog";return"posthog"!==a&&(e+="."+a),t||(e+=" (stub)"),e}}),Object.defineProperty(u.people,"toString",{configurable:!0,enumerable:!0,writable:!0,value:function(){return u.toString(1)+".people (stub)"}}),o="init capture register register_once register_for_session unregister unregister_for_session getFeatureFlag getFeatureFlagResult isFeatureEnabled reloadFeatureFlags updateEarlyAccessFeatureEnrollment getEarlyAccessFeatures on onFeatureFlags onSessionId getSurveys getActiveMatchingSurveys renderSurvey canRenderSurvey getNextSurveyStep identify setPersonProperties group resetGroups setPersonPropertiesForFlags resetPersonPropertiesForFlags setGroupPropertiesForFlags resetGroupPropertiesForFlags reset get_distinct_id getGroups get_session_id get_session_replay_url alias set_config startSessionRecording stopSessionRecording sessionRecordingStarted captureException loadToolbar get_property getSessionProperty createPersonProfile opt_in_capturing opt_out_capturing has_opted_in_capturing has_opted_out_capturing clear_opt_in_out_capturing debug".split(" "),n=0;n<o.length;n++)g(u,o[n]);e._i.push([i,s,a])},e.__SV=1)}(document,window.posthog||[]);
  posthog.init('<ph_project_token>', {api_host: 'https://us.i.posthog.com', defaults: '2026-05-30'})
</script>
```

**Step 3：接 MCP（可选，但这是 agent 路线的入口）**

```bash
npx @posthog/wizard mcp add
```

装完后，Claude Code / Cursor / Codex / VS Code / Zed 里就能调那 38 个注册工具。

**Step 4：信号产生并进入管线**

某个用户在结账页连续点击失效的 "Submit" 按钮——PostHog 抓到 rage click 事件和关联的 session replay，error tracking 那边同时收到对应的 JS 异常。两条信号被发射进 signals 管线，经 buffer 汇入 grouping workflow，按 embedding 相似度聚到同一份 SignalReport 下。

**Step 5：报告与（可能的）自动修复**

报告生成流程先跑 safety judge，再选定你的前端仓库，在沙箱里做多轮研究——研究环节能调各产品的 MCP 工具与 skills，查这个 session 的事件时间线、读 replay 上下文。结论写进报告：actionability 判定为"可自动修"，优先级、摘要、建议 reviewer 一并产出。如果报告被判定为立即可执行，autonomy 系统直接启动一次 Tasks 编码任务——在沙箱里改代码、出 commit、开 PR。

**Step 6：人在 Inbox 里 review + merge**

报告和 PR 一起出现在 Inbox。你看到的不是一条裸告警，而是带研究过程的活文档：每一步判断都有署名的 artefact 记录。merge 与否，决定权始终在人手里——这是整条管线的设计边界。

---

## 与同类项目的横向对照

| 维度 | PostHog | Plausible | Mixpanel | Amplitude |
|---|---|---|---|---|
| 开源 + 自托管 | ✅ hobby deploy（MIT，`ee/` 例外） | ✅ AGPL + Docker | ❌ 闭源 SaaS | ❌ 闭源 SaaS |
| 产品分析 | ✅ | ❌（仅 Web 分析） | ✅ | ✅ |
| Session Replay | ✅ | ❌ | ✅ | ✅ |
| Feature Flags + 实验 | ✅ | ❌ | ✅ | ✅ |
| 错误追踪 + 日志 | ✅ | ❌ | ❌ | ❌ |
| LLM 可观测 | ✅ | ❌ | – | – |
| MCP server + agent skills | ✅ 多数产品自带 | ❌ | – | – |
| 信号 → 报告 → PR | ✅ Signals + Tasks | ❌ | ❌ | ❌ |
| 免费层 | 每产品月度免费额度（README 口径：1M events / 5k recordings / 1M flag requests / 100k exceptions / 10GB logs / 1,500 survey responses） | 按流量分档 | 有免费层 | 有免费层 |

"–" 表示本文未逐一核实，不下断言；竞品的功能面也在变，采用前以各自官网为准。

这张表想表达一件事：**PostHog 是少数把"产品分析 + 行为回放 + 实验 + 错误追踪 + LLM 可观测 + agent 接口面"放进同一个开源仓库的平台**。代价是单个产品对 SaaS 专业玩家（Replay 对 FullStory 一类、实验对 Optimizely 一类）的深度未必占优；换来的是全链路信号在同一套数据模型里，这是"信号 → 报告 → PR"能成立的前提——五个 SaaS 之间没有这条路径。

---

## 适用边界

**推荐使用**：

- 想用一个开源、可自托管、覆盖产品 + 工程 + AI 可观测性的统一平台
- 需要从产品信号（错误 / 行为 / 实验）一路追到 PR，不愿意在五个 SaaS 之间切窗口
- 已经在用 Claude Code / Cursor，希望把 PostHog 当 MCP server 接进编辑器
- 团队规模小、单实例每月 10 万 events 以内——hobby deploy 按官方口径够用，但要接受无官方支持

**不推荐或要想清楚**：

- 只需要一个页面 PV / UV 看板 → Plausible 更轻量，不必扛一个 Django + ClickHouse + Redis + object storage 的全家桶
- 数据量级在十亿 events/月、有专门数据团队 → PostHog Cloud 按量计费可行，但 SaaS 数据基础设施（Snowflake 一类 + dbt 一类）的组合更成熟
- 强合规需求 → 先查官方安全与合规材料，确认认证范围与数据驻留（Cloud 有 US/EU 两区）再决定
- 不希望任何 agent / LLM 触达产品数据 → steering 集成（MCP、Slack、Self-driving）不接就不存在这条路径；内部 agent 管线（Signals scout、Tasks）属于平台功能，采用前读 `products/signals/ARCHITECTURE.md` 确认边界
- 想要百分百 FOSS → 官方提供 [posthog-foss](https://github.com/PostHog/posthog-foss)，剥离了全部专有代码；主仓库是 MIT expat 加 `ee/` 目录单独的 Enterprise license（生产使用 `ee/` 功能需要订阅合规）

---

## 决策建议

按团队现状选：

1. **初创团队、单一产品、验证 PMF** → PostHog Cloud 免费层 + 产品分析 + Feature Flags；agent 路线暂不接
2. **增长期团队、多产品、要统一分析** → PostHog Cloud 付费层 + Session Replay + Experiments + Error Tracking，数据仓库把 Stripe / HubSpot 一类业务数据拉进来
3. **工程效率团队、想用 agent 加速迭代** → 接 MCP 到编辑器，开 Self-driving 的 Inbox 报告，先让人 review 跑顺，再考虑 Tasks 自动编码的范围
4. **数据合规要求高、必须自托管** → hobby deploy 撑小规模，或评估官方企业方案；自托管意味着没有官方支持与保证，运维成本自担
5. **完全 FOSS 立场** → 用 posthog-foss，接受 enterprise 功能缺席
6. **大厂、亿级 events、有数据平台** → 把 PostHog 当一个模块评估（比如只接 replay 或 flags），不强求全套

---

## 阅读路径

按需读：

- **只想上手**：README + `npx -y @posthog/wizard@latest` + [posthog.com/docs](https://posthog.com/docs)
- **想理解 monorepo 划分**：`docs/internal/monorepo-layout.md` + `products/README.md` + `products/architecture.md`（frozen dataclasses、facade、隔离规则）
- **想看产品实现**：`products/<p>/backend/`（Django app）+ `products/<p>/frontend/scenes/`
- **想接 MCP / skills**：[posthog.com/mcp](https://posthog.com/mcp) + `services/mcp/definitions/`（工具注册）+ 任意产品的 `products/<p>/skills/`
- **想看 self-driving 实现**：`products/signals/ARCHITECTURE.md`（管线、Temporal workflow、autonomy 全在里面）
- **想自托管**：[posthog.com/docs/self-host](https://posthog.com/docs/self-host) + `bin/deploy-hobby` + troubleshooting 指南
- **给 agent 读的入口**：[posthog.com/llms.txt](https://posthog.com/llms.txt) 索引了全部文档，changelog 有纯 Markdown 版

---

## 边界声明

本文读数基于 `PostHog/posthog` 仓库 2026-10-08 的 GitHub API 与 main 分支文件：40,190 stars、3,485 forks、Python 主语言、MIT expat + `ee/` Enterprise license 混合。产品计数给的是双口径——README 宣传 7 组 22 项、`products/` 下 98 个目录——两者都会随版本漂移，7 月时这两个数字分别是 13 项（加 PostHog Code 入口）和 80 个。MCP 工具数（26 个操作 + 12 个 query wrapper）取自 `services/mcp/definitions/` 当次读数；signals 管线机制取自 `products/signals/ARCHITECTURE.md` 当次读数。仓库处于活跃迭代期（描述里连定位语都在改），具体能力以仓库当时版本和 [posthog.com/changelog](https://posthog.com/changelog) 为准。

PostHog 值得长期跟踪的理由不在某一个功能，而在它把"产品数据 → agent 行动"这条路径做成了产品化的默认工作流：信号自动聚合成报告，报告可以自动变成 PR，而 review 权始终留在人手里。这条路径目前的竞品几乎都没走；它反过来要求使用团队接受"agent 读产品数据"这个前提——接受与否，是选型时比功能清单更靠前的判断。
