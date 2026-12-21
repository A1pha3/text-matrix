---
title: "Agent Substrate：把百万级 AI Agent 装进 8 个 Pod 的「演员-工人」多路复用运行时"
date: "2026-10-02T03:23:27+08:00"
lastmod: "2026-12-15T00:00:00+08:00"
draft: false
slug: "agent-substrate-substrate-agent-multiplexing-runtime"
github_repo: "agent-substrate/substrate"
source_key: "gh:agent-substrate/substrate"
description: "Agent Substrate 是一个 secure-by-default 的 Agent 执行运行时，把大量「常驻 Agent」当作可暂停/恢复的演员（Actor）多路复用到少量工人（Worker）上，靠全状态快照实现亚秒级激活与 30 倍超卖，让百万级沙箱的密度比标准容器运行时高一个数量级。"
categories: ["技术笔记"]
topics: ["ai-agent"]
tags: ["AI Agent", "Kubernetes", "Go"]
---

## 目录

- [本文导读](#本文导读)
- [它解决的是一个「空闲率」问题](#它解决的是一个空闲率问题)
- [核心抽象：Actor、Worker 和它们之间的调度契约](#核心抽象actorworker-和它们之间的调度契约)
- [一次 Teleport 的完整链路](#一次-teleport-的完整链路)
- [两条沙箱路线：gVisor vs microVM](#两条沙箱路线gvisor-vs-microvm)
- [示例：十分钟跑通 Counter Demo（kind 本地版）](#示例十分钟跑通-counter-demokind-本地版)
- [生产化视角：什么团队现在就该关注它](#生产化视角什么团队现在就该关注它)
- [常见问题 FAQ](#常见问题-faq)
- [常见错误排查](#常见错误排查)
- [自测题](#自测题)
- [进阶方向](#进阶方向)
- [写在最后](#写在最后)
- [参考资料](#参考资料)

## 本文导读

读完本文你将能够：

- 说清 Agent Substrate 要解决的核心问题：为什么「按峰值常驻」跑 Agent 是资源浪费，以及「actor/worker 多路复用」如何把它变成「按活跃度复用」
- 理解一次 suspend/resume「teleport」的完整链路：谁触发、谁快照、快照存哪、流量怎么路由回去
- 对照 gVisor / microVM 两种沙箱形态，判断自己的 Agent 负载该接哪一层
- 用 kind 十分钟跑通 Counter Demo，亲手验证「暂停的 actor 记得自己的计数器」

## 它解决的是一个「空闲率」问题

先看一个反直觉的数字：官方演示里，一个 8 个物理 Pod 的小集群，同时「住」着约 250 个有状态 Agent。这不是把 Agent 塞得更挤，而是承认一个事实——**Agent 大部分时间在闲着**。

一个典型的编码 Agent：接收任务 → 调 LLM → 执行工具 → 等待用户/上游 → 再调 LLM。其中真正占用 CPU/内存的窗口可能只有百分之几，但它却像一个常驻 Web 服务一样占着完整的容器：文件系统、内存里的会话状态、网络连接，全都要在。如果你要跑一百万个这样的 Agent，按峰值配置常驻，成本会先杀死你。

Agent Substrate（Go 编写，Apache-2.0，项目归属独立组织 agent-substrate，与 Google 的 Agent Executor、CNCF Sandbox 项目 kagent 同属一个生态）给出的方案，是把 Kubernetes 里两个早已存在、但从未为 Agent 组合过的能力拼起来：

1. **CRIU 式的全状态快照**（通过 gVisor 的 `runsc` checkpoint/restore，或 Cloud Hypervisor microVM）
2. **Actor 模型的按需激活**

于是架构变成两层映射：**大量 Actor（逻辑上的 Agent 实例）映射到少量 Worker（真实跑着的 Pod）**。Actor 没有流量时被挂起（suspend）成快照，流量来了再在任意一个空闲 Worker 上恢复（resume）。项目文档的术语叫 **Actor Teleport**——演员可以随时「传送」到任何一个有空位的舞台上。

这里要回答一个关键问题：**为什么不能直接用 Kubernetes 的 HPA 或普通Serverless？** 因为 K8s 调度器面向的是「低频、长生命周期」的工作负载，扩缩容以秒到分钟计，而 Agent 的激活要求毫秒级恢复、还要把会话状态和文件系统原样带回。用冷启动的 serverless 又丢状态。Substrate 的做法是把「基础设施生命周期」继续交给 K8s，把「Agent 特有的低延迟调度 + 快照」自己写在这一层之上。

## 核心抽象：Actor、Worker 和它们之间的调度契约

理解这套系统只需要记住六个概念：

| 概念 | 是什么 | 类比 |
|------|--------|------|
| **Actor** | 逻辑 Agent 实例，有自己的状态（内存 + 文件系统）和身份 | 一个「会话」 |
| **Worker** | 物理上真实运行的沙箱 Pod（gVisor 或 microVM） | 一个「舞台」 |
| **WorkerPool** | Worker 的池子，声明预热的算力容量，可配 HPA 自动伸缩 | NodePool |
| **ActorTemplate** | Actor 的镜像/规格模板（含快照配置），由 control plane 管理 | Deployment 的 PodTemplate |
| **Atespace** | Actor 所属的全局隔离边界，也是身份的前半（Actor 按 `(atespace, name)` 寻址） | 租户空间 |
| **SandboxConfig** | 集群级资源，保存某一类沙箱（runsc 或 microVM 内核）的二进制与版本 | 运行时版本清单 |

注意 Atespace 不是 Kubernetes namespace 的别名——官方 glossary 明确说它是**全局作用域**的隔离边界，不落在任何 K8s namespace 里。两套作用域并存：WorkerPool 住在 K8s namespace 里（被 `atecontroller` 调和成 Deployment），而 Actor 和 ActorTemplate 住在 atespace 里。同一个 Actor 名可以在两个 atespace 里各存一份。

关键设计决策有三个，值得逐个展开。

### 1. 低观点（low-opinion）系统：它不是 Agent SDK

README 明确划界：Substrate **不是**构建 Agent 的 SDK，而是运行 Agent 的系统。它管理的是标准 OCI 容器（gVisor 在内核层面拦截），因此框架无关——ADK、LangChain、Claude Code、CodeX、Antigravity 都能跑；MCP Server 也能作为一个 Actor 部署进来当「耐用工具」。这意味着你不需要重写 Agent 逻辑，只需要给它一个 ActorTemplate。甚至工作负载本身也不必是 AI Agent：自治、不受信、大部分时间空闲的 agent 只是它隔离与调度模型的目标场景。

### 2. 安全默认（secure-by-default）

这是最值得单独讲的一层，因为「Agent 会执行不可信代码」时，**沙箱本身就是产品的一部分**。Substrate 把每个 Actor 都当作不受信、且彼此敌对来设计：

- **所有工作负载强制沙箱化**：每个 Actor 跑在独立的 gVisor `runsc` 或 Cloud Hypervisor microVM 里，不支持普通 Linux 容器；
- **每 Actor 加密身份**：活跃 Actor 默认拿到短期 SPIFFE X.509 证书，出口网关还能按需签发带 Actor 身份与 atespace 的 JWT；
- **沙箱内零凭据**：密钥、API token、云凭据都不进沙箱，由出口网关（`atenet-egress`）在沙箱外注入到放行请求中——即使被提示注入攻陷，也没有可外泄的东西；
- **默认拒绝网络**：Actor 默认无入站路径（只能经 `atenet-router`），没有横向访问 Actor 或控制面的通道，出站受出口网关管控；
- **边缘可插拔策略**：出口网关是可替换的策略执行点（PEP），可以接你自己的授权、DLP、提示注入扫描或云 IAM 引擎，而不把策略代码塞进不受信沙箱里。

### 3. 基于 Kubernetes，但自己管调度

Worker 的生命周期（Pod、DaemonSet、自动伸缩）交给 Kubernetes，但 **Actor 到 Worker 的分配由 Substrate 自己的控制面完成**——因为 K8s 调度器不懂「毫秒级激活延迟」这件事。官方数据是 sub-500ms 的 resume、每秒 500+ 次 suspend/resume 激活，密度比标准容器运行时高 10 倍（官方给出 10x–30x 超卖区间）。这个「双层调度」的取舍很经典：基础设施复用 K8s 生态，Agent 特有的低延迟调度自己写。

## 一次 Teleport 的完整链路

把 demo 里的流程拆开看，suspend/resume 不是「把容器停了」这么简单：

1. **挂起**：控制面（`ate-api-server`）决定把某个 Actor 从 Worker 上撤下。节点上的 `atelet` DaemonSet 指挥 Worker 内部的 `ateworker`（gVisor 版即 `ateworker-gvisor`）执行 `runsc` checkpoint——把整个进程树连同内存、打开的文件描述符打成快照。快照先留在节点本地，同时上传对象存储（同步 suspend 返回前传完，异步——也是默认——由 `atelet` 后台上传）。
2. **腾位**：原 Worker 立刻可以承载别的 Actor。资源按「活跃 actor 数」流动，不是按「登记 actor 数」静态划分。
3. **恢复**：流量到达时，`atenet` 路由层发现目标 Actor 没有活跃 Worker，触发 resume——从快照（本地或对象存储）restore，恢复内存里的变量和文件系统里的中间产物。
4. **路由**：`atenet` 把请求转发到新 Worker，调用方无感。

对 Agent 的意义：**会话状态（volatile RAM）和文件系统状态在 hibernation 周期之间完整保留**。一个 Claude Code 实例被挂起三天再唤醒，它的工作目录、shell 历史、甚至内存里缓存的内容都还在。这就是官方敢做 30 倍超卖的底气——挂起不是杀死重建，是真正的冻结。

快照并不是只有「全量」一档。官方用 **snapshot fidelity** 定义了三层保真度，按包含关系递进：

- **`VOLUMES`**：只存 DurableDir 卷里的数据，内存和 rootfs 改动丢弃，恢复时冷启动；
- **`ROOTFS`**：在上面基础上保存容器文件系统的改动，内存仍丢弃；
- **`MEMORY`**：卷 + rootfs + 进程内存全打包，才能热恢复。

模板的 `preferredFidelity` 决定上限（默认 `MEMORY`），且是 best-effort——某一层抓不到或代价太高时会降级。此外每个 ActorTemplate 创建时系统会做一次「黄金启动」并捕获成 **Golden Snapshot**——此后该模板的新 Actor 首次恢复默认从这个共享快照出发，不必各自冷启动。亚秒级激活的数字，就是靠这两层快照分层垫出来的。

## 两条沙箱路线：gVisor vs microVM

Substrate 把沙箱技术做成可插拔，目前两条主线，共享同一套生命周期 API：

| | gVisor 路线（默认） | microVM 路线 |
|---|---|---|
| 实现 | `ateworker-gvisor`，runsc checkpoint/restore | `ateworker-microvm`，Kata Containers 跑在 Cloud Hypervisor VMM 上 |
| 隔离 | 用户态内核拦截（系统调用级） | 硬件虚拟化 |
| 快照 | CRIU 式进程级快照，轻量；卷与 rootfs 存成独立 checkpoint bundle | 内存型 VM 快照；rootfs 写留在宿主侧 overlay，恢复走 userfaultfd 按需换页 |
| 适合 | 普通 Agent / 工具执行 | 强隔离需求（跑完全不可信代码） |

这对平台团队很关键：先用 gVisor 跑密度，遇到需要强隔离的租户切 microVM，上层编排不用改。一个工程细节：gVisor 后端目前要求 `runsc` 带 `--allow-connected-on-save` 标志，绕开 checkpoint 时网络恢复的一个 bug。

## 示例：十分钟跑通 Counter Demo（kind 本地版）

最快建立体感的方式是官方 Counter Demo——一个有状态 Go HTTP 计数器，演示「挂起后状态不丢」。当前仓库（1.0 之后）的 Quickstart 已改用统一的 `ate-setup` 命令，步骤如下：

```bash
# 前置：Go + kubectl + docker，其余依赖（kind 等）由 Go 自动管理
git clone https://github.com/agent-substrate/substrate.git
cd substrate

# 让 ate-setup 指向本地 kind 集群/registry（每个 shell 都要 export）
export ATE_INSTALL_KIND=true

# 1. 装 ate 系统（控制面）+ 快照存储，并放行 router 的 SPIFFE 身份
go run ./cmd/ate-setup deploy ate-system \
  --credential-provider='{"name":"k8s.io"}' \
  --ingress-allowed-spiffe-ids=spiffe://cluster.local/ns/ate-system/sa/atenet-client

# 2. 装 counter demo（会自动建 atespace、ActorTemplate 并等 Golden Snapshot 就绪）
go run ./cmd/ate-setup deploy demo counter

# 3. 装 kubectl-ate 插件，创建 counter actor
go install ./cmd/kubectl-ate
kubectl ate create actor my-counter-1 -a ate-demo-counter --template counter

# 4. 起本地代理（替代早先的 kubectl port-forward），把请求经 router 送到 actor
kubectl ate proxy actor my-counter-1 -a ate-demo-counter
```

另开一个终端，计数：

```bash
curl -X POST -i http://localhost:8000/
```

每次请求同时给三个计数器加一：一个在进程内存里，一个写在 durable 卷 `/home/counter/a.txt`，一个写在 rootfs `/rootfs-counter.txt`。多打几次，然后手动挂起：

```bash
kubectl ate suspend actor my-counter-1 -a ate-demo-counter
```

恢复没有独立命令——再发一次 curl，路由层发现目标 Actor 不在任何 Worker 上，自动从快照恢复并转发，三个计数器都从挂起前的值继续走。这个「内存里的数、卷里的数、rootfs 里的数都记得自己到几」的小实验，就是全状态快照最直观的证明。把 ActorTemplate 的 `preferredFidelity` 分别改成 `VOLUMES` 或 `ROOTFS` 再跑一遍，你会看到低保真度下哪些计数器被重置——这是理解快照分层最好的练习。

两个默认值值得知道：

- 上面 `--credential-provider` 装的内置凭据提供器，初始策略是**拒绝一切**——不把某个 namespace 显式授权给 atespace，Actor 就注入不到任何 Secret；
- kind 环境下快照位置自动设为 `gs://ate-snapshots/`（由 `ATE_INSTALL_KIND=true` 带出），生产环境需显式配置 `SNAPSHOT_LOCATION`。

## 生产化视角：什么团队现在就该关注它

诚实地说，Substrate 已经跨过 1.0：README 明确写了「reached 1.0」，承诺公共 API、CLI、配置格式保持稳定，不升大版本不做破坏性变更；最新 release 是 v1.0.1（2026-11-20）。这意味着它不再是可以随便忽略 API 漂移的实验品，可以认真评估落地了。项目目前约 9,000 star、1,000+ fork，on GitHub 活跃维护。

生态位也很清晰：它背后站着 Google 的 **Agent Executor**（仓库 `google/ax`，Google 开源的 agentic 编排运行时，声明式地跑数百万 agent 工作负载，明确「runs on top of Agent Substrate」做沙箱执行）和 CNCF Sandbox 项目 **kagent**（仓库 `kagent-dev/kagent`，用它跑沙箱化、有状态的 agent 工作负载）。换句话说，AX 和 kagent 是跑在 Substrate 之上的「上层编排」，Substrate 自己是底下那层运行时。

三类团队值得关注：

1. **Agent 平台团队**：如果内部要跑成百上千个常驻编码/自动化 Agent，「按活跃度复用」的密度收益是直接的算力账。
2. **RL 训练基础设施**：README 特别点名——agentic、inference、training 混部时，Agent 沙箱的快速起停直接影响 rollout 吞吐。
3. **MCP 托管服务**：把 MCP Server 当 Actor 部署，天然获得沙箱隔离 + 按需激活 + 状态持久化，比常驻容器便宜得多。

对照检查你的场景是否匹配：Agent 是否**有状态**（无状态 serverless 已经够用）？是否**空闲率高**（一直忙的负载复用收益小）？是否需要**毫秒级恢复**（能接受冷启动的用普通 Job 即可）？三个都是 yes，Substrate 就是为你这类负载设计的。

## 常见问题 FAQ

**Q：它和普通的 K8s Job / Deployment 有什么本质区别？**
A：Job 是一次性运行、结束即销毁；Deployment 是常驻占位。Substrate 的 Actor 是「可冻结的会话」——不用时快照下放释放算力，用时毫秒级恢复且状态原样带回。它不替代 K8s，而是补上 K8s 缺失的「有状态、低延迟激活」这一层。

**Q：必须放弃现有的 Agent 框架吗？**
A：不用。它跑标准 OCI 镜像，框架无关，ADK / LangChain / Claude Code / Codex 都能直接部署，只需提供 ActorTemplate，不改 Agent 逻辑。

**Q：百万 Agent 是不是要百万个 Pod？**
A：不是。百万是「登记的 Actor 数」，真正跑着的 Worker Pod 只是少量预热池；按活跃 Actor 数动态流动，这也是 10x–30x 超卖的来源。

**Q：已经 1.0 了，API 还会不会变？**
A：README 承诺公共 API、CLI、配置格式保持稳定，破坏性变更只发生在大版本升级时。但项目整体目标支持「最新稳定版 K8s + 前一个 minor 版」，集群侧要跟着升级节奏走。

## 常见错误排查

- **Actor 起不来、报找不到凭据**：默认凭据提供器是 default-deny。先确认已把对应 namespace 授权给 Actor 所在的 atespace，Secret 才能注入。
- **新加的节点上没有 Worker**：Worker 只调度到带版本标签的节点，需先执行 `kubectl label node <node> ate.dev/substrate-version=<build version>`。
- **本地 demo curl 连不上 8000**：确认已用 `kubectl ate proxy actor ...` 起代理（而非老的 port-forward），且装系统时带上了 `--ingress-allowed-spiffe-ids`，否则 proxy 无法通过 router 鉴权。
- **`runsc` 恢复网络失败**：gVisor 后端需要支持 `--allow-connected-on-save` 的 runsc 版本，否则 checkpoint 后网络可能恢复不了。
- **挂起后状态「丢了一部分」**：检查模板的 `preferredFidelity`——只有 `MEMORY` 保内存，低档位会重置内存或 rootfs 改动。

## 自测题

1. 为什么说 Agent 负载「按峰值常驻」浪费？多路复用把资源计量单位从什么改成了什么？
2. 一次 Teleport 涉及 ate-api-server、atelet、ateworker、atenet 四个组件，各自负责什么？
3. 三层 snapshot fidelity 分别保住哪些状态？想让「内存计数器」挂起后不丢，至少要哪一档？
4. Atespace 和 K8s namespace 是什么关系？Actor 的身份怎么寻址？
5. Agent Executor 和 kagent 与 Substrate 是什么关系——谁跑在谁之上？

## 进阶方向

- 读一遍一手文档：`docs/concepts/architecture.md`（控制面/节点监管/网络栈）与 `docs/reference/glossary.md`（核心术语），比任何二手解读都准。
- 动手做保真度实验：切换 `preferredFidelity` 三档跑 Counter Demo，观察哪些计数器被重置。
- 跟踪生态：看 `google/ax` 如何把 Agent 工作负载声明式地编排到 Substrate 上，理解「编排层 × 运行时层」的分工。
- 关注安全模型：读 threat model，理解 zero-credentials、SPIFFE 身份、MITM 出口策略如何协同。

## 写在最后

Agent 基础设施这两年的主旋律是「更聪明的编排」，Substrate 选的是另一条更底层也更朴素的路：**Agent 是一种新的负载形态，它需要一种新的运行时**。Actor 模型 + 全状态快照 + K8s 生态，三个都是旧零件，拼出来的却是「百万 Agent 常驻」这个此前不可能的密度。它未必是最终形态，但「按活跃度复用有状态 Agent」这个思路，大概率会成为下一代 Agent 平台的标配。

## 参考资料

- 项目主页：[agent-substrate/substrate](https://github.com/agent-substrate/substrate)（Go · Apache-2.0 · 约 9,000 stars）与官网 ate.dev
- 架构文档：[Architecture](https://github.com/agent-substrate/substrate/blob/main/docs/concepts/architecture.md)
- 术语表：[Glossary](https://github.com/agent-substrate/substrate/blob/main/docs/reference/glossary.md)
- 安全与威胁模型：[Security Guide](https://github.com/agent-substrate/substrate/blob/main/docs/security/security.md)
- Counter Demo：[demos/counter](https://github.com/agent-substrate/substrate/tree/main/demos/counter)
- 生态：[Agent Executor (google/ax)](https://github.com/google/ax)、[kagent (kagent-dev/kagent)](https://github.com/kagent-dev/kagent)
- 社区：每周四社区会议，CNCF Slack 有 #substrate-users / #substrate-dev 频道
