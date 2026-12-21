---
title: "google/ax：把自治智能体当成一种工作负载来编排"
date: "2026-10-03T03:50:00+08:00"
slug: "google-ax-agent-orchestration-runtime"
github_repo: "google/ax"
source_key: "gh:google/ax"
description: "Google 开源的 agentic 编排运行时 ax（约 1.52 万 Stars，Go，Apache-2.0），用 Task/Workspace/Model/Gateway 四个声明式原语在 Kubernetes 集群上运行沙箱化智能体任务；v0.4.0 起以 Postgres 持久化状态与分布式锁，提供 suspend/resume 检查点与 ax ssh 观测能力。本文基于 2026-12-11 的一手资料拆解其架构、概念模型与上手路径。"
draft: false
categories: ["技术笔记"]
topics: ["ai-agent"]
tags: ["Google", "AI Agent", "Kubernetes", "Go", "开源"]
---

# google/ax：把自治智能体当成一种工作负载来编排

> **目标读者**：平台工程师、智能体基础设施团队、需要在集群规模上跑自治任务的技术决策者
> **文章形态**：原理拆解 / 架构分析
> **证据来源**：google/ax 仓库 README、DESIGN.md、docs/ 与 GitHub Releases API（2026-12-11 取证），版本 v0.4.0；文中数字与命令均来自当时的一手资料

## 学习目标

读完这篇，你应该能回答四个问题：AX 凭什么把智能体单列为一种工作负载；四个声明式原语各自解决什么；一个 Task 从 YAML 到沙箱经历哪些状态；以及在自己的集群上采用它要付出哪些真实成本。

文件里凡涉及版本号、命令、字段名的地方，都对齐到 v0.4.0。若你读到的是更早的资料，请以本文「从 v0.3 到 v0.4」一节为准——那中间发生了一批破坏性变更。

## 目录

- [核心判断](#核心判断)
- [为什么智能体是一种新的工作负载](#为什么智能体是一种新的工作负载)
- [系统地图：四个原语加一个沙箱层](#系统地图四个原语加一个沙箱层)
- [一个任务的一生：从 YAML 到沙箱](#一个任务的一生从-yaml-到沙箱)
- [从 v0.3 到 v0.4：架构演进与破坏性变更](#从-v03-到-v04架构演进与破坏性变更)
- [上手路径与真实成本](#上手路径与真实成本)
- [常见错误排查](#常见错误排查)
- [常见问题 FAQ](#常见问题-faq)
- [边界与采用建议](#边界与采用建议)
- [自测题](#自测题)
- [进阶方向](#进阶方向)
- [参考资料](#参考资料)

## 核心判断

AX 是 Google 开源的智能体编排运行时（agentic orchestration runtime）。它的核心主张一句话讲完：**自治智能体是一种新的工作负载类型，需要专门的控制平面，而不是塞进现有容器编排或工作流引擎里凑合**。

这个判断值得认真对待。智能体既不是无状态微服务，也不是跑完即退的批处理任务——它会积累状态、需要严格隔离、持续调用模型 API 和工具服务，而且「没人盯着就在循环里烧钱」是真实风险。现有基础设施对这些特性的支持都是间接的：Kubernetes 管生命周期但不懂模型凭证，工作流引擎管步骤但不提供沙箱。

AX 的解法是给出四个声明式原语（Gateway、Workspace、Task、Model），加上一组 kubectl 风格的动词，跑在 Kubernetes 之上。截至 2026-12-11，仓库约 15,238 Stars、850 Forks，主语言 Go，Apache-2.0 协议，2026 年 3 月 30 日创建，最新稳定版 v0.4.0（2026-12-07 发布，此前有 rc.1 至 rc.3 三个候选版）。

需要 upfront 说明：README 顶部保留了 WARNING——核心概念、协议与规范仍在快速演进，稳定版之前很可能出现破坏性变更。v0.3 到 v0.4 的跨度已经验证了这句话不是套话。

## 为什么智能体是一种新的工作负载

这个「为什么」决定了 AX 的形状，也解释了它为什么没有直接复用 Kubernetes Job 或 Argo Workflows。

**第一，它很贵，而且会自己烧钱。** 一个卡在循环里的智能体可能几分钟内打光 API 额度。AX 把 `suspend` 做成一等公民：暂停时给 actor 打检查点、释放资源，恢复时从保存的 `/workspace` 接着跑。空闲的智能体不该一直占着算力。

**第二，它跑的是不受信任的代码。** 智能体生成的命令要落在有 CPU/内存上限的沙箱里。AX 自己不做沙箱，而是把每个 Task 调度为 Agent Substrate 上的 actor，由后者提供隔离与资源限制。

**第三，它需要凭证，但不该看见凭证。** 这是 v0.4 补上的关键一环：`Gateway` 在沙箱外替换 HTTP 头，Task 里只放一个占位符，真实密钥从头到尾不进入 agent 可见的环境。

**第四，它的启动成本集中在准备环境。** 克隆仓库、挂载 MCP server、铺技能包，每个任务重复一遍很浪费。Workspace 把这些准备工作声明化并预加热成快照，后续任务从快照热启动。

把这四点合起来看，你会理解 AX 为什么选择「集群级控制平面 + 细粒度原语」而不是「进程级编排框架」——它优化的是成千上万个短生命周期任务的调度与隔离，不是单个 agent 的调用顺序。

## 系统地图：四个原语加一个沙箱层

理解 AX 先记住这张对照表（来自 README 的「Why?」一节，已含 v0.4 新增的 Gateway）：

| 你想要 | AX 给你的原语 |
|---|---|
| 在带 CPU/内存上限的隔离沙箱里跑不受信任的智能体代码 | `Task` |
| 预接好 Git 仓库、MCP server、技能包，让每个智能体热启动 | `Workspace` |
| 声明平台自身用哪个 LLM，凭证来自 Kubernetes Secret | `Model` |
| 限制智能体只能访问哪些主机，并注入凭证而不让它看见 | `Gateway` |
| 暂停空闲智能体，之后从断点精确恢复 | `ax suspend` / `ax resume` |
| 钻进运行中的智能体看它在干什么 | `ax ssh` |

分层看，AX 的架构是三层：

- **下层：Agent Substrate**。AX 不自己做沙箱，每个任务被调度为 Substrate 上的沙箱化 actor。v0.4.0 要求 Substrate v1.0.0，AX 通过其 Control API（`api.ate-system.svc.cluster.local:443`）通信。这是部署 AX 的硬前置——Substrate 必须先在集群里跑起来。
- **中层：AX 控制平面**。`ax-server` 通过 gRPC（默认 8080 端口）对外服务，解析 `ax.io/v1alpha1` 清单、维护分布式锁、直接与 Substrate 对账，并把 AX 自己拥有的状态写进 Postgres。
- **上层：`ax` CLI**。刻意做成 kubectl 手感：`apply` / `get` / `describe` / `delete`，外加智能体专属动词 `suspend` / `resume` / `ssh` / `promote`。

DESIGN.md 里有一句设计取舍很关键：把上百万个短生命周期任务存成 Kubernetes CRD 会把 etcd 推过舒适区（单数字 GB 存储上限、写速率瓶颈）。所以 AX 把资源存进 Postgres，而 actor 自己的状态（含 `Ready` condition）在每次 get/list 时从 Substrate 实时读取，AX 从不留副本。这是一种「控制面状态与执行面状态分离」的设计，避免了两层状态漂移。

## 一个任务的一生：从 YAML 到沙箱

AX 的声明式体验长这样。注意字段名都是 v0.4.0 的写法——`workspace` 是单数、`goal` 是对象、镜像必须按 digest 固定：

```yaml
# task.yaml
apiVersion: ax.io/v1alpha1
kind: Gateway
metadata:
  name: github
spec:
  egress:
    - https:
        hostnames: ["github.com"]
---
apiVersion: ax.io/v1alpha1
kind: Workspace
metadata:
  name: golang
spec:
  profile:
    image: "ghcr.io/my-org/coding-agent@sha256:..."
  setup:
    gateway:
      name: github
    git:
      - repo: https://github.com/golang/go.git
        ref: "my-fix"
    files:
      - path: "AGENTS.md"
        content: |
          - 提交前运行 `go test`。
          - 不要修改公开 API。
---
apiVersion: ax.io/v1alpha1
kind: Task
metadata:
  name: test
spec:
  workspace:
    name: golang
  goal:
    text: "修复损坏的构建。"
  debug: true   # 开了才能 ax ssh
```

然后是一组对 Kubernetes 用户毫无学习成本的命令。有个行为变化务必记住：`ax apply` 之后任务处于 `Suspended`，要显式 `ax resume` 它才真正运行：

```bash
ax apply -f task.yaml
ax resume task test                  # 新任务默认挂起，resume 才调度 actor
ax get tasks
# NAME          ATESPACE   STATE     ACTOR         AGE
# test          default    Running   test          1m
ax describe task test                # 看 state 与 condition 详情
ax ssh test -- ls -la /workspace     # 进沙箱执行命令
ax suspend task test                 # 打检查点并暂停
ax resume task test                  # 从保存的 /workspace 恢复
```

`Task` 的状态字段叫 `state`，取值与 Substrate 的 actor state 对齐，包括 `RESUMING`、`RUNNING`、`SUSPENDING`、`SUSPENDED`、`CRASHED`、`DELETING`、`REVERTING`。条件则有两个：`WorkspaceReady`（准备工作完成，之后一直是 True）和 `Ready`（任务正在运行且 `WorkspaceReady` 为 True，这是该等的那个）。

`suspend` / `resume` 最能体现「智能体是特殊工作负载」：自治任务经常进入长空闲（等外部事件、等人工确认），检查点暂停再精确恢复，直接对应成本问题。

Gateway 的凭证注入值得单独看一眼。下面的规则让 egress 网关在沙箱外把占位符换成真实密钥，Task 侧只留占位符：

```yaml
spec:
  egress:
    - https:
        hostnames: ["api.example.com"]
        effects:
          replaceHeaders:
            - header: x-api-key
              credentialUri: "ate-secret://k8s.io/default/default/my-creds/api-key"
```

## 从 v0.3 到 v0.4：架构演进与破坏性变更

如果你的资料停留在 v0.3.x，下面这些变化会直接让旧 YAML 和旧命令失效。这一节是本次评审对照一手资料重点更新的部分。

**执行路径从队列改成直接执行。** 2026-09-26 的提交把基于 Redis Streams 的异步队列与 `ax-controller` worker 池，换成 `ax-server` 内的同步对账加细粒度分布式锁（按 `lock:task`、`lock:workspace`、`lock:model` 加锁）。v0.4.0 又进一步把状态存储迁到 Postgres。结果是你不再需要单独部署 controller，但锁租约仍需续期——PR #490 专门修过 Redis 锁租约与 suspend/resume 超时。

**存储层从 Redis 换成 Postgres。** v0.4.0 的 `ax-server` 用 Postgres 存资源清单与锁租约，Postgres 和 ax-server 都加了 NetworkPolicy。部署清单里因此多了 `postgres.yaml` 与 `ax-postgres` secret。锁等待方轮询，不依赖 `LISTEN/NOTIFY`，所以任何连接池都能用。

**Task 的字段清理最密集。** 旧版 `workspaces` 数组改成单数 `workspace`，且一个任务最多绑定一个 Workspace；`goal: "字符串"` 改成 `goal: {text: "..."}`；`branch` 改成 `ref`（接受分支、tag 或 commit SHA）；Task 与 Workspace 都不可变，重新 apply 要么不变要么失败。`WatchTask` RPC 与 `ax watch` 被移除，资源名必须符合 RFC 1123 标签。

**镜像从「有默认值」改成「必须显式指定」。** v0.4.0 移除了服务端默认镜像：Task 必须给 `spec.profile.image` 或 `spec.profile.ateTemplate.name`，且镜像要按 digest 固定（如 `ghcr.io/org/img@sha256:...`），光写 tag 会在创建 ActorTemplate 时被拒。默认限制是 1 CPU（`1000m`）与 `512Mi` 内存。

**新命令与命名变更。** 新增 `ax local`、`ax install/uninstall`、`ax promote`（把任务复制到另一个集群）、`ax ctx`、`ax tunnel`、`--trace`；组件重命名 `ax-task-runner` → `ax-runner`、`ax-harness` → `ax-launcher`；会话环境变量 `AX_SESSION_FILE` → `AX_SESSION_ID`。另外 v0.4 只支持 Google 作为 Model provider，Anthropic 的 Model 示例已被移除——但 Gateway 的 egress 规则仍可指向任意域名，两件事别混为一谈。

**门槛也抬高了。** 既有集群要求 Kubernetes 1.37+（本地 Kind 用到 1.36+），`ax install` 需要 cluster-admin，源码构建用 Go 1.27.4，且 CLI、server、runner 必须从同一个 AX ref 构建——用 `go install ...@latest` 拿到的 CLI 可能和 server 的 RPC API 对不上。

## 上手路径与真实成本

前置条件比一般开源项目重：你需要一个满足版本要求的 Kubernetes 集群、预先装好 Agent Substrate v1.0.0、一个可写快照存储，以及（源码部署时）一个集群能拉取镜像的 registry。官方提供了三条路，按成本从低到高：

```bash
# 1. 一行脚本装 CLI
curl -fsSL https://github.com/google/ax/releases/latest/download/install.sh | sh
export PATH="$HOME/.ax/bin:$PATH"

# 2a. 本地一键起 Kind + Substrate + AX（最省事）
ax local start

# 2b. 或在已有集群部署（需 cluster-admin，Substrate 已就位）
ax install
kubectl apply -f https://raw.githubusercontent.com/google/ax/main/examples/workerpool.yaml

# 3. 跑第一个任务：apply 后记得 resume
curl -fsSL https://raw.githubusercontent.com/google/ax/main/examples/simple.yaml | ax apply -f -
ax resume task simple-task
```

README 明确说 AX「如果用过 Kubernetes 会感到相似」——这既是优点也是门槛：它不试图降低 K8s 的复杂度，而是在 K8s 之上加一层智能体语义。没有集群运维能力的团队，上手成本是真实的。

文档是这套系统的强项：`docs/concepts.md` 讲四个原语与任务生命周期，`docs/manifests.md` 给每种 kind 的完整注解示例，`docs/sandbox.md` 说明沙箱启动时 runner 做了什么，`docs/runner.md` 定义控制平面与任务容器之间的契约，`docs/networking.md` 讲通过 atenet 路由触达运行中任务，`docs/installation.md` 给版本固定的部署步骤，`docs/observability.md` 讲日志、指标与 trace，`DESIGN.md` 提供架构全文与 API 参考。这套文档密度在 v0.4 阶段的开源项目里不多见。想要 UI 的话还有独立的 AX Studio（另一个仓库）。

## 常见错误排查

**`ax apply` 报镜像相关错误。** 先看 `spec.profile.image` 是不是按 digest 固定。写 `my-agent:v1` 这种可变 tag 会在创建 ActorTemplate 时被 Substrate 拒掉，任务根本不会创建。用 `docker buildx imagetools inspect <image:tag>` 或 `crane digest` 把 tag 解析成 digest 再填。

**任务一直停在 `Suspended`。** 这是设计行为，不是故障。新任务 apply 后默认挂起，必须 `ax resume task <name>` 才调度 actor。第一次 resume 还要等工作区初始化（克隆 Git 仓库），耗时较长；CLI 先超时也不要紧，任务会在后台继续起来，用 `ax get tasks` 看进度。

**`ax ssh` 连不上。** 两个常见原因：Task 没设 `spec.debug: true`（guest 服务默认不开），或者 `Ready` condition 还没变成 True。先 `ax describe task <name>` 确认状态再连。

**Workspace apply 卡在 `Preparing`。** 说明上次初始化被中断，重新 apply 同一个清单即可重试；如果 `Phase` 是 `Failed`，设置失败原因，需要删掉 Workspace 重建。注意 Workspace 不可变，不能直接改字段。

**Gateway 规则不生效。** 检查 Task 是否真的绑定了这个 Gateway，以及域名是否匹配——通配符只覆盖最左标签，`*.example.com` 匹配 `api.example.com`，但不匹配 `example.com` 或 `a.b.example.com`。此外，绑定中的 Workspace 或 Gateway 会被拒绝删除，这是有意为之的保护。

## 常见问题 FAQ

**AX 和 LangGraph、CrewAI 这类框架冲突吗？** 不冲突，层次不同。后者解决单进程内的流程编排，AX 解决集群级的工作负载运行。你可以在 AX 的沙箱里跑一个用 LangGraph 写的 agent。

**一定要有 Kubernetes 集群吗？** 生产部署要。`ax local start` 会用 Kind 起一个本地集群，适合体验和开发，但它仍然是 Kubernetes。没有容器编排环境的团队，AX 不是合适的起点。

**为什么用 Postgres 而不是继续存 etcd？** DESIGN.md 给的理由是规模：上百万短生命周期任务作为 CRD 会压垮 etcd 的存储上限和写速率。Postgres 存 AX 自己拥有的清单与锁，actor 的实时状态仍从 Substrate 读，避免两边各存一份而漂移。

**AX 适合跑多大粒度的任务？** 它刻意把 Task 做小：一个 Task 是廉价的、可隔离、可挂起、可丢弃的执行单元。一个 agent 可以是一个 Task，也可以是它拆分出来的一整棵 Task 树的根节点。

**Model 只支持 Google，是不是不能用别的模型？** v0.4 的 Model 资源目前只支持 Google provider。但 Gateway 的 egress 可以指向任意 HTTPS 主机并注入凭证，所以通过自建代理调用其他模型是另一条路，只是要自己承担适配。

## 边界与采用建议

**本文不覆盖**：AX 内部控制平面源码、与其他编排框架的横向基准测试，以及任何性能数据——仓库目前没有公开 benchmark，这里不做推断。

**风险清单**：

1. 官方 WARNING 级的不稳定承诺：v1 之前可能有破坏性变更，而 v0.3 → v0.4 已经发生过一轮字段与命令的大改。
2. 强依赖 Agent Substrate，且 v0.4 要求其 v1.0.0；两个仓库的版本耦合要一起评估。
3. 基础设施门槛高：Kubernetes 1.37+、Postgres、cluster-admin、digest 固定的镜像仓库，缺一不可。
4. 社区规模仍小（约 1.52 万 Stars、850 Forks、92 个未关 issue），遇到边缘问题主要靠读文档和源码。

**采用顺序建议**：如果你在构建内部智能体平台、需要批量跑不受信任的自治任务，AX 的「声明式 + 沙箱 + 检查点 + 凭证隔离」组合是这个方向上较完整的开源尝试，值得在非生产环境跟踪其概念演进；如果只是想编排单个智能体的工具调用流程，集群级抽象是杀鸡用牛刀，选轻量框架更合适。

## 自测题

1. AX 把智能体单列为工作负载的四条理由分别是什么？哪一条直接催生了 Gateway 原语？
2. v0.4.0 中一个 Task 最多能绑定几个 Workspace？字段名叫什么？
3. `ax apply` 之后任务处于什么状态？用什么命令让它开始运行？
4. 为什么 AX 选择 Postgres 而不是把任务存成 Kubernetes CRD？
5. `Gateway` 的 `replaceHeaders` 解决了什么安全问题？Task 侧为什么要放占位符？

## 进阶方向

- 通读 `DESIGN.md` 的 API 参考，把每个 RPC 和 `ax` CLI 命令对应起来。
- 用 `ax local start` 起本地环境，跑通 `examples/simple.yaml`，再给任务绑定一个 Workspace 观察快照预热。
- 给一个真实 agent 配 Gateway，验证 egress 白名单与凭证注入，确认密钥没有出现在沙箱环境里。
- 读 PR #515 与 #490，理解从队列到直接执行、从 Redis 到 Postgres 的迁移动机。
- 对比 Agent Substrate 的 actor 状态机与 AX 的 `Task.state`，理解两者如何对齐。

## 参考资料

- [google/ax 仓库与 README](https://github.com/google/ax)
- [AX DESIGN.md：架构与 API 参考](https://github.com/google/ax/blob/main/DESIGN.md)
- [核心概念 docs/concepts.md](https://github.com/google/ax/blob/main/docs/concepts.md)
- [清单编写 docs/manifests.md](https://github.com/google/ax/blob/main/docs/manifests.md)
- [版本固定安装 docs/installation.md](https://github.com/google/ax/blob/main/docs/installation.md)
- [v0.4.0 Release Notes](https://github.com/google/ax/releases/tag/v0.4.0)
- [Agent Substrate 仓库](https://github.com/agent-substrate/substrate)
- [AX 主页 agentexecutor.io](https://agentexecutor.io)

---

**仓库信息**：[google/ax](https://github.com/google/ax) · Go · Apache-2.0 · 约 1.52 万 Stars / 850 Forks · 创建于 2026-03-30 · 最新稳定版 v0.4.0（2026-12-07）· 主页 [agentexecutor.io](https://agentexecutor.io)
