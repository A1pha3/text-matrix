---
title: "RTX 3090 本地运行 LLM 实战：vLLM 与 llama.cpp 双引擎对比"
date: "2026-04-29T20:35:22+08:00"
lastmod: "2026-10-09T00:00:00+08:00"
slug: "club-3090-rtx-3090-llm-local-serving-guide"
github_repo: "noonghunna/club-3090"
source_key: "gh:noonghunna/club-3090"
description: "基于 noonghunna/club-3090 仓库的 RTX 3090 本地 LLM 部署指南：vLLM 与 llama.cpp 两条引擎路线的实测对比（69/89 TPS 对 21-59 TPS）、Qwen3.6-27B INT4 AutoRound 量化方案、prefill cliffs 显存悬崖的成因与 TP=2 逃逸原理，以及 Genesis、tolist_cudagraph、Marlin pad 三个补丁各自修复的真实问题。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["vLLM", "llama.cpp", "LLM", "Qwen", "本地部署"]
---

# RTX 3090 本地运行 LLM 实战：vLLM 与 llama.cpp 双引擎对比

## 前言

在消费级显卡上跑一个 27B 参数、支持 26 万 token 上下文的多模态模型，几年前还需要专业卡集群，今天一张二手 RTX 3090 就够了。差距不是靠某一篇论文拉开的，而是量化方法、推理引擎和大量踩坑补丁一点点垒出来的。

[noonghunna/club-3090](https://github.com/noonghunna/club-3090) 就是这堆工程经验的集合体。它 2026 年 4 月 28 日由作者的两个单卡/双卡配方仓库合并而来，现在有 2300+ stars，Apache-2.0 协议，最新 release 是 v0.12.0（2026-09-29）。仓库本身不是模型也不是推理框架，而是"可用的 Docker Compose 配置 + 补丁 + 实测数据"：每个模型每种引擎每个拓扑一个 compose 文件，配套 `setup.sh` 下载校验权重、`launch.sh` 启动并做健康检查、`bench.sh` 跑标准测速，最后暴露一个 OpenAI 兼容 API。

引擎覆盖 vLLM、SGLang、llama.cpp、ik_llama.cpp 和 exllamav3 五条路线，模型矩阵从 Qwen3.6-27B、Qwen3.8-27B 扩展到 Qwen3.6-35B-A3B 和 Gemma 4 系列，拓扑覆盖 1× 到 8× 卡。主推配置始终围绕 Qwen3.6-27B 的 INT4 AutoRound 量化版：双卡 TP=2 跑出 69/89 TPS（每秒生成的 token 数，两组数字分别对应叙事和代码基准），单卡 llama.cpp 零补丁跑出 21 TPS 的"打不死"基线，配上 MTP 投机解码后到 50-59 TPS。

本文按当前版本（2026-10 核查）梳理：硬件怎么选、两条引擎路线各自适合什么场景、262K 上下文的真实边界在哪、那三个补丁到底修了什么 bug，最后给出从克隆仓库到第一次对话的完整流程。

## 学习目标

- 理解 24GB 显存对 27B 级模型意味着什么，以及为什么 INT4 量化是单卡前提
- 能根据场景在 vLLM（TP=2 双卡）和 llama.cpp（单卡）之间做出选择，说得出各自的实测 TPS 和代价
- 知道 prefill cliffs 是显存 OOM 而非精度问题，理解 TP=2 和 llama.cpp 逃逸悬崖的原理
- 能独立完成 `setup.sh` → `launch.sh` → 验证 → `bench.sh` 的完整部署流程，并在出问题时知道去查哪个文档

## 目录

1. [为什么是 RTX 3090](#1-为什么是-rtx-3090)
2. [引擎路线：vLLM 与 llama.cpp](#2-引擎路线vllm-与-llamacpp)
3. [Qwen3.6-27B：模型、量化与上下文的真实边界](#3-qwen3627b模型量化与上下文的真实边界)
4. [Prefill cliffs 与三个补丁](#4-prefill-cliffs-与三个补丁)
5. [部署：从克隆到第一次对话](#5-部署从克隆到第一次对话)
6. [场景选型与日常运维](#6-场景选型与日常运维)
7. [快速参考](#7-快速参考)
8. [常见问题](#常见问题)
9. [自测题](#自测题)
10. [动手练习](#动手练习)
11. [进阶路径](#进阶路径)
12. [资料口径说明](#资料口径说明)

---

## 1. 为什么是 RTX 3090

### 1.1 24GB 显存是 27B 级模型的入场线

本地跑 LLM 的显存开销分三块：模型权重、KV Cache、激活值。权重是硬底线——Qwen3.6-27B 的 FP16 权重约 54GB，单张消费卡装不下，必须量化。INT4 之后权重文件约 19GB（含视觉塔，见 [Lorbus/Qwen3.6-27B-int4-AutoRound](https://huggingface.co/Lorbus/Qwen3.6-27B-int4-AutoRound) 的实际文件大小），24GB 显卡塞进权重后还能给 KV Cache 留出 2-3GB，配合 KV 量化支撑中等长度上下文。仓库的 [HARDWARE.md](https://github.com/noonghunna/club-3090/blob/master/docs/HARDWARE.md) 由此画出了硬边界：**显存低于 24GB 的卡不用考虑**，3060/3070/3080 12GB 一律放不下。

3090 的位置很微妙：它已停产，只能买二手，但它是二手市场上最便宜的 24GB GDDR6X 显卡。RTX 4090 同为 24GB 但价格高得多；RTX 5090 有 32GB，价格又上了一档；RTX A6000 48GB、CMP 170HX 64GB 属于另立预算的选项——事实上社区已经在 4090、5090、A6000 和 CMP 170HX 上验证过这套配置，HARDWARE.md 的硬件兼容表逐卡列了注意事项。

### 1.2 前置条件

| 组件 | 要求 | 说明 |
|------|------|------|
| GPU | 1-2× RTX 3090（24GB） | 3090 Ti/4090/5090/A6000 可用；<24GB 不行 |
| 系统 | Linux（Ubuntu 22.04+ 已测） | vLLM 仅 Linux + CUDA；Windows 走 WSL2；llama.cpp 可在 macOS/Windows 原生跑 |
| 驱动 | 580.x 或更新 | vLLM 镜像是 CUDA 13 运行时，旧驱动加载不了 CUDA 13 内核；ik_llama 的 cu13 镜像还要求驱动支持的 CUDA ≥ 13.2 |
| 容器 | Docker + NVIDIA Container Toolkit | 仅 vLLM 路径需要；llama.cpp 不需要 Docker |
| 磁盘 | 每个模型预留 ~30GB | 权重 ~19GB + vLLM 镜像 ~9GB |

驱动这一条值得单独强调：**580.x 是硬性下限，不是建议值**。vLLM 路线的镜像基于 CUDA 13 构建，570 及更早的驱动会在加载内核时直接失败。用 `nvidia-smi` 看右上角的"CUDA Version"确认驱动支持的 CUDA 上限。

### 1.3 Ampere 架构的得与失

RTX 3090 是 Ampere 架构（sm_86）。TF32 张量核正是这一代引入的，基础矩阵运算不吃亏；但更新的优化——比如 FlashAttention-3——是围绕 Hopper 架构设计的，Ampere 用不上。3090 的 GDDR6X 显存带宽约 936 GB/s，解码是带宽瓶颈，这也是它和 4090（约 30% 解码优势）差距的主要来源。

对这套配置更关键的是：Qwen3.6-27B 是混合架构模型（DeltaNet 线性注意力与标准注意力层交错），它的长上下文推理路径在 24GB 单卡上会撞上显存悬崖（见第 4 节）。悬崖不是 Ampere 独有的问题，但 Ampere 消费卡上可用的修复手段，多数来自社区补丁树 Genesis（同样见第 4 节）。

### 1.4 NVLink：有则更好，没有照跑

3090 支持 NVLink（需另购桥接器，约 $70-150），官方标称带宽 112.5 GB/s，远高于 PCIe 4.0 x16 的 ~32 GB/s。但仓库的设计立场是 **NVLink 不是必需品**：双卡 compose 启动时会跑 `scripts/detect_nvlink.sh` 自动检测，没有桥就设 `NCCL_P2P_DISABLE=1` 走 PCIe。

实测数据（BENCHMARKS.md 的 NVLink A/B 行）很有参考价值：在现代 vLLM 上，NVLink 对**解码**速度的提升只有个位数百分比（+3.8%/+1.9%），但对**预填充**的提升显著（+35-49%）——TP=2 模式下预填充要对整个激活张量做跨卡 all-reduce（跨卡数据归约通信），带宽敏感；解码每步只同步一个 token，几乎不受影响。所以结论是：NVLink 是预填充和长上下文的杠杆，不是解码的。纯聊天用途不值得为它加预算。

---

## 2. 引擎路线：vLLM 与 llama.cpp

项目支持五个引擎，但主力路线是 vLLM 和 llama.cpp 两条，其余是特定场景的增强：ik_llama.cpp 和 beellama（llama.cpp 社区分支）在单卡上榨出更高速度，SGLang 在项目早期标注为 blocked，如今已进入引擎列表并出现在部分硬件的实测行里，exllamav3 也在支持列表中。

### 2.1 vLLM：功能全，双卡 TP=2 是主力

vLLM 的核心竞争力是 PagedAttention——把 KV Cache 按页管理、按需分配，而不是为最大上下文一次性预留显存。高并发和长上下文场景下这个设计优势很大。

实测数字（均出自 BENCHMARKS.md，`bench.sh` 协议：3 次预热 + 5 次实测，报叙事/代码两组 TPS）：

| 配置 | 卡 | 上下文 | TPS（叙事/代码） |
|------|----|--------|-----------------|
| `vllm/dual.yml`（基线，2026-04-29） | 2× 3090 PCIe | 262K（单提示实测验证到 237K） | 69 / 89 |
| `vllm/dual.yml`（v0.24.0 pin，2026-06-30） | 2× 3090 PCIe | 262K | 70 / 91.5 |
| `vllm/dual` + NVLink | 2× 3090 FE | 262K | 72.7 / 93.4 |
| `vllm` 单卡 long-text | 1× 3090 | ~180K | 50 / 67 |

功能面：vision、tools（函数调用）、streaming、MTP 投机解码（n=3，接受长度 2.9-3.5）全部可用。KV Cache 用 fp8 或 TurboQuant 3bit 压缩后，262K 上下文的 KV 池实际可容纳约 2.4 个满长度请求。

`dual.yml` 是 **TP=2 张量并行**：模型权重切成两半，每卡驻留约 7GB，两层卡按层同步计算，不是"各跑一个实例再负载均衡"。TP=2 带来三样东西：激活显存减半（逃离 prefill cliffs，见第 4 节）、KV 池翻倍、解码速度比单卡快约三成。代价是每层之间要过一次 NCCL all-reduce，PCIe 上每次约 30-50 微秒，合计 10-20% 的吞吐税。

vLLM 路线的前提是接受补丁：默认配置依赖 Genesis 补丁树和 `patch_tolist_cudagraph.py`（第 4 节详述），镜像基于 nightly 构建。2026 年 6 月起，生产路径转向 vLLM 稳定版 pin（dual 配置在 v0.24.0 和 v0.25.1 上都有完整的验证行），nightly + Genesis 组合已标记弃用。

### 2.2 llama.cpp：零补丁，悬崖免疫

llama.cpp 走的是另一套工程哲学：自己写 CUDA 内核、用 ggml 的手动内存管理在启动时预分配固定缓冲、发布预编译内核不做运行时 JIT。没有 PyTorch 缓存分配器的碎片问题，没有 Triton autotune 的运行时编译，显存占用从启动那一刻起就定死了。

实测数字：

| 配置 | 量化 | 上下文 | TPS（叙事/代码，解码） |
|------|------|--------|----------------------|
| `llamacpp/default`（2026-04-21） | Q5_K_XL | 262K 分配 | 21 / 21 |
| `llamacpp/mtp`（2026-05-23 起主推） | Q4_K_M + MTP n=2 | 200K（实填 ~183K） | 50.3 / 58.9 |
| `ik_llama/iq4ks-two-stage` | IQ4_KS + 双段投机 | 200K | 59.4 / 97.8 |
| `beellama/dflash`（单卡默认） | Q5_K_S + DFlash | 160K | 50.2 / 99.7 |

原始 21 TPS 是 2026 年 4 月的无投机基线；MTP 主线配置出来后，单卡 llama.cpp 的代码解码速度已经接近 vLLM dual 的单卡分摊值（58.9 对 60-63），vLLM 的总吞吐优势基本就是第二张卡本身。社区分支再往上叠：ik_llama.cpp 的双段投机解码（ngram + MTP）把代码推到 97.8 TPS，beellama 的 DFlash 路线 99.7 TPS，是单卡最快的代码生成路径，2026-05-30 起成为单卡默认配置。

llama.cpp 路线的零依赖是它最硬的卖点：**零补丁、无 Genesis、无 AutoRound**。单卡上跑不动的场景（长提示、多轮累积上下文），它是最稳的兜底。

### 2.3 怎么选

| 场景 | 推荐 | 依据 |
|------|------|------|
| 追求单流解码速度（写代码） | beellama/dflash 或 ik_llama | 单卡 97-100 TPS，无补丁依赖 |
| 多模态、多路并发 API 服务 | vLLM dual | 功能面最全，并发吞吐最高 |
| 26 万 token 级长文档 | vLLM dual | 262K 验证到 237K；单卡方案最高 200K |
| Agent 多轮累积上下文 | vLLM dual（TP=2）或 llama.cpp | 单卡 vLLM 有 Cliff 2b 风险（第 4 节） |
| 最省心的兜底 | llamacpp/default | 零补丁、无悬崖、慢但打不死 |

一个常见的组合是：主力 vLLM dual 日常用，`llamacpp/default` 留着当保险。`scripts/switch.sh` 让两者之间的切换只是一条命令。

---

## 3. Qwen3.6-27B：模型、量化与上下文的真实边界

### 3.1 为什么是它

Qwen3.6-27B 是 Qwen 家族的中型旗舰，27B 参数外加视觉塔（image-text-to-text），原生支持工具调用。在"单张 24GB 卡塞下一个全功能多模态模型"这个约束下，它是当时社区配置积累最完整的选项——仓库的全部补丁、验证脚本和基准数据最初都是围绕它建立的。后来加入的 Qwen3.8-27B、Qwen3.6-35B-A3B（MoE）、Gemma 4 26B/31B 共用这套基础设施，但深度调优的仍是 Qwen3.6-27B。

27B 这个规模卡得很准：INT4 量化后权重 ~19GB，24GB 显存装得下；再大一点的稠密模型量化后单卡就放不下了，只能靠 TP 切分或换量化格式。

### 3.2 INT4 AutoRound 与保留下来的 MTP 头

[AutoRound](https://github.com/intel/auto-round) 是 Intel 的训练后量化方法：不用全量微调，用 signSGD（符号梯度下降）在少量校准数据上学习每层的舍入值和裁剪范围，精度普遍好于 RTN（Round-to-Nearest，直接四舍五入量化）这类免训练方法。仓库选用的 [Lorbus 的量化版](https://huggingface.co/Lorbus/Qwen3.6-27B-int4-AutoRound)有一个关键细节：**MTP 融合层 `mtp.fc` 保留为 BF16 未量化张量**。

这不是随手为之。普通的 AutoRound 量化会把 `mtp.fc` 打包成 INT4，而 vLLM 的 `Qwen3_5MTP` 加载器按 `fc.weight` 找参数，遇到 `fc.qweight` 会静默跳过——MTP"加载成功"但参数为零，草稿接受率 0%。模型仓库的 INTERNALS.md 记录了这个坑和排查过程。挑选量化版本时，可以在 safetensors 索引里搜 `mtp.fc.weight`（而不是 `mtp.fc.qweight`）来确认量化版是否绕开了这个坑。

MTP（Multi-Token Prediction）本身是投机解码机制：模型每步用 MTP 头连猜多个 token，主模型一次验证，猜中率高就能一步输出多个 token，解码速度提升 2-3 倍。它不改变输出分布，不是"提升生成质量"的技术——n=3 配置下接受长度 2.9-4.0，省的是验证的算力，不是让选择更准。

### 3.3 262K：能启动不等于能填满

Qwen3.6-27B 声明支持 262K token 上下文，但"模型声明"和"你的卡能实际用到"是两回事，这个差距值得单独一节。

**双卡 vLLM**：262K 配置可正常服务，单提示验证到 237K（NIAH 长文本召回测试通过）。KV 池在 fp8 压缩下约有 2.4 倍 262K 的容量，多请求并发时按需分页。

**单卡 llama.cpp**：262K 的 `CTX_SIZE` 能启动、能通过 91K 深度的 needle（大海捞针式召回）测试，但实际填充到约 125K 就会 OOM——预填充阶段 FlashAttention 的临时显存随实际填充量增长，而不是随启动时预留量。仓库用逐级爬升的 ceiling-ladder 探针（[PR #200](https://github.com/noonghunna/club-3090/pull/200)）量出了安全线：**单卡把 `CTX_SIZE` 设为 200000**，可实填约 183K 并留有 1.1GB 余量。经验估算公式：KV 池预留约 25MB/千 token。

**长上下文的延迟代价**：短提示预填充约 1057 token/s，填到 183K 深度时降到 457 token/s——把一份 18 万 token 的文档喂进去，光预填充就要等 4 分钟。"能装下"和"交互可用"在长上下文场景是两个概念，Agent 类应用要预留这个等待。

**KV 量化的质量暗礁**：needle 召回测试全对不等于 KV 量化无损。社区的长上下文基准（Anbeeld，同款模型同款卡）显示：32K 处 needle 测试在所有 KV 量化模式下都是 100%，但 99.9 分位的 KL 散度从 BF16 到 3bit 量化掉到 54%——尾部精度恰恰是 JSON 键名、代码括号、工具调用参数出错的地方。仓库的官方建议：代码和 Agent 工作负载至少用 `q5_0`/`q4_1`（K 侧非对称量化，K cache 比 V 敏感），把更激进的 KV 量化当作"换上下文长度"的权衡而非免费午餐。`verify-stress` 7/7 通过只认证召回，不认证生成质量。

---

## 4. Prefill cliffs 与三个补丁

这是整个仓库技术含量最高的部分。2026 年 4 月项目刚合并时，让 Qwen3.6-27B 在 24GB Ampere 卡上稳定运行需要三个补丁；理解它们各自修的是什么，比记住名字重要。

先纠正一个容易望文生义的误解：**prefill cliffs（预填充悬崖）不是精度问题，是显存 OOM**。名字里的"cliff"指的是显存占用在特定上下文深度处突然跳升、直接撞墙。

### 4.1 悬崖本身：两种触发模式

[CLIFFS.md](https://github.com/noonghunna/club-3090/blob/master/docs/CLIFFS.md) 记录了完整的法证过程，对单卡 vLLM 有两个悬崖：

**Cliff 1**：25K token 以上的工具消息触发 chunked prefill（把超长提示切块预填充）时，FlashAttention 2 的 `softmax_lse` 被填充到 max_seqlen 尺寸，长上下文下浪费 50-100MB 并可能 OOM。已在 Genesis v7.69 修复关闭。

**Cliff 2**：DeltaNet（Gated Linear Attention）前向内核 `chunk_gated_delta_rule_fwd` 的中间张量级联——TP=1 下 48 个 value head，T=4128 时活跃张量合计约 500MB。单提示超过约 50-60K token（2a）或多轮 Agent 对话累积到 21-26K 上下文（2b）时撞上。**2b 至今未彻底关闭**，是单卡 vLLM 跑 Agent 工作负载的主要风险，跟踪在 [issue #41](https://github.com/noonghunna/club-3090/issues/41)。

HARDWARE.md 对悬崖的概括值得引用：这些是"激活显存悬崖"，形态适用于 Qwen3-Next 家族的混合注意力模型——不是 Qwen3.6-27B 独有的 bug，而是这类架构在 24GB 约束下的共性约束。

### 4.2 逃逸路径一：TP=2

TP=2 时 value head 维度被切分，每卡 24 个头，同一内核在每张卡上各跑一半，活跃张量从 ~500MB 降到 ~250MB；权重也从每卡 ~14GB 降到 ~7GB。2026-05-03 的 soak 测试验证：`dual.yml` 连续 5×5 压测零错误零显存增长，每卡稳定 23.5GB。这就是 dual 配置敢开 262K 上下文的原因——**悬崖对 TP=2 直接失效**，不是被修复，是物理上够不着了。

### 4.3 逃逸路径二：llama.cpp

llama.cpp 三个实现层面的差异让它天然免疫：

1. **不同的 GDN 内核实现**——vLLM 用 flash-linear-attention 的 Triton 内核（级联张量的来源），llama.cpp 自己写了 DeltaNet 的 CUDA 实现，单步工作缓冲更小、中间计算更串行；
2. **不同的内存分配器**——vLLM 用 PyTorch 缓存分配器（为训练设计，形状多变时复用空闲块，固定形状推理下反而累积碎片），llama.cpp 的 ggml 启动时按算子类型预分配固定缓冲，没有缓存层；
3. **没有 JIT 和 Triton autotune**——vLLM 运行时遇到新形状会触发新编译并钉住内存，llama.cpp 的内核从启动起布局就定死了。

### 4.4 三个补丁各自修了什么

vLLM 路线在 2026 年 4 月需要三件套，llama.cpp 路线零补丁。三者职责不同，修复的问题从下到上：

**Genesis 补丁树（[Sandermage/genesis-vllm-patches](https://github.com/Sandermage/genesis-vllm-patches)）**——20 多个运行时 monkey-patch（热替换 vLLM 内部函数实现）的集合，首要职责是**绕过 TurboQuant KV 对混合架构的限制**：vLLM 的 TurboQuant KV cache 检测到"注意力 + Mamba"混合模型时直接拒绝初始化（要求均匀注意力层做边界保护），Genesis 重写这个检查，只对注意力层计算边界保护，支持 SM 80-86。后续版本（v7.14 的 P65 起）陆续修复了投机解码与 TurboQuant、CUDA Graph 交互的一串 bug——vllm#40880 的根因是预填充分支的 cudagraph 捕获把投机验证批次当成了首块预填充，捕获的内核忽略已缓存 KV，草稿和验证模型都从"无上下文的内核"里产出噪声，工具调用场景下噪声收敛到同一个 `<tool_call>` 特殊 token 并级联。当时修的是输出退化，与上面说的 OOM 悬崖是两回事。项目当前 pin Genesis v7.72.2，2026 年 6 月起生产路径转向 vLLM 稳定版，nightly + Genesis 组合已标记弃用。

**`patch_tolist_cudagraph.py`**——仓库自留补丁，修一个启动崩溃：TurboQuant 预填充代码里的 `query_start_loc.tolist()` 强制 GPU→CPU 同步，而 CUDA Graph 捕获期间这种拷贝是非法的，直接 `RuntimeError`。补丁用 `torch.cuda.is_current_stream_capturing()` 判断包装这两处调用：捕获期间走图安全路径，推理时走原路径。没有它，官方退路是 `cudagraph_mode=none`，代价是短提示 TPS 掉 55%，整条 TurboQuant 路线就不划算了。

**Marlin pad（vLLM PR [#40361](https://github.com/vllm-project/vllm/pull/40361)）**——TP=2 专属。Marlin INT4 GEMM 内核要求 `out_features ≥ 64`，而 TP=2 把 MTP 相关层 128 的输出维度切成每卡 64，恰好压线；另一些形状切到 64 以下，内核直接崩。补丁在加载时把不足的维度填充到 64，`apply_weights` 时再切回来，代价是每次 Marlin 调用多一次内存拷贝，实测损耗不到 0.5% TPS。**这个补丁已经完成了历史使命**：修复以 vllm#45295 进入 vLLM v0.24.0 原生代码，2026-07-02 起仓库注销了 vendored 版本。

三件套的边界值得记一下：Genesis 和 tolist 补丁是单卡/双卡都需要的 TurboQuant 路线依赖；Marlin pad 只影响 TP=2 的双卡 compose；llama.cpp 路线一件都不用。

---

## 5. 部署：从克隆到第一次对话

以下命令以仓库当前 README（v0.12.0 时代）为准。

### 5.1 环境自检

```bash
# 驱动版本与显存确认（需要 580.x+，右上角 CUDA Version ≥ 13）
nvidia-smi

# Docker 能否访问 GPU（vLLM 路线需要）
docker run --rm --gpus all nvidia/cuda:13.0-runtime-ubuntu22.04 nvidia-smi
```

两条都通过再继续。磁盘确认预留 30GB 以上；llama.cpp 路线不装 Docker 也行。

### 5.2 三条命令跑起来

```bash
git clone https://github.com/noonghunna/club-3090.git && cd club-3090

bash scripts/setup.sh           # 选模型；下载权重并做 SHA 校验
bash scripts/launch.sh          # 选配置；启动并自动跑健康检查
```

`setup.sh` 支持直接传模型名（如 `bash scripts/setup.sh qwen3.6-27b`），会下载 ~19GB 权重、校验哈希，并按所选引擎克隆补丁。`launch.sh` 会列出当前机器能跑的配置让你选，启动后自动做一轮快速检查，并把一条测试用的 curl 命令打印给你。

启动完成后，默认配置的 API 在 `localhost:8010`：

```bash
curl -sf http://localhost:8010/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model":"qwen3.6-27b","messages":[{"role":"user","content":"Capital of France?"}],"max_tokens":200}'
```

OpenAI 兼容意味着现有应用的 `base_url` 指过来就能用，换引擎不改业务代码。

### 5.3 测速、切换与设置

```bash
bash scripts/bench.sh            # 标准测速：叙事/代码 TPS、显存、MTP 接受率
bash scripts/switch.sh --list    # 列出本机可跑的全部配置（--all 含已退役的）
bash scripts/switch.sh <slug>    # 切换到某个配置代号（带 🧪 标记的需要 --force）
bash scripts/settings.sh show    # 查看已保存设置及来源
bash scripts/update.sh           # 之后升级：拉最新栈并重跑 setup
```

测速协议是 3 次预热 + 5 次实测，采样参数固定（temperature 0.6、top_p 0.95、关闭思考模式），报告叙事和代码两组均值 TPS。BENCHMARKS.md 里所有实测行都出自这个协议，这也是社区跨机器数据可以互相比较的原因。

设置（权重目录、默认配置等）保存在 `~/.config/club-3090/`，所有 checkout 共享。如果偏好终端界面，`tools/serve-cockpit` 提供一个叫 `c3` 的驾驶舱：`uv pip install -e tools/serve-cockpit` 装好后运行 `c3`，浏览配置目录、一键启停、盯 GPU 和容器状态。

### 5.4 监控与验证

```bash
# 显存实时监控
watch -n 1 nvidia-smi

# 单卡 INT4 权重 + 中等上下文的典型占用：~21-22.4GB
```

显存到 24GB 上限就是第 4 节说的悬崖区——先想到降上下文或 KV 量化，而不是加请求。仓库的验证体系分三层：`verify-full.sh` 快速功能测试（8 项，1-2 分钟）、`verify-stress.sh` 边界压测（长上下文阶梯 + 工具预填充，5-10 分钟）、soak 测试（长时间连续运行，专查显存泄漏与静默空响应）。换配置或换量化之后跑一遍对应层级，比"看起来正常"可靠得多。

---

## 6. 场景选型与日常运维

### 6.1 典型场景

**本地开发后端**：OpenAI 兼容 API 意味着把现有应用的 base_url 指向 `localhost:8010` 即可，无网络延迟、无 API 账单，迭代 Agent 提示词时尤其顺手。

**隐私敏感数据**：病历、法务卷宗、企业内部文档不出本机，这是本地部署最没有争议的理由。

**超长文档处理**：双卡 vLLM 验证到 237K 单提示；要喂整仓代码库或长篇卷宗，这是单卡方案给不了的容量。记得把预填充时间算进预期（第 3.3 节）。

**离线环境**：Docker 镜像 + 权重文件打包带走，llama.cpp 路线连 Docker 都不需要。

### 6.2 功耗与噪音

仓库的生产默认是**每卡 230W 功耗墙**：安静、低温、稳定，实测 `sudo nvidia-smi -pl 330 -i 0` 提到 330W 能再拿约 10% 的 TPS，再往上收益递减（3090 的 SM（流式多处理器）频率在 1.9GHz 附近饱和）。双卡 230W×2 约 460W，850W 电源绰绰有余。5090 的功耗特性不同：解码是显存带宽瓶颈，实际功耗 ~550W 就到顶，预填充才是算力瓶颈要吃满 600W——跨卡迁移配置时功耗结论不能直接照搬。

### 6.3 值得知道的项目动态

- **公告区比文档新**：最新的 slug、数据和注意事项先发在 [Discussions 的 Announcements 分区](https://github.com/noonghunna/club-3090/discussions/categories/announcements)，仓库文档随后跟进——两者冲突时以公告为准。
- **Community projects**：生态里已有第三方管理面板（如 VykosX/club-3090-server，浏览器管理 + 多后端路由 + 按用户配额），仓库 README 明确标注其尚未被官方收编，属于社区指针。
- **AI Studio**：`bash scripts/setup-image-studio.sh` 可以在聊天模型之外加装开权重图像/视频/音频生成，由 Open WebUI 驱动。

---

## 7. 快速参考

**项目**：[noonghunna/club-3090](https://github.com/noonghunna/club-3090) · Apache-2.0 · v0.12.0（2026-09-29）· 2300+ stars

**硬件起点**：1-2× RTX 3090（24GB）· Ubuntu 22.04+ · 驱动 580.x+ · Docker + NVIDIA Container Toolkit · 磁盘 ~30GB/模型

**最小流程**：

```bash
git clone https://github.com/noonghunna/club-3090.git && cd club-3090
bash scripts/setup.sh && bash scripts/launch.sh
curl -sf http://localhost:8010/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model":"qwen3.6-27b","messages":[{"role":"user","content":"Hello"}],"max_tokens":50}'
```

**代表性能**（叙事/代码 TPS）：vLLM dual 69/89 · vLLM 单卡 50/67 · llama.cpp MTP 50/59 · beellama DFlash 50/100 · llama.cpp 原始基线 21/21

**引擎选择**：单流速度选 beellama/ik_llama，功能与并发选 vLLM dual，稳定兜底选 llamacpp/default。

**关键文档**：上手 [GETTING_STARTED.md](https://github.com/noonghunna/club-3090/blob/master/docs/GETTING_STARTED.md) · 硬件 [HARDWARE.md](https://github.com/noonghunna/club-3090/blob/master/docs/HARDWARE.md) · 悬崖详解 [CLIFFS.md](https://github.com/noonghunna/club-3090/blob/master/docs/CLIFFS.md) · 全部实测 [BENCHMARKS.md](https://github.com/noonghunna/club-3090/blob/master/BENCHMARKS.md) · 排错 [TROUBLESHOOTING.md](https://github.com/noonghunna/club-3090/blob/master/docs/TROUBLESHOOTING.md)

---

## 常见问题

### 一张 3090 够吗？

够。单卡 INT4 权重 ~19GB，运行时占用 ~21-22.4GB，能跑。双卡的三个理由：TP=2 物理上逃离 prefill cliffs（Agent 多轮场景尤其重要）、KV 池翻倍支撑 262K 上下文、解码速度快约三成。预算紧就单卡起步，长上下文和 Agent 重度用户直接双卡。

### vLLM dual 和 llama.cpp 单卡怎么选？

看两个数字：要不要 200K 以上的上下文、要不要 vision 和多路并发。都要，vLLM dual 没有替代品；都不用，llama.cpp 的 MTP 主线配置 50-59 TPS 零补丁，省掉整个第 4 节的心智负担。写代码为主的单卡用户可以直接看 beellama DFlash（99.7 TPS）。

### INT4 会掉精度吗？能上更高精度吗？

仓库用一套 150 分制的质量测试（社区称 8-pack，覆盖多任务指令跟随与代码）来回答这个问题：AutoRound INT4 权重的双卡配置拿 109-111 分，llama.cpp 的 Q4_K_M 量化拿 100 分，5090 上的原生 FP4 拿 117 分——量化路径之间的差距存在但不大，日常使用能感知的部分更小。但**单卡没有"更高精度"的选项**：INT8 权重 ~27-38GB，超出 24GB 显存，FP16 更不可能。想提精度的现实路径是 llama.cpp 路线选 Q5/Q6 量化（权重更大，上下文相应缩短），或双卡 TP=2 分摊。

### 三个补丁都要打吗？

vLLM + TurboQuant 路线：Genesis 和 tolist 补丁是当前配置的内置依赖（setup 阶段自动应用），不用手动操作；Marlin pad 只在 TP=2 双卡下有意义，且 vLLM v0.24.0 起已上游化，新部署不再需要。llama.cpp 路线：一个都不需要。

### 上下文设多大合适？

单卡 llama.cpp：`CTX_SIZE=200000` 是实测安全上限，262K 的默认值只能填到 ~125K。双卡 vLLM：262K 可用（验证到 237K）。任何单卡方案超过 100K 都要有预填充等待数分钟的心理准备。

---

## 自测题

### 第一题：为什么 24GB 显存是这套方案的硬性门槛？

<details>
<summary>查看答案</summary>

INT4 量化后权重文件 ~19GB（含视觉塔），显存低于 24GB 连权重都装不下，KV Cache 和激活值没有立足之地。HARDWARE.md 明确列出 3060/3070/3080 12GB 一律不可行。

</details>

### 第二题：prefill cliffs 是什么问题？哪两条路能绕开？

<details>
<summary>查看答案</summary>

是激活显存 OOM，不是精度问题。两种触发：25K+ token 工具消息的 chunked prefill（Cliff 1，已修复）和 ~50-60K 单提示 / 21-26K 累积多轮的 DeltaNet GDN 前向张量级联（Cliff 2，2b 场景未彻底关闭）。绕开方式：TP=2 把每卡活跃张量和权重都减半，物理上够不着悬崖；llama.cpp 用不同的内核实现和 ggml 手动内存管理，天然免疫。

</details>

### 第三题：Lorbus 的量化版为什么要把 mtp.fc 保留为 BF16？

<details>
<summary>查看答案</summary>

普通 AutoRound 会把 mtp.fc 打包成 INT4，vLLM 的 MTP 加载器按 `fc.weight` 找参数、遇到 `fc.qweight` 会静默跳过，MTP 加载后参数为零、草稿接受率 0%。保留 BF16 张量让加载器能正确匹配参数名，投机解码才能真正工作。

</details>

### 第四题：单卡 llama.cpp 的 CTX_SIZE 为什么建议 200000 而不是 262144？

<details>
<summary>查看答案</summary>

262K 配置能启动、能通过 91K 召回测试，但实际填充到 ~125K 就会 OOM——预填充阶段 FlashAttention 的临时显存随实际填充量增长，与启动预留量无关。ceiling-ladder 探针实测：200K 配置可填 ~183K 且留有 1.1GB 余量；262K 配置的"Max ctx"标头声明的是能装，不是能填。

</details>

### 第五题：NVLink 值得为这套配置加购吗？

<details>
<summary>查看答案</summary>

多数情况不值得。现代 vLLM 下 NVLink 对解码的提升只有 +3.8%/+1.9%，对预填充有 +35-49%——它是预填充和长上下文的杠杆。纯聊天/代码补全场景 PCIe 照跑，桥接器的 $70-150 省下；长文档重度用户可以算一笔预填充时间的账再决定。

</details>

---

## 动手练习

### 练习 1：环境体检

1. `nvidia-smi` 确认显存 ≥ 24GB、驱动 ≥ 580.x、右上角 CUDA Version ≥ 13
2. `docker run --rm --gpus all nvidia/cuda:13.0-runtime-ubuntu22.04 nvidia-smi` 确认容器能访问 GPU
3. `df -h` 确认预留 ≥ 30GB

三项全过才算就绪；第 2 项失败通常是 NVIDIA Container Toolkit 没装好或驱动过旧。

### 练习 2：跑通第一条对话

1. 克隆仓库，`bash scripts/setup.sh qwen3.6-27b`（或交互式选模型），等待 ~19GB 权重下载与 SHA 校验
2. `bash scripts/launch.sh` 选一个当前显存能容纳的配置，等健康检查通过
3. 用 5.2 节的 curl 命令发第一条消息，确认返回 JSON

卡住时先看 `docker logs -f <container>` 的启动日志，再到 TROUBLESHOOTING.md 对号入座。

### 练习 3：量化对比与显存观察

1. `bash scripts/bench.sh` 跑标准测速，记录叙事/代码 TPS 和显存占用
2. `watch -n 1 nvidia-smi` 挂在另一个终端，观察推理时的显存波动
3. `bash scripts/switch.sh --list` 看看本机还能跑什么，换一个量化或引擎，重复测速

对比结果时注意控制变量：功耗墙、上下文长度、KV 量化模式任何一个不同，TPS 就不可比——BENCHMARKS.md 每行都带着完整的硬件环境描述（rig）就是这个原因。

---

## 进阶路径

**跑稳（第 1 周）**：单卡 llamacpp/default 跑通全流程 → `verify-full.sh` 和 `bench.sh` 形成基线 → 读一遍 GLOSSARY.md 把 TPS/KV/MTP/TP 术语对齐。

**调优（第 2-4 周）**：llama.cpp 路线上 MTP（llamacpp/mtp，50-59 TPS）；或 vLLM 路线上 dual（TP=2）解锁 262K；用 verify-stress 和 soak 验证稳定性；按第 3.3 节校准自己工作负载的上下文与 KV 量化组合。

**深入（1 个月+）**：读 CLIFFS.md 和 INTERNALS.md 理解补丁机制；在 RUN_EVALS.md 的框架下测自己的工作负载质量（8-pack 质量集、aider-polyglot 代码题）；把带完整硬件环境描述（rig）的数据提回 BENCHMARKS.md——这个仓库的性能矩阵就是靠社区跨机器数据长起来的。想折腾生成式全栈，AI Studio 的图像/视频/音频管线是下一个 playground。

---

## 资料口径说明

### 信息来源

| 来源 | 用途 |
|------|------|
| [club-3090 仓库](https://github.com/noonghunna/club-3090)（README、docs/HARDWARE.md、docs/CLIFFS.md、models/qwen3.6-27b/INTERNALS.md、BENCHMARKS.md、scripts/lib/profiles/arch_patches.yml） | 项目定位、配置结构、补丁机制、悬崖法证、全部 TPS/显存/上下文数据 |
| [Lorbus/Qwen3.6-27B-int4-AutoRound](https://huggingface.co/Lorbus/Qwen3.6-27B-int4-AutoRound) | INT4 量化文件实际大小（~19GB）、mtp.fc 保留细节 |
| [vLLM PR #40361 / #45295](https://github.com/vllm-project/vllm/pull/40361) | Marlin pad 的提出与上游化 |
| NVIDIA 官方规格 | RTX 3090 NVLink 112.5 GB/s、PCIe 4.0 x16 带宽、GDDR6X 带宽 |

### 时效性

本文初稿基于 2026-04-29 的项目状态（v0.12.0 之前），2026-10-09 按仓库 master（v0.12.0，2026-09-29 发布）全面修订：端口由 8020 更新为 8010、补齐 launch/switch 脚本体系、SGLang 与 ik_llama/beellama 路线、Marlin pad 上游化、单卡 262K 填充上限等均按当前文档口径更新。性能数字均为各 BENCHMARKS.md 行标注的实测值，硬件与 rig 描述以原行为准；公告区可能已有更新的 slug 和数据，以 [Announcements](https://github.com/noonghunna/club-3090/discussions/categories/announcements) 为最新口径。
