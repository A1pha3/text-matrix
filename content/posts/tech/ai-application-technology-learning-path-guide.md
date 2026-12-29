---
title: "近年 AI 应用技术学习路线：从 LLM、RAG 到 Agent 工程"
date: "2026-04-14T10:30:00+08:00"
slug: "ai-application-technology-learning-path-guide"
github_repo: "anthropics/claude-cookbooks"
source_key: "gh:anthropics/claude-cookbooks"
summary: "一篇面向工程师的 AI 应用技术路线图：先把 LLM、Prompt、RAG、Function Calling 与 MCP 打稳，再进入 Agent、Workflow、Context、Skill 与评估工程。"
description: "系统梳理 LLM、Prompt Engineering、Fine-tuning、RAG、MCP、Agent、Multi-Agent、Workflow Engineering、Context Engineering、Agent Skill、OpenClaw、Harness Engineering 等核心主题，给出从入门到进阶的学习顺序、工程边界、练习题与实战示例。"
draft: false
categories: ["技术笔记"]
topics: ["coding-agent"]
tags: ["LLM", "AI Agent", "Prompt Engineering", "MCP", "RAG"]
---

> **目标读者**：希望系统掌握 AI 应用技术的开发者与工程师
> **前置知识**：掌握至少一门编程语言，了解基本的数据结构和算法
> **预计完成时间**：3 到 6 个月，取决于每周投入时间和已有工程基础

<!-- truncate -->

## 学习目标

读完本文后，你应该能够：

- 画出 AI 应用技术栈的三层核心组成（模型层、应用层、基础设施层）并解释分层的必要性
- 对比 RAG 与 Fine-tuning 的适用边界，能为具体场景选择合适方案
- 解释 MCP 协议解决的本质问题，并说明为什么它需要成为开放标准
- 设计一个包含工具调用的简单 Agent 系统
- 制定一条从课程学习到生产部署的完整迁移路径

---

## 目录

- [前言](#前言)
- [学习路线总览](#学习路线总览)
- [§1 LLM：大语言模型基础](#1-llm大语言模型基础)
- [§2 Prompt Engineering：提示词工程](#2-prompt-engineering提示词工程)
- [§3 Fine-tuning：微调技术](#3-fine-tuning微调技术)
- [§4 RAG：检索增强生成](#4-rag检索增强生成)
- [§5 Function Calling 与 MCP](#5-function-calling-与-mcp)
- [§6 Agent：智能体架构](#6-agent智能体架构)
- [§7 Multi-Agent：多智能体系统](#7-multi-agent多智能体系统)
- [§8 Workflow Engineering：工作流编排](#8-workflow-engineering工作流编排)
- [§9 Context Engineering：上下文工程](#9-context-engineering上下文工程)
- [§10 Agent Skill：智能体技能](#10-agent-skill智能体技能)
- [§11 OpenClaw：开源 AI 助手框架](#11-openclaw开源-ai-助手框架)
- [§12 Harness Engineering：评估工程](#12-harness-engineering评估工程)
- [端到端实战：构建企业知识库问答智能体](#端到端实战构建企业知识库问答智能体)
- [学习路线总结](#学习路线总结)
- [常见问题 FAQ](#常见问题-faq)
- [推荐学习资源](#推荐学习资源)
- [练习](#练习)
- [自测题](#自测题)
- [进阶路径指引](#进阶路径指引)
- [核心术语表](#核心术语表)
- [资料口径说明](#资料口径说明)

---

## 前言

过去几年，AI 应用开发从"会调用一个聊天接口"迅速演化成一套完整工程体系：模型选择、提示词、检索、工具调用、上下文管理、工作流、智能体、评估集。任何一环薄弱，最终产品都会在稳定性、成本或可维护性上出问题。

这篇文章把近年最常见的 AI 应用技术主题串成一条学习路线。它适合两类读者：一类是想从零建立系统认知的开发者，另一类是已经做过 Prompt、RAG 或 Agent 项目，但希望补齐工程全貌的人。

读完这篇文章，你能建立 AI 应用技术的系统认知框架，理解每个技术的核心原理与适用边界，拿到一条从理论到实践的学习顺序。正文给足了可直接复用的代码示例，每个主题末尾还配了练习题与自测检查清单。

**本文定位**：这是一篇技术路线图，不是单点深度教程。每个主题都会交代核心概念、为什么需要它、适用边界和最小实践；真正进入生产系统时，还需要结合具体模型、数据、权限、安全和成本约束继续细化。

---

## 学习路线总览

这条路线可以拆成三种阅读深度。初学者先拿到概念地图，有经验的开发者重点看实现取舍，架构师和团队负责人则更应该关注边界、评估和治理。

| 路径 | 目标人群 | 核心问题 | 难度范围 |
| ---- | ---- | ---- | ---- |
| 入门路径 | AI 初学者 | 这个技术是什么？ | ⭐ 到 ⭐⭐ |
| 进阶路径 | 有经验的开发者 | 这个怎么实现？ | ⭐⭐ 到 ⭐⭐⭐ |
| 专家路径 | 架构师与团队负责人 | 为什么这样设计？ | ⭐⭐⭐ 到 ⭐⭐⭐⭐ |

**建议的学习顺序**：LLM 基础 → Prompt Engineering → RAG → Function Calling / MCP → Agent → Workflow / Context → Multi-Agent → Skill / Evaluation

整条路线盖在一套三层技术栈上。后面每个章节都能对应到其中一层：

- **模型层**：LLM 本身，提供通用推理能力。能力通用但不受你控制，更新换代快。
- **应用层**：提示词、RAG、工具调用、Agent、工作流——把模型能力适配到具体任务的全部工程，是本文的主角。
- **基础设施层**：GPU、向量数据库、部署与监控平台，负责把应用规模化跑起来。

分层的好处是各层可以独立演进：换模型不动应用代码，换部署平台不动模型选型。

**依赖关系图**：

```mermaid
graph LR
A[LLM 基础] --> B[Prompt Engineering]
B --> C[Function Calling]
C --> D[MCP]
B --> E[Fine-tuning]
B --> F[RAG]
D --> G[Agent]
F --> G
G --> H[Multi-Agent]
G --> I[Workflow Engineering]
H --> J[Agent Skill]
G --> K[Context Engineering]
I --> L[Harness Engineering]
K --> L
```

---

## §1 LLM：大语言模型基础

LLM 是整条路线的地基。理解它，重点不在背参数，而在知道它"能做什么、不能做什么"。

现代主流 LLM 几乎都基于 Transformer 的 **Decoder-Only** 架构——只保留自回归解码部分，输入一段文本，逐个 Token 预测下一个 Token。相比 BERT 的 Encoder-Only 和 T5 的 Encoder-Decoder，Decoder-Only 在生成式任务上表现更稳，也成为 GPT、Llama 等模型的一致选择。

```mermaid
graph TD
A[Transformer 原始架构] --> B[Encoder-Only<br/>如 BERT]
A --> C[Encoder-Decoder<br/>如 T5]
A --> D[Decoder-Only<br/>当前主流：GPT、Llama]
style D stroke:#f66,stroke-width:2px
```

Decoder-Only 的核心机制是**自注意力（Self-Attention）**：序列中每个 Token 都会对序列内所有其他 Token 计算相关性权重，再按权重加权求和得到自己的新表示。这正是它能"理解上下文"的根源——捕捉长距离依赖就是靠这一步。

```text
输入序列：["我", "喜欢", "AI", "技术"]

自注意力计算（简化）：
每个 Token 都会"关注"所有其他 Token，计算相关性权重：

"我"   → 关注 [我:0.3, 喜欢:0.5, AI:0.1, 技术:0.1]  → 主要是"喜欢"的施事者
"喜欢" → 关注 [我:0.4, 喜欢:0.1, AI:0.3, 技术:0.2]  → "我"喜欢"AI"和"技术"
"AI"   → 关注 [我:0.1, 喜欢:0.3, AI:0.2, 技术:0.4]  → "AI"是一种"技术"
"技术" → 关注 [我:0.1, 喜欢:0.2, AI:0.4, 技术:0.3]  → 与"AI"强关联

→ 每个 Token 的表示 = 所有 Token 的加权求和
→ 权重越大，表示该 Token 对当前 Token 越重要
```

**工程边界**：LLM 自己是"无状态函数"——它不知道训练数据截止之后的事，也不知道你的私有数据。这让"如何把外部知识、工具、上下文喂给它"成为后续所有章节的主题。

---

## §2 Prompt Engineering：提示词工程

提示词工程的目标是：**不改模型参数，仅通过组织输入来引导正确的输出**。它的杠杆来自一个事实——LLM 是从海量文本里学出来的，对输入的"模式"极其敏感。

最有效的三种手段：

1. **Few-Shot 示例**：给出输入输出对，让模型模仿格式。适合翻译、分类、抽取等结构化任务。
2. **思维链（CoT）**：要求模型"展示推理过程"，能显著提升数学、逻辑类问题的正确率。
3. **角色设定与约束**：用明确的角色、任务、约束、输出格式把任务边界说清楚。

```markdown
# 示例：翻译任务

# 示例 1
用户：把"早上好"翻译成英文
AI：Good morning

# 示例 2
用户：把"晚安"翻译成英文
AI：Good night

# 正式请求
用户：把"你好"翻译成英文
AI：
```

```markdown
# 示例：数学问题

用户：计算 245 + 178，请展示计算过程。
AI：让我一步步思考：

第 1 步：245 + 100 = 345
第 2 步：345 + 70 = 415
第 3 步：415 + 8 = 423

答案是 423
```

```markdown
# 角色
你是一位资深的前端工程师，擅长 React 和 TypeScript。

# 任务
审查以下代码，找出潜在的性能问题。

# 约束
- 只关注性能问题，不关注代码风格
- 每个问题给出具体的修改建议
- 按严重程度排序（高 → 中 → 低）

# 输出格式
| 问题 | 严重程度 | 位置 | 修改建议 |
| ---- | ---- | ---- | ---- |

# 代码
{待审查的代码}
```

**工程边界**：提示词工程受上下文窗口限制，也无法让模型"记住"长期知识。当提示词怎么调都达不到效果、或需要模型固化某种行为时，就要考虑 §3 的微调。

---

## §3 Fine-tuning：微调技术

微调是在**特定数据集上继续训练预训练模型**，让它适应特定任务。它解决的是提示词解决不了的问题：模型行为方式不对（输出风格、专业用语、固定格式）。

全参微调代价极高。现实里更常用**参数高效微调（PEFT）**，其中 **LoRA（Low-Rank Adaptation）** 是最主流的一种：冻结原权重，只在旁边加一条低秩旁路，训练的参数占比常在 1% 以下。

```text
原始更新：ΔW (100×100 = 10,000 参数)
LoRA 分解：A (100×2 = 200 参数) × B (2×100 = 200 参数)
实际训练：400 参数 = 10,000 参数的 4%
```

```mermaid
graph LR
subgraph weights["原始权重 W (d×d)"]
W0[冻结的 W₀]
end

subgraph LoRA 旁路分支
A[A 矩阵 r×d<br/>可训练] --> B[B 矩阵 d×r<br/>可训练]
end

Input(输入 x) --> W0
Input --> A
B --> Add((+))
W0 --> Add
Add --> Output(输出 y)
```

配合 Hugging Face 的 `peft` 库，用 LoRA 微调一个模型只需几行代码：

```python
import torch
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM

model = AutoModelForCausalLM.from_pretrained(
"meta-llama/Meta-Llama-3-8B",
torch_dtype=torch.bfloat16,
device_map="auto"
)

lora_config = LoraConfig(
r=16,
lora_alpha=32,
target_modules=["q_proj", "v_proj"],
lora_dropout=0.05,
bias="none",
task_type="CAUSAL_LM"
)

model = get_peft_model(model, lora_config)
model.print_trainable_parameters()
# 输出示例：trainable params: 8,388,608 || all params: 8,075,097,856 || trainable%: 0.1039
# 32 层 × (q_proj + v_proj) × 2×(16×4096) = 约 839 万可训练参数，占比约 0.1%
```

**RAG vs 微调怎么选**：模型"不知道某个知识"（内部文档、最新新闻）→ 用 RAG；模型"行为方式不对"（输出格式、语气）→ 用微调。两者常组合使用。

---

## §4 RAG：检索增强生成

RAG 解决 LLM 的两个天然短板：**知识有截止日期**、**无法访问私有数据**。思路是把答案的来源从"模型记忆"移到"外部知识库"。

标准流程分两条流水线：

```text
┌─────────────────────────────────────────────────────────────┐
│                      RAG 工作流程                              │
└─────────────────────────────────────────────────────────────┘

用户问题 ──→ 编码为向量 ──→ 在向量数据库中检索 ──→ 获取相关文档
│
▼
┌───────────────────────────────┐
│         LLM 生成答案            │
│  (基于检索结果 + 自身知识)        │
└───────────────────────────────┘
│
▼
最终回答
```

```mermaid
graph TD
subgraph 离线索引阶段
Doc[原始文档] --> Split[文本分割]
Split --> Embed[Embedding 编码]
Embed --> DB[(向量数据库)]
end

subgraph 在线查询阶段
Q[用户问题] --> QEmbed[Embedding 编码]
QEmbed --> Search[向量相似度检索]
DB --> Search
Search --> TopK[Top-K 候选文档]
TopK --> ReRank{重排序 Re-Ranker}
ReRank --> FinalDocs[精选文档]
FinalDocs --> LLM[LLM 生成]
Q --> LLM
LLM --> Ans(最终回答)
end
```

- **离线索引**：把文档切块（Chunk）、编码成向量、存入向量数据库。
- **在线查询**：把问题编码成向量，检索 Top-K 近似文档，可选重排序，再拼进上下文让 LLM 生成。

用 LangChain 搭一条最小 RAG 管道：

```python
from langchain_community.vectorstores import Chroma
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

text_splitter = RecursiveCharacterTextSplitter(
chunk_size=500,
chunk_overlap=50,
separators=["\n\n", "\n", "。", "！", "？", ".", " "]
)

chunks = text_splitter.split_text(your_document_text)

vectorstore = Chroma.from_texts(
texts=chunks,
embedding=OpenAIEmbeddings()
)

results = vectorstore.similarity_search("如何配置 LoRA？", k=3)
for doc in results:
print(doc.page_content)
```

**工程要点**：切片大小、重叠窗口、检索 Top-K、重排序是否必要，都直接影响回答质量，是需要反复实验的维度。

---

## §5 Function Calling 与 MCP

LLM 只能"想"，不能"做"。Function Calling 给了它调用外部工具的能力：模型根据用户意图，输出一个结构化调用（工具名 + 参数），由你的代码真正执行。

```python
from openai import OpenAI

client = OpenAI()

messages = [
{"role": "user", "content": "今天北京的天气怎么样？"}
]

tools = [
{
"type": "function",
"function": {
"name": "get_weather",
"description": "获取指定城市的天气信息",
"parameters": {
"type": "object",
"properties": {
"location": {
"type": "string",
"description": "城市名称，如'北京'、'上海'"
}
},
"required": ["location"]
}
}
}
]

response = client.chat.completions.create(
model="gpt-4.1",
messages=messages,
tools=tools
)

tool_call = response.choices[0].message.tool_calls[0]
print(tool_call.function.name)    # → "get_weather"
print(tool_call.function.arguments)  # → '{"location": "北京"}'
```

**MCP（Model Context Protocol）** 在 Function Calling 之上解决一个更系统的问题：**工具如何被标准化地发现、连接和复用**。MCP 出现之前，每个框架有自己的一套工具格式，同一个工具要在 LangChain、CrewAI 里各写一遍适配层。MCP 由 Anthropic 在 2024 年 11 月发布，把"模型 ↔ 工具/数据源"的连接抽成开放协议：工具按协议实现一次，任何支持 MCP 的客户端都能直接接入。支持 MCP 的框架和工具越多，这个生态就越有价值——这也是它必须做成开放标准、而不能是某个框架私有协议的原因。

---

## §6 Agent：智能体架构

Agent 把前面几章的能力装在一起：**LLM 提供大脑，工具提供手脚，记忆提供上下文，规划提供行动路线**。

```text
Agent = LLM（大脑）+ Planning（规划）+ Memory（记忆）+ Tools（工具）
```

最经典的执行范式是 **ReAct（Reasoning + Acting）**：思考 → 行动 → 观察 → 再思考，循环直到任务完成。

```mermaid
graph TD
Start((接收目标)) --> Think[思考 Thought<br/>LLM 分析当前状态]
Think --> Plan[规划 Plan<br/>分解为可执行步骤]
Plan --> Act[行动 Action<br/>调用工具执行]
Act --> Obs[观察 Observation<br/>获取执行结果]
Obs --> Check{任务完成?}
Check -- 是 --> End((结束))
Check -- 否 --> Think
```

一个具体例子能直观看到这个循环：

```text
┌─────────────────────────────────────────────────────────────┐
│                    ReAct 执行示例                              │
└─────────────────────────────────────────────────────────────┘

用户：北京明天的天气适合户外运动吗？

Thought 1：我需要先查北京明天的天气，再判断是否适合户外运动。
Action 1：调用 get_weather(location="北京", date="明天")
Observation 1：明天北京晴，气温 25°C，湿度 40%，风速 3 级

Thought 2：天气晴朗、温度适宜、湿度低、风速小，非常适合户外运动。
Action 2：无需更多工具调用
Answer：明天北京天气晴朗，气温 25°C，湿度适中，非常适合户外运动！
推荐活动：跑步、骑行、徒步。
```

---

## §7 Multi-Agent：多智能体系统

单个 Agent 在复杂任务上常显得力不从心。Multi-Agent 的核心思路是**拆**：把一个大任务拆给多个各司其职的智能体。常见的协作模式有三种：

```mermaid
graph TD
subgraph 层级模式 Hierarchical
H_Main[主智能体] --> H_Sub1[子智能体 A]
H_Main --> H_Sub2[子智能体 B]
end

subgraph 协作模式 Collaborative
C_A[智能体 A] <--> C_B[智能体 B]
C_A --> C_Sum(汇总结果)
C_B --> C_Sum
end

subgraph 竞争模式 Competitive
Comp_A[智能体 A] --> Comp_Eval{选择最佳结果}
Comp_B[智能体 B] --> Comp_Eval
Comp_C[智能体 C] --> Comp_Eval
end
```

- **层级模式**：一个主 Agent 调度多个子 Agent，职责清晰，适合有明确分工的场景。
- **协作模式**：平级 Agent 互通消息、汇总结果，适合需要观点碰撞的场景。
- **竞争模式**：多个 Agent 各自产出，由评估者挑选最佳，适合"比质量"的场景。

用 CrewAI 定义一个"研究员 + 写手"的协作团队：

```python
from crewai import Agent, Task, Crew

researcher = Agent(
role="研究员",
goal="收集并分析最准确的信息",
backstory="你是一位专业的研究员，擅长从多个来源收集信息。"
)

writer = Agent(
role="技术写手",
goal="将复杂技术用易懂的语言解释清楚",
backstory="你是一位资深技术作家，擅长将复杂概念通俗化。"
)

research_task = Task(
description="研究 LLM 最新发展趋势",
agent=researcher
)

write_task = Task(
description="撰写一篇 LLM 科普文章",
agent=writer
)

crew = Crew(agents=[researcher, writer], tasks=[research_task, write_task])
result = crew.kickoff()
```

**工程边界**：多 Agent 不等于更可靠。智能体一多，协调开销、上下文传递、错误传播都会被放大。能用单个 Agent 解决的问题就别拆；拆分要跟着真实分工走，而不是"为了拆而拆"。

---

## §8 Workflow Engineering：工作流编排

Agent 擅长"自主决策"，但很多任务其实是**确定性流程**——固定步骤、固定依赖，不需要模型每一次都重新规划。工作流工程就是把这类流程写成代码：定义步骤、状态、转换和异常处理。

用 LangGraph 的 `StateGraph` 写一个"检索 → 生成 → 校验"的固定流程：

```python
from typing import TypedDict
from langgraph.graph import StateGraph, END

class State(TypedDict):
    question: str
    docs: list
    answer: str

def retrieve(state: State) -> dict:
    docs = vectorstore.similarity_search(state["question"], k=3)
    return {"docs": [doc.page_content for doc in docs]}

def generate(state: State) -> dict:
    context = "\n\n".join(state["docs"])
    prompt = (
        "仅根据以下资料回答问题，资料不足就回答未找到。\n\n"
        f"资料：\n{context}\n\n问题：{state['question']}"
    )
    return {"answer": llm.invoke(prompt)}

def validate(state: State) -> str:
    # 答案为空说明检索没命中，回到检索步骤重试一次
    return "done" if state["answer"] else "retry"

graph = StateGraph(State)
graph.add_node("retrieve", retrieve)
graph.add_node("generate", generate)
graph.set_entry_point("retrieve")
graph.add_edge("retrieve", "generate")
graph.add_conditional_edges(
    "generate", validate,
    {"done": END, "retry": "retrieve"}
)
app = graph.compile()

result = app.invoke({"question": "如何配置 LoRA？", "docs": [], "answer": ""})
print(result["answer"])
```

每个节点是一个函数，边定义了执行顺序，条件边处理降级与重试——整条路径完全确定，没有给模型留下"自由发挥"的空间。

**Agent vs Workflow 怎么选**：路径固定、可预期 → 用 Workflow，稳定可控、成本低；路径开放、需要临场决策 → 用 Agent。两者可以组合——把 Agent 作为工作流中的一个"节点"。

---

## §9 Context Engineering：上下文工程

上下文工程的本质是回答一个问题：**往窗口里放什么，才能让模型表现最好**。它在上下文窗口有限的前提下，系统性地管理"该放的信息、不该放的信息、以什么结构放"。

一个实用做法是用结构化标签（如 XML）组织上下文，让模型能清晰区分"任务、背景、代码、约束"：

```xml
<task>
审查以下代码的安全问题
</task>

<context>
<project>Web API 服务</project>
<language>Python</language>
<framework>FastAPI</framework>
</context>

<code>
{待审查代码}
</code>

<constraints>
只关注 OWASP Top 10 安全风险
</constraints>
```

**上下文窗口不够怎么办**：优先 1）增量摘要压缩历史；2）相关性检索只取相关片段；3）结构化标签减少冗余。仍不够时，可用 Multi-Agent 把上下文分散到不同智能体。

---

## §10 Agent Skill：智能体技能

Skill 是把"特定功能封装成可复用单元"的标准格式（Agent Skills 规范）：一个技能就是一个目录，核心是一份 `SKILL.md` 定义文件，配上可选的脚本与资料目录。

```text
code-reviewer/
├── SKILL.md       # 技能定义文件（必需）
├── scripts/       # 可执行脚本（可选）
│   └── lint.py
├── references/    # 补充文档（可选，按需加载）
│   └── REFERENCE.md
└── assets/        # 模板、静态资源（可选）
```

`SKILL.md` 用 frontmatter 声明元信息，正文写操作指引：

```markdown
---
name: code-reviewer
description: 审查代码的安全性和性能问题。当用户要求 code review、
  检查代码质量或排查安全漏洞时使用。
---

# Code Reviewer

## 步骤
1. 读取待审查的代码文件
2. 运行 scripts/lint.py 做静态检查
3. 按安全 → 性能 → 风格的顺序输出审查报告

## 边界
只审查给出的文件，不主动修改代码。
```

规范只强制两个字段：`name`（小写字母、数字和连字符，不超过 64 个字符，且必须与目录名一致）和 `description`（不超过 1024 个字符，要写清"做什么、什么时候用"）。版本号、作者等信息放进可选的 `metadata` 字段。

理解 Skill 的关键是**渐进式加载**：智能体启动时只读每个技能的 `name` 和 `description`（约 100 个 token），判断当前任务命中某个技能后，才加载完整 `SKILL.md` 正文和对应的脚本、文档。技能装得再多，也不会撑爆上下文窗口。

Skill 的价值在于沉淀：一次调试好的能力封装成技能目录后，可以跨任务、跨会话反复使用，也能直接分享给别人，不必每次从零写提示词和胶水代码。

---

## §11 OpenClaw：开源 AI 助手框架

从 §6 到 §10，我们都在讨论"怎么设计一个智能体"。OpenClaw 回答的是"怎么把它跑起来、接进真实的消息流"——这是一个开源 AI 助手框架，跑在你自己的设备上，把智能体接进 Telegram、Discord、WhatsApp、Slack、iMessage 等 20 多个消息渠道。

```text
┌─────────────────────────────────────────────────────────────┐
│                     OpenClaw 系统架构                         │
└─────────────────────────────────────────────────────────────┘

┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   消息平台   │     │   消息平台   │     │   消息平台   │
│ (Telegram)  │     │  (Discord)  │     │  (WhatsApp) │
└──────┬──────┘     └──────┬──────┘     └──────┬──────┘
       │                   │                   │
       └───────────────────┼───────────────────┘
                           │
                 ┌─────────▼─────────┐
                 │      Gateway      │
                 │    本地控制平面     │
                 └─────────┬─────────┘
                           │
       ┌───────────────────┼───────────────────┐
       │                   │                   │
┌──────▼──────┐     ┌──────▼──────┐     ┌──────▼──────┐
│   智能体    │     │    Tools    │     │   Memory    │
│   (大脑)    │     │  (工具集)   │     │  (记忆)     │
└─────────────┘     └─────────────┘     └─────────────┘
```

核心是 **Gateway**：一个跑在本地的控制平面，负责会话、工具、事件和渠道连接。消息渠道接入 Gateway，Gateway 把消息交给智能体处理，智能体再调用工具、读写记忆；本地的控制台（Control UI）、CLI 都连到它上面。模型本身是可插拔的——Claude、Codex、本地模型都以插件形式接入，换模型不动其他配置。

安装与启动：

```bash
# 方式一：官方安装脚本（支持 macOS / Linux / Windows，需要时自动装 Node.js）
curl -fsSL https://openclaw.ai/install.sh | bash

# 方式二：npm 安装（需要 Node.js 24.16+ 或 26.1+，推荐 Node 26）
# npm 12 及以上要带 --allow-scripts；npm 11.15 及更早去掉这个参数
npm install -g openclaw@latest --allow-scripts=openclaw

# 初始化配置并安装守护进程
openclaw onboard --install-daemon

# 启动 Gateway（默认端口 18789）
openclaw gateway run --port 18789 --verbose

# 查看状态、打开本地控制台
openclaw gateway status
openclaw dashboard
```

**LangChain vs OpenClaw**：LangChain 是开发库，给你构建智能体的抽象；OpenClaw 是完整框架，给你从消息接入到日常运行的整套方案。快速落地一个接入 Telegram/Discord 的助手用 OpenClaw，深度定制智能体逻辑用 LangChain。

---

## §12 Harness Engineering：评估工程

越复杂的 Agent 系统越需要客观度量。Harness Engineering（评估工程）的核心主张是：**用评估驱动开发，而不是靠手感调参**。

第一步是建立**评估集**——一组覆盖不同难度和场景、带期望行为的测试用例：

```json
[
{
"id": "eval_001",
"input": "帮我查一下北京明天的天气",
"expected_tool": "get_weather",
"expected_params": {"location": "北京"},
"difficulty": "easy"
},
{
"id": "eval_002",
"input": "帮我规划一个北京三日游，预算 5000 元",
"expected_tools": ["search_attractions", "search_hotels", "calculate_budget"],
"difficulty": "hard"
}
]
```

然后进入"定义 → 运行 → 分析失败 → 修改配置"的循环，直到成功率达标：

```text
┌─────────────────────────────────────────────────────────────┐
│                   评估驱动的开发循环                            │
└─────────────────────────────────────────────────────────────┘

┌──────────────┐
│ 1. 定义评估集  │ ← 包含多样化用例、边界案例、期望输出
└──────┬───────┘
│
▼
┌──────────────┐
│ 2. 运行评估   │ ← 执行所有用例，收集结果
└──────┬───────┘
│
▼
┌──────────────┐
│ 3. 分析失败   │ ← 定位失败用例，分析根因
└──────┬───────┘
│
▼
┌──────────────┐
│ 4. 修改配置   │ ← 调整提示词/智能体配置/工具定义
└──────┬───────┘
│
▼
┌─────────┐
│ 成功率？ │
└────┬────┘
╱         ╲
达标       未达标
│           │
▼           └──→ 返回步骤 2
发布
```

这相当于把软件工程里的 CI/CD 思想引入 AI 应用：**每次改动都跑评估，用数据说话，而不是靠感觉**。

---

## 端到端实战：构建企业知识库问答智能体

把前面所有技术串起来：一个企业知识库问答智能体，同时使用 RAG（查知识库）、Function Calling（查数据库、联网搜索）和 Agent 循环。

架构如下：

```text
┌─────────────────────────────────────────────────────────────┐
│              企业知识库问答智能体架构                            │
└─────────────────────────────────────────────────────────────┘

用户提问 ──→ 智能体（LLM）
│
├──→ 工具 1：知识库检索（RAG）
│       └── 向量数据库 → 返回相关文档
│
├──→ 工具 2：数据库查询（Function Calling）
│       └── SQL 数据库 → 返回结构化数据
│
└──→ 工具 3：网络搜索（Function Calling）
└── 搜索 API → 返回最新信息
```

用 OpenAI Function Calling 实现一个最小可运行版本：

```python
import json
from openai import OpenAI
from langchain_community.vectorstores import Chroma
from langchain_openai import OpenAIEmbeddings

client = OpenAI()

vectorstore = Chroma(
collection_name="company_docs",
embedding_function=OpenAIEmbeddings()
)

def execute_sql_safely(sql: str) -> str:
normalized_sql = sql.strip().lower()
if not normalized_sql.startswith("select"):
return "安全策略拒绝：只允许 SELECT 查询。"

# 真实项目中应在这里接入只读数据库连接，并加入参数化查询、超时和审计。
return "这里返回只读 SQL 查询结果。"

tools = [
{
"type": "function",
"function": {
"name": "search_knowledge_base",
"description": "在企业知识库中检索相关文档",
"parameters": {
"type": "object",
"properties": {
"query": {
"type": "string",
"description": "检索关键词"
}
},
"required": ["query"]
}
}
},
{
"type": "function",
"function": {
"name": "query_database",
"description": "查询企业数据库获取结构化数据，如订单、客户信息等",
"parameters": {
"type": "object",
"properties": {
"sql": {
"type": "string",
"description": "SQL 查询语句"
}
},
"required": ["sql"]
}
}
}
]

def execute_tool(tool_name: str, arguments: dict) -> str:
if tool_name == "search_knowledge_base":
results = vectorstore.similarity_search(arguments["query"], k=3)
return "\n\n".join([doc.page_content for doc in results])
elif tool_name == "query_database":
return execute_sql_safely(arguments["sql"])
return "未知工具"

def run_agent(user_message: str, max_iterations: int = 5) -> str:
messages = [{"role": "user", "content": user_message}]

for _ in range(max_iterations):
response = client.chat.completions.create(
model="gpt-4.1",
messages=messages,
tools=tools
)

msg = response.choices[0].message

if not msg.tool_calls:
return msg.content

messages.append(msg.model_dump(exclude_none=True))

for tool_call in msg.tool_calls:
result = execute_tool(
tool_call.function.name,
json.loads(tool_call.function.arguments)
)
messages.append({
"role": "tool",
"tool_call_id": tool_call.id,
"content": result
})

return "达到最大迭代次数，请尝试更具体的问题。"
```

对应地，为这个智能体准备一组端到端评估用例：

```json
[
{
"id": "e2e_001",
"input": "公司的年假政策是什么？",
"expected_tool": "search_knowledge_base",
"difficulty": "easy"
},
{
"id": "e2e_002",
"input": "上个月销售额最高的产品是什么？",
"expected_tool": "query_database",
"difficulty": "medium"
},
{
"id": "e2e_003",
"input": "对比我们产品和竞品的市场表现，给出分析报告",
"expected_tools": ["search_knowledge_base", "query_database"],
"difficulty": "hard"
}
]
```

---

## 学习路线总结

把全篇串成一句话：**先让模型"会说话"（LLM 与提示词），再让它"有知识"（RAG 或微调），接着让它"能动手"（Function Calling / MCP），再让它"会规划"（Agent），人多力量大就拆智能体（Multi-Agent），复杂任务用流程固化（Workflow），最后用评估兜底（Harness Engineering）**。

建议的产品落地顺序：最小可用 → 提示词工程 → 需要时加 RAG → 需要时加工具 → 封装成 Agent → 用评估集固化质量。每一步都先做小、做对，再谈扩展。

⬆️ [返回目录](#目录)

---

## 常见问题 FAQ

### Q1：我应该从哪个技术开始学？

如果你完全没有 AI 开发经验，从 **Prompt Engineering** 开始。它不需要复杂基础设施，只要能调用一个 LLM API 就能练习，而且能很快反馈出任务边界。掌握提示词技巧后，再按顺序学习 RAG → Function Calling → Agent。

### Q2：微调和 RAG 到底该选哪个？

一个实用判断是：如果问题是“模型不知道某个知识”（如公司内部文档、最新新闻），优先选 RAG；如果问题是“模型的行为方式不对”（如输出格式、对话风格），再考虑微调。两者也可以组合使用。

### Q3：学智能体开发需要什么基础？

你需要：1）熟练使用至少一门编程语言（Python 推荐）；2）理解 API 调用和异步编程；3）基本的 LLM 使用经验（至少用过 ChatGPT 或 Claude 的 API）。Function Calling 是智能体开发的前置知识，务必先掌握。

### Q4：OpenClaw 和 LangChain 有什么区别？

LangChain 是一个**开发库**，提供构建智能体的工具和抽象；OpenClaw 是一个**开源 AI 助手框架**，把智能体跑在你自己的设备上，并接进 Telegram、Discord、WhatsApp 等消息渠道。快速搭一个能收发消息的助手，OpenClaw 更方便；深度定制智能体逻辑，LangChain 更灵活。

### Q5：如何评估我的 AI 应用是否足够好？

建立评估集（Evaluation Set），包含 20 到 50 个覆盖不同场景的测试用例。每个用例定义输入、期望行为和评分规则，运行后统计成功率。成功率低于 80% 的场景需要重点优化。参考 §12 Harness Engineering 了解详细方法。

### Q6：上下文窗口不够用怎么办？

优先尝试：1）增量摘要——对历史对话进行压缩；2）相关性检索——只检索与当前问题相关的上下文；3）结构化模板——用 XML/JSON 减少冗余描述。如果仍然不够，考虑 Multi-Agent 架构将上下文分散到不同智能体。

---

## 推荐学习资源

### 官方文档与论文

| 资源 | 类型 | 链接 |
| ---- | ---- | ---- |
| Attention Is All You Need | 论文 | [arXiv](https://arxiv.org/abs/1706.03762) |
| OpenClaw 文档 | 框架文档 | [docs.openclaw.ai](https://docs.openclaw.ai/) |
| Anthropic Cookbook | 示例代码 | [GitHub](https://github.com/anthropics/claude-cookbooks) |
| PEFT 库文档 | 微调工具 | [GitHub](https://github.com/huggingface/peft) |
| LangChain 文档 | 框架文档 | [python.langchain.com](https://python.langchain.com/) |
| MCP 规范 | 协议文档 | [modelcontextprotocol.io](https://modelcontextprotocol.io/specification/) |

### 在线学习平台

| 平台 | 课程 | 特点 |
| ---- | ---- | ---- |
| Fast.ai | Practical Deep Learning | 实践导向 |
| Coursera | Deep Learning Specialization | 系统全面 |
| Hugging Face | Transformers 课程 | 专注于 LLM |
| DeepLearning.AI | ChatGPT Prompt Engineering | 提示词专项 |

### 开源项目推荐

| 项目 | 用途 | 链接 |
| ---- | ---- | ---- |
| LlamaIndex | RAG 开发 | [GitHub](https://github.com/run-llama/llama_index) |
| LangGraph | 工作流与 Agent 编排 | [GitHub](https://github.com/langchain-ai/langgraph) |
| Dify | 零代码/低代码 AI 平台 | [GitHub](https://github.com/langgenius/dify) |
| CrewAI | Multi-Agent 开发 | [GitHub](https://github.com/crewAIInc/crewAI) |
| RAGAS | RAG 评估 | [GitHub](https://github.com/explodinggradients/ragas) |

---

## 练习

下面三个练习用来检验你对 AI 应用技术栈的理解，建议动手实现后再对照行为：

1. **搭建本地 LLM 环境并跑通一个 Q&A 任务**：用 Ollama 安装 Llama 3（8B），用 Python 写一个调用本地 LLM 的简单 Q&A 脚本。要求：能接收用户输入，发给本地 LLM，打印回答。完成后试试：如果用户输入的问题需要外部知识（例如"今天天气怎么样"），你的脚本能否处理？

2. **用 LlamaIndex 搭建一个简单 RAG 管道**：选一个你熟悉的文档集（例如公司技术文档、个人笔记），用 LlamaIndex 搭建一个 RAG 管道。要求：能接收用户问题，从文档集检索相关片段，拼成上下文发给 LLM，返回回答。观察：检索返回的片段是否真的相关？需不需要调整 chunk 大小和 overlap？

3. **用 LangGraph 实现一个简单 Agent**：用 LangGraph 写一个只调用一个工具（例如 `get_weather(city: str)`）的 ReAct 循环。要求：处理 `Observation → Reasoning → Action` 三步，设置终止条件（循环次数上限或任务完成标记）。完成后对比：和直接用 OpenAI API function calling 实现同样功能，哪边代码更清晰？

---

## 自测题

下面 5 道题用来检验你对全文核心概念的掌握程度。点击参考答案前的三角展开查看解析。

1. AI 应用技术栈的三层核心组成是什么？为什么需要分这三层？

<details>
<summary>参考答案</summary>

三层是：**模型层**（LLM，负责推理）、**应用层**（Prompt Engineering / RAG / Agent / Fine-tuning，负责任务设计）、**基础设施层**（GPU、向量数据库、部署平台，负责运行和扩展）。分三层是因为：模型层的能力通用但不可控，应用层负责把通用能力适配到具体任务，基础设施层负责把应用层的能力规模化。三层可以独立演进——例如换模型不影响应用层代码，换部署平台不影响模型和能力选型。

（对应章节：§1 LLM 基础 + §6 Agent 架构 + 学习路线总览）

</details>

2. RAG（检索增强生成）解决的本质问题是什么？它的两个核心步骤是什么？

<details>
<summary>参考答案</summary>

RAG 解决的本质问题是：**LLM 的知识有截止日期，且无法访问私有数据**。如果不做 RAG，LLM 只能基于训练数据回答，无法回答"我们公司去年 Q3 的营收是多少"这类问题。

两个核心步骤：
1. **检索（Retrieve）**：根据用户问题，从外部知识库（向量数据库）检索相关片段
2. **增强生成（Augment & Generate）**：把检索到的片段拼成上下文，发给 LLM，生成回答

（对应章节：§4 RAG：检索增强生成）

</details>

3. Prompt Engineering 和 Fine-tuning 的区别是什么？什么场景用哪个？

<details>
<summary>参考答案</summary>

- **Prompt Engineering**：不改模型参数，只优化输入提示词。成本低、速度快、适合快速迭代。但受上下文窗口限制，且无法让模型"记住"专业知识。
- **Fine-tuning**：在特定数据集上继续训练预训练模型，使其适应特定任务。成本高、需要数据集、效果持久。适合需要模型"记住"专业知识的场景（例如法律、医疗）。

选择依据：先试 Prompt Engineering，如果效果不够再考虑 Fine-tuning。LoRA 等参数高效微调方法可以降低成本，值得优先尝试。

（对应章节：§2 Prompt Engineering + §3 Fine-tuning）

</details>

4. MCP（模型上下文协议）解决的本质问题是什么？为什么它需要成为开放标准？

<details>
<summary>参考答案</summary>

MCP 解决的本质问题是：**LLM 如何以标准化方式发现、连接和调用外部工具与数据源**。在 MCP 之前，每个框架（LangChain、CrewAI、AutoGen）有自己的工具格式，工具无法跨框架复用。

它需要成为开放标准，因为：工具生态需要网络效应——越多框架和工具支持 MCP，开发者越能一次开发、到处使用。如果 MCP 只是某个框架的私有协议，网络效应起不来，工具复用和生态协作都受限制。

（对应章节：§5 Function Calling 与 MCP）

</details>

5. 从课程学习到生产部署，需要补哪些工程能力？

<details>
<summary>参考答案</summary>

课程通常覆盖：概念理解、示例跑通、基础代码实现。但生产部署还需要补：
1. **日志和可观测性**：能把每次 LLM 调用、工具调用、错误记录下来
2. **监控和告警**：能监控 Token 消耗、延迟、错误率，并在异常时告警
3. **容错和重试**：能处理 LLM 调用失败、工具调用超时、网络错误
4. **成本控制和预算**：能给每个用户、每个任务设定 Token 预算，避免失控
5. **安全和权限控制**：能控制 Agent 能访问哪些工具、能操作哪些数据

（对应章节：§8 Workflow Engineering + §12 Harness Engineering）

</details>

---

## 进阶路径指引

掌握基础路线后，可选择以下三大进阶方向：

### 路径 A：AI 基础设施方向

深入理解模型训练和部署的工程实践：

1. **模型量化与推理优化**：学习 GPTQ、AWQ、vLLM 等推理加速技术
2. **分布式训练**：学习 DeepSpeed、FSDP 等大规模训练框架
3. **模型服务化**：学习 Triton Inference Server、BentoML 等部署方案

### 路径 B：AI 应用产品方向

深入理解 AI 产品的设计和用户体验：

1. **AI 产品设计**：学习人机交互设计、AI UX 实践建议
2. **多模态应用**：学习视觉、语音等多模态 AI 应用开发
3. **AI 安全与对齐**：学习 RLHF、Constitutional AI 等对齐技术

### 路径 C：AI 智能体深度方向

深入理解智能体系统的高级架构：

1. **智能体评估与优化**：深入学习 Harness Engineering，建立 CI/CD for AI 流程
2. **复杂 Multi-Agent 系统**：学习 LangGraph 等图编排框架
3. **自主智能体**：探索 AutoGPT、BabyAGI 等自主智能体架构

---

## 核心术语表

| 术语 | 英文 | 释义 |
| ---- | ---- | ---- |
| 大语言模型 | Large Language Model (LLM) | 参数规模达数十亿以上的语言模型，能理解和生成自然语言 |
| 提示词工程 | Prompt Engineering | 通过优化输入提示词来引导 LLM 产生期望输出的技术 |
| 微调 | Fine-tuning | 在特定数据集上继续训练预训练模型，使其适应特定任务 |
| 低秩适配 | LoRA (Low-Rank Adaptation) | 只训练少量低秩参数的参数高效微调方法 |
| 检索增强生成 | RAG (Retrieval-Augmented Generation) | 结合外部知识库检索来增强 LLM 回答质量的方法 |
| 函数调用 | Function Calling | LLM 根据上下文决定调用外部工具或 API 的机制 |
| 模型上下文协议 | MCP (Model Context Protocol) | Anthropic 提出的 Agent 与工具连接的开放标准 |
| 智能体 | Agent | 能自主感知、决策和执行动作的 AI 系统 |
| 多智能体 | Multi-Agent | 多个专业智能体协作完成复杂任务的系统 |
| 上下文工程 | Context Engineering | 系统性管理 LLM 上下文信息的工程实践 |
| 智能体技能 | Agent Skill | 将特定功能封装为可复用单元的标准格式 |
| 开源 AI 助手框架 | OpenClaw | 跑在本地设备、接入消息渠道的开源智能体框架 |
| 评估工程 | Harness Engineering | 通过系统化评估驱动 AI 系统开发的工程实践 |
| 思维链 | Chain-of-Thought (CoT) | 引导模型展示推理过程的提示词技巧 |
| 少样本学习 | Few-Shot Learning | 通过少量示例引导模型学习特定输出模式 |
| 向量数据库 | Vector Database | 专门存储和检索向量嵌入的数据库 |
| 词元 | Token | LLM 处理文本的基本单位 |
| 上下文窗口 | Context Window | LLM 一次能处理的最大 Token 数量 |
| 幻觉 | Hallucination | LLM 生成看似合理但实际错误的内容 |
| 自注意力 | Self-Attention | Transformer 中计算序列内部元素相关性的机制 |
| 重排序 | Re-Ranker | 对初步检索结果进行精细相关性排序的模型 |

⬆️ [返回目录](#目录)

---

## 资料口径说明

本文基于多个 AI 应用技术课程和开源项目撰写。需要说明的边界：

1. **课程和资源版本时效性**：本文提到的开源项目（LlamaIndex、LangGraph、Dify、CrewAI、OpenClaw 等）和课程资源都在快速迭代，章节结构、代码示例、API 接口可能随版本变化，请以各项目 GitHub 仓库的最新 commit 为准。
2. **代码示例的语言和框架依赖**：本文提到的代码示例主要基于 Python 生态（LlamaIndex、LangGraph、CrewAI 均为 Python 框架），如果团队用其它语言（TypeScript/Java/C#），需要自己翻译示例。
3. **MCP 协议生态成熟度**：文中讲到的 MCP 协议在 2024 年 11 月才推出，生态仍在早期。工具数量、稳定性、兼容性都在快速变化，文中 MCP 与 OpenClaw 的版本信息以 2026 年 9 月的状态为准。
4. **基准数据和性能对比**：文中可能提到的性能数据（例如 Token 消耗、延迟、并发能力）来自特定测试环境，实际表现会因任务特征、模型选择、硬件条件而变化。
5. **生产部署能力缺口**：学习路径覆盖了从概念到生产的关键知识点，但生产部署还需要自己补日志、监控、容错、成本控制等工程能力。
6. **多语言支持**：部分资源（例如 DeepLearning.AI 课程、Hugging Face 课程）以英文为主，中文翻译可能不完整或滞后。请以各项目官方文档的语言版本为准。

---

**文档元信息**：

- 难度等级：⭐⭐⭐
- 类型：技术笔记
- 更新日期：2026-09-23
- 预计阅读时间：90 分钟
