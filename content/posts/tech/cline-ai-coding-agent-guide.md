---
title: "Cline：把 AI 编程助手从补全推进到自主编程的边界"
slug: "cline-ai-coding-agent-guide"
github_repo: "cline/cline"
source_key: "gh:cline/cline"
description: "Cline 是一个开源的 AI 编程智能体（Agent），能创建和编辑文件、执行终端命令、操作浏览器、调用 MCP 工具，每一步变更都需人工审核。它不绑定特定模型，支持 Anthropic、OpenAI、Google Gemini、OpenRouter、AWS Bedrock 等主流 API 提供商。"
date: "2026-04-24T11:40:00+08:00"
categories: ["技术笔记"]
topics: ["coding-agent"]
tags: ["AI 编程", "Claude", "VS Code", "MCP", "开源"]
---

# Cline：把 AI 编程助手从补全推进到自主编程的边界

Cline 的核心设计是"人在回路"：模型负责自主编程，人负责每一步变更的审核与放行。它和 GitHub Copilot 的差别不在"会不会写代码"，而在人介入的层级——Copilot 只处理行级补全，Cline 处理的是"读文件 → 改文件 → 跑命令 → 看结果 → 再改"的多步循环。Cline 最早以 VS Code 扩展的形式出现（仓库 2024 年 7 月创建），此后逐步长出 CLI、JetBrains 插件、SDK、macOS/Windows 桌面应用和 Kanban 多 Agent 任务板，定位从"VS Code 里的编程助手"变成"IDE、终端和桌面里的开源编码 Agent"。

Cline 适合谁：需要在编辑器里完成多文件改动、跑构建/测试、做端到端验证的开发者，尤其是愿意为每一步变更点确认按钮的人。不适合谁：只想要行内补全、不想审核任何变更、或任务只是单点问答的人——前者用 Copilot 更轻，后者直接问模型客户端更直接。它和 Claude Code 现在都有 CLI 与编辑器入口，真正差异在默认的审核严格程度：Cline 把"每一步都确认"做成默认，Claude Code 的默认审核更宽松。两者底层能接同一批模型，差异更多在工作流和生态绑定上。

> **项目地址**：[github.com/cline/cline](https://github.com/cline/cline)

## 核心数据（截至 2026-09-30）

| 项目 | 值 |
|------|-----|
| Stars / Forks | 约 7.0 万 / 约 7.6 千 |
| 开源协议 | Apache-2.0 |
| 主要语言 | TypeScript |
| 产品面 | VS Code 扩展、CLI、桌面应用（macOS/Windows）、JetBrains 插件、SDK、Kanban 任务板 |
| 安装量 | 约 550 万（VS Code Marketplace 口径） |

## 一、Cline 的组件构成与系统地图

Cline 现在是一条产品线，共用同一套 Agent 核心：VS Code 扩展、CLI、桌面应用、JetBrains 插件、SDK，以及网页端的 Kanban 任务板。下面这张图以最常用的 VS Code 扩展为工作面，展示 Agent 循环如何把文件编辑、终端、浏览器和 MCP 四条机制组织起来。

```
┌─────────────────────────────────────────────────────────────────┐
│                        VS Code 编辑器                            │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │                    Cline 扩展                              │  │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────────┐   │  │
│  │  │  聊天面板   │  │  diff 视图  │  │  检查点时间线    │   │  │
│  │  │  (任务输入) │  │  (变更审核) │  │  (快照/还原)     │   │  │
│  │  └──────┬──────┘  └──────┬──────┘  └────────┬────────┘   │  │
│  │         │                │                  │            │  │
│  │         ▼                ▼                  ▼            │  │
│  │  ┌─────────────────────────────────────────────────────┐ │  │
│  │  │          Agent 循环（核心调度层）                    │ │  │
│  │  │  分析 → 规划 → 执行 → 验证 → 完成                   │ │  │
│  │  └──┬──────────┬──────────┬──────────┬─────────────────┘ │  │
│  │     │          │          │          │                   │  │
│  └─────┼──────────┼──────────┼──────────┼───────────────────┘  │
│        ▼          ▼          ▼          ▼                       │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────────────┐       │
│  │文件编辑 │ │终端执行 │ │浏览器   │ │ MCP 工具扩展    │       │
│  │(diff)   │ │(shell)  │ │(Computer│ │ (自定义 server) │       │
│  │         │ │         │ │  Use)   │ │                 │       │
│  └─────────┘ └─────────┘ └─────────┘ └─────────────────┘       │
└────────┬───────────┬───────────────────────────┬───────────────┘
         │           │                           │
         ▼           ▼                           ▼
   ┌──────────┐  ┌────────┐              ┌─────────────────┐
   │ 工作区   │  │ 系统   │              │  外部服务       │
   │ 文件树   │  │ shell  │              │ (Jira/AWS/...)  │
   └──────────┘  └────────┘              └─────────────────┘
                        │
                        ▼
              ┌─────────────────────┐
              │  LLM Provider       │
              │  (Claude Sonnet /   │
              │   GPT / Gemini /    │
              │   OpenRouter /      │
              │   本地模型)         │
              └─────────────────────┘
```

四个要点：

- **Cline 是一个多入口产品**：VS Code 扩展、CLI、桌面应用、JetBrains 插件共用同一套 Agent 核心，但你最常用到的入口是 VS Code 扩展。
- **Agent 循环是核心调度层**：分析 → 规划 → 执行 → 验证 → 完成。所有四条机制都由这个循环驱动。
- **LLM 可替换**：Claude 系列综合表现最好，也支持 OpenRouter、OpenAI、Gemini、AWS Bedrock、本地模型。Cline 不绑死模型。
- **MCP 是能力扩展面**：模型本身不擅长直接操作外部系统（Jira、AWS、PagerDuty），MCP 提供标准协议让 Cline 调用自定义工具。

## 二、四条并行机制

先说一个贯穿所有机制的前置开关：Plan / Act 双模式。Plan 模式下 Cline 只读代码、提问、给方案，不动任何文件；方案对齐后切到 Act 模式才真正执行。每个文件变更和终端命令默认都要你批准，也提供自动放行开关——是否用、用到什么程度，决定了第五节的风险清单会不会落到你头上。

Cline 的能力拆开看是四条并行机制，各自有独立的触发条件、代价和人工审核要求。

| 机制 | 触发条件 | 代价 | 人工审核 |
|------|----------|------|----------|
| **文件编辑** | 创建/修改源码、配置、文档 | LLM 推理 + diff 视图渲染 | 每个文件变更在 diff 视图点确认 |
| **终端执行** | 安装依赖、跑构建、运行测试、部署 | LLM 推理 + 命令执行时间 + 系统资源 | 每条命令点批准；可选"运行时继续"放行长进程 |
| **浏览器测试** | Web 端到端验证（点击、截图、控制台日志） | LLM 推理 + Computer Use 调用 + 浏览器进程 | 启动浏览器、每次截图/点击可观察 |
| **MCP 工具** | 操作外部系统（Jira 工单、AWS EC2、PagerDuty 事件） | LLM 推理 + MCP server 进程 + 外部 API 调用 | 工具调用前展示参数，需确认 |

四条机制不是互斥的——一次任务里 Cline 可能先编辑文件、再跑终端命令、再启动浏览器验证、再调 MCP 工具拉取外部数据。但每一条都有独立的代价和审核方式。

### 2.1 文件编辑

Cline 编辑文件时不会直接落盘，而是先在 VS Code 的 diff 视图里展示变更。你可以：

- 在 diff 视图里直接编辑 Cline 的改动
- 还原整个变更
- 在聊天里反馈，让 Cline 再改一轮

所有变更记录在文件的时间线里，方便事后追踪和还原。

### 2.2 终端执行

Cline 借助 VS Code v1.93 的 shell 集成，可以直接在终端里执行命令、接收输出并实时响应。覆盖场景包括安装依赖、运行构建、部署应用、管理数据库、执行测试。

对于长时间运行的进程（如开发服务器），Cline 提供"运行时继续"按钮——点击后命令继续在后台跑，Cline 不等它结束就继续下一步。这是为了让 Agent 循环不被 `npm run dev` 这类长进程卡死。命令默认跑在可见终端里，输出流式回传给模型；也可以在设置里切换为后台进程执行。

### 2.3 浏览器测试

Web 任务里 Cline 可以启动浏览器、点击元素、输入文本、滚动页面、捕获截图和控制台日志。这一层依赖模型的 Computer Use（看屏幕操作）能力，具体差异在第四节展开。

### 2.4 MCP 工具

借助 Model Context Protocol（MCP），Cline 可以创建自定义工具来扩展能力。只需要求 Cline"添加一个工具"，它就会创建新的 MCP 服务器并注册到扩展中。

典型场景：获取 Jira 工单、管理 AWS EC2 实例、获取 PagerDuty 事件详情。

### 2.5 CLI 独有的无人值守能力

同一套 Agent 核心放进终端后，长出了编辑器里没有的几样东西，都指向"不需要人盯着的场景"：

- **Headless 模式**：`cline "跑测试并修复失败"` 直接以命令行参数下发任务，输出可接管道和 JSON，用于 CI/CD 和脚本编排。
- **多 Agent 团队**：`cline --team-name auth-sprint "..."` 由一个协调 Agent 拆解任务、分派给各有独立工具和上下文的执行 Agent，团队状态跨会话保留。
- **定时任务**：`cline schedule create` 按 cron 周期运行固定任务，比如每天早上汇总 PR 状态。
- **消息平台接入**：`cline connect telegram|slack|discord|gchat|whatsapp` 把聊天线程映射为 Agent 会话，配好访问控制后可当团队机器人用。
- **Zen 模式**：`cline --zen` 把任务丢进后台 hub 进程后立即退出，适合下班前扔一个长任务进去。

编辑器里"每步确认"的默认设置和这些无人值守能力对应两种不同的使用方式：前者靠人审核兜底，后者把审核换成了沙箱、权限配置和事后检查。跑 headless 前先想清楚放行策略，别把 `--yolo` 当默认。

## 三、MCP 解决的外部系统调用问题

让 Cline 直接调外部 API 看似更简单，但直接调 API 有三处硬伤：

1. **凭据管理**：API key 写在 prompt 里会被 LLM 看见，也会进入请求日志。一旦 prompt 被分享或日志被采集，凭据就泄露了。MCP 把凭据留在 server 进程里，LLM 只看到"调用这个工具"的抽象，不接触原始凭据。
2. **协议稳定性**：Jira、AWS、PagerDuty 各家 API 协议不同，版本迭代频繁。MCP 把"如何调外部系统"封装在 server 端，LLM 只需要知道"有这个工具、参数是什么"。
3. **可观测性**：直接调 API 时，调用过程对用户不可见。MCP 把每次工具调用都做成可观察的事件——Cline 会展示"即将调用 Jira MCP 工具，参数是 issue=PROJ-123"，用户可以审核、拒绝、追溯。

这把凭据、协议、可观测性三件事从 LLM 那里挪到 server 进程，Agent 调用外部系统时才可控、可审、可换。

## 四、浏览器自动化与 Computer Use 的代价

浏览器自动化这一层，Cline 依赖模型的 Computer Use 能力——"看屏幕、点鼠标、敲键盘"的视觉操作。它和传统的 Selenium / Playwright 脚本式自动化不同：后者是"写死步骤"，前者是"看截图决定下一步"。

- **优势**：Cline 不需要预先知道页面结构，遇到弹窗、布局变化、动态加载都能自适应。这是脚本式自动化做不到的。
- **代价一：调用成本**：每次 Computer Use 都要发截图给模型，截图越大、调用越频繁，token 消耗越高。一次完整的"测试这个应用"可能消耗数十次 Computer Use 调用，账单比纯文本对话贵一个数量级。
- **代价二：模型绑定**：浏览器自动化要吃掉模型的视觉能力，用的是支持 Computer Use 的前端模型——Claude 最成熟，GPT 系列等也有。换成本地小模型后这一层基本不可用；纯后端任务则可以完全绕开，换任何模型都行。
- **代价三：不确定性**：模型看截图决策不是确定性的，同样的页面、同样的任务，两次运行可能走不同路径。这对回归测试是缺点（不可复现），对探索性测试是优点（能发现脚本测不到的问题）。

如果完全不需要浏览器测试（后端、CLI 工具、库开发），可以忽略这一层，Cline 仍然能用其他模型工作。

## 五、人工审核防住的三类风险

Cline 的设计原则是人在回路（human-in-the-loop）：每个文件变更和终端命令都需要你审核。自动执行在工程上有三类风险：

1. **文件变更的不可逆性**：Cline 改文件时走 diff 视图，但如果自动放行，一次错误的批量重命名、一次误删 import、一次把 `production` 写进测试配置，都可能让代码库进入难以回滚的状态。即便有 Git，"AI 改了 30 个文件、其中 5 个是错的"也比"人改了 3 个文件、全是错的"更难排查。
2. **终端命令的副作用**：`rm -rf`、`DROP DATABASE`、`kubectl delete`、`terraform destroy` 这类命令一旦执行就不可逆。Cline 不知道你的 `~/.aws/credentials` 是不是生产环境凭据，也不知道当前目录是不是真的项目根目录。人工审核是最后一道防线。
3. **MCP 工具的外部影响**：MCP 工具能调 Jira、AWS、PagerDuty，意味着 Cline 能改外部系统状态——关 EC2 实例、改 Jira 工单状态、触发 PagerDuty 事件。这些操作的副作用不在本地代码库里，Git 救不了你。

Cline 的检查点机制（每个步骤拍工作区快照）能还原文件变更，但还原不了已经执行的终端命令和已经调用的 MCP 工具。把审核权留在人手里，正是因为这些操作不可逆。

## 六、任务流案例：修复一个 lint 错误

下面追踪一次"修复一个 lint 错误"的完整路径，把四条机制如何配合串起来。

**场景**：你有一个 TypeScript 项目，`src/utils/format.ts` 里有一个 lint 错误 `no-unused-vars`，变量 `tempBuffer` 声明了但没使用。你打开 Cline，输入：

```
@problems 修复所有 lint 错误
```

`@problems` 是 Cline 的上下文添加方式之一，会把工作区当前的错误和警告作为上下文喂给模型。完整执行路径分六步：

1. **上下文收集**：`@problems` 把 ESLint 报告喂给 Cline，它看到 `src/utils/format.ts:42 tempBuffer 未使用`。
2. **分析**：Cline 读取 `src/utils/format.ts` 源码，定位第 42 行的声明，判断 `tempBuffer` 在第 45 行被赋值但从未被读取。
3. **规划**：给出方案——删除第 42 行的声明和第 45 行的赋值，在聊天面板展示计划，等你确认。
4. **执行**：你点"同意"后，diff 视图展示两处删除的具体内容，你可以在 diff 里直接改，确认后落盘。
5. **验证**：Cline 建议运行 `npm run lint`，你批准后它在终端执行，输出 `0 errors, 0 warnings`。
6. **完成**：Cline 在聊天面板报告修复结果，检查点时间线记录本次任务的全部快照。

几个细节：

- **机制切换显式**：第 2 步用文件编辑机制，第 5 步切到终端执行机制。Cline 不会偷偷跑命令，每次切机制都会在聊天面板说明。
- **审核分两层**：第 3 步规划阶段确认方案，第 4 步执行阶段在 diff 视图点保存。
- **检查点是任务级**：第 6 步记录的是整个工作区快照，而非单文件快照。
- **浏览器和 MCP 机制未触发**：这个任务不需要端到端验证，也不需要调外部系统。四条机制按需触发，不是每次任务都全开。

## 七、创建一个完整的 MCP 工具

场景：让 Cline 能查询 GitHub 仓库的 Stars 数。

### 7.1 创建 MCP server

在项目根目录创建 `mcp-servers/github-stars/index.ts`：

```typescript
// mcp-servers/github-stars/index.ts
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";

const server = new McpServer({
  name: "github-stars",
  version: "1.0.0",
});

server.tool(
  "get_repo_stars",
  "获取 GitHub 仓库的 Stars 数量",
  {
    owner: z.string().describe("仓库所有者，例如 cline"),
    repo: z.string().describe("仓库名，例如 cline"),
  },
  async ({ owner, repo }) => {
    const url = `https://api.github.com/repos/${owner}/${repo}`;
    const response = await fetch(url, {
      headers: {
        Accept: "application/vnd.github+json",
        "User-Agent": "cline-mcp-server",
      },
    });

    if (!response.ok) {
      return {
        content: [{ type: "text", text: `GitHub API 返回 ${response.status}: ${response.statusText}` }],
        isError: true,
      };
    }

    const data = (await response.json()) as { stargazers_count: number };
    return {
      content: [{ type: "text", text: `${owner}/${repo} 当前 Stars: ${data.stargazers_count}` }],
    };
  }
);

const transport = new StdioServerTransport();
await server.connect(transport);
```

### 7.2 配置 package.json

```json
{
  "name": "github-stars-mcp",
  "version": "1.0.0",
  "type": "module",
  "scripts": {
    "build": "tsc",
    "start": "node dist/index.js"
  },
  "dependencies": {
    "@modelcontextprotocol/sdk": "^1.0.0",
    "zod": "^3.23.0"
  },
  "devDependencies": {
    "@types/node": "^22.0.0",
    "typescript": "^5.5.0"
  }
}
```

同目录创建 `tsconfig.json`：

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "ES2022",
    "moduleResolution": "node",
    "outDir": "./dist",
    "rootDir": "./",
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true
  },
  "include": ["index.ts"]
}
```

### 7.3 构建并注册

```bash
cd mcp-servers/github-stars
npm install && npm run build
```

然后在 VS Code 里打开 Cline，输入：

```
添加一个 MCP 工具，路径是 mcp-servers/github-stars/dist/index.js，用 node 启动
```

Cline 会自动在 `cline_mcp_settings.json` 里写入配置。也可以手动编辑（配置文件路径：`~/Library/Application Support/Code/User/globalStorage/saoudrizwan.claude-dev/settings/cline_mcp_settings.json`）：

```json
{
  "mcpServers": {
    "github-stars": {
      "command": "node",
      "args": ["/absolute/path/to/mcp-servers/github-stars/dist/index.js"],
      "env": {},
      "disabled": false,
      "autoApprove": []
    }
  }
}
```

### 7.4 调用

注册完成后，在 Cline 聊天面板输入：

```
查一下 cline/cline 仓库的 Stars 数
```

Cline 会识别出这是 MCP 工具 `get_repo_stars` 的调用场景，展示调用参数（`owner=cline, repo=cline`），确认后执行。结果回到聊天面板（数字是查询时的实时数据，会随仓库增长变化）：

```
cline/cline 仓库当前 Stars: 69,585
```

### 7.5 排查 MCP 工具加载失败

如果工具没出现在 Cline 的可用工具列表里：

1. **检查路径**：`cline_mcp_settings.json` 里的 `args` 必须是绝对路径，相对路径不会生效。
2. **手动跑 server**：在终端执行 `node /absolute/path/to/dist/index.js`，看是否有报错。MCP server 通过 stdio 通信，正常启动后会等待输入不退出，如果立即退出说明启动失败。
3. **检查依赖**：`dist/index.js` 依赖 `node_modules`，如果在非原目录运行可能找不到依赖。
4. **看 Cline 日志**：VS Code 的 Output 面板选 "Cline" 频道，能看到 MCP server 的启动日志和报错堆栈。

## 八、API 提供商与模型选择

Cline 不绑死模型，支持几乎所有主流 AI API 提供商：

| 提供商 | 说明 |
|--------|------|
| **OpenRouter** | 200+ 模型，一个 Key 调多家 |
| **Anthropic** | Claude 系列（浏览器自动化能力最成熟） |
| **OpenAI** | GPT 系列 |
| **Google Gemini** | Gemini 系列 |
| **AWS Bedrock** | Claude、Llama 等托管模型 |
| **Azure / GCP Vertex** | 微软和谷歌云的托管模型 |
| **Cerebras / Groq** | 高速推理 |
| **Vercel AI Gateway** | 一个网关路由多家提供商 |
| **LM Studio / Ollama** | 本地模型 |
| **任意 OpenAI 兼容 API** | 自托管或第三方端点 |

**模型选择策略**：

- **需要浏览器测试**：尽量用支持 Computer Use 的前端模型，Claude 最成熟。
- **纯文件编辑 + 终端执行**：可以换 GPT、Gemini、本地模型。本地模型成本最低，但能力上限受模型规模限制。
- **复杂多步任务**：Claude Sonnet 综合最稳，尤其是涉及大范围重构、跨文件改动的场景。

## 九、上下文添加方式与检查点机制

### 9.1 上下文添加方式

| 方式 | 说明 |
|------|------|
| `@url` | 粘贴 URL，将网页内容转换为 Markdown |
| `@problems` | 添加工作区错误和警告 |
| `@file` | 添加文件内容，避免浪费 API 请求 |
| `@folder` | 一次性添加整个文件夹内容 |

用 `@file` 和 `@folder` 等于显式声明上下文——如果不加，Cline 会自己决定读哪些文件，可能漏掉关键文件，也可能读太多无关文件浪费 token。

### 9.2 规则文件与技能

`.clinerules` 文件放项目约定：编码规范、架构约束、部署流程、测试要求。CLI、VS Code 扩展和 JetBrains 插件都会自动读取。技能（skills）更进一步，让模型按需加载特定规则，而不是每次全量塞进上下文。

### 9.3 检查点

Cline 在处理任务时会为每个步骤拍摄工作区快照。你可以用"Compare"按钮比较快照与当前工作区的差异，用"Restore"按钮还原到任意时间点。检查点是任务级的——一次任务里的所有快照属于同一条时间线，跨任务的快照不共享。

## 十、与 Claude Code、Copilot 的边界对照

| 维度 | Cline | Claude Code | GitHub Copilot |
|------|-------|-------------|----------------|
| **入口形态** | VS Code 扩展 / CLI / 桌面应用 / JetBrains 插件 / SDK | CLI / IDE 扩展 / 桌面应用 | VS Code / JetBrains / Visual Studio 扩展 |
| **人介入层级** | 每个文件变更、每条命令 | 每个文件变更、每条命令 | 行内补全建议 |
| **任务粒度** | 多文件、多步骤 | 多文件、多步骤 | 单行/多行补全 |
| **终端执行** | ✅ 原生终端 / CLI | ✅ 原生终端 | ❌ |
| **浏览器测试** | ✅ 模型 Computer Use | ✅ Chrome 集成 | ❌ |
| **MCP 支持** | ✅ 原生支持 | ✅ 支持 | ❌ |
| **本地模型** | ✅ LM Studio/Ollama | ✅ | ❌ |
| **企业管控** | ✅ SSO/全局配置/私有部署 | ✅ 托管策略/SSO 网关 | ✅ |
| **适用场景** | 编辑器 / 终端内的多步任务 | 终端优先、脚本化、远程服务器 | 行内补全、轻量建议 |

**本质差异**：

- **Cline vs Copilot**：Copilot 处理的是"下一行写什么"，Cline 处理的是"这个任务怎么做完"。前者是补全，后者是 Agent。两者不冲突——很多人同时用 Copilot 做行内补全、用 Cline 做多步任务。
- **Cline vs Claude Code**：两者都是 Agent，也都有 CLI 和编辑器入口。差异在默认的审核严格程度和生态：Cline 把每一步确认做成默认，开放接入任意模型、本地模型和 MCP 工具；Claude Code 更偏终端优先、脚本化和 Anthropic 生态。选哪个主要看你的工作流绑不绑编辑器。

## 十一、安装与基本使用

### 11.1 安装

- **VS Code 扩展**：在扩展市场安装 [Cline](https://marketplace.visualstudio.com/items?itemName=saoudrizwan.claude-dev)，打开侧边栏的 Cline 面板，选择提供商并填入 API Key（用 OpenRouter 的话，Key 在 [openrouter.ai/keys](https://openrouter.ai/keys) 申请）
- **CLI**：`npm i -g cline`，首次运行按提示完成认证
- **桌面应用 / JetBrains 插件**：从 [cline.bot/desktop](https://cline.bot/desktop) 和 [JetBrains Marketplace](https://plugins.jetbrains.com/plugin/28247-cline) 下载

### 11.2 基本使用

1. **打开 Cline**：按 `Cmd/Ctrl + '` 或点击活动栏图标
2. **输入任务**：描述你想完成的任务；先 Plan 后 Act，方案对齐再执行
3. **添加图片**（可选）：比如根据 UI 设计图生成代码
4. **审核变更**：Cline 展示 diff 视图，审核每一个变更
5. **执行命令**：对于终端命令，点击按钮批准执行
6. **完成任务**：Cline 展示最终结果

### 11.3 技巧：在侧边栏打开 Cline

按照[这个指南](https://docs.cline.bot/features/customization/opening-cline-in-sidebar)将 Cline 打开在编辑器右侧，可以同时看到文件管理器和 Cline 的变更。

## 十二、FAQ 与常见排查

### Cline 与 GitHub Copilot 有什么区别？

Copilot 处理"下一行写什么"（补全），Cline 处理"这个任务怎么做完"（Agent）。两者可以同时用。

### Cline 安全吗？

Cline 的设计原则是人在回路，每个文件变更和终端命令都需要你审核。如果对所有变更都无脑点确认，等同于自动执行，第五节列出的三类风险都会出现。

### 需要多少 API 配额？

量级由任务类型决定：纯文本的文件编辑和终端任务最便宜；浏览器测试最贵，因为每次 Computer Use 调用都要把截图发给模型，一轮端到端验证动辄几十次调用，开销比纯文本对话高一个数量级。用本地模型（LM Studio/Ollama）可以摊掉 API 成本，但会失去 Computer Use 能力。

### 支持哪些编程语言？

Cline 不限定编程语言，靠阅读源码文本理解代码结构。具体效果取决于所用模型——Claude Sonnet 对主流语言（Python、TypeScript、Go、Rust、Java）支持最好。

### 能在 CI/CD 里无人值守运行吗？

可以，这是 CLI 的主场景。`cline "任务描述"` 直接在脚本里下发任务，`--json` 输出结构化事件供管道消费；配合 `cline schedule create` 还能做定时任务。无人值守意味着没有人审核，先把自动放行范围和运行环境（容器、最小权限凭据）收窄再上线。

### API 配额超限怎么办？

1. 切换 provider（Anthropic 直连超限 → 切 OpenRouter）
2. 降级模型（Opus → Sonnet → Haiku）
3. 换本地模型（Ollama，无 API 限流）
4. 降低任务粒度，减少单次 token 消耗

### diff 视图冲突怎么办？

如果 Cline 改文件的同时手动改了同一个文件，先在 diff 视图点"还原"放弃 Cline 的变更，保存手动改动，再让 Cline 重新执行变更，最后合回手动改动。

### 长任务中断如何恢复？

重启 VS Code，在检查点时间线找到中断前的最后一个快照，用 Restore 还原，重新输入任务。Cline 不会自动恢复中断的任务——Agent 循环是同步的，中断即结束。

### Cline 一直跑同一个命令怎么办？

如果 Cline 在某个命令上反复跑，多半是模型陷入了循环。手动停止，在聊天里指出问题，提供更多上下文。

### 企业版有什么额外能力？

SSO 登录、企业全局配置（模型访问范围、MCP 控制、规则与工作流）、VPC/本地/气隙私有部署、自带推理（接 Bedrock、Vertex、Azure OpenAI 或本地推理）、代码不用于训练的退出选项，以及花费与用量管理看板。详情见 [enterprise page](https://cline.bot/enterprise)。

## 十三、采用顺序与决策建议

### 第一周：先试

1. 装 Cline 扩展，配 OpenRouter API Key
2. 跑一次"修复 lint 错误"任务，体验 diff 视图审核和终端执行审核
3. 跑一次"重构这个函数"任务，体验多文件改动
4. 观察 token 消耗，建立成本直觉

### 第二周：再试

1. 试浏览器测试，观察 Computer Use 的工作方式和 token 消耗
2. 创建一个 MCP 工具，理解 MCP 协议的价值
3. 试检查点机制，体验时间线还原
4. 试 `@url` 和 `@folder`，看大上下文处理

### 长期使用的三个习惯

1. 建立审核习惯——如果无脑点确认，说明该回到 Copilot
2. 建立 MCP 工具库，把团队常用外部系统做成 MCP 工具
3. 建立成本预算，超了就降级或换本地模型

### 什么时候换 Claude Code

- 深度用 Anthropic 生态（Claude 官方 Skills、插件、Agent 市场）
- 长期在纯终端环境（Vim / Emacs / ssh）工作，且不想引入 Cline 的 CLI
- 任务高度脚本化，默认放行、靠 git 回退，不逐条审核

Cline 现在也有 CLI 和 SDK，所以"终端环境"已经不是 Cline 的硬边界，更精确的说法是看生态偏好与审核强度。

### 什么时候不必上 Cline

- 纯代码补全场景，用 Copilot 更轻
- 单点问答（"这段代码什么意思"），直接问 Claude Desktop 或 ChatGPT
- 不想审核任何变更——Cline 的价值在人介入审核

## 延伸阅读

- [Cline 官方文档](https://docs.cline.bot/)
- [Cline Discord](https://discord.gg/cline)
- [Model Context Protocol (MCP)](https://github.com/modelcontextprotocol)
- [Anthropic Computer Use 文档](https://docs.anthropic.com/en/docs/build-with-claude/computer-use)