---
title: "DeepSeek-TUI 已更名 Codewhale：终端编程智能体的五个月转型"
date: "2026-05-04T10:08:26+08:00"
lastmod: "2026-10-07T12:00:00+08:00"
slug: "deepseek-tui-terminal-coding-agent-guide"
github_repo: "codewhale-hq/Codewhale"
source_key: "gh:codewhale-hq/Codewhale"
description: "DeepSeek-TUI 自 v0.8.41（2026-05-23）起更名为 Codewhale，并在五个月内从 DeepSeek 专属工具转型为模型无关的终端编程智能体：50 条 provider 路由、Plan/Work/Operate 三模式、Fleet 与 Workflow 编排、macOS Seatbelt 与 Linux bubblewrap 沙箱。本文基于 v0.10.0 梳理它的现状、迁移路径与采用建议。"
draft: false
categories: ["技术笔记"]
topics: ["coding-agent"]
tags: ["AI Agent", "Coding Agent", "DeepSeek", "Rust"]
---

# DeepSeek-TUI 已更名 Codewhale：终端编程智能体的五个月转型

DeepSeek-TUI 这个名字已经不存在了。官方 `docs/REBRAND.md` 写得很明确：从 v0.8.41（2026 年 5 月 23 日）起，项目以 `codewhale` 之名发布——npm 包、crates.io crate、二进制命令全部换名，仓库现在叫 [codewhale-hq/Codewhale](https://github.com/codewhale-hq/Codewhale)。本文初版发布于更名前 19 天，写的是 v0.8.8 时代的"DeepSeek 专属编程智能体"。五个月过去，项目的实际变化远不止改名：模型接入从 DeepSeek 单一选项扩展到约 50 条 provider 路由；交互模式从 Plan/Agent/YOLO 换成 Plan/Work/Operate，另配一根独立的三档审批姿态轴；编排体系长出了 Fleet、Workflow 和 lane 三层；安全侧补上了审批回执和 Linux 沙箱。Star 数从本文初版记录的 2,213 涨到 41,059（截至 2026-10-07），MIT 许可和 Rust 实现没变。

更名后的定位，README 一句话讲完：**The open-source coding agent that works with any model.** 它在你自己的终端里读项目、改文件、跑命令、检查自己的工作，模型用托管的还是本地随你挑。历史沿革也被坦然写进了 "History and license" 一节：Codewhale 起家于 `deepseek-tui`，至今仍读取那个项目的配置和会话，现在 provider-neutral、独立维护，不隶属于任何模型厂商。

这次转型的工程做法值得单独一提：从 v0.8.41 到 v0.10.0 的几十个版本没有丢下老用户——`~/.deepseek/` 下的配置、会话、技能、任务和 MCP（Model Context Protocol）配置全部保留并作为只读回退，`DEEPSEEK_*` 环境变量继续生效，DeepSeek 仍是默认 provider。下面按"改了什么、怎么运作、怎么迁移、该不该用"的顺序展开。

## 一张表看懂改名迁移

如果你在初版文章发布前后装过这个项目，下面这张对照表能直接回答"我装的东西去哪了"。它整理自官方 `docs/REBRAND.md` 的迁移表：

| 表面 | 更名前 | 现在 |
|------|--------|------|
| GitHub 仓库 | Hmbown/DeepSeek-TUI | codewhale-hq/Codewhale |
| 命令行命令 | `deepseek` / `deepseek-tui` | `codewhale` / `codew`（同一可执行文件的别名） |
| npm 包 | `deepseek-tui` | `codewhale` |
| crates.io crate | `deepseek-tui-cli` / `deepseek-tui` | `codewhale-cli` / `codewhale-tui` 等 `codewhale-*` |
| 发布资产名 | `deepseek-<platform>` | `codewhale-<platform>`；校验清单改为 `codewhale-artifacts-sha256.txt` |
| 配置与状态目录 | `~/.deepseek/` | 新装写入 `~/.codewhale/`，旧目录作为回退继续读取 |
| 交互模式 | Plan / Agent / YOLO | Plan / Work / Operate |

更名文档同时说明：DeepSeek provider 集成完全没动，改的只是本地 CLI 和 TUI（终端界面）品牌。旧版二进制 shim（`deepseek`、`deepseek-tui`）在 v0.9.0 被移除，所以从 0.8.x 升级的用户需要重新安装一次（见后文迁移一节）。

## 架构：五层骨架与一次进行中的拆分

官方 `docs/ARCHITECTURE.md` 给出的分层在五个月里保持了稳定，可以直接沿用初版文章的分析框架：

```text
┌─────────────────────────────────────────────────────────┐
│                      User Interface                      │
│   TUI (ratatui)  │  one-shot/exec  │  Config/CLI  │ Web  │
└───────────┬──────────────────────────────────────────────┘
            ▼
┌─────────────────────────────────────────────────────────┐
│                       Core Engine                        │
│    Agent Loop (Engine::run_turn) │ Session │ Turn 编排   │
└───────────┬──────────────────────────────────────────────┘
            ▼
┌─────────────────────────────────────────────────────────┐
│                  Tool & Extension Layer                  │
│    Tools │ Skills │ Hooks │ MCP │ Plugins │ Workflows    │
└───────────┬──────────────────────────────────────────────┘
            ▼
┌─────────────────────────────────────────────────────────┐
│            Runtime API + Task Management                 │
│    HTTP/SSE（serve --http）│ 持久任务队列（task_manager） │
└───────────┬──────────────────────────────────────────────┘
            ▼
┌─────────────────────────────────────────────────────────┐
│                       LLM Layer                          │
│   OpenAI 兼容适配 │ Anthropic/Responses 适配 │ 重试策略   │
└─────────────────────────────────────────────────────────┘
```

初版文章把 Agent Loop 放在 `crates/core/`，这个描述已经失效。当前架构文档专门用一段边界说明澄清：真正的 turn loop 是 `crates/tui/src/core/engine/turn_loop.rs` 里的 `Engine::run_turn`；`crates/core` 只负责 provider 无关的请求构造、上下文片段、工具调用解析和会话类型，**不拥有** agent loop——那里曾有一个误导性的 `engine/` 占位目录，因为没有调用方、会在不接触模型的情况下发出 `TurnComplete`，已在 v0.9.11 删除。

正在进行的大动作是把运行时从 TUI crate 里拆出来：`crates/runtime`（`codewhale-runtime`）正在按 `docs/design/TUI_DECONSTRUCTION.md` 记录的顺序承接 engine、tools、config、client 和 stores——这几个必须整体搬走，永不进 `crates/core`；TUI 保留唯一写终端的权力。CI 里有边界检查脚本强制这条规则并逐步收紧对残留引用的容忍度。对使用者的含义是：读源码找实现时，模块路径在 v0.10.x 还会频繁变动，认 `crates/tui/src` 里的现状即可。

workspace crate 从初版列出的 14 个扩到现在的 26 个。挑几个改变项目能力边界的：

| Crate | 职责 |
|-------|------|
| `workflow` / `workflow-js` | Workflow 引擎与 QuickJS 脚本层（前身 whaleflow，v0.10.0 更名） |
| `lane` | Fleet/Workflow 运行实例：`codewhale lane list/status/attach/logs/stop` |
| `task_manager`（在 tui 内） | 持久任务队列、工作池、任务时间线与产物，落盘 `~/.codewhale/tasks` |
| `telemetry` | 匿名聚合用量计数，唯一允许构造/发送遥测 payload 的 crate |
| `localization` | UI chrome 字符串的 locale 注册表，15 种语言；不影响模型输出语言 |
| `models` | 请求/响应数据结构与离线模型元数据目录 |
| `palette` | 主题色 token 与对比度计算 |
| `memory` | 本地、带来源标注的记忆与可恢复状态（是库，不是第二个 agent loop） |
| `secrets` | OS keyring 存取 API key，附共享的输出脱敏（sanitize/redact） |

LLM 层不再是单一的 OpenAI 兼容通道：现在有 OpenAI 兼容、Anthropic、Responses 三种 wire 适配器，外加 DeepSeek 请求边界处理。有意思的细节是默认端点——DeepSeek 一方路由的 base URL 是 `https://api.deepseek.com/beta`（`provider_defaults.rs`），走 `/v1` 仍可配置，但会放弃 strict tool mode、chat prefix completion 等 beta 特性。

## 模式与审批姿态：两根正交轴

初版文章把 Plan/Agent/YOLO 写成一根 Tab 轴。现在的模型拆成了两根正交的轴，这可能是对使用行为影响最大的设计变化：

**模式轴（Tab 或 `/mode`）**决定 agent 正在做什么：Plan 只读调研，运行时在中心拒绝一切文件改动和 shell 执行；Work 是常规多步执行（内部名仍是 `agent`，`/mode act` 是兼容别名）；Operate 用目标（`/goal`）、命名步骤、依赖和完成检查驱动一组子智能体跑完整个计划，执行权限与 Work 相同，改变的是调度方式——父会话是操作员，小任务自己做，多步工作先陈述带依赖和验收的紧凑计划，再经 Workflow 工具委派。

**姿态轴（Shift+Tab）**决定什么时候先问你：Ask（默认逐个审批）、Auto-Review、Full Access。即使 Full Access，硬安全策略仍然生效。推理力度的切换键换成了 `Ctrl+T`——初版文章写的 `Shift+Tab` 现在切的是姿态，老用户容易在这里按错。

两轴之外还有一个容易误解的点：`--model auto` 和 `/model auto` 是按轮路由到具体模型和思考档位，不是 TUI 模式，不在 Tab 循环里。老的 YOLO 精神没有消失：CLI 的 `--yolo` 标志保留，解析为 `danger-full-access` 姿态——完全跳过沙箱，文档对它的风险表述也直白：applies no sandbox at all。

## 模型接入：约 50 条路由，DeepSeek 仍是默认

`codewhale auth list` 能列出约 50 个 provider；README 说内置 40 多条路由，覆盖 Anthropic、DeepSeek、Google、Mistral、Moonshot、OpenAI、OpenRouter、xAI 等，外加任意 OpenAI 兼容端点和本地运行时。接入方式三选一：

```bash
codewhale auth set --provider deepseek      # 交互输入，key 存入 OS keyring
codewhale auth status --provider deepseek   # 查看生效的 key 来源
codewhale config set providers.<name>.base_url "..."   # 自建 OpenAI 兼容网关
```

第三方 OpenAI 兼容宿主不占 provider 枚举，以 `[providers.<name>]` 配置表声明 base URL、模型和 key 环境变量即可；可用模型来自实时的 `GET /v1/models` 加上内置目录，不是编译期写死的名单。本地模型走 Ollama、vLLM 或 SGLang——如果 Ollama 已经在跑一个聊天模型，Codewhale 启动时会自动接上它，这是 README quickstart 里唯一的"零配置"路径。

值得强调的是：**DeepSeek 仍是默认 provider**（`docs/PROVIDERS.md` 原话 "DeepSeek remains the default provider"），模型目录也同步到了 DeepSeek 当前的产品线。2026-10-07 从 DeepSeek 官方定价页抓取的价格如下（非高峰时段价；高峰时段全部翻倍，高峰为周一至周五 01:00–04:00 与 06:00–10:00 UTC）：

| 模型 | 上下文 | 缓存命中输入 | 缓存未命中输入 | 输出 |
|------|--------|--------------|----------------|------|
| `deepseek-flash`（V4.1-Flash） | 1M | $0.003 / 1M | $0.15 / 1M | $0.60 / 1M |
| `deepseek-v4-pro`（V4-Pro-0813） | 1M | $0.022 / 1M | $0.66 / 1M | $1.98 / 1M |

费用追踪（`pricing.rs`）按轮和会话统计用量，对缓存命中/未命中分开计价；一个对用户友好的边界是：模型价格未知的就报未知，不会把成本显示成免费。初版文章那张"Pro 限时五折至 2026-05-05"的定价表已经完全过期，本文不再收录。

## 工具系统与编排层

工具面在五个月里做了两轮结构化。内置工具仍集中在 `crates/tui/src/tools/` 下，但现在按族组织：`git_tool.rs` 是动作化的 Git 工具（`status | diff | log | show | blame`，v0.9.3 起删掉了逐动作的旧别名），`github/` 统一了只读上下文和受保护的评论/关闭操作（依赖 `gh` CLI，默认延迟加载，通过 `tool_search` 发现），`automation.rs` 把调度暴露为模型可见工具。延迟发现是这一轮的关键词：原生、MCP、插件工具默认不占上下文，需要时经 `tool_search` 按策略调出。

两个值得单独交代的子系统：

**RLM（Recursive Language Model）**。初版写的 `rlm_query` 并行 1–16 个 flash 子任务已经不存在。v0.8.33 把一次性 RLM 工具重构成"头/手"模型：`rlm_open` 起一个带大上下文的命名 Python 内核，`rlm_eval` 跑有界的探测代码，`rlm_configure` 调运行时反馈，`rlm_close` 关闭。正常 Agent 路径现在持有一个会话持久 `repl` 内核，动作形态的 `rlm_*` 表面仍注册但对新 turn 隐藏，只为旧会话回放保留。源码注释里两个安全细节值得记住：内核是环境脱敏的（environment-scrubbed），但**不是 OS 沙箱**；嵌套子 RLM 深度硬上限 3。

**子智能体与编排**。swarm 系统在 v0.8.5 移除后，创建面收敛为单一 `agent` 工具，`subagent/coord.rs` 补了窄口径的协调工具（`agents/list`、`agents/message`、`agents/followup`、`agents/interrupt`、`agents/wait`、`agents/coordinate`）。在这之上，v0.10.0 把编排做成了产品级：**Fleet**（`/fleet`）管理保存的角色与模型分配，角色拼写收敛为 general/explore/planner/reviewer/implement/test/advisor；**Workflow** 把命名步骤、依赖、结果交接和校验门组织成可脚本化的流程，workflow-js 提供 QuickJS 脚本层，流程文件可以随仓库提交；**lane** 给这些运行实例提供持久挂接面。派发不等于完成（dispatch ≠ settled ≠ verified）——Operate 的系统提示要求有写权限的子智能体返回真实的验证证据，这是文档里少见的把"验收"写进契约的设计。

## LSP 后编辑诊断：机制没变，语言翻倍

初版详述的"写完即诊断"闭环保留至今：每次 `write`、`edit` 或 patch 动作成功后，引擎经 `core/engine/lsp_hooks.rs` 触发 `LspManager`（懒加载的 stdio 传输池），把 `publishDiagnostics` 结果格式化为 HTML 块；在下一次 API 请求前，`flush_pending_lsp_diagnostics()` 把收集到的错误作为合成 user 消息注入。变化是语言服务器从 5 个扩到 8 个：

| 语言 | 语言服务器 |
|------|-----------|
| Rust | rust-analyzer |
| Go | gopls |
| Python | pyright |
| TypeScript/JavaScript | typescript-language-server |
| Java | jdtls |
| PHP | intelephense |
| Vue | vue-language-server |
| C/C++ | clangd |

对长会话的实际价值在于：模型自己写出的编译错误会在下一轮就被看见，不需要用户复制粘贴报错。

## 安全模型：沙箱、回执与遥测默认开

安全是这五个月变化最密集的区域，也是初版文章说得最轻、现在必须说重的部分。

**沙箱矩阵**。macOS 用 Seatbelt 生成 profile；Linux 改用 bubblewrap，但需要显式启用（装了 bwrap 也不自动开）；Windows 目前没有对外宣告的 OS 命令沙箱；seccomp 实现处于休眠状态、未接入命令执行。另有一条远程路线：沙箱后端抽象可以把 shell 执行路由到阿里云 OpenSandbox。0.10.x 修掉了一个真实的越权缺口——`workspace-write` 沙箱现在默认网络受限，沙箱里的 `curl`、包安装和 `git fetch` 都会被 OS 拒绝，除非通过 `sandbox_network_access` 配置、`danger-full-access` 姿态或单次提升提示显式放行。

**回执与审计**。每个会话的 `approval_receipts.jsonl` 记录每一次审批请求与决定（包括谁决定的）；`/receipts` 列出会话里动过的每个文件、命令和审批；`~/.codewhale/audit.log` 是只追加的安全事件日志——注意它记录的是凭据保存、钩子环境变量名、审批路由这类事件，**不是**操作记录，命令和文件变更要去 `/receipts` 查。发送前可用 `/preview-request` 看到脱敏后的完整请求。

**回滚**。turn 前后的 side-git 工作区快照落在 `~/.codewhale/snapshots/`，`/restore N` 和 `revert_turn` 恢复文件状态但不改对话历史和用户自己的 `.git`；崩溃检查点与离线队列持久化在 `~/.codewhale/sessions/checkpoints/`。

**遥测默认开启**。README Safety 一节明说：匿名聚合用量计数默认开启，`codewhale config set telemetry false` 关闭。初版文章没有这条，现在它是评估"本地优先"承诺时必须知道的事实——代码在本地跑，用量统计默认会出门，隐私敏感的环境装完先关。

## 一次真实任务怎么流过系统

把上面的机制串起来，看一次"修失败测试"在 Codewhale 里的完整流转：

```bash
codewhale exec "fix the failing tests and explain what changed"
```

引擎先按当前模式组装请求。假设是 Work 模式、Ask 姿态：模型先调 `read` 和 `git diff` 摸清现状，需要看仓库 PR 上下文时经 `tool_search` 发现并调出 `github` 工具；决定动手时发起 `edit`，引擎向用户弹审批框，批准后命令在 Seatbelt（或启用了 bubblewrap 的 Linux）里执行；写盘成功触发 LSP 钩子，`pyright` 报出的类型错误在下一次 API 请求前以合成消息回到模型手里，模型接着修——这就是"写完即诊断"省下的往返。每一步的动作与审批决定写进会话的回执文件；任务结束，`/receipts` 能给出这次会话动了哪些文件、跑了哪些命令的完整清单，不满意就 `/restore` 回到任意 turn 的快照。同样的任务也能交给后台队列（`/task add`）或 CI 里的无头调用（`exec` 流式输出 JSON），时间线经 runtime threads 持久化，事件流支持断点重放。

## 安装与迁移

新装一条命令（macOS/Linux，校验和验证的二进制落到 `~/.local/bin`）：

```bash
curl -fsSL https://codewhale.net/install.sh | sh
```

其他路线：Windows 用 `winget install HunterBown.CodeWhale`（或 Scoop、GitHub Releases 安装器）；npm 和 Cargo 路线保留：

```bash
npm install -g codewhale                 # 包装同一批发布二进制
cargo install codewhale-cli --locked     # 从 crates.io 构建
```

安装指南提醒过一件事：一条机器只选一条路线装，多个安装会在 PATH 上打架。装完跑 `codewhale doctor` 体检，`codewhale auth set --provider <name>` 存 key，然后 `/provider`（或 F3）选模型。文档索引里另有 Docker、Nix、Android/Termux 和可选的 CNB 镜像说明。

从初版时代（v0.8.8）升级的老用户走 `docs/REBRAND.md` 的三步：卸掉旧包（`npm uninstall -g deepseek-tui`，或 `cargo uninstall deepseek-tui-cli` 和 `cargo uninstall deepseek-tui`），新名安装，然后用 `codewhale` 起动。`~/.deepseek/` 里的配置、会话、技能、任务、MCP 配置不会被删除，新装优先写 `~/.codewhale/`，旧目录作为读取回退一直生效；Homebrew 用户 `brew tap Hmbown/deepseek-tui && brew install codewhale` 即可（旧 `deepseek-tui` formula 保留为弃用别名）。

## 采用建议

**可以现在就用**：终端重度用户；需要在托管 API 和本地模型之间切换的团队（Ollama 自动接入的成本几乎为零）；想要审批回执和会话审计的合规敏感环境——`approval_receipts.jsonl` 加 `/receipts` 的组合在同类工具里少见；已有 `~/.deepseek/` 资产的用户，迁移是渐进的，不装新版旧状态也不会丢。

**值得等一等再看**：把安全完全押在 OS 沙箱上的 Windows 团队——当前没有对外宣告的 OS 命令沙箱，seccomp 未接线；想要图形界面的用户——基于 GPUI 框架的原生桌面应用还在开发中，现在是社区维护的 VS Code 扩展和内置的 `codewhale web` 本地浏览器客户端；对每条 provider 路由做生产级验收的团队——README 自己也建议对照厂商文档核对 descriptor 表里的 base URL 和 key 环境变量。

**从哪开始**：装好后在 `/provider` 里接一个模型，跑通 quickstart 那句 "Fix the failing tests and explain what changed"，再用 `/receipts` 把刚才发生的事完整看一遍。这二十分钟会同时告诉你它的能力边界和它对"可审计"的执念。

## 结语

五个月里，这个项目把最大的资产——DeepSeek 语境下的先发用户——转换成了 provider-neutral 的通用终端智能体，同时没有破坏任何老用户的数据面：会话、配置、任务、技能全部兼容读取。转型真正立住的部分不在名字，而在两处：工程纪律上，一万多行的 CHANGELOG 和生成式发布流程让每个行为变化可追溯；产品设计上，审批姿态、回执、side-git 快照和"派发不等于完成"的验收契约，把 agent 的自由度框在可审计的边界里。对一个跑在你机器上、拿着你 API key 的工具来说，后者可能比多支持几个模型更重要。

## 版本与事实基准

本文事实核查截至 2026-10-07，主要来源：

- 仓库元数据：GitHub API，stars 41,059 / forks 3,569，MIT，创建于 2026-01-19
- 版本：v0.10.0（2026-09-22 发布，GitHub Releases、npm `codewhale` 0.10.0、crates.io `codewhale-cli` 0.10.0 三处一致；主分支 CHANGELOG 已有 0.10.1 条目但尚未打 tag）
- 更名：`docs/REBRAND.md`（v0.8.41，2026-05-23）；架构：`docs/ARCHITECTURE.md`；模式：`docs/MODES.md`；快捷键：`docs/KEYBINDINGS.md`；Provider：`docs/PROVIDERS.md`
- DeepSeek 定价：[官方定价页](https://api-docs.deepseek.com/quick_start/pricing)（2026-10-07 抓取，高峰价为非高峰两倍）

文中所有命令、路径和快捷键均以 v0.10.0 行为为准；项目处于活跃开发期，模块路径（尤其 `crates/tui/src` 内部）可能随后续版本继续移动，以官方文档为准。
