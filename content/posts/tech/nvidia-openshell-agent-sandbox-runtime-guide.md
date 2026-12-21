---
title: "NVIDIA OpenShell：用内核沙箱 + 形式化验证，把自主 Agent 关进可声明的笼子"
date: 2026-10-04T03:35:00+08:00
slug: "nvidia-openshell-agent-sandbox-runtime-guide"
github_repo: "ai-openshell/openshell"
source_key: "gh:ai-openshell/openshell"
description: "OpenShell 是开源的自主 AI Agent 安全运行时，用内核级沙箱约束文件、系统调用与网络访问，用形式化验证审查策略变更。本文拆解其 gateway、supervisor、sandbox 三层架构与采用边界。"
draft: false
categories: ["技术笔记"]
topics: ["ai-agent"]
tags: ["AI Agent", "NVIDIA", "沙箱", "形式化验证", "开源"]
---

# NVIDIA OpenShell：用内核沙箱 + 形式化验证，把自主 Agent 关进可声明的笼子

## 核心判断

自主 Agent 的价值和风险来自同一件事：它要能读文件、装依赖、调 API、用凭据，才真正「有用」。但把这三样放开给一个不可完全信任的模型驱动进程，等于把数据、密钥和网络同时交出去。OpenShell 的立场很直接：**能力可以给，但每一项都必须是策略里声明过的**。它用两条腿走路——内核级沙箱在运行时强制约束每个 Agent 能碰什么文件、发什么系统调用、连什么网络；形式化验证（formal verification）在策略变更落地前，先算清楚这次变更会多放行哪些危险访问。

截至 2026 年 12 月初，这个 Rust 写成的运行时在 GitHub 上有约 2.2 万 stars（22,324）；最新稳定版 v0.1.11 于 12 月 1 日发布。项目已进入 CNCF，代码与议题迁到 `ai-openshell/openshell` 仓库维护，官方文档仍托管在 docs.nvidia.com/openshell。

这篇文章帮你判断：**你的 Agent 工作流，值不值得引入一层「策略先行、内核强控」的运行时。**

## 学习目标

读完这篇，你应该能：

- 说清 OpenShell 用哪两层机制约束自主 Agent，各自解决什么问题；
- 区分 Gateway、Supervisor、Sandbox 的职责，以及它们分处隔离边界的哪一侧；
- 用 CLI 跑通一个最小沙箱，并理解一次「申请新访问 → 人工批准」的循环；
- 判断自己的 Agent 工作流是否值得引入这层运行时。

## 目录

- [核心判断](#核心判断)
- [学习目标](#学习目标)
- [问题边界：为什么裸跑 Agent 不安全](#问题边界为什么裸跑-agent-不安全)
- [系统地图：三层架构](#系统地图三层架构)
- [关键机制：两个核心设计](#关键机制两个核心设计)
- [一个任务如何流过系统](#一个任务如何流过系统)
- [上手示例：安装与第一个 Agent](#上手示例安装与第一个-agent)
- [常见问题 FAQ](#常见问题-faq)
- [常见错误与排查](#常见错误与排查)
- [采用边界与决策建议](#采用边界与决策建议)
- [自测题](#自测题)
- [进阶方向](#进阶方向)
- [参考](#参考)

## 问题边界：为什么裸跑 Agent 不安全

让 Agent 直接跑在宿主机上，问题不在「模型坏」，而在**权限粒度**。一个能执行任意命令的进程，天然拥有它所在用户的所有权限：读 `/etc` 下的配置、向任意域名发请求、把密钥带出去。传统容器（如 Docker）隔离了进程视图，但 Agent 场景的诉求更细——不是「能不能跑」，而是「这个 Agent 这次能碰哪几个文件、只连哪几个域名、只用哪几把凭据」。

为什么容器不够？因为容器隔离的是「整台机器的一层视图」，而 Agent 需要的是「每次访问粒度的授权」。OpenShell 的切入点是两层治理：**策略（policy）声明边界，内核强制边界**。它没有发明新的隔离技术，而是把「声明 + 强制 + 变更审查」三个环节补成一个闭环。

## 系统地图：三层架构

OpenShell 的部署拓扑由三部分构成，对应控制面、可信执行面与隔离执行面（官方架构文档的边界划分：Supervisor 与 Sandbox 分居隔离边界两侧，策略决策永远在可信侧）：

| 组件 | 位置 | 关键职责 |
|------|------|----------|
| Gateway（网关） | 控制面 | 管理沙箱生命周期与访问权限，签发凭据、附加 providers（凭据源），协调进入沙箱的连接；策略 prover 也运行在网关内 |
| Supervisor（监督器） | 边界可信侧 | 检查每个请求是否合策略，按策略供给凭据、解析 DNS、代开已批准的连接，保持与网关的链路 |
| Sandbox（沙箱） | 边界隔离侧 | 与不可信的 Agent 同侧：拥有 Agent 进程、识别发出请求的程序、拦截 TCP 与 DNS 并上报 Supervisor——它只报告、不决策 |

Gateway 可部署在 Kubernetes 上（Helm 安装，要求 CNI 强制 `NetworkPolicy`），也支持本地单机模式。SDK 有 Python / TypeScript / Go / Rust 四种，应用通过 SDK 连接 Gateway，而非直接操纵沙箱。

## 关键机制：两个核心设计

### 机制一：内核级策略强制

沙箱里每个 Agent 的运行边界由内核控制，而不是靠应用层自觉。以 Linux 后端为例：workload 以单一非 root 身份运行、不带任何 Linux capabilities，文件系统访问由 Landlock 限制，网络操作由 seccomp 用户通知（seccomp user notification）截获：

- **文件**：只能访问策略允许的路径（Landlock 限制）。
- **系统调用**：只能发起策略允许的调用。
- **网络**：Sandbox 拦截 TCP 打开与 DNS 查询（seccomp），经 Sandbox 协议送往 Supervisor；Supervisor 查策略后决定放行或拒绝。边界外层围栏（outer network fence）拒绝 workload 除 Supervisor 通道外的一切出口——Agent 无法直连任何服务、网关、DNS 或私有地址。

凭据处理是这套设计里最反直觉也最关键的一点：**Agent 永远看不到真实凭据**。Supervisor 只在「请求命中策略允许的端点」时，才把对应凭据注入到该请求上。这意味着即使 Agent 被诱导去读环境变量、翻配置目录，也拿不到能外带的密钥——凭据根本不在它能触达的文件系统里。

### 机制二：策略变更的形式化审查

光有运行时强制不够——策略本身会演进，而「这次改策略会多放行什么」必须提前算清。策略 prover（验证器）运行在网关内，用形式化验证检查 Agent 提议的网络规则变更：凡是会新增危险访问的——首次带凭据触达新主机、新的 HTTP 方法、访问云元数据端点——都会被标记，阻断自动批准，等待人工审查。它同时也以独立命令 `openshell-prover` 发布，可在 CI 里对策略与边界做离线检查。

这两个机制合起来，回答的是同一类问题：**Agent 的每一次越权尝试，要么在运行时被内核拦住，要么在变更落地前被验证器揪出。**

## 一个任务如何流过系统

以 README 的「Run Your First Agent」为例：它运行 OpenCode（一个编码 Agent），通过免费的 OpenRouter 模型工作。流程大致是：

1. `openshell sandbox create --name demo` 建一个最小 Ubuntu 沙箱——默认镜像里**没有预装任何 Agent**，先给一个空房间。
2. 把 Agent 跑进沙箱，它开始读仓库文件、执行命令、尝试联网调用模型。
3. 当 Agent 需要新的访问（首次访问某个 API 端点、或需要某个凭据）时，策略里没有这条 → 请求被拦下。
4. 操作者看到「需要批准的新访问」提示，决定放行或拒绝——这就是策略变更的人工审查环节。
5. 批准的访问成为策略的一部分，后续同类请求不再重复询问。

关键体验是：**Agent 的自主性没有消失，只是每一次能力扩张都变得可见、可审、可回滚**。这也呼应了 OpenShell 宣称的「agent-first」——它自己就是用 Agent 驱动的工作流开发的。

## 上手示例：安装与第一个 Agent

安装脚本会同时装好 CLI 和本地 Gateway。以下命令来自官方 README，可直接照抄：

```bash
# 安装 CLI + 本地网关
curl -LsSf https://raw.githubusercontent.com/ai-openshell/openshell/main/install.sh | sh
# 建一个最小的 Ubuntu 沙箱
openshell sandbox create --name demo
```

四种语言的 SDK 把应用接到 Gateway，安装方式如下（尽量让 SDK 与 Gateway 保持同一发行版本）：

```bash
uv add openshell                                              # Python
npm install @ai-openshell/sdk                                 # TypeScript
go get github.com/ai-openshell/sdk-go@vX.Y.Z                  # Go
cargo add openshell-sdk --git https://github.com/ai-openshell/openshell --tag <release-tag>  # Rust
```

跑通 `demo` 沙箱后，照「Run Your First Agent」把 OpenCode 放进去，就能亲手体验一次「Agent 申请新访问 → 你批准 → 后续放行」的循环。想让编码 Agent 直接学会驱动 CLI，可以给它装官方 skills：`npx skills add ai-openshell/openshell`。

## 常见问题 FAQ

- **OpenShell 和 Docker 有什么不同？** Docker 隔离进程视图，但 Agent 诉求是每次访问粒度的授权；OpenShell 在容器之上补了策略声明、内核强制和变更审查的闭环。
- **Agent 真的拿不到密钥吗？** 运行时里没有真实凭据，只有占位符；Supervisor 只在请求命中策略允许的端点时才注入真实凭据，所以翻环境变量、读配置目录都带不走密钥。
- **支持哪些平台？** Linux、macOS（Apple Silicon）或 Windows WSL 2（实验性），另需 Docker、Podman 或宿主机虚拟化；原生 Windows 另有独立的 Windows 构建说明。
- **项目现在归谁维护？** 已纳入 CNCF，开发迁移到 `ai-openshell/openshell`，roadmap 与议题都在新仓库。

## 常见错误与排查

- **策略变更迟迟不被批准**：先查 prover 是否标记了「首次带凭据触达新主机」「新 HTTP 方法」或「访问云元数据端点」——这类变更会阻断自动批准，必须人工审查。
- **Agent 完全连不上网**：检查外层围栏（outer network fence）与 Supervisor 通道；workload 只允许经 Supervisor 这一条受控出口，直连网关、DNS 或私有地址都会被拒。
- **SDK 安装找不到包**：新版本的包名在 `ai-openshell` 组织下（如 `@ai-openshell/sdk`、`sdk-go`），别再用旧的组织名；并让 SDK 与 Gateway 版本一致。
- **沙箱起不来**：确认底层是 Docker / Podman / 宿主机虚拟化之一；Kubernetes 部署还要确认 CNI 强制 `NetworkPolicy`，否则隔离边界不成立。

## 采用边界与决策建议

### 适合

- **跑编码 / 运维类自主 Agent 的团队**——Agent 需要真实文件与网络访问，又不想放开整台机器。
- **多 Agent 或「Agent 舰队」（fleets）规模化**——策略在 Gateway 统一治理，而不是每个 Agent 各管各的。
- **有合规 / 密钥管控要求的环境**——凭据不可见 + 网络逐条审查，直接满足「密钥不落 Agent 文件系统」这类约束。

### 需要注意

- **运行时要求**：Linux、macOS（Apple Silicon）或 Windows WSL 2（实验性），且需要 Docker / Podman / 宿主机虚拟化。这不是一个纯软件库，是带内核组件的运行时，部署门槛高于普通 npm 包。
- **成熟度**：0.1.x 仍处于快速迭代期（v0.1.11 于 2026 年 12 月初发布，已形成稳定发布节奏）——策略格式、API 都可能演进，生产大规模接入前需要先做兼容性观察。
- **策略设计成本**：形式化审查的收益建立在「策略写得清」的前提下，把策略抽象得过高会丢失审查粒度。

### 决策建议

想评估的团队，推荐路径：先在本机跑通 `sandbox create` + Run Your First Agent，重点体验「Agent 请求新访问 → 人工批准」这个循环是否顺滑；再针对自己最敏感的一项能力（读哪个目录 / 连哪个域名 / 用哪把凭据）写一条策略，验证内核强制是否如文档所述。跑通这两步再谈生产部署，不要上来就全量托管现有 Agent。

**一句话决策**：如果你的 Agent 已经开始碰文件、连网络、用凭据，而你还靠「信它不乱来」——OpenShell 值得一试；如果 Agent 目前只做纯文本推理，它暂时帮不上你。

## 自测题

1. OpenShell 的「两条腿」分别是什么，各自在哪个时间点起作用？
2. 为什么 Sandbox 只上报、不决策，而 Supervisor 才是可信侧？
3. Agent 被诱导去读环境变量找密钥时，为什么拿不到真实凭据？
4. 哪种策略变更会触发 prover 标记、阻断自动批准？举一个例子。

（答案：①内核级运行时强制 + 变更落地前的形式化审查；②Sandbox 与不可信 Agent 同侧，策略决策必须留在可信侧；③运行时只有占位符，真实凭据仅在命中策略端点时由 Supervisor 注入；④首次带凭据触达新主机、新增 HTTP 方法、访问云元数据端点等。）

## 进阶方向

跑通最小闭环后，可继续深入：读官方文档的 Architecture 一节，把每条消息如何在 Sandbox 与 Supervisor 之间流转搞清楚；用 `openshell-prover` 在 CI 里对策略与边界做离线检查；再研究 Kubernetes 上用 Helm 部署 Gateway 时，CNI 如何强制 `NetworkPolicy` 把网络围栏落地。

## 参考

- 仓库：[github.com/ai-openshell/openshell](https://github.com/ai-openshell/openshell)
- 官方文档：[docs.nvidia.com/openshell](https://docs.nvidia.com/openshell/latest/)
- License：Apache License 2.0
