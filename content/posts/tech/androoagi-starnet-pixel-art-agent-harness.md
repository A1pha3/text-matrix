---
title: "StarNet：像素太空站里的真实 Agent——把运行时状态投影成游戏世界的本地优先桌面 Harness"
date: "2026-10-02T03:23:27+08:00"
lastmod: "2026-10-06T09:30:00+08:00"
draft: false
slug: "androoagi-starnet-pixel-art-agent-harness"
github_repo: "androoAGI/starnet"
source_key: "gh:androoAGI/starnet"
description: "StarNet 是一个本地优先的开源桌面 Agent harness：你把 AI Agent 编组成一支「船员」，安置在一座像素风太空站里——房间是权限域、走廊是授权交接通道、摆下的物件是真实的能力授予，画面不是装饰，而是实时运行状态的投影。BYOK、本地状态、真实模型调用与真实开销。"
categories: ["技术笔记"]
topics: ["ai-agent"]
tags: ["AI Agent", "桌面应用", "Tauri", "本地优先"]
---

## 目录

- [本文导读](#本文导读)
- [一句话定位：harness，不是 chatbot](#一句话定位harness不是-chatbot)
- [产品契约是字面的：你画的布局就是工作流](#产品契约是字面的你画的布局就是工作流)
- [核心能力清单：把「桌面 Agent 工作站」该有的都做齐](#核心能力清单把桌面-agent-工作站该有的都做齐)
- [架构：运行时四层与三条铁律](#架构运行时四层与三条铁律)
- [一次任务怎么流过这套系统](#一次任务怎么流过这套系统)
- [上手：三种姿势](#上手三种姿势)
- [终端模式：不开桌面窗口也能用](#终端模式不开桌面窗口也能用)
- [冷静面：什么人该用，什么人该等等](#冷静面什么人该用什么人该等等)
- [自测题](#自测题)
- [常见问题 FAQ](#常见问题-faq)
- [进阶方向](#进阶方向)
- [写在最后](#写在最后)

## 本文导读

读完本文你将能够：

- 说清 StarNet 与「AI 套壳聊天机器人」的本质区别：站台是运行时状态的投影，产品契约是字面意义的（房间=权限域，走廊=交接通道）
- 理解它的四层架构（前端 / Node sidecar / Tauri 壳 / 共享契约）以及为什么密钥永远不进前端
- 跟着一次任务走完从派活到 OUTBOX 交付的完整链路，看懂空间隐喻如何落到实处
- 判断「游戏化 UI」在这里是噱头还是工程决策
- 用 OpenRouter key 或本地 Ollama 在自己机器上跑起来，并接上 Telegram/Discord 远程对话

## 一句话定位：harness，不是 chatbot

打开 StarNet 的截图，第一反应大概率是「这是个游戏」。像素艺术的太空站、房间、小人在工位间走动——但它不是模拟经营，也不是给聊天机器人换皮。README 里有一条硬性产品法则：

> **界面永远不得断言 harness 无法证明的状态。**

这句话值得展开：大多数 AI 应用的 UI 展示的是「乐观渲染」——模型还没答完，界面已经亮出思考中、已完成。StarNet 反过来：屏幕上每一个像素级的忙碌、空闲、协作状态，都必须来自本地运行时可验证的真实事件流。小人在工位上干活，是因为 sidecar 真的在流式调用模型；OUTBOX 里出现文件，是因为工具真的执行完写盘了。**不模拟收入、不模拟完成、不模拟模型活动、不模拟开销**——这是它和一切「AI 宠物/模拟器」项目的分水岭。

## 产品契约是字面的：你画的布局就是工作流

StarNet 最有意思的设计是把抽象的 Agent 编排概念全部映射成空间隐喻，而且是**强约束**而非纯装饰：

| 空间元素 | 真实含义 |
|----------|----------|
| 房间（room） | 一个能力受限的团队（capability-scoped team） |
| 走廊（hallway） | 一条被授权的交接通道（handoff lane） |
| 摆放的对象 | 一次真实的能力授予（capability grant） |

这意味着权限模型是「画」出来的：你把某个 agent 放进哪个房间、房间之间是否连通走廊，直接决定了它能调用什么工具、能把任务交接给谁。多 Agent 协作的权限边界第一次变得肉眼可见——不是 YAML 里的 policy 列表，而是一张你能指着讨论的地图。

每个 agent 是一次**真正独立、有边界的运行**：独立的工作区、独立的 transcript、独立的内存、独立的权限集。你可以同时跑多个，每个都是完整的 agent run，有真实成本。

## 核心能力清单：把「桌面 Agent 工作站」该有的都做齐

- **BYOK（bring your own key）**：粘贴 OpenRouter key，或用 Anthropic / OpenAI / Google 账号 OAuth 登录；密钥存操作系统 keychain，永不进前端。
- **从任何地方给它发消息**：把 agent 接到 Telegram、Discord、Slack、Signal 或 Matrix，离开桌面也能和你的站台对话。
- **Night Shift（夜班）**：让站台整夜运行，agent 在一条显式、可调的「缰绳」（leash）内持续干活，每个离席动作都有日志可审计。
- **Recipes / Skills / 定时任务**：可复用的多步骤配方、技能授予、cron 计划任务，产出可见。
- **Task Briefs（任务简报）**：遇到歧义时不瞎猜，而是把问题压缩成一个带选项的具体提问，通过任何已连接渠道问你。
- **OUTBOX（成品收件箱）**：交付物以真实文件的形式落在 OUTBOX 里，而不是埋在聊天记录里做考古。
- **MCP 连接器**：可挂 MCP server 和 paste-a-key / OAuth 连接器扩展能力面。
- **语音**：按住说话输入，统一的站台语音输出。
- **真实账本**：花费、预算、运行历史落盘并原样展示。

值得单独表扬的是 Task Briefs 和 Night Shift 这两个设计：前者把「AI 静默猜错」这个最恼人的失败模式变成了显式提问；后者承认了 agent 工作的现实形态——长任务、非同步、需要审计边界，而不是假装一切都在你的注视下发生。

## 架构：运行时四层与三条铁律

| 路径 | 职责 |
|------|------|
| `frontend/` | 原生 JavaScript 的站台世界与桌面 UI |
| `sidecar/` | 本地 Node agent 运行时：provider、工具、持久化、预算、同意确认（consent） |
| `shared/` | 跨边界的加法式事件与 schema 契约 |
| `src-tauri/` | Rust/Tauri 桌面壳与捆绑运行时 |
| `test/` | 单元、契约、集成与发布门禁测试 |
| `qa/` | 现场 QA 凭据、用户旅程与发现台账——发布就绪与否，以这里的记录为准 |

后两个目录不属于运行时，但 README 把它们与四个运行时目录并列，释放的信号很明确：这个项目的发布流程由测试与 QA 记录把守，不由某次「感觉差不多了」把守。

三条架构铁律：

1. **前端只消费真实事件**：通过 localhost HTTP/NDJSON 和 SSE 消费 sidecar 的事件流——UI 状态是投影，不是源头。
2. **密钥归本地权威**：密钥由 sidecar / OS keychain 持有，**永不进前端**。前端被 XSS 也偷不走你的 API key。
3. **加法式契约**（`shared/` 目录的设计约束）：跨边界 schema 只加不改，避免前端与 sidecar 版本漂移时互相破坏。

sidecar 只用 Node 核心模块，零依赖即可运行——这也意味着你可以完全脱离桌面壳、用浏览器访问它，桌面应用只是原生分发形态。想往源码里钻，README 给的入口是 [docs/README.md](https://github.com/androoAGI/starnet/blob/master/docs/README.md)：`BRAIN.md` 是五分钟了解核心概念的最快通道，`EXECUTION_BACKENDS.md` 讲清工具到底在主机 shell 还是沙箱里执行。要提醒的是，这份活文档自己声明「代码才是唯一事实来源」——读文档结论前，先到 trunk 代码里核一遍。

## 一次任务怎么流过这套系统

以「让 agent 整理一批本地文件、产出一份报告」为例：

1. 你把任务派给某个房间里的 agent。它有自己的工作区、transcript、内存和权限边界——隔壁房间的 agent 看不见也碰不着。
2. sidecar 开始流式调用模型，站台上对应的小人进入工作状态。这个动画不是播放出来的，是事件流的投影。
3. agent 要动文件时，每步工具调用都过显式的能力与同意（consent）检查：房间没授予的能力，工具就碰不了。
4. 中途遇到歧义，它不猜，而是发来一条 Task Brief——一个带选项的具体问题，顺着 Telegram 或其他你连着的渠道找到你。
5. 收工时，报告作为真实文件落进 OUTBOX，花费记进账本，transcript 和内存写盘。关掉应用，明天接着用。

全程 UI 展示的每个状态都对应一条 sidecar 事件——这就是「界面不得断言无法证明的状态」在日常使用里的样子。

## 上手：三种姿势

**姿势一：装桌面版。** Windows 10/11 与 macOS（Apple Silicon 用 `aarch64.dmg`，别在 M 系芯片上用 x64 包跑 Rosetta）都有签名的安装包，macOS 侧另经 Apple 公证；发布流水线拒绝未通过 Authenticode / Developer ID / 公证校验的产物。

**姿势二：跑源码，零安装。** 只要 Node 18+（仓库 CI 用的是 Node 22）：

```bash
git clone https://github.com/androoAGI/starnet.git
cd starnet
node sidecar/index.js
# 打开 http://localhost:8787，接一个 provider
```

**姿势三：给前两种姿势换一个免费大脑。** 这不是另一种安装方式，而是换 provider：装 Ollama、`ollama pull qwen3:8b`，在首启的大脑选择屏或 SETTINGS → PROVIDERS 选 OLLAMA。StarNet 只在能列出你本地模型后才报告就绪。挑模型时注意选支持工具调用的（`ollama show <model>` 会列出）——agent 是靠工具调用干活的。README 的诚实提醒有两层：本地模型更小，长任务上预期更慢更糙；长任务还需要大上下文窗口，一个 8B 模型工作时会占约 10 GB 显存。

隐私边界很明确：模型请求会离开你的机器（除非你用本地 provider），但站台状态、transcript、内存、账本**全部留在本地 StarNet 工作区**，除非你显式使用网络工具或连接器。完整的数据流向图，仓库里有一份 [PRIVACY.md](https://github.com/androoAGI/starnet/blob/main/PRIVACY.md)。

## 终端模式：不开桌面窗口也能用

桌面版附带一个 `starnet` 命令，让你在终端里操作同一座站台——它读的是和 App 完全相同的运行时状态，因此不会显示站台无法证明的工作。这是 2026 年新补进来的能力，读旧资料时容易漏掉。

不带参数运行会打开一个实时仪表盘：左侧是船员名单（谁在工作会转圈），旁边是所选 agent 的对话，每条审批是一张卡片，用 `y` / `n` 回答，`v` 先看完整请求。StarNet 没开也没关系——`starnet` 会在后台把它拉起来，密钥留在 App 的 keychain 里，不弹窗口，托盘图标显示它在跑。macOS 上若窗口没被唤回，从菜单栏图标（Open StarNet）打开，Dock 点击目前不会带回那个窗口。

一个典型示例是查看待办并批量处理审批：

```bash
starnet ls                    # 列出所有 agent 与其未决请求
starnet approve               # 通过审批；starnet deny 拒绝
starnet watch                 # 实时事件流，每条一行
starnet flow                  # 查看工作流
starnet -p "整理 downloads 并出一份报告"   # 跑一次，结果直接写到 stdout
```

命令位置随平台不同：Windows 在 `%LOCALAPPDATA%\StarNet\bin\starnet.cmd`，macOS 在 `/Applications/StarNet.app/Contents/Resources/bin/starnet`。安装器会把命令目录加进用户 `PATH`（macOS 首次启动时软链到 `~/.local/bin` 并按需写进 `~/.zprofile`；设 `STARNET_NO_CLI_LINK=1` 可关闭）。从源码 checkout 跑则用 `node bin/starnet.js`。完整命令清单见 `starnet --help`。

## 冷静面：什么人该用，什么人该等等

该现在就用的人：

- 想在自己机器上长期养几个「数字员工」、对数据出境敏感的个人用户
- 研究 multi-agent 权限/交接机制的实践者——空间化的权限模型是很好的思维实验场
- 从 OpenClaw 或 Hermes 迁移的用户：StarNet 能直接读取磁盘上的 agent 主目录，从 persona、指令、内存和模型配置铸出一个 StarNet agent（API key 不迁移，需在 CONNECT → ABILITIES → CONNECTED → API KEYS 重新输入）

该再等等的人：

- Linux 用户：公开发布列车只覆盖 Windows/macOS，Linux 包只是内部构建产物
- 追求打磨体验的 macOS 用户：README 自己承认 Windows 是测试最充分的平台，macOS 真实覆盖较少
- 需要团队/云端多租户的场景：local-first 是产品定位，不是当前目标

另外注意许可的细节：MIT 覆盖**代码**，但 StarNet 的名字、logo、站台美术和品牌标识保留所有权利——可以 fork 可以商用，但必须换名字换美术，不能以 StarNet 名义分发。

## 自测题

读完以后，用下面几道题检验自己是否真的理解了这套设计，而不只是记住了几个名词：

1. 站台上的小人正在工位干活。按「界面不得断言无法证明的状态」这条法则，这个动画背后必须存在什么？如果 sidecar 的模型调用其实已经失败，正确的界面表现应该是什么？
2. 你想让 A 房间的 agent 把任务交接给 B 房间的 agent，但两个房间之间没有走廊。这在 StarNet 的权限模型里意味着什么？要打通需要改动什么？
3. BYOK 场景下，为什么密钥必须放在 sidecar / OS keychain 而不是前端？如果前端被 XSS 攻破，这套设计能保住什么？
4. 一个 Task Brief 和一个「模型没想明白就自己猜着往下做」的行为，本质区别在哪？前者如何把歧义变成你能回答的问题？
5. 「加法式契约」要求跨边界 schema 只加不改。当 sidecar 升级而旧版前端还在运行时，这条约束避免了哪一类故障？

参考答案思路：1. 必须存在 sidecar 真实流式调用模型的事件；调用失败就该显示失败/空闲，不能继续播放忙碌动画。2. 没有走廊就没有被授权的交接通道，交接在权限层不被允许；要打通得显式建走廊（授予 handoff lane）。3. 密钥一旦进前端就可能被 XSS 窃取；放在本地权威侧，前端失守也拿不到 API key。4. Task Brief 把歧义压缩成一个带选项的具体问题、经已连接渠道抛给你；而不是静默猜错。5. 避免版本漂移时新增字段把旧消费者读崩，前端忽略未知字段即可继续工作。

## 常见问题 FAQ

**StarNet 和「AI 宠物 / 模拟器」项目的根本区别是什么？** 它不是动画模拟。模型调用、工具执行、花费、内存与 transcript 都是真实发生并落盘的；站台画面只是这些可证明状态的投影，不模拟收入、完成度、模型活动或开销。

**必须用桌面客户端才能跑吗？** 不必。sidecar 只用 Node 核心模块，`node sidecar/index.js` 后浏览器打开 `http://localhost:8787` 即可；桌面壳只是原生分发形态。想本地免费跑可选 Ollama，注意挑支持工具调用的模型，长任务需要大上下文窗口（8B 模型约占 10 GB 显存）。

**密钥会不会上传到云端？** 不会进前端：它们由 sidecar 持有并存入 OS keychain。模型请求在运行时确实会离开你的机器（除非用本地 provider），但站台状态、transcript、内存和账本都留在本地工作区，除非你主动启用网络工具或连接器。完整数据流见 [PRIVACY.md](https://github.com/androoAGI/starnet/blob/master/PRIVACY.md)。

**macOS 上该下哪个包？** Apple Silicon（M 系）选 `aarch64.dmg`，别用 `x64.dmg` 走 Rosetta；Intel Mac 才用 `x64.dmg`。安装包经过 Developer ID 与 Apple 公证校验，流水线会拒收未通过校验的产物。

**常见错误排查：点了 provider 却一直不就绪？** 这是新手最常踩的坑。若是 Ollama，StarNet 只有在能列出本地模型后才报告就绪——先确认 `ollama` 服务在 `127.0.0.1:11434` 上跑着、且模型已 `pull`；再看模型是否支持工具调用（`ollama show <model>`）。若是 OpenRouter/OAuth，检查 key 是否有效、是否粘贴到了正确的渠道；密钥相关状态都在应用内查看，前端不会保存它们。

**Linux 用户怎么办？** 公开发布列车目前只覆盖 Windows 与 macOS，Linux 包只是内部构建产物，没有公开支持目标。真要在 Linux 上跑，走源码 + 浏览器的方式更现实。

## 进阶方向

想把这些概念用到自己的项目里，可以按下面顺序深挖：

1. **读一手文档**：从 [docs/README.md](https://github.com/androoAGI/starnet/blob/master/docs/README.md) 进入，`BRAIN.md` 建立心智模型，`STARNET_BEHAVIOR_CONTRACT.md` 看界面到底该解释什么。记住文档自己说的「代码才是事实来源」。
2. **看架构取舍**：`EXECUTION_BACKENDS.md` 讲工具在主机还是沙箱执行，`DECISIONS.md` 记录哪些工程决策已锁定，适合理解「为什么这样设计」。
3. **研究权限模型实操**：在站台里亲手画房间与走廊，观察权限边界如何随布局变化，把空间隐喻翻译成你自己的 capability-scoped 设计。
4. **盯发布状态**：`RELEASE_READINESS.md` 与 `qa/` 目录说明发布就绪如何被测试与 QA 记录把守——这是把「感觉差不多了」变成可审计门禁的范例。

## 写在最后

StarNet 的真正贡献未必是像素美术本身，而是它用一个极端具象的方式回答了一个抽象问题：**multi-agent 系统的状态和权限，如何让人真正「看见」并「审计」？** 房间是权限域、走廊是交接通道、物件是能力授予——这些映射把安全边界从配置文件搬进了空间直觉。加上「界面不得断言无法证明的状态」这条产品法则，它给所有做 agent 可视化/编排界面的团队提供了一个值得抄的基准：可视化不是美化，是状态投影的保真度问题。

项目信息：[androoAGI/starnet](https://github.com/androoAGI/starnet)（JavaScript/Rust · MIT），截至 2026-12 仓库约 2,075 star、最新桌面版 v0.16.0（2026-12-09）；桌面版在 [starnet-releases](https://github.com/androoAGI/starnet-releases/releases/latest) 发布。
