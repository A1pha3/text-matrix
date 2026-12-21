---
title: "Outlines：在生成时就把 LLM 输出锁进结构里，而不是事后修补"
date: 2026-07-23T02:55:00+08:00
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["LLM", "结构化输出", "Pydantic"]
description: "Outlines 是一个 LLM 结构化生成库，在 token 生成阶段直接约束输出，保证 JSON、类型或语法永远合法。它开创的生成时掩码方法，是 XGrammar、llguidance 等结构化引擎承接的第一代方案。"
github_repo: "dottxt-ai/outlines"
source_key: "gh:dottxt-ai/outlines"
slug: dottxt-ai-outlines-llm-structured-output-guide
---

# Outlines：在生成时就把 LLM 输出锁进结构里，而不是事后修补

LLM 的输出不可控，多数方案是生成完再修：解析、正则、重试。Outlines 换了个位置动手——在每一步生成 token 时，只允许模型选符合结构的 token，把非法的可能性直接挡在生成过程之外。

读下去之前，先说清这篇文章能给你什么：一是搞懂"生成时约束"到底是什么、和重试解析差在哪；二是看清同一个约束在本机模型和云 API 两种后端下，保证程度其实不一样；三是用完知道自己的场景到底要不要引这个库。

理解它，先抓住一件事：这既是一个能直接用的库，也是一段行业共享的算法遗产——你给它一个 Python 类型、Pydantic 模型或正则，它编译成一个有限状态机（finite-state machine，FSM），再用这个 FSM 去掩码每一步的 logits。这个思路最早来自 Willard 与 Louf 的论文 Efficient Guided Generation for Large Language Models（arXiv:2307.09702），后来 vLLM、SGLang 等推理框架做结构化输出时都沿用了同一套逻辑——只是如今它们更常用更快的新引擎（XGrammar、llguidance），很少有人还直接挂在 Outlines 上。下面把这两层拆开看。

## 系统地图：约束发生在哪一层

先看 Outlines 在工作里处于什么位置。它不替代模型，也不替代推理框架，它夹在两者之间，替你把"输出类型"翻译成"生成时的约束"。关键在约束落地的姿势不同，取决于推理后端能不能拿到 logits：

```mermaid
flowchart LR
    A[开发者定义输出类型] --> B[Pydantic / Literal / int / 正则 / CFG]
    B --> C[Outlines 编译约束]
    C --> D{推理后端}
    D -->|白盒：本机拿得到 logits| E[Transformers / llama.cpp / MLX]
    D -->|server：连本地或远程服务| F[OpenAI / Anthropic / Gemini / vLLM / Ollama]
    E --> G[逐 token 掩码非法 logits]
    F --> H[转成服务端结构化输出参数]
    G --> I[合法输出]
    H --> I
```

两条路径的保证程度不一样。白盒一侧，Outlines 在本机逐 token 掩码，有模型词表的完整打分，能把每个非法 token 直接压掉，这是最硬的一档。server 一侧拿不到 logits，Outlines 做的是翻译：对 OpenAI，把约束写进 `response_format` 的 JSON Schema（`strict` 模式）；对 vLLM server，传 `structured_outputs` 字段；真正执行掩码的是远端服务自己的引擎，收紧程度取决于它怎么实现。写代码时两侧共用同一套输出类型，但心里要清楚：逐 token 保证只在白盒那侧成立。

## 先拆开两件事：生成时约束 ≠ 生成后解析

"先生成，再解析，失败重试"和"生成时保证合法"是两种不同的工程姿态，差别落在三个地方：

| 维度 | 生成后解析 | 生成时约束 |
|------|-----------|-----------|
| 失败怎么处理 | 重试、正则修复、降级 | 没有非法输出，不需要重试 |
| 成功率依赖 | 模型能力和 prompt 技巧 | 约束本身，与模型能力无关 |
| 额外成本 | 重试的 token 和时间 | 编译一次 FSM，之后每步取合法 token 集合平均 O(1) |

Outlines 走第二条路。它的工作方式不是"猜一个合法输出"，而是把结构先编译成一个可判定的约束，再让模型只能在这个约束里走。

## 核心机制：一个 FSM 怎么把输出锁住

### 1. 算法从哪来：正则、JSON 模型、文法都变成状态机

"生成时保证合法"这件事能做到，靠的不是 prompt，而是一个可计算的结构。FSM 跟踪已生成的前缀处在哪个状态，告诉你下一个位置还允许哪些 token：输出是 JSON，你已生成了 `{"rating":`，那么下一个 token 只能是合法数字或引号；剩下所有不满足状态的 token 一律把 logits 压到负无穷，模型只能从剩下的里采样。整个约束过程是确定性的，与模型是否"听话"无关。

成本结构也在论文里写清楚了：朴素做法是每生成一个 token，就拿整个词表把状态机过一遍，代价 O(N)；论文的改进是给词表按状态建索引，每一步取出合法 token 集合平均只要 O(1)。编译一次 FSM 是昂贵的，但编译完就固定了，之后状态机跟着前缀往前走——这也是生成时约束对比重试方案在成本上的底气。

### 2. 类型即约定

Outlines 的 API 对齐 Python 的类型系统，输出类型直接作为第二个参数传给模型对象。先初始化一个模型：

```python
from typing import Literal
import outlines
import openai

client = openai.OpenAI()
model = outlines.from_openai(client, "gpt-4o")

sentiment = model(
    "Analyze: 'This product completely changed my life!'",
    Literal["Positive", "Negative", "Neutral"],
)
# 只会是三者之一，不会是别的词
```

`Literal` 枚举固定的选项，`int` 只放行数字 token，`bool` 只放行 true/false。写起来就是 Python 类型注解，不需要学新的 DSL。

### 3. 复杂对象：Pydantic 模型直接复用

更有结构的输出用 Pydantic 定义，然后整个模型类当输出类型传入。`outlines.from_openai` 换成 `outlines.from_transformers(model, tokenizer)`、`outlines.from_ollama(client, ...)`，其余代码不变——这是 Outlines 的 Provider independence，切换推理后端只改初始化那一行。

```python
from enum import Enum
from pydantic import BaseModel

class Rating(Enum):
    poor = 1
    fair = 2
    good = 3
    excellent = 4

class ProductReview(BaseModel):
    rating: Rating
    pros: list[str]
    cons: list[str]
    summary: str

review = model("Review the XPS 13.", ProductReview)
parsed = ProductReview.model_validate_json(review)
```

已有的 Pydantic 模型不用改，Outlines 把它编译成约束，生成的字符串保证能被 `model_validate_json` 解析。注意模型调用返回的始终是字符串，转成对象这一步要自己做。

### 4. 语法层：正则与上下文无关文法

类型和 Pydantic 覆盖不了的部分，走最底层的语法约束：一段必须匹配固定格式的文本，用 `outlines.types.Regex` 包一段正则；带嵌套的自定义结构（比如 XML 方言），用 `outlines.types.CFG` 包一段 Lark 语法描述。大多数结构化生成库只支持 JSON，Outlines 把 JSON Schema、正则、CFG 一并纳入，这是它相对其他库的差异点。

这一档和前面几档的本质区别在于：`Literal`、`int` 偏自 Python 的类型系统，Pydantic 偏自数据模型，而 CFG 是真正意义上的"语言"——它不再依赖模型碰巧学会的格式习惯，而是直接规定整门语言里哪些串合法。

### 5. 函数调用：让输出直接对齐函数签名

面向 Agent 的场景，输出不想停在"一段文本"，而是要直接变成"一次函数调用"。Outlines 允许把 Python 函数本身当输出类型：函数签名就是约束，返回的是与签名对齐的参数 JSON——参数名、参数类型都按定义生成，拿到手 `json.loads` 之后就能 `func(**params)` 直接调。和前几档的区别在于，约束的粒度从"值的形状"抬升到"能跑起来的接口"。

## 一档约束，装上就能跑

先别急着纠结架构，用起来就是一行初始化、一个输出类型。装出来：

```bash
pip install outlines                     # 核心库
pip install "outlines[transformers]"     # Hugging Face 本地模型
pip install "outlines[llamacpp]"         # llama.cpp
pip install "outlines[openai]"           # OpenAI API
pip install "outlines[vllm]"             # vLLM server 集成
```

extras 只装对应 provider 的客户端依赖，推理引擎本身（比如 vLLM 服务）要另行部署。背后只有一个统一约定：`model(prompt, output_type)`。换后端只改 `from_transformers`、`from_ollama`、`from_openai` 这种初始化行，其余代码不动。用本地模型跑起来长这样：

```python
import outlines
from transformers import AutoModelForCausalLM, AutoTokenizer
from typing import Literal

model = outlines.from_transformers(
    AutoModelForCausalLM.from_pretrained(
        "microsoft/Phi-3-mini-4k-instruct", device_map="auto"),
    AutoTokenizer.from_pretrained("microsoft/Phi-3-mini-4k-instruct"),
)

reply = model(
    "Analyze: 'This product completely changed my life!'",
    Literal["positive", "negative", "neutral"],
)
# 只会是三者之一，不会是别的词
```

生成中还有一层自动发生的加速：当前缀把下一个位置逼到只剩唯一合法 token 时，这个 token 无需模型参与，直接填入。约束越具体，能这样跳过的位置越多。

## 一个流程案例：产品评论结构化分析

把前面的机制串起来看一次完整调用：

1. 定义 `ProductReview` 模型，四个字段：rating、pros、cons、summary。
2. `outlines.from_openai` 初始化模型，把 `ProductReview` 作为输出类型传入。
3. Outlines 把模型编译成 FSM——每个位置该是哪些 token、不该是哪些 token。
4. 模型开始生成，FSM 要求第一个 token 只能走合法开头。
5. 每一步，如果模型想选一个不在当前合法集合里的 token，Outlines 把它的 logits 压掉，让模型从剩余合法 token 里重选。
6. 生成结束，得到的字符串一定落在 `ProductReview` 允许的结构里。
7. `ProductReview.model_validate_json(review)` 直接解析，不需要错误处理分支。

## 性能：算法遗产的接力

说到性能，得先把"库"和"引擎"分开。Outlines 有两个身份：对开发者，它是描述约束的库；对推理栈，它曾经也是在每一步做 logits 掩码的引擎。

它的引擎层这几年换过血。核心算法先拆成了独立的 outlines-core 库，用 Rust 重写；到 v1，模型调用还能直接指定 `backend` 参数，在 outlines_core、llguidance、xgrammar 三个引擎里挑。默认规则是 JSON Schema 和正则走 outlines_core，CFG 走 llguidance——outlines_core 不支持 CFG，xgrammar 不支持 llama.cpp 模型，选型时看特性矩阵。这个参数只对本机推理（Transformers、LlamaCpp、MLX）有意义，server 模式下真正干活的引擎由服务端决定。

服务端的格局也定型了。vLLM 的结构化输出后端是 xgrammar 和 guidance（llguidance）两个，默认 `auto`，按请求细节自动选；v0.12 起请求字段统一为 `structured_outputs`，老的 `guided_json` 系列已删除。SGLang 的选项是 xgrammar、outlines、llguidance，默认 xgrammar。也就是说，serving 层几乎没有人还在每一步跑 Python 版的 Outlines。

这些新引擎快在哪，给个量级。XGrammar（arXiv:2411.15100）把词表拆成"上下文无关、可预检查"和"上下文相关、需运行时解释"两部分，再配一个持久执行栈，并把文法计算与 GPU 前向重叠，论文报告相对现有方案最高 100 倍加速、端到端接近零开销。llguidance 是纯 Rust 引擎，掩码在运行时现算，对 128k 词表的典型开销在 50 微秒量级，还没有明显的启动成本——这是它和"预编译全部状态"的老式 FSM 方案在工程上的分野。它还支持 fast-forward：接下来一段输出被约束完全确定时直接快进，不逐 token 解码。渗透面也早已超出推理框架——OpenAI 的 JSON Schema 输出、Chromium、SGLang、llama.cpp 里跑的都是它。

对读者，含义是：如果你已经在用 vLLM、SGLang 服务，结构化能力框架自带了，不必为了它再引入 Outlines，你缺的只是"描述输出形状"的那一层接口；而想在 Python 里对模型对象直接声明输出类型、拿到结果就读，Outlines 作为库仍是最顺手的入口。它是引擎意义上的开创者，今天更多是描述层意义上更好用的那个。

## 边界：100% 是目标，不是绝对承诺

"100% 合法"是 Outlines 的官方定位，但要把它读准确。它保证的是"生成的 token 一定落在约束定义的集合里"，这是机制层面能做到的。前提有两个：一是模型词表里必须存在能表达目标结构的 token——某个字符压根不在词表里时，约束在这一点上无从落地，生成会失败而不是乱生成；二是白盒路径才有逐 token 掩码，走 server 时最终能不能收紧取决于远端服务。所以"100%"是对"格式合规"的保证，不是对"内容正确"的保证——模型可以在合法结构里给出语义上错的答案，这一点和任何 LLM 应用一样需要自己兜底。

## 谁该先上，谁可以等

适合直接用的场景：

- 输出要喂给程序继续处理，参数格式错一次就崩一次的工具调用、函数调用。
- 分类、信息抽取，要求结果一定落在预设集合里。
- 团队自己托管模型（Transformers、llama.cpp、Ollama、本地 vLLM），想要逐 token 级别的保证。

可以先等等的场景：

- 纯文本生成，写文章、讲故事，不需要结构约束。
- 只调某一家云厂商的 API：它自带的 structured output 已经接近一等公民——OpenAI 的 JSON Schema 输出底层用的就是 llguidance——没必要再绕一层库。
- 已经把服务托管在 vLLM、SGLang 上：这些框架默认就自带结构化引擎（SGLang 默认 xgrammar，vLLM 在 xgrammar 和 llguidance 之间自动选），单独引 Outlines 反而多一层依赖。

如果还在 Outlines、Instructor、BAML 之间犹豫，给一条大致的分界线：Outlines 和 Instructor 都致力于"用 Python 描述输出"，适合做原型、直连模型对象；BAML 偏工程化、带独立的 DSL，适合要集中维护 schema 的团队；而约束最终落到 vLLM、SGLang 上时，真正执行的是 XGrammar 这类引擎，库只负责替你描述形状。所以挑库看的是"描述是否顺手"，而不是引擎本身——那一层早已由 serving 栈替你决定了。

## 结尾

Outlines 真正站住的地方，不是它作为库的那一层 API，而是它把"模型会不会输出奇怪格式"从运行时问题变成了编译期问题，并把这个方法做成了行业惯例。后来更快的 XGrammar、llguidance 替代它在 serving 框架里的位置，但生成时掩码的思路就是从它的论文里长出来的。对直接使用它的人来说，收益是去掉重试和解析的胶水代码；对整个生态来说，它不是炫技的库，而是结构化生成这条技术路线公认的起点。

想把这个理解落地，可以找一台装得上的小模型（比如 `SmolLM2`）自己跑三件事：先用 `Literal` 锁定三个词，连问十次，确认每次输出都在三者之内；然后传一个 Pydantic 模型，故意把 `summary` 字段改成超长文本，看生成的 JSON 是不是照样能被 `model_validate_json` 解析；最后把同一个模型切到 OpenAI 后端，对比一下"逐 token 掩码"和"远端 `response_format`"对异常输入的表现差别。三条跑完，这篇讲的两个边界——格式保证不等于内容正确、白盒和 server 强弱不同——就都验证了。
