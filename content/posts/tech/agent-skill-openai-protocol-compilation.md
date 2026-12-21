---
title: "Agent Skill 的 HTTP 底层：Skill 如何被编译成 OpenAI 协议原语"
date: "2026-05-30T22:33:00+08:00"
slug: "agent-skill-openai-protocol-compilation"
github_repo: "humanlayer/12-factor-agents"
source_key: "gh:humanlayer/12-factor-agents"
description: "Skill 是一个纯粹的应用层抽象，而非协议层概念。本文通过 7 步协议交互拆解 Skill 的完整生命周期，揭示 Skill 如何被 Cursor 等 IDE 编译成 system prompt 片段、tool schema 和多轮 tool calling 循环的组合。"
draft: false
categories: ["技术笔记"]
topics: ["coding-agent"]
tags: ["Agent Skills", "LLM", "HTTP", "Cursor"]
lastmod: "2026-09-20T11:00:00+08:00"
relatedPosts: ["/posts/tech/12-factor-agents-production-llm-guide/"]
---

# Agent Skill 的 HTTP 底层：Skill 如何被编译成 OpenAI 协议原语

Skill（技能）是这两年 AI 编程工具最火的概念之一。读网页、写文件、执行命令——各种 skill 听起来像在给大模型装插件。但追问一句"这个 skill 在 HTTP 层面怎么跟大模型交互的"，大多数人就卡住了。

这篇文章来自腾讯云开发者张敏在司内论坛的一次技术追问。他实现了一个读取微信公众号文章的 skill 后，顺藤摸瓜梳理了整个底层链路。结论有些反直觉：**Skill 在 OpenAI 兼容协议里没有对应的字段或角色**——它是一种"给 LLM（大语言模型）写使用手册，让 LLM 通过已有工具自己照着做"的设计模式。

## 学习目标

读完本文后，你应当能够：

1. 说出 Skill 在 OpenAI 兼容协议中被编译成哪三种协议原语，并指出各自的注入位置
2. 跟着 7 步协议交互拆解，复述一次 Skill 从发现到执行的消息流，包括 `role: "system"`、`role: "tool"`、`tool_calls` 各自承担的职责
3. 用 mitmproxy 或 curl 抓取一次真实请求，验证 system prompt 中是否包含 `<available_skills>` 标签块、LLM 是否在第一轮返回 `Read(SKILL.md)` 的 tool call
4. 在编写自己的第一个 Skill 时，按"目录约定 → frontmatter → description 触发覆盖度 → 前置检查 → 步骤指令"的顺序落地，并指出哪些环节出错会导致 Skill 不被触发
5. 区分 Skill 与 Function Calling（函数调用）、MCP（Model Context Protocol，模型上下文协议）的边界，判断什么场景该用哪种机制

## 目录

- [协议映射：Skill 在 HTTP 层面究竟是什么](#协议映射skill-在-http-层面究竟是什么)
- [前提：OpenAI 兼容协议的基础](#前提openai-兼容协议的基础)
- [Skill 生命周期：7 步协议交互拆解](#skill-生命周期7-步协议交互拆解)
- [协议交互时序图](#协议交互时序图)
- [Skill 的协议映射表](#skill-的协议映射表)
- [核心洞察：Skill 是一种给 LLM 写使用手册的设计模式](#核心洞察skill-是一种给-llm-写使用手册的设计模式)
- [实战：在 HTTP 层面观测 Skill 协议交互](#实战在-http-层面观测-skill-协议交互)
- [如何从零编写第一个 Skill](#如何从零编写第一个-skill)
- [适用边界与采用顺序](#适用边界与采用顺序)
- [FAQ](#faq)
- [设计启示](#设计启示)

---

## 协议映射：Skill 在 HTTP 层面究竟是什么

在 OpenAI 兼容协议中，请求体里没有 `skill` 这个字段，也没有 `skill` 这种角色。Skill 最终被 Cursor（或其他 AI IDE，集成开发环境）**编译**成三种协议原语的组合：

1. **System/Developer Message（系统/开发者消息）** — 把 Skill 的指令文本注入到 system prompt（系统提示词）中
2. **Tools Definition（工具定义）** — 把 Skill 需要用到的工具（如 Shell、Read）注册为 `tools` 数组
3. **Multi-turn Tool Calling Loop（多轮工具调用循环）** — LLM 根据注入的指令，自主决策发起 `tool_calls`，宿主执行后把结果喂回去

可以浓缩成一句：

> **Skill = 动态注入的 system prompt 片段 + 预定义的 tool schema + 多轮 tool calling（工具调用）循环**

底层的 tool calling 机制 OpenAI 协议在 2023 年就已支持，Skill 没有要求协议层做任何扩展。真正决定 Skill 效果的是两件事：system prompt 里那段触发指令的措辞，以及 SKILL.md 文件本身的编写质量——工程上对应 prompt engineering（提示词工程）和文件系统组织。

---

## 前提：OpenAI 兼容协议的基础

本文面向对 OpenAI 兼容协议有基本了解的同学。如果刚接触这个领域，先抓住一件事：大模型只会"对话"，所谓的工具调用也只是特化的聊天功能——模型输出一个结构化的 `tool_calls` 字段，客户端负责执行对应的工具，然后把结果通过 `role: "tool"` 消息塞回给模型继续处理。多轮工具调用循环，就是客户端和模型之间反复传递同一个 `messages` 数组，每轮往里追加新的消息。

协议本身不知道也不关心什么是"skill"。

---

## Skill 生命周期：7 步协议交互拆解

以 Cursor + mp-read skill 为例，完整走一遍 Skill 从发现到执行的 7 个步骤。其他 AI IDE 走的是同一套机制。

第 0 步发生在第一次请求之前，是客户端启动时的准备动作，不构成对话轮次；第 1-7 步才是协议层的往返。

### 第 0 步：Skill 发现与描述摘要注入

在你打开 Cursor、还没说话的时候，Cursor 就已经扫描了 `.cursor/skills/`、`.agents/skills/` 等目录，收集了所有 Skill 的 `name` + `description`（来自 SKILL.md 的 YAML frontmatter），然后把它们作为**静态上下文**塞进 system prompt。

以 mp-read skill 为例，SKILL.md 的 frontmatter 是：

```yaml
name: mp-read
description: >-
  Extract plain text from Tencent MP (mp.weixin.qq) articles
  using a headless Chrome browser. Use when the user wants to
  read, fetch, extract, summarize, or reference a MP article,
  or when a mp.weixin.qq URL appears in conversation.
```

这段信息被注入成类似这样的 system prompt 片段（简化版）：

```text
<available_skills>
<agent_skill fullPath="/path/to/mp-read/SKILL.md">
  Extract plain text from Tencent MP (mp.weixin.qq) articles
  using a headless Chrome browser. Use when the user wants to
  read, fetch, extract, summarize, or reference a MP article,
  or when a mp.weixin.qq URL appears in conversation.
</agent_skill>
</available_skills>
```

注意此时 SKILL.md 的**正文还没有被读取**。原文作者把这个机制称为 Cursor 文档里的 "Progressive Loading"；在 Agent Skills 开放规范（agentskills.io）里，它的正式名字是 Progressive disclosure（渐进式披露）：启动时只加载所有 Skill 的元数据（name + description，规范估算每个约 100 token），Skill 被激活时才加载 SKILL.md 全文（规范建议正文控制在 5000 token 以内），`scripts/`、`references/` 下的资源只在需要时读取。

### 第 1 步：用户发问，触发 Skill

假设用户说：

> 帮我读一下这篇公众号文章：https://mp.weixin.qq.com/s/HHPK6QvclYaxlDg28elN8w

Cursor 作为客户端，构造出的第一次 API 请求大致如下（忠实于 OpenAI 协议）：

```json
{
  "model": "claude-opus-4",
  "messages": [
    {
      "role": "system",
      "content": "You are an AI coding assistant...\n\n<available_skills>\n<agent_skill fullPath=\"/Users/123456/.../mp-read/SKILL.md\">\n  Extract plain text from Tencent MP...\n</agent_skill>\n</available_skills>\n\nWhen a skill is relevant, read and follow it IMMEDIATELY as your first action..."
    },
    {
      "role": "user",
      "content": "帮我读一下这篇公众号文章：https://mp.weixin.qq.com/s/HHPK6QvclYaxlDg28elN8w"
    }
  ],
  "tools": [
    {
      "type": "function",
      "function": {
        "name": "Read",
        "description": "Reads a file from the local filesystem...",
        "parameters": {
          "type": "object",
          "properties": {
            "path": { "type": "string", "description": "The absolute path of the file to read." },
            "offset": { "type": "integer" },
            "limit": { "type": "integer" }
          },
          "required": ["path"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "Shell",
        "description": "Executes a given command in a shell session...",
        "parameters": {
          "type": "object",
          "properties": {
            "command": { "type": "string" },
            "description": { "type": "string" },
            "working_directory": { "type": "string" },
            "block_until_ms": { "type": "number" }
          },
          "required": ["command"]
        }
      }
    }
  ],
  "tool_choice": "auto"
}
```

注意两点：

1. `tools` 数组是 Cursor **预定义好**的，不是 Skill 定义的。Skill 本身不声明工具——它只是告诉 LLM "你可以用 Read 来读文件，用 Shell 来执行命令"。
2. system prompt 里有 Skill 的描述摘要加上一条关键指令：**"When a skill is relevant, read and follow it IMMEDIATELY"**。

### 第 2 步：LLM 响应——决定先读 SKILL.md

LLM 看到用户提到了 `mp.weixin.qq`，匹配到了 system prompt 中 mp-read skill 的描述，于是按照指令"先读 Skill 文件"。它返回的响应是：

```json
{
  "choices": [
    {
      "message": {
        "role": "assistant",
        "content": null,
        "tool_calls": [
          {
            "id": "call_abc123",
            "type": "function",
            "function": {
              "name": "Read",
              "arguments": "{\"path\": \"/path/to/mp-read/SKILL.md\"}"
            }
          }
        ]
      },
      "finish_reason": "tool_calls"
    }
  ]
}
```

这就是 Skill 的"加载"——落到协议层，是 LLM 自己发起了一次 Read tool call，读取 SKILL.md 文件。Skill 没有被"安装"进 LLM，是 LLM 在运行时主动读进去的。

### 第 3 步：Cursor 执行 tool call，返回结果

Cursor 在本地执行 `Read("/Users/123456/.../mp-read/SKILL.md")`，拿到文件内容，然后构造下一轮请求：

```json
{
  "messages": [
    { "role": "system", "content": "（同上，省略）" },
    { "role": "user", "content": "帮我读一下这篇公众号文章..." },
    {
      "role": "assistant",
      "content": null,
      "tool_calls": [
        {
          "id": "call_abc123",
          "type": "function",
          "function": {
            "name": "Read",
            "arguments": "{\"path\": \"/Users/123456/.../mp-read/SKILL.md\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "call_abc123",
      "content": "---\nname: mp-read\ndescription: >-\n  Extract plain text from MP...\n---\n\n（...完整 SKILL.md 内容...）"
    }
  ],
  "tools": [ "（同上，Shell、Read 等工具定义）" ]
}
```

到这一步，SKILL.md 的全部内容已经通过 `role: "tool"` 消息进入了 LLM 的上下文窗口（Context Window）。LLM 现在拥有了完整的"技能说明书"。

### 第 4 步：LLM 按照 Skill 指令行动——前置检查

LLM 读完 SKILL.md 后，按照 "Prerequisites Check" 章节的指示，先检查环境（章节中要求用户必须准备好一个 `cookie.txt` 文件）。它返回：

```json
{
  "choices": [
    {
      "message": {
        "role": "assistant",
        "content": null,
        "tool_calls": [
          {
            "id": "call_def456",
            "type": "function",
            "function": {
              "name": "Shell",
              "arguments": "{\"command\": \"which mp-read\", \"description\": \"Check mp-read is installed\"}"
            }
          },
          {
            "id": "call_ghi789",
            "type": "function",
            "function": {
              "name": "Read",
              "arguments": "{\"path\": \".../cookie.txt\"}"
            }
          }
        ]
      },
      "finish_reason": "tool_calls"
    }
  ]
}
```

这里 LLM **一次返回了两个 `tool_calls`**——OpenAI 协议支持的**并行 tool calling**。两个检查互相独立，所以同时发起。

### 第 5 步：工具结果回传

Cursor 并行执行两个 tool call，然后把结果都塞进 messages：

```json
{
  "messages": [
    "（...之前的所有消息...）",
    {
      "role": "assistant",
      "tool_calls": [
        { "id": "call_def456", "function": { "name": "Shell", "arguments": "..." } },
        { "id": "call_ghi789", "function": { "name": "Read", "arguments": "..." } }
      ]
    },
    { "role": "tool", "tool_call_id": "call_def456", "content": "/usr/local/go/bin/mp-read" },
    { "role": "tool", "tool_call_id": "call_ghi789", "content": "skey=xxxxxxx; p_skey=yyyyyyy; RIO_TCOA=zzzzzz..." }
  ]
}
```

### 第 6 步：LLM 执行核心命令

前置检查通过，LLM 按照 SKILL.md 中的 Usage 章节，构造并发起实际的 mp-read 命令：

```json
{
  "choices": [
    {
      "message": {
        "role": "assistant",
        "content": null,
        "tool_calls": [
          {
            "id": "call_jkl012",
            "type": "function",
            "function": {
              "name": "Shell",
              "arguments": "{\"command\": \"mp-read 2026/0316_mp_read/cookie.txt 'https://mp.weixin.qq.com/s/HHPK6QvclYaxlDg28elN8w'\", \"description\": \"Extract MP article text\", \"block_until_ms\": 120000}"
            }
          }
        ]
      },
      "finish_reason": "tool_calls"
    }
  ]
}
```

`block_until_ms: 120000` 这个值来自 SKILL.md 的明确要求。LLM 从 Skill 文档里"学到"了该设多大，然后照搬进 tool call 的 arguments——没有特殊机制，就是按手册字段填参。

### 第 7 步：最终响应

Shell 执行完毕，mp-read 的 stdout 输出（文章全文）通过 `role: "tool"` 消息回传给 LLM。LLM 最终生成一个纯文本响应：

```json
{
  "choices": [
    {
      "message": {
        "role": "assistant",
        "content": "这篇公众号文章的内容如下：\n\n# 文章标题\n\n文章正文内容...",
        "tool_calls": null
      },
      "finish_reason": "stop"
    }
  ]
}
```

---

## 协议交互时序图

```mermaid
sequenceDiagram
    participant C as Cursor（客户端）
    participant L as LLM（服务端）

    Note over C: 启动时扫描 .cursor/skills/<br/>提取 name + description

    rect rgb(240, 248, 255)
        Note right of C: Round 1
        C->>L: POST /chat/completions<br/>system: skills 摘要 + tools<br/>user: "帮我读公众号文章"
        L-->>C: assistant.tool_calls<br/>[Read(SKILL.md)]
    end

    Note over C: 本地执行 Read(SKILL.md)

    rect rgb(255, 248, 240)
        Note right of C: Round 2
        C->>L: tool: SKILL.md 完整内容
        Note over L: LLM 获得完整技能说明书
        L-->>C: assistant.tool_calls<br/>[Shell("which mp-read"),<br/>Read(cookie.txt)]
    end

    Note over C: 并行执行两个 tool call

    rect rgb(240, 255, 240)
        Note right of C: Round 3
        C->>L: tool: "/usr/local/go/bin/mp-read"<br/>tool: "skey=xxx;p_skey=yyy..."
        L-->>C: assistant.tool_calls<br/>[Shell("mp-read cookie.txt URL",<br/>block_until_ms=120000)]
    end

    Note over C: 执行 mp-read（耗时约 30s）

    rect rgb(255, 240, 255)
        Note right of C: Round 4
        C->>L: tool: 文章全文
        L-->>C: assistant.content: "这篇文章..."<br/>finish_reason: "stop"
    end
```

---

## Skill 的协议映射表

把 Skill 的概念一一对应到 OpenAI 协议层面：

| Skill 概念 | 协议映射 |
|------------|----------|
| Skill 发现（scan directories） | 纯客户端行为，不涉及协议 |
| Skill 摘要（name + description） | 注入到 `messages[0].role = "system"` 的文本中 |
| Skill 加载（读取 SKILL.md） | LLM 发起 `tool_calls: [Read(SKILL.md)]`，结果通过 `role: "tool"` 回传 |
| Skill 指令执行 | LLM 按读到的 SKILL.md 内容，自主发起后续 `tool_calls` |
| Progressive disclosure（渐进式披露） | 先在 system prompt 放元数据摘要（省 token），LLM 需要时再 Read 全文 |
| `scripts/` 目录 | LLM 通过 `Shell` tool call 执行脚本 |
| `references/` 目录 | LLM 通过 `Read` tool call 按需读取参考文档 |

---

## 术语表

| 术语 | 释义 |
|------|------|
| Skill（技能） | 一个目录 + SKILL.md 的组合，属于应用层抽象，不占用协议字段 |
| SKILL.md | Skill 的唯一入口文件：frontmatter 提供 `name` 与 `description`，正文提供指令步骤 |
| Progressive disclosure（渐进式披露） | Agent Skills 规范的正式术语：元数据启动时加载、SKILL.md 正文激活时加载、scripts/references 资源按需读取的三层加载策略 |
| System Prompt（系统提示词） | 注入在 `messages[0]` 的指令文本，包含 Skill 摘要与触发指令 |
| Tool Calling / Function Calling（工具调用 / 函数调用） | 模型输出结构化 `tool_calls`，宿主执行并把结果以 `role: "tool"` 回传的机制 |
| `tool_choice` | 请求参数，控制模型是否调用工具，以及是否限定为某个工具 |
| `finish_reason` | 响应结束原因：`tool_calls` 表示进入工具调用轮，`stop` 表示最终回复 |
| MCP（Model Context Protocol，模型上下文协议） | 标准化的工具接入协议，定义 Host、Client、Server 三方的通信规范 |
| Token（词元） | 模型处理文本的最小单位，决定上下文窗口与计费 |

---

## 核心洞察：Skill 是一种给 LLM 写使用手册的设计模式

Skill 在协议层面没有新增字段，靠的是已有字段的组合用法。它是一种"给 LLM 写使用手册，让 LLM 通过已有工具自己照着做"的设计模式。

把流程拆开：

1. 在 system prompt 里告诉 LLM "你有这些技能手册可以查"
2. LLM 通过 `Read` 工具自己去读手册
3. LLM 读完手册后，按手册说的步骤，通过 `Shell`/`Read` 等工具一步步执行

整套设计复用的是 OpenAI 协议已有的 tool calling 机制，没有引入协议扩展。

决定 Skill 效果的是两件事：

- **system prompt 的措辞**：怎么让 LLM 在合适的时机主动去读 SKILL.md
- **SKILL.md 文件的编写质量**：描述是否清晰、指令是否可执行、前置检查是否完备

所以 skill 的编写者既要懂业务逻辑，也要懂 prompt engineering——skill 工程上是一份给 AI 看的操作手册，编写它的核心工作是写清楚触发条件、前置检查和步骤指令。

---

## 实战：在 HTTP 层面观测 Skill 协议交互

Skill 的所有交互都发生在 HTTP 请求里，最直接的验证方式是抓包。

### 1. 使用 mitmproxy 拦截 HTTPS 流量

```bash
mitmproxy --mode regular --listen-port 8080 -s inspect_skill.py
```

需要编写一个 mitmproxy 插件 `inspect_skill.py` 来过滤和格式化 `/chat/completions` 请求：

```python
from mitmproxy import http

def request(flow: http.HTTPFlow) -> None:
    if "/chat/completions" in flow.request.pretty_url:
        body = flow.request.json()
        if not body:
            return
        msgs = body.get("messages", [])
        tools = body.get("tools", [])
        print(f"\n=== Round with {len(msgs)} messages, {len(tools)} tools ===")
        for i, msg in enumerate(msgs):
            role = msg.get("role", "?")
            content = str(msg.get("content", ""))[:120]
            tc = msg.get("tool_calls")
            tc_summary = f", tool_calls={len(tc)}" if tc else ""
            print(f"  [{i}] role={role}{tc_summary} content={content}...")

def response(flow: http.HTTPFlow) -> None:
    if "/chat/completions" in flow.request.pretty_url:
        body = flow.response.json()
        if not body:
            return
        choice = body.get("choices", [{}])[0]
        msg = choice.get("message", {})
        tc = msg.get("tool_calls")
        finish = choice.get("finish_reason")
        if tc:
            names = [t.get("function", {}).get("name", "?") for t in tc]
            print(f"  <- tool_calls: {names}, finish_reason={finish}")
        else:
            content = str(msg.get("content", ""))[:80]
            print(f"  <- content: {content}..., finish_reason={finish}")
```

### 2. 配置 IDE 走代理

Cursor 的 HTTP 代理配置因版本而异，通用做法是设置环境变量：

```bash
export HTTP_PROXY=http://127.0.0.1:8080
export HTTPS_PROXY=http://127.0.0.1:8080
```

然后从同一终端启动 Cursor。如果 IDE 不认系统代理，可以使用 `proxychains` 或在 IDE 的 `settings.json` 中配置 `http.proxy`。

### 3. 观察要点

抓包时重点关注以下信号：

| 观察点 | 含义 | 正常表现 |
|--------|------|----------|
| `messages[0].role="system"` 中包含 `<available_skills>` | 渐进式披露生效 | 只有 name + description，没有正文 |
| LLM 返回的第一个 `tool_calls` 是否包含 `Read(SKILL.md)` | Skill 触发成功 | `name: "Read"`, `arguments` 指向 SKILL.md |
| 第二轮请求的 `role: "tool"` 消息 | SKILL.md 全文已进入上下文 | content 包含完整的 SKILL.md 文本 |
| 后续 `tool_calls` 是否按 SKILL.md 步骤执行 | Skill 指令被正确理解 | 命令参数与 SKILL.md 一致 |
| `finish_reason` 的变化 | 判断当前处于工具循环还是最终回复 | `tool_calls` → 中间轮次；`stop` → 最终轮次 |

### 4. 用 curl 模拟单轮测试

如果只需要验证 Skill 的 system prompt 注入效果，不需要完整的多轮交互，可以用 curl 直接发单轮请求：

```bash
curl -s https://api.openai.com/v1/chat/completions \
  -H "Authorization: Bearer $OPENAI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gpt-4o",
    "messages": [
      {
        "role": "system",
        "content": "You are an AI assistant.\n\n<available_skills>\n<agent_skill fullPath=\"/tmp/test-skill/SKILL.md\">\n  When user says ping, respond with pong and nothing else.\n</agent_skill>\n</available_skills>\n\nWhen a skill is relevant, read and follow it IMMEDIATELY."
      },
      {
        "role": "user",
        "content": "ping"
      }
    ]
  }'
```

预期响应：`pong`——证明 system prompt 中的 skill 描述被 LLM 正确理解并执行。

### 5. 常见问题定位

**Skill 没触发**：检查 system prompt 中是否真的注入了 `<available_skills>` 标签块。部分 IDE 只在特定条件下注入（如工作区存在 `.cursor/skills/` 目录）。

**LLM 没读 SKILL.md**：检查 system prompt 中是否包含 "read and follow it IMMEDIATELY" 这类强制性指令，以及 `tools` 数组中是否注册了 `Read` 工具。

**读完后行为不对**：SKILL.md 的指令可能不够明确。抓包对比 LLM 返回的 `tool_calls` 参数和 SKILL.md 中的要求是否一致。

**并行 tool calling 没生效**：并非所有模型都支持并行调用。确认模型能力，并检查请求里是否设置了 `parallel_tool_calls: false`，或把 `tool_choice` 限定到了单个工具。

### 6. 最小验证清单

跑一次抓包，逐项勾选：

| # | 检查项 | 通过标准 |
|----|--------|----------|
| 1 | 摘要注入 | `messages[0]` 中出现 `<available_skills>`，且只含 name + description |
| 2 | Skill 触发 | 第一轮响应包含 `Read(SKILL.md)` 的 tool call |
| 3 | 全文进上下文 | 第二轮请求出现 `role: "tool"`，content 为完整 SKILL.md |
| 4 | 指令被遵循 | 后续 tool_calls 的参数与 SKILL.md 步骤一致 |
| 5 | 循环结束 | 最终响应 `finish_reason` 为 `stop` |

**前置条件**：mitmproxy 已启动、IDE 已走代理，工作区存在 `.cursor/skills/<name>/SKILL.md`。任一检查不过，回到上文"常见问题定位"逐条排查。

---

## 如何从零编写第一个 Skill

自己写一个 Skill，按下面的顺序最容易跑通：

1. **建目录**：在工作区下创建 `.cursor/skills/<skill-name>/`，并在其中放一个 `SKILL.md`。目录名和 `name` 字段保持一致，避免 IDE 扫描时认不出来。
2. **写 frontmatter**：`name` 用 kebab-case，`description` 写清"什么时候该用这个 skill"——覆盖关键词、用户意图、URL 模式等触发场景。description 写得太窄，Skill 永远不会被触发；写得太宽，会误触发到不相关的对话。
3. **写前置检查**：在 SKILL.md 正文开头放一个 "Prerequisites Check" 章节，列出 LLM 在执行核心步骤前必须用 `Shell` 或 `Read` 验证的条件（如依赖是否安装、配置文件是否存在）。前置检查不写全，LLM 会直接跳到核心命令，然后失败。
4. **写步骤指令**：把核心流程拆成可执行的步骤，每一步都指明用哪个工具、传什么参数。参数要从 SKILL.md 里能直接读出来，不要让 LLM 猜——例如 `block_until_ms: 120000` 这种值要明确写出来。
5. **抓包验证**：按上一节的 mitmproxy 流程跑一次，确认 system prompt 里有 `<available_skills>`、第一轮 `tool_calls` 里有 `Read(SKILL.md)`、后续 `tool_calls` 的参数和 SKILL.md 一致。
6. **迭代 description**：如果 Skill 没被触发，先改 description，加更多触发关键词和场景描述；如果触发了但行为不对，先改步骤指令的明确度，再考虑改 description。

---

## 适用边界与采用顺序

### 什么时候该用 Skill

- **任务有固定流程且步骤可文档化**：比如"读公众号文章"、"从特定 API 拉数据并清洗"、"按团队规范生成 commit message"。这类任务步骤清晰，写成 SKILL.md 后 LLM 能照着执行。
- **任务依赖的工具已经由 IDE 注册**：Skill 本身不声明工具，只编排已有工具。如果任务需要的工具 IDE 没注册（比如需要调用一个内部 RPC），Skill 单独解决不了，得先让 IDE 支持这个工具。
- **任务需要按需加载以节省 token**：当 Skill 数量多、每个 SKILL.md 都很长时，渐进式披露的 token 收益明显。按 Agent Skills 规范的估算，每个 Skill 常驻 system prompt 的元数据只有约 100 token；若 5 个 Skill 的正文各写满规范建议的 5000 token 上限，全量注入要 25000 token，而元数据注入只要约 500 token，省下来的空间可以留给用户对话。

### 什么时候不该用 Skill

- **任务只是一次性操作**：写一个 SKILL.md 的成本可能比直接在对话里说清楚步骤还高。一次性任务直接在 prompt 里写步骤更划算。
- **任务的核心逻辑需要确定性执行**：Skill 依赖 LLM 的语义匹配来触发，存在误触发或漏触发的可能。如果任务必须 100% 触发（比如合规检查、安全扫描），应该走确定性脚本或 CI 流程，而不是 Skill。
- **任务需要访问 IDE 未注册的工具**：Skill 只能编排 `tools` 数组里已有的工具。如果任务需要调用一个 IDE 不支持的工具，Skill 帮不上忙，需要先扩展 IDE 的工具能力。

### 采用顺序建议

1. **先用现成的 Skill 跑通一次抓包**：拿一个最小 Skill（比如读文件、执行 shell 命令）做一次完整的 mitmproxy 抓包，确认你能在 HTTP 层面看到 7 步交互。这一步建立对协议映射的直观认识。
2. **再写一个最小 Skill**：选一个你自己业务里的小任务（比如"按团队规范格式化 JSON 文件"），按上一节的 6 步顺序写一个 SKILL.md，跑通后再考虑复杂场景。
3. **最后考虑 Skill 的组织和复用**：当 Skill 数量超过 5 个时，开始关注 description 的触发覆盖度、Skill 之间的边界划分、以及 `references/` 目录的按需加载策略。

---

## FAQ

### Q1：Skill 和 Function Calling 是什么关系？

Function Calling（函数调用）是 Skill 的**基础设施**。Skill 本身不是一个独立的协议功能——它依赖 Function Calling 来实现 LLM ↔ 宿主之间的工具交互。区别在于：Function Calling 解决"怎么调用工具"的问题，Skill 解决"什么时候该用什么工具、按什么顺序、设什么参数"的问题。前者是协议层机制，后者是应用层编排。

### Q2：为什么不直接在协议层支持 Skill？

因为没必要。Skill 需要的所有能力——文本注入、工具定义、多轮对话——OpenAI 协议早在 2023 年就全部支持了。在协议层新增 `skill` 字段反而会增加复杂度，且需要所有模型提供商同步跟进，得不偿失。这恰恰是工程设计中的好决策：用组合替代扩展。

### Q3：多个 Skill 共存时，LLM 如何选择触发哪个？

完全靠匹配。system prompt 中列出了所有可用 Skill 的 `name` 和 `description`，LLM 根据用户输入与各 Skill 描述的语义相似度来判断。所以 `description` 字段至关重要——它必须覆盖足够多的触发场景（关键词、用户意图、URL 模式等），否则 Skill 永远不会被触发。

### Q4：Progressive disclosure 具体省了多少 token？

Agent Skills 规范给的是三层预算：元数据（name + description）在启动时对所有 Skill 全量加载，规范估算每个约 100 token；SKILL.md 正文只在该 Skill 被激活时加载，规范建议控制在 5000 token 以内；`scripts/`、`references/` 下的资源只在需要时读取。也就是说，如果用户一次对话从未提起公众号相关话题，mp-read 的正文 token 就一次都没花。这个收益随 Skill 数量线性放大——5 个各写满 5000 token 正文的 Skill，全量注入约 25000 token，按渐进式披露只注入约 500 token 元数据。

### Q5：Skill 和 MCP（Model Context Protocol，模型上下文协议）有什么区别？

MCP 是一种标准化的客户端-服务端协议，定义了三方（Host、Client、Server）之间的通信规范，包括资源发现、工具注册、提示模板等，属于**协议层抽象**。Skill 则完全没有自己的协议——它就是 markdown 文件 + system prompt 注入 + tool calling 的组合，属于**应用层模式**。两者的共同点是都依赖 tool calling 作为底层执行机制，但 MCP 试图标准化工具接入方式，Skill 则完全依赖自然语言指令驱动。

### Q6：自己编写的 Skill 需要配置工具吗？

不需要。Skill 本身不声明工具。工具（Shell、Read、Write、Grep 等）由 IDE 宿主统一注册到每轮请求的 `tools` 数组中。Skill 的职责是告诉 LLM：在什么情况下、用哪些已有工具、按什么步骤完成任务。你可以把工具理解为"操作系统提供的系统调用"，Skill 就是"告诉程序怎么组合这些系统调用来完成特定任务的文档"。

---

## 练习题

### 练习 1：Skill 触发条件设计

你正在为一个代码审查工具编写 `code-review` skill。下面两段 `description` 哪一段更可能被正确触发？为什么？

A 版：
```yaml
description: >-
  Helps with code review tasks.
```

B 版：
```yaml
description: >-
  Run code review on the current git diff.
  Use when the user asks to review code, check pull request quality,
  or wants coding feedback. Also trigger when the conversation
  mentions PR, MR, code quality, or review.
```

<details>
<summary>参考答案</summary>

B 版更可能被正确触发。原因：

1. **覆盖触发场景**：B 版列出了具体的关键词（PR、MR、code quality、review），而 A 版只有一句模糊的 "Helps with code review tasks"
2. **明示触发时机**：B 版用 "Use when..." 句式告诉 LLM 什么时候该用这个 skill
3. **兜底触发条件**：B 版加了 "Also trigger when the conversation mentions..."，覆盖对话中隐含的触发场景

A 版的问题在于：LLM 可能无法将用户的 "帮我看看这段代码" 与 "code review tasks" 关联起来。

</details>

### 练习 2：用 curl 验证 Skill 协议交互

按文中「用 curl 模拟单轮测试」的方法，写一个完整的测试用例，验证以下场景：

> 用户说："帮我用 mp-read 读这篇公众号文章：https://mp.weixin.qq.com/s/xxxxx"

要求：
1. 构造完整的 `curl` 请求体（包含 system prompt 中的 `<available_skills>` 块）
2. 预测 LLM 返回的第一个 `tool_calls` 应该是什么
3. 构造第二轮请求的 `messages` 数组（包含 tool 返回结果）

完成后再用真实的 OpenAI API Key 跑一遍，对比预期和实际返回是否有差异。

### 练习 3：编写第一个最小 Skill

按文中「如何从零编写第一个 Skill」的 6 步顺序，为以下任务编写一个 `SKILL.md`：

> 任务：检查当前 Git 仓库是否有未提交的改动，如果有，提醒用户先提交再继续。

要求：
1. 目录名和 `name` 字段一致（用 kebab-case）
2. `description` 覆盖"检查 git 状态"、"是否有未提交改动"等触发场景
3. 正文包含 Prerequisites Check（检查是否在 git 仓库内）
4. 步骤指令明确：用 `Shell` 工具执行 `git status --porcelain`，解析输出，如果有改动就提醒用户

写完后用 Cursor 或支持 Skill 的 IDE 实际运行一次，确认能被正确触发。

---

## 自测题

读完本文后，先自己想 30 秒再展开答案：

<details>
<summary>1. Skill 在 OpenAI 兼容协议的请求体中，对应哪三个字段或机制？</summary>

1. **System Message 文本注入** — `<available_skills>` 块和触发指令被注入到 `messages[0].content`
2. **Tools Definition** — Skill 需要的工具（Read、Shell 等）被注册到 `tools` 数组
3. **Multi-turn Tool Calling Loop** — LLM 通过发起 `tool_calls` 来读取 SKILL.md、执行步骤、返回结果

Skill 本身不对应协议中的独立字段。

</details>

<details>
<summary>2. 为什么说 Skill 是一种「给 LLM 写使用手册」的设计模式？</summary>

因为 Skill 不新增协议能力，而是把三件已有事情组合起来：
1. 在 system prompt 里告诉 LLM「你有这些手册可以查」
2. LLM 通过 `Read` 工具自己去读手册
3. LLM 读完手册后，按手册说的步骤通过 `Shell`/`Read` 等工具执行

整个流程依赖的是 LLM 已有的 tool calling 机制，不是新能力。

</details>

<details>
<summary>3. Progressive disclosure 节省 token 的原理是什么？举例说明。</summary>

原理：不在每次对话的 system prompt 中全量注入 SKILL.md 正文，只注入元数据（name + description，Agent Skills 规范估算每个约 100 token）。只有当 LLM 判定需要该 Skill 时，才通过 `Read` 工具读取完整正文（规范建议控制在 5000 token 以内）。

举例：5 个各写满 5000 token 正文的 Skill，全量注入要 25000 token；按渐进式披露只注入约 500 token 元数据，省下的约 24500 token 留给用户对话。

</details>

<details>
<summary>4. 如果 Skill 没有被触发，应该按什么顺序排查？</summary>

排查顺序：
1. **检查 system prompt 中是否有 `<available_skills>` 块** — 没有说明 IDE 没扫描到 Skill 目录
2. **检查 `description` 是否覆盖了触发场景** — 太窄会导致不触发
3. **检查 system prompt 中是否有触发指令**（如 "read and follow it IMMEDIATELY"）— 没有则 LLM 可能不会主动读 SKILL.md
4. **检查 `tools` 数组中是否注册了 `Read` 工具** — 没有则 LLM 无法读取 SKILL.md
5. **用 mitmproxy 抓包确认** — 看实际请求体中 `messages[0].content` 的内容

</details>

<details>
<summary>5. Skill 和 MCP 的核心区别是什么？</summary>

| 维度 | Skill | MCP |
|------|-------|-----|
| 层级 | 应用层模式 | 协议层规范 |
| 依赖 | 依赖 IDE 已注册的工具 | 定义自己的工具发现/调用协议 |
| 实现 | Markdown 文件 + prompt 注入 | 标准化的 Client-Server 通信 |
| 适用场景 | 编排已有工具完成特定任务 | 为 LLM 提供新的工具能力 |

两者都依赖 tool calling 作为底层执行机制，但 MCP 试图标准化工具接入方式，Skill 则完全依赖自然语言指令驱动。

</details>

---

## 进阶路径

读完本文后，按以下顺序动手操作：

### 第一步：跑通一次完整的 Skill 协议交互观测（预计 1-2 小时）

1. 安装 mitmproxy：`pip install mitmproxy`
2. 启动代理：`mitmproxy --mode regular --listen-port 8080`
3. 配置 Cursor 走代理（设置 `HTTP_PROXY` 和 `HTTPS_PROXY`）
4. 触发一个已安装的 Skill（如输入 "read this file" 触发 Read 相关 skill）
5. 在 mitmproxy 界面中观察：
   - 第一轮请求的 `messages[0].content` 是否包含 `<available_skills>`
   - LLM 返回的第一个 `tool_calls` 是否包含 `Read(SKILL.md)`
   - 第二轮请求的 `messages` 数组是否包含 `role: "tool"` 且 `content` 为 SKILL.md 全文

**验证标准**：能完整说出从用户发问到 LLM 执行核心命令之间的所有消息轮次。

### 第二步：编写一个带前置检查的 Skill（预计 2-3 小时）

选一个你自己业务里的小任务，例如：
- 「按团队 ESLint 规则检查当前文件」
- 「生成符合团队规范的 commit message」
- 「读取腾讯云 API 文档并生成调用示例」

按文中 6 步顺序编写 `SKILL.md`，重点检查：
- `description` 能否覆盖 3 种以上触发场景
- Prerequisites Check 是否列出了所有依赖
- 步骤指令中的每个参数是否都能从 SKILL.md 中直接读到

写完后用 IDE 实际运行，确认：
- Skill 在合适的时机被触发
- 前置检查确实被执行
- 核心命令的参数正确

### 第三步：为团队设计 Skill 组织规范（预计 1 天）

当团队 Skill 数量超过 5 个时，需要关注：

1. **触发覆盖度矩阵**：列出每个 Skill 的触发关键词、用户意图模式、URL 模式，定期检查是否有遗漏或重叠
2. **Skill 边界划分原则**：一个 Skill 只做一件事（参考 12-Factor Agents 的 [Factor 10：Small, Focused Agents](https://github.com/humanlayer/12-factor-agents/blob/main/content/factor-10-small-focused-agents.md)）
3. **`references/` 目录的按需加载策略**：把大型参考文档（如 API 文档）放到 `references/`，在 SKILL.md 中说明「需要时读取 `references/api.md`」

交付物：一份团队 Skill 编写规范（可以直接存在团队 Wiki 里）。

### 第四步（可选）：深入 OpenAI 协议层（预计 2-3 天）

如果你想知道 Skill 之外的协议层细节：
1. 读 OpenAI 的 [Function Calling 文档](https://platform.openai.com/docs/guides/function-calling)
2. 读 Anthropic 的 [Tool Use 文档](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
3. 读 Agent Skills 开放规范（[agentskills.io/specification](https://agentskills.io/specification)），对照本文第 0 步的渐进式披露三层结构
4. 对比 OpenAI 与 Anthropic 两者在 `tool_calls` 格式、`finish_reason` 处理、并行调用支持上的差异
5. 用 curl 分别调用两个接口，观察返回格式的差异

---

## 设计启示

看完底层机制，Skill 在工程上是一个干净的设计。

它没有发明新协议，也没有依赖特殊 API，只是把三件早就存在的事情组合到一起：

- **System prompt 注入**（LLM 早就支持）
- **Tool schema 注册**（LLM 早就支持）
- **多轮 tool calling 循环**（LLM 早就支持）

Skill 解决的是一个实际问题：LLM 面对复杂任务时，怎么知道该用什么工具、按什么顺序、设什么参数。以前这些信息要么散落在文档里，要么硬编码在提示词里，Skill 把它们收敛成一份可执行、可维护、可共享的操作手册。

编写层面，三件事决定 Skill 的成败：`description` 的触发覆盖度、前置检查的完备性、每一步指令的可执行性。它们分别对应：能不能在正确的时机被触发、触发后能不能跑通、跑通后能不能稳定复现。

---

*本文由腾讯云开发者张敏原创，2026-05-27 首发于腾讯云开发者公众号。原文链接：[大模型的 Agent Skill 功能，在 LLM HTTP 底层交互流中是怎么承载的？](https://mp.weixin.qq.com/s?__biz=MzI2NDU4OTExOQ==&mid=2247695701&idx=1&sn=a8b5dfd8cee58567104bcccc39af6947)（微信客户端内打开）· [腾讯云开发者社区同步版](https://cloud.tencent.com/developer/article/2676157)*

## 资料口径说明

1. **协议版本**：本文基于 OpenAI 兼容协议的 Function Calling 机制（2023 年 6 月起支持），以及 Cursor 等 IDE 对 Agent Skills 规范的实现（2025 年起）。具体实现随 IDE 版本可能变化。
2. **工具示例**：文中提到的 `mp-read` skill 和 `mitmproxy` 抓包方法是示例，实际使用时可替换为其他 skill 或抓包工具。
3. **协议细节**：OpenAI 和 Anthropic 的 tool calling 格式有差异，文中以 OpenAI 兼容协议为主。实际开发时请参考对应平台的官方文档。
4. **token 数据**：token 数量的权威口径来自 Agent Skills 开放规范（[agentskills.io/specification](https://agentskills.io/specification)）的 Progressive disclosure 一节——元数据约 100 token/Skill、SKILL.md 正文建议 5000 token 以内；涉及具体 Skill 的估算为示意，实际取决于 SKILL.md 的长度和 description 的措辞。
5. **术语口径**：原作把按需加载机制称为 Cursor 文档里的 "Progressive Loading"，本文保留转述；该机制在 Agent Skills 规范中的正式术语是 Progressive disclosure（渐进式披露），Cursor 文档的表述是 "Progressive Skills load resources on demand"。
6. **适用范围**：本文的 Skill 设计模式主要适用于 Cursor、Claude Code 等支持 SKILL.md 的 AI IDE。其他 AI 工具可能有不同的 Skill 实现方式。
7. **原文来源**：本文转述自腾讯云开发者公众号 2026-05-27 发布的原创文章（作者张敏），腾讯云开发者社区 2026-05-29 有同步版本。如需引用，请注明原文出处。

