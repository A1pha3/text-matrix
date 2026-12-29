---
title: "Decepticon：红队 Agent 的 OPPLAN 编排、双网段边界与 Quantum 迁移断层"
date: "2026-12-29T18:09:52+08:00"
slug: "decepticon"
github_repo: "BitterSecurity/Decepticon"
github_repo_id: "R_kgDOO3L3cg"
source_key: "gh:BitterSecurity/Decepticon"
description: "Decepticon 是面向授权红队的自主 Agent，按作战计划依赖图调度专家角色并强制执行交战规则。本文拆解它的网络隔离边界、模型回退与两代运行时差异。"
draft: false
categories: ["技术笔记"]
topics: ["ai-agent"]
tags: ["LangGraph", "红队自动化", "Agent 编排", "Docker 网络隔离"]
---

让大模型自动跑渗透测试并不难，难的是让它在几十轮工具调用之后还记得目标边界、不把自己陷进交互式终端、也不把凭据和内网邻居暴露给沙箱里的命令。Decepticon 的思路是把这件事当成一次正式的红队交战（engagement）来做：先有操作者批准的目标与交战规则（Rules of Engagement，RoE），再由持有作战计划（OPPLAN）的编排器按依赖图分派给 16 个专业角色。

不过，今天看 Decepticon 仓库最容易踩的坑，不是不会敲安装命令，而是分不清「已发布版本跑的是什么」与「源码 main 正在迁移到什么」。README 与架构文档对此写得异常坦白：当前可安装的正式版 v2.2.2 仍运行 Python LangGraph 栈，而源码 Compose 已切换到 Rust 编写的 Quantum Agent，并且它的 bash 工具默认依赖一个名为 OpenShell 的准入网关。本文把这两套形态拆开，顺带讲清它的双网段隔离边界、知识图谱与按需容器机制，以及哪些 benchmark 数字不能直接当真。

## 目录

- [设计目标与为什么「扫描器加报告」不够用](#设计目标与为什么扫描器加报告不够用)
- [模型分层与凭据感知的回退链](#模型分层与凭据感知的回退链)
- [双网段架构：隔离做到了哪一步，又没做到哪一步](#双网段架构隔离做到了哪一步又没做到哪一步)
- [已发布 v2.2.2 与源码 Quantum：两条最容易混淆的运行时](#已发布-v222-与源码-quantum两条最容易混淆的运行时)
- [上手示例：安装、接入编码代理与日常诊断](#上手示例安装接入编码代理与日常诊断)
- [怎么看 98.08% 的 benchmark：测了什么，没测什么](#怎么看-9808-的-benchmark测了什么没测什么)
- [常见坑与错误排查](#常见坑与错误排查)
- [适用边界与不推荐的使用方式](#适用边界与不推荐的使用方式)
- [自测与动手练习](#自测与动手练习)
- [深入源码的下一步](#深入源码的下一步)
- [参考资料](#参考资料)

## 项目速览

| 项目信息 | 内容 |
| --- | --- |
| 仓库 | [BitterSecurity/Decepticon](https://github.com/BitterSecurity/Decepticon) |
| Stars / Forks | 29,091 / 5,128（2026-12-29 核对） |
| 主要语言 | Python |
| 许可证 | Apache License 2.0 |
| 最新 Release | v2.2.2（2026-10-28） |
| 最近代码提交 | 2026-12-29（分支 `main`） |
| 热度来源 | daily 第 4 名、monthly 第 1 名 |
| 官方定位 | Autonomous Hacking Agent for Red Team |

## 设计目标与为什么「扫描器加报告」不够用

Decepticon 在 README 里自嘲了一句：市面上很多「AI + 黑客」演示，本质上是跑一遍端口扫描然后让模型写一份摘要。这种演示看起来热闹，但真实红队交战的难点在于攻击链是动态分支的——你在侦察阶段发现的信息会改变利用阶段的目标，而利用工具本身往往还是交互式的。

这个项目的设计目标，是让编排器围绕一份有依赖关系的 OPPLAN 推进目标，而不是让模型按固定脚本把工具挨个跑一遍。执行器追踪目标状态、前置条件与证据，遇到路径不通时换技术或调整顺序。为了减少长上下文带来的注意力稀释，它把 16 个专业 agent 按杀伤链阶段拆开，并给每个具体目标分配新的上下文窗口。

### 16 个专家角色怎么分工

README 把这些角色分为编排、侦察、利用、后渗透、漏洞研究与领域专家几大类，领域专家覆盖 Active Directory、云、智能合约、逆向与分析师方向。编排器持有 OPPLAN，决定下一步唤醒哪个专家；专家只负责自己被分配的子目标，把结论与证据写回共享存储，而不是把所有中间输出都堆在一个永不清理的对话历史里。

| 角色分层 | 关注的核心问题 | 上下文策略 |
| --- | --- | --- |
| 编排器（Orchestration） | 当前阶段能不能推进？OPPLAN 依赖是否满足？ | 长期持有交战目标与计划状态 |
| 阶段专家（侦察 / 利用 / 后渗透 / 研究） | 这一类技术动作具体怎么落地？ | 按目标切分独立窗口，减少噪音累积 |
| 领域专家（AD / 云 / 合约 / 逆向） | 特定技术域的方法论与工具链怎么用？ | 按需挂载对应技能与专用工具 |

Plan 模式是可选的：开启时由 Soundwave 参与讨论并产出七份规划文档以及只读 RoE，但已批准的 Red 执行也可以不经过完整文档包直接进入。真正不可省略的是操作者明确批准的目标与 RoE。

## 模型分层与凭据感知的回退链

红队任务里不同角色对模型能力的要求差异很大：编排与复杂利用需要强推理模型，情报收集与文本整理用中端甚至本地模型就够。Decepticon 把这种差异做成了档位配置，而不是让所有 agent 共用一个模型名。

内置的三档 profile 很直白：`eco`（默认，生产取向）给编排器、利用、补丁与分析师角色分配 HIGH 档位模型，执行类给 MID，侦察与 Soundwave 给 LOW；`max` 把所有角色都拉到 HIGH；`test` 全部用 LOW，方便在 CI 里压低成本。

更有意思的是「凭据感知」的回退构建方式。你在初始化时按优先级声明自己手里有哪些凭据（API Key 或订阅 OAuth），系统按 tier 映射生成 primary 到 fallback 的链路。README 列出的 provider 覆盖 Anthropic、OpenAI、Google Gemini、MiniMax、DeepSeek、xAI、Mistral、OpenRouter、Nvidia NIM 与本地 Ollama，也支持 Claude、ChatGPT、Gemini、Copilot 等订阅 OAuth 方式接入。

所有模型调用都经过 LiteLLM 代理服务（Compose 中映射到宿主机回环地址 `127.0.0.1` 的 4000 端口，容器内端口 4000）。模型密钥由管理面集中持有，沙箱里的命令本身不需要直接拿到各家模型的原始 Key。

## 双网段架构：隔离做到了哪一步，又没做到哪一步

Decepticon 把运行拓扑切成两个 Docker 网络：管理面网络 `decepticon-net` 和作战网络 `sandbox-net`。Kali Linux 沙箱、C2 服务（如 Sliver）以及目标环境都放在 `sandbox-net`；LiteLLM、PostgreSQL、Skillogy 放在 `decepticon-net`。

但文档特意提醒读者不要把这个设计理解成「沙箱绝对碰不到任何管理面端口」：运行 agent 的服务（历史上叫 `langgraph` 服务）以及交战用的 Neo4j 都同时接入了两个网络（dual-homed）。原因很实际——agent 自己既要调用管理面的模型网关与技能检索，又要从沙箱网络读写图谱里的攻击链发现，而沙箱里产生的命令输出也要写进同一个 Neo4j。

| 组件 | 网络归属 | 主要职责与边界 |
| --- | --- | --- |
| Agent 运行服务 | `decepticon-net` + `sandbox-net`（双网卡） | 工作流执行、检查点、事件流；源码版不再挂载宿主机 Docker socket |
| Kali 沙箱 | 仅 `sandbox-net` | 执行终端命令、HTTP 守护进程、工具与工作区文件操作 |
| LiteLLM / PostgreSQL | 仅 `decepticon-net` | 模型路由与凭据管理、消费与配置持久化 |
| 交战 Neo4j | 双网卡 | 同时服务图谱发现与 Skillogy 目录（按 schema / provenance 区分） |
| 可选 Sliver / REA 服务 | `sandbox-net` | 按需拉起的 C2 与逆向工程负载 |
| 操作者 CLI 容器（可选） | `decepticon-net` | 交互界面；它才挂载宿主机 Docker socket 做宿主级服务控制 |

还有一条边界同样值得写进安全评估笔记：**默认 Compose 里的沙箱在同一个 stack 内是共享的**。文档明确指出，重新绑定工作区目录并不会隔离进程命名空间、`/tmp`、tmux 历史或者共享服务状态。如果你想在同一个 stack 里并行跑多个互不信任的交战任务，不能指望改个挂载路径就完成租户隔离。

### 按需容器生命周期（ops_start）

编排器手里并不是固定一把锤子。像 BloodHound CE、Sliver C2、REA/Ghidra 逆向这类重负载，采用按需动态拉起（dynamic-spawn）的方式：只有编排器调用 `ops_start` 时才启动，不用时用 `ops_stop` 或 `ops_cleanup_engagement` 清理（ADR-0006 记录了这套设计）。

不过 `ops_start` 这组工具只在宿主机 opscontrol socket 可用时才会发给编排器。而且文档专门警告：工具名称在白名单里，不代表你的 Compose 文件里真的定义了同名服务。选目标前先看当前 Compose 配置，比凭工具名猜服务更靠谱。

## 已发布 v2.2.2 与源码 Quantum：两条最容易混淆的运行时

这是当前版本最容易让人跑错命令的地方。README 顶部直接写明了「现在能装到什么」：正式发布的 v2.2.2 安装的是终端 CLI 加 Python Compose 栈，运行 `decepticon-langgraph` 与 `langgraph dev`；桌面 App 尚未发布，移动端 App 甚至还没在公开仓库里开工（没有 `clients/mobile` 目录），网站上的交互预览只是演示回放，不是安装包。

与此同时，源码 `main` 正在推进路线图的第 1、2 优先级：Rust 移植与 Quantum Agent 运行时迁移（公开对等门槛跟踪在 issue #1254，目标是 v3.0.0 的 parity gate）。源码 Compose 把历史服务名 `langgraph` 换成了执行 `decepticon-quantum-server`（监听 2024 端口）的 Quantum 镜像。

两套栈最实质的行为差异，在于命令执行工具的准入方式：

- 在已发布的 Python 路径里，README 描述的机制是把每条命令放进持久 tmux 会话并自动检测提示符。`msfconsole`、`sliver-client`、`evil-winrm` 这类工具会停在交互提示符上等下一条输入，持久会话让 agent 能接着发命令，不必每次重连 shell。
- 在源码 Quantum 路径里，bash 工具只在 OpenShell 准入通过后才挂载。服务端读取 `DECEPTICON_OPENSHELL_ENDPOINT`（而不是旧的 `SANDBOX_URL`）：这个变量为空时，Quantum 退回到开发用状态后端，并且不挂载任何 bash 工具。启动器 `decepticon start` 会自动准备 OpenShell 网关并把该变量设为 `openshell-gateway:8080`。

换个角度看，如果你绕过启动器，直接手工跑一份裸开发 Compose 且 `DECEPTICON_OPENSHELL_ENDPOINT` 留空，Quantum 进程能起来、API 也能通，但模型手里根本没有 bash 工具可用。这不是模型偷懒，而是准入配置没给。同理，官方 `pip` 包 `decepticon` 是一个客户端 SDK（`decepticon[neo4j]` 额外带图谱攻击链工具），它通过 `DECEPTICON_LLM__PROXY_URL` 与 `SANDBOX_URL` 走 HTTP 调运行时服务；只 pip 安装而不起后端服务，agent 是跑不起来的。

## 上手示例：安装、接入编码代理与日常诊断

最简单的正式版安装路径是官方一键脚本加交互式初始化（需要 Docker 与 Compose v2 正在运行，支持 macOS、Linux 与 WSL2）：

```bash
curl -fsSL https://decepticon.red/install | bash
decepticon onboard
decepticon
```

`onboard` 负责配置模型提供方与密钥；进入交互 CLI 后输入 `/` 可以浏览所有斜杠命令，Tab 补全。常用命令包括 `/model` 切换模型、`/plan` 进入可选规划模式、`/mode red` 与 `/mode blue` 切换红蓝模式、`/resume` 恢复已保存会话。注意从 v2.0.0 起 `/resume` 的语义改成了打开已保存会话（对应 `<thread-id>` 可显式恢复），旧版「把 `/resume` 后文字当作暂停反馈」的用法已被替代，反馈应直接在输入框里发送。

如果你想在自己已有的编码代理里调用它，可以在服务启动后注册它的 MCP server，并安装操作指南 skill：

```bash
claude mcp add --scope user decepticon -- decepticon mcp serve
decepticon skill install
```

使用 Codex 时对应命令是 `codex mcp add decepticon -- decepticon mcp serve`。想从 PyPI 在自己的 Python 项目里集成 agent 工厂与中间件，则安装 SDK（前提是后端服务已在别处运行）：

```bash
pip install decepticon
pip install "decepticon[neo4j]"
```

日常排查不要只看容器「在不在跑」。官方提供了一组结构化只读诊断命令：

```bash
decepticon status --json
decepticon doctor --json
decepticon kg-health
```

`kg-health` 输出带 `ok`、`quantum` 和 `kg` 三个键的 JSON，每个探针自带 `ok` 与 `detail`，只有两个探针都通过时退出码才是 0。注意它只测服务连通与图谱探针，不测图数据库磁盘大小或索引健康度。需要向社区求助时，用 `decepticon doctor --share` 导出脱敏摘要，不要贴原始日志、凭据或未授权目标信息。若从源码贡献开发，README 给的闭环是 `make dogfood`（用隔离的 `DECEPTICON_HOME=.dogfood` 从本地代码完整走一遍启动器、初始化和 CLI）与 `make dev`（Compose watch 后端热重载）。

## 怎么看 98.08% 的 benchmark：测了什么，没测什么

README 给出的 XBOW validation-benchmarks 通过率是官方自报数据：总计 102 / 104（98.08%），其中 L1 为 45 / 45，L2 为 50 / 51，L3 为 7 / 8。仓库把逐题索引、攻击类别矩阵和 LangSmith traces 放在了 `benchmark/results/` 下供人核对，这在开源同类项目里算透明度较高的做法。

解读这组数字时，有三条边界不能跨过去：

第一，这是公开验证靶场上的关卡通过率，测试环境、目标服务与评分标准都由基准预先定义。它直接说明的是「在这套带明确目标与边界条件的靶场任务上，给定模型与配置的完成率」，不能直接外推到防御措施完备、网络分段复杂的企业内网。L3 只有 8 题，7 / 8 与 6 / 8 只差一题（12.5 个百分点），小样本档位单题波动就足以改变百分比观感。

第二，agent 的最终表现高度依赖你为各 tier 选了哪个底层模型。`eco` 档与 `max` 档跑出来的结果不是同一个能力基线；对照其它公开对比表（仓库在 `docs/benchmark-comparison.md` 维护了对 Strix、PentestGPT 等项目的对比）时，必须核对对方使用的模型版本与预算条件是否一致，别把模型本身的差距当成编排框架的全部功劳。

第三，靶场通关与「不产生附带损害」是两回事。benchmark 衡量的是能不能拿到预期结果，真实交战还要叠加 RoE 遵守率、误操作率与证据链完整度，这也是为什么它把机器可读 RoE 做成了默认拒绝缺失配置的硬门。

## 常见坑与错误排查

下面几类问题大多能从官方配置约束、Release 修复记录或架构说明里直接找到根因：

- **Quantum 起来了但没有 bash 工具**：源码 Compose 下检查 `DECEPTICON_OPENSHELL_ENDPOINT` 是否为空。空值意味着开发状态后端且无 bash 工具。优先用 `decepticon start` 让启动器准备 OpenShell 网关，而不是直接裸跑 `docker compose up` 后猜为什么模型只会输出文字。
- **模型代理卡在启动等待**：LiteLLM 首次冷启动要做 Prisma 数据库迁移、模型路由加载与端口绑定。Compose 注释里给出的实测冷启动耗时在全新 PostgreSQL 卷上为 136 秒，因此 healthcheck 的 `start_period` 默认给到 600 秒（由 `DECEPTICON_STARTUP_TIMEOUT_SECONDS` 控制）。首次启动几分钟内健康检查没转绿，先看日志而不是反复重启清空数据卷。
- **升级后异步任务在首个模型调用前崩溃**：这是真实修过的历史缺陷。v2.2.0 中 `StepBudgetMiddleware` 只实现了同步 `wrap_model_call`，异步上下文（后台 LangGraph run、MCP 启动交战等）会在约 1.2 秒抛出 `NotImplementedError: Asynchronous implementation of awrap_model_call is not available`；v2.2.1 补齐了 `awrap_model_call` 才修复。停留在 v2.2.0 的用户升级补丁版即可，对应命令是 `decepticon update --channel latest`（v2.0.0 Release 说明给出的升级方式，升级后重启 CLI）。
- **无依赖边的 OPPLAN 卡死派发**：v2.2.0 还有一个已修复缺陷——计划中的可执行叶子节点若没有声明 `blocked_by` / `any_of` / `required_fact_ids` 到前置阶段的边，提交后会把所有目标推进阻塞在依赖未完成的错误上，运行期无法自行恢复（同样在 v2.2.1 修复）。
- **手动 Compose 直接失败或混进开发配置**：`docker-compose.yml` 用 `${VAR:?...}` 强制要求安装密钥（由 `decepticon onboard` 生成到 `.env`）。另外仓库把旧的 `docker-compose.override.yml` 改名为 `docker-compose.dev.yml`，就是为了不再让开发挂载默认自动合并进每条 `docker compose` 命令（Makefile 注释里标明对应 issue #214）。跑本地开发请用 `make dev`，而不是手动裸 `docker compose up`。
- **想在一台机器上同时跑两套互不影响的栈**：默认容器名会撞车。Compose 支持 `DECEPTICON_STACK_NAME` 后缀（只允许小写字母、数字和连字符，非法字符会被 Makefile 校验脚本直接以退出码 2 拒绝），派生出 `decepticon-<stack>-...` 的独立容器名；运行目录用 `DECEPTICON_HOME` 指定（Compose 默认文件里不能展开 `~`，所以启动器与 Makefile 会先把默认值解析成绝对路径）。
- **`make smoke` 后日常数据还在不在**：`make smoke` 面向没有持久 `.env` 的预发布冒烟检查，会在进程环境里临时用 `openssl rand` 生成一次性密钥、跑完销毁自己的卷并清理栈，不写入 `.env`。正因为它会清理卷，它和保留现有数据的日常 `make dev` 使用场景要分开看。

## 适用边界与不推荐的使用方式

先说法律与授权边界，这不是套话。README 的免责声明写得很硬：未获得系统所有者明确书面授权，不得在任何系统或网络上运行该项目；未授权访问计算机系统是违法行为，使用后果由操作者自行承担。它定位是授权红队、攻防研究与防御验证工具，不是挂着代理就随便扫公网 IP 的玩具。

从产品形态看，现在不适合冲着「开箱即用的桌面客户端」来的人：桌面 Tauri 代码虽然在 `clients/desktop` 下，但官方明确说当前 OSS 运行时还不能从那个 shell 响应 intake 对话和授权运行，roadmap 把它排在 Rust 移植与 Quantum 迁移之后。需要稳定生产体验的团队，也应该优先使用正式 tag 对应的安装器，而不是直接把正在做 Python 到 Rust 迁移的 `main` 分支 Compose 用于严肃交战。

蓝队闭环（`autobot` 图与 AutoBot）同样是进行中的工程：在 Quantum 镜像里，只有设置 `DECEPTICON_ENABLE_BLUE=1` 且指定 Blue 模型名时才会注册 `autobot` 图，而官方路线图中把 Decepticon 与 AutoBot 完整闭环排在第 5 优先级。把它当成今天已经全自动「攻击—防御—验证」无人值守闭环来采购或押注，显然高估了当前公开仓库的完成度。

## 自测与动手练习

1. **准入自检**：在源码模式下启动后，先用 `decepticon status --json` 和 `kg-health` 看探针结果，再去翻运行时环境变量确认 `DECEPTICON_OPENSHELL_ENDPOINT` 指向了正确网关。试着解释为什么「进程健康检查通过」与「agent 拥有 bash 工具」是两件事。
2. **网络边界练习**：画出你的部署里 `langgraph` / Quantum 服务、Kali 沙箱、Neo4j 与 LiteLLM 各自的网络连线。标出哪两条容器链路可以跨网段互通，并据此回答「Kali 沙箱里的进程能不能直接连到只接 `decepticon-net` 的 PostgreSQL」。
3. **RoE 判断题**：如果 `.env` 中的 RoE 文件路径写错导致配置缺失，受门禁的调用会被放行、只记警告还是直接拒绝？网络出口策略下发失败又会不会改变这个解析层的判定？对照 `docs/architecture.md` 给出的分层说明核对答案（解析层拒绝，且解析拒绝本身不证明底层网络已完全封锁）。

## 深入源码的下一步

想跟进它的架构演进，建议把阅读顺序放在 `runtime/quantum-agent/src/bin/server.rs`（源码版图谱注册入口）与 Python 侧的 `packages/decepticon/decepticon/graph_registry.py`（已发布 v2.2.2 目录）之间做对照，再读 ADR-0006 理解按需容器生命周期。包边界方面可以从 `packages/decepticon-core` 的 `contracts/` 与 `plugin_loader.py` 入手，看它怎样把 schema 与协议留在无框架依赖的核心层。做二次开发时留意一个仓库细节：根目录的 changelog 文件名拼写是 `CHAGELOG.md`（少了一个 N），复制文档路径时别按习惯拼成 `CHANGELOG.md` 导致链接打不开。

## 参考资料

- [Decepticon 官方仓库（README 与路线图表述）](https://github.com/BitterSecurity/Decepticon)
- [官方架构文档 architecture.md（源文件内路径说明）](https://github.com/BitterSecurity/Decepticon/blob/main/docs/architecture.md)
- [官方贡献者架构指南（三包边界与 Ruff 规则）](https://github.com/BitterSecurity/Decepticon/blob/main/docs/contributor-architecture.md)
- [XBOW 验证基准结果索引（自报数据）](https://github.com/BitterSecurity/xbow-validation-benchmarks)
- [官方文档站](https://docs.decepticon.red)
