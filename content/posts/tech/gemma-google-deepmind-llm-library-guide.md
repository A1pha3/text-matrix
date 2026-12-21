---
title: "Gemma 解读：Google DeepMind 的开源模型家族与官方 JAX 库"
date: "2026-04-12T02:31:39+08:00"
lastmod: "2026-10-09T00:00:00+08:00"
slug: gemma-google-deepmind-llm-library-guide
github_repo: "google-deepmind/gemma"
source_key: "gh:google-deepmind/gemma"
description: "google-deepmind/gemma 是 Gemma 开源权重模型的官方 JAX 使用与微调库。本文梳理 Gemma 2/3/3n/4 家族演进、Gemma 4 五档规格与 MoE 架构、库的真实 API，以及与 transformers 等路径的选型边界。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["Gemma", "Google", "DeepMind", "LLM", "JAX"]
---

# Gemma 解读：Google DeepMind 的开源模型家族与官方 JAX 库

先说清这个仓库是什么：`google-deepmind/gemma` 不是模型本身，而是 Gemma 开源权重模型的**官方 JAX 库**——README 原话是 "A JAX library to use and fine-tune Gemma"。它解决的问题是：在 JAX/TPU 技术栈里，用与 DeepMind 同源的实现去推理和微调 Gemma，而不是自己对着模型卡重写 transformer。但它不是使用 Gemma 的唯一路径，也不一定是大多数应用开发者的最短路径——Hugging Face `transformers`、llama.cpp、LiteRT 各有各的位置。选型判断放在文末。

截至 2026-10-09 复核：仓库 5,774 stars、1,032 forks、36 位贡献者，Apache-2.0（代码许可，权重许可另说，见下文），最新 release v4.0.1（2026-05-20），代码以 Python 为主（68.3%），Jupyter Notebook 占 31.6%。

## 先分清两条线：模型家族 vs 这个库

谈 Gemma 最容易犯的混淆是把"模型"和"这个仓库"当成一回事。它们是两条分发线：

| | Gemma 模型家族 | google-deepmind/gemma 仓库 |
|---|---|---|
| 是什么 | 开源权重的 LLM 家族（Gemma 2/3/3n/4） | `gemma` PyPI 包，官方 JAX 实现 |
| 权重/代码在哪 | Kaggle、Hugging Face、Google Cloud Storage | GitHub + PyPI |
| 谁在用权重 | transformers、llama.cpp、LiteRT、这个 JAX 库…… | 想在 JAX 里跑 Gemma 的人 |
| 许可 | Gemma 4 权重 Apache 2.0；此前各代为 Gemma 专用条款 | Apache 2.0 |

也就是说，`pip install gemma` 装的是代码，不是权重；权重要单独从 Kaggle Hub 或 GCS 检查点加载。库与家族的对应关系也有一条硬边界：**这个库从 Gemma 2 起支持**，Gemma 1 没有对应的检查点枚举和模型类。

## 家族演进：从 Gemma 1 到 Gemma 4

| 代 | 权重上线时间 | 规模 | 该库的模型类 |
|---|---|---|---|
| Gemma 1 | 2024-02 | 2B、7B | 无（库不支持） |
| Gemma 2 | 2024-06 | 2B、9B、27B | `Gemma2_2B` / `Gemma2_9B` / `Gemma2_27B` |
| Gemma 3 | 2025-03 | 1B、4B、12B、27B（270M 于 2025-08 追加） | `Gemma3_270M` / `Gemma3_1B` / `Gemma3_4B` / `Gemma3_12B` / `Gemma3_27B` |
| Gemma 3n | 2025-06（HF 仓库 2025-06-03 创建） | E2B、E4B | `Gemma3n_E2B` / `Gemma3n_E4B` |
| Gemma 4 | 2026-03（HF 仓库 2026-03-02 起，12B 为 2026-05-23） | E2B、E4B、12B、26B A4B、31B | `Gemma4_E2B` / `Gemma4_E4B` / `Gemma4_26B_A4B` / `Gemma4_31B` |

几处容易写错的节点，对照官方口径修正一下：Gemma 2 首发是 9B 和 27B（2024-06-27 官方博客），2B 是后来补上的——7B 属于 Gemma 1，Gemma 2 从来没有 7B。Gemma 3n 不是"Gemma 3 的多模态版"，而是面向端侧的独立分支：E2B/E4B 里的 E 指 effective（有效参数），靠 per-layer embeddings（PLE）技术让实际参与计算的参数远小于总参数。Gemma 4 的官方发布口径是 2026 年 4 月（DeepMind 官网时间线），权重实际在 2026-03 初就上了 Hugging Face，库的支持随 v4.0.0 落地（CHANGELOG 记 2026-04-17，GitHub release 2026-05-13）。

## Gemma 4 现状：五档规格

Gemma 4 是目前家族的主力，技术报告已挂 arXiv（[2607.02770](https://arxiv.org/abs/2607.02770)）。按官方 model card 与源码定义，五档规格如下：

| 档位 | 参数量 | 上下文窗口 | 模态（输入） | 架构 |
|---|---|---|---|---|
| E2B | 有效 2.3B（含 embeddings 5.1B） | 128K | 文本、图像、音频 | Dense |
| E4B | 有效 4.5B（含 embeddings 8B） | 128K | 文本、图像、音频 | Dense |
| 12B | 11.95B | 256K | 文本、图像、音频 | Unified（encoder-free） |
| 26B A4B | 总 25.2B，激活 3.8B | 256K | 文本、图像 | MoE |
| 31B | 30.7B | 256K | 文本、图像 | Dense |

架构上有五处事实值得单独拎出来：

- **MoE 结构**：26B A4B 是家族里唯一的 MoE，源码 `Gemma4_26B_A4B` 的配置是每层 128 个专家、每个 token 激活 top-8——这就是"总参 25.2B、激活 3.8B"的来历，推理成本接近 4B 档而容量对齐 26B。
- **12B Unified 是 later addition**：encoder-free 架构直接吃原始音频与图像 patch，2026-05 权重才上线。`gemma` 库当前的四档检查点枚举里还没有 12B——model card 宣布了五档、库提供四档，这个时间差用的时候要心里有数。
- **音频**：原生支持在 E2B/E4B/12B 三档，最长 30 秒；视频按帧处理，最长 60 秒（1fps 口径）。库的 `Gemma4` 模型类内置 Conformer 音频编码器，`chat()` 有 `audio=` 参数。
- **词表**：所有档位统一 262,144（model card 写 262K，源码 `num_embed=262144`，两处对得上）。
- **推理特性**：全家族可配置 thinking mode（先输出推理轨迹再回答）、原生 function calling、原生 `system` 角色支持。训练数据覆盖 140+ 语言，知识截止 2025-01。

技术报告链接的现状：Gemma 1/2/3 的报告 README 里给的是 [goo.gle/GemmaReport](https://goo.gle/GemmaReport)、[goo.gle/gemma2report](https://goo.gle/gemma2report)、[Gemma3Report.pdf](https://storage.googleapis.com/deepmind-media/gemma/Gemma3Report.pdf)；Gemma 4 是 [model card](https://ai.google.dev/gemma/docs/core/model_card_4) + arXiv 2607.02770。

## 许可：代码和权重是两套，且分了代

这是选型时最值得较真的地方，也是介绍 Gemma 的文章最容易写错的地方：

- **仓库代码**：Apache 2.0，一直如此。
- **Gemma 1/2/3/3n 权重**：Gemma 专用使用条款（HF 上 license 标签为 `gemma`），商用可用但要接受 Google 的条款，含使用限制。
- **Gemma 4 权重**：**Apache 2.0**。HF 上 `google/gemma-4-E4B-it` 等模型卡的 frontmatter 已改为 `license: apache-2.0`，并链接官方 [gemma_4_license](https://ai.google.dev/gemma/docs/gemma_4_license) 页。这是家族第一次把权重放进标准开源许可。

如果你的应用依赖"权重可自由再分发、无附加条款"，Gemma 4 之前的代际都需要先读一遍 Gemma 条款再决定。

## 库的架构地图

真实代码结构（2026-10 main 分支）：

```
gemma/                  # 包根
├── gm/                 # 主包（API 对齐 Kauldron 的 kd 命名空间）
│   ├── nn/             # 模型定义：Gemma2/3 系列、gemma3n/、gemma4/（含 audio 子模块）
│   ├── text/           # 采样器：ChatSampler、Sampler、工具调用采样、tokenizer
│   ├── ckpts/          # CheckpointPath 枚举与权重加载
│   ├── data/           # 训练数据变换（如 Seq2SeqTask）
│   ├── evals/          # 评估（如 SamplerEvaluator）
│   ├── sharding/       # 分片
│   └── losses/ math/ tools/ vision/ typing/ ...
├── peft/               # 参数高效微调：LoRA 适配器、量化
├── research/           # 研究性项目：t5gemma（encoder-decoder 架构）
└── diffusion/          # Diffusion Gemma 适配器（实验性）
```

仓库根还有 `colabs/`（10 个官方 notebook：sampling、multimodal、finetuning、lora_finetuning、lora_sampling、quantization_aware_training、quantization_sampling、sharding、tokenizer、tool_use）和 `examples/`（classification、dpo、lora、multimodal、npo、seq2seq、sharding 七个脚本）。文档站 [gemma-llm.readthedocs.io](https://gemma-llm.readthedocs.io) 的指南导航与 colabs 一一对应。

检查点路径集中在 `gm.ckpts.CheckpointPath` 枚举里，命名规则是 `GEMMA<代>_<规模>_<PT|IT>`（Pre-trained / Instruction-Tuned），例如 `GEMMA4_E4B_IT` 指向 `gs://gemma-data/checkpoints/gemma4-e4b-it`。Gemma 2 系只有 2B/9B/27B——没有 7B。

## 一次多模态对话如何流过这个库

README 给的最小示例可以直接跑（`image1`/`image2` 是 `PIL.Image` 对象）：

```python
from gemma import gm

# Model and parameters (Gemma 4)
model = gm.nn.Gemma4_E4B()
params = gm.ckpts.load_params(gm.ckpts.CheckpointPath.GEMMA4_E4B_IT)

# Example of multi-turn conversation
sampler = gm.text.ChatSampler(
    model=model,
    params=params,
    multi_turn=True,
)

prompt = """Which of the 2 images do you prefer ?

Image 1: <|image|>
Image 2: <|image|>

Write your answer as a poem."""
out0 = sampler.chat(prompt, images=[image1, image2])

out1 = sampler.chat('What about the other image ?')
```

这条调用链在库内部发生的事（对应 `gm/text/_chat_sampler.py` 的类文档）：

1. `Gemma4_E4B()` 实例化模型结构，`load_params()` 从 GCS 拉对应检查点的权重。
2. `ChatSampler` 按模型的 tokenizer 版本自动选择底层采样器与提示格式，统一支持 Gemma 2/3/3n/4 四代。
3. `chat()` 收到 prompt 后自动加 BOS 和 turn 标签；`<|image|>` 占位符位置由视觉编码器填充图像特征，`<|audio|>` 同理。
4. 采样循环按 `sampling` 参数选定的方法生成 token（默认 Greedy），KV cache 状态由采样器自动维护。
5. 输出过滤 end-of-turn token；`multi_turn=True` 时对话历史自动进入下一轮上下文，所以第二轮直接问 "What about the other image?" 就能引用前两轮看过的图。

想控制生成随机性，参数挂在采样方法对象上，而不是直接挂在 ChatSampler 上——这是新手常踩的坑。四种方法都在 `gm.text` 下（源码字段为准）：

| 方法 | 字段（默认值） |
|---|---|
| `gm.text.Greedy` | 无（逐 token 取 argmax） |
| `gm.text.RandomSampling` | `temperature=1.0` |
| `gm.text.TopkSampling` | `temperature=1.0, k=1` |
| `gm.text.TopPSampling` | `p=0.9, temperature=1.0` |

```python
sampler = gm.text.ChatSampler(
    model=model,
    params=params,
    multi_turn=True,
    sampling=gm.text.TopPSampling(p=0.95, temperature=0.8),
)
```

另外两条 API 线索值得知道：`chat()` 的签名里有 `max_new_tokens`、`audio=`、`audio_lengths=` 等参数；`gm.text.Sampler` 是低层无状态版本（需手动拼 `<start_of_turn>` 等模板、手动传递状态），官方文档原话是 "For most use cases, prefer `gm.text.ChatSampler` instead"。

## 微调：Kauldron 体系下的 LoRA 三件套

这个库的微调不走自定义训练循环，而是基于 DeepMind 的 [Kauldron](https://github.com/google-deepmind/kauldron) 配置式训练框架。官方 LoRA 示例（`examples/lora.py`）的核心配置如下（省略了数据集构建与评估两段）：

```python
return kd.train.Trainer(
    seed=42,
    train_ds=_make_dataset(training=True, batch_size=batch_size, max_length=max_length),
    # Model definition
    model=gm.nn.LoRA(
        rank=4,
        model=gm.nn.Gemma3_4B(
            tokens="batch.input",
            text_only=True,
        ),
    ),
    # Load the weights from the pretrained checkpoint
    # Use `SkipLoRA` as the original checkpoint does not contain the LoRA
    # weights.
    init_transform=gm.ckpts.SkipLoRA(
        wrapped=gm.ckpts.LoadCheckpoint(
            path=gm.ckpts.CheckpointPath.GEMMA3_4B_IT,
        )
    ),
    num_train_steps=10_000,
    train_losses={
        "xentropy": kd.losses.SoftmaxCrossEntropyWithIntLabels(
            logits="preds.logits",
            labels="batch.target",
            mask="batch.loss_mask",
        ),
    },
    optimizer=kd.optim.partial_updates(
        optax.adafactor(learning_rate=0.005),
        # We only optimize the LoRA weights. The rest of the model is frozen.
        mask=kd.optim.select("lora"),
    ),
)
```

三件套各管一件事：`gm.nn.LoRA(rank=4, model=...)` 给模型包上 LoRA 适配器；`gm.ckpts.SkipLoRA` 让预训练权重加载时跳过尚不存在的 LoRA 参数；`kd.optim.partial_updates(..., mask=kd.optim.select("lora"))` 把优化器约束到只更新 LoRA 权重。运行方式是 `python -m kauldron.main --cfg=examples/lora.py --cfg.workdir=/tmp/...`。示例数据管线用 `gm.data.Seq2SeqTask` 包 TFDS 数据集（官方 demo 用 mtnt/en-fr 翻译集），评估用 `gm.evals.SamplerEvaluator`。

两个使用边界，都出自源码与官方示例本身：

- **LoRA 微调暂不支持多模态**。`examples/lora.py` 里留着官方 TODO："At the moment, LoRA fine-tuning with multimodal is not supported. Will be fixed soon."——示例里 `text_only=True` 就是这个原因。
- **梯度累积尚未实现**（同文件 TODO："Add Gradient accumenlation"）。batch size 在数据集层配置（示例值 16），别按其他框架的习惯找 `gradient_accumulation_steps` 参数。

全量微调走 `colabs/finetuning.ipynb`；量化相关有 `quantization_aware_training` 与 `quantization_sampling` 两个 notebook（QAT 路线，HF 上也能下到 `gemma-4-*-qat-q4_0-gguf` 量化产物）。想改架构做实验，`gm.nn.config.TransformerConfig` 暴露了完整结构参数（层数、注意力模式、sliding window 等），`docs/research.md` 有一个 12 层小 transformer 的完整示例。

## 权重获取：Kaggle Hub 是官方通道

库文档 `docs/checkpoints.md` 给的下载方式是 Kaggle Hub：

```python
import kagglehub

kagglehub.login()

weights_dir = kagglehub.model_download(f'google/gemma-3/flax/gemma3-4b-it')
```

要点：需要 `kagglehub.login()`（接受模型条款），选 **Flax** 变体（这个 JAX 库吃 Flax 格式），归档里是权重目录加 `tokenizer.model`。一个当前时点的坑，文档原话："Gemma 4 Flax checkpoints will be updated on Kaggle when possible"——即 Gemma 4 的 Flax 检查点在 Kaggle 上还在补齐过程中，通过 `gm.ckpts.load_params()` 走 GCS（`gs://gemma-data/`）加载是另一条不依赖 Kaggle 同步的路径。

## 采用建议：谁该用这个库，谁不必

**适合**：需要在 JAX/TPU 环境做 Gemma 微调研究或对齐实验的团队——Kauldron 配置式训练、sharding 支持和官方检查点同源是这里的不可替代项；想在 Gemma 架构上做结构改动的研究者（`TransformerConfig` 全参数暴露 + research/ 目录的可参考实现）。

**不必**：只是想把 Gemma 接进应用的开发者。Hugging Face `transformers` 直接支持全系 Gemma（HF 模型卡标注 `library_name: transformers`），量化 GGUF 产物（含 QAT q4_0）可直接进 llama.cpp/LM Studio 类工具，端侧还有 LiteRT 路线——这些生态的工程摩擦都更小。这个 JAX 库的 5.7k stars 与其说是热度，不如说是研究社区规模的反映。

**选代际**：新项目直接从 Gemma 4 起步——五档覆盖手机（E2B/E4B）到服务器（26B A4B/31B），权重已转 Apache 2.0，thinking mode、function calling、system role 都是应用侧马上用得上的能力；已有 Gemma 3 部署的，注意 3/3n 权重仍是 Gemma 专用条款，迁移前过一遍条款差异。

**两个现状风险**：仓库 README 自我声明 "This is not an official Google product"（官方支持按文档站和 issue 跟踪，无 SLA）；main 分支 CHANGELOG 已写入 v4.1.0（2026-06-11，"Release Diffusion Gemma"）但 tag 和 release 尚未发布——引用版本特性时以 PyPI 实际版本（当前 4.0.1，要求 Python ≥3.12）为准。

## 结尾

Gemma 这个仓库的价值不在"又一个推理库"，而在于它是 Gemma 权重的**同源官方实现**：模型结构定义、检查点枚举、Kauldron 训练配置三样东西放在一起，构成了一条从官方权重到自定义微调的最短 JAX 路径。Gemma 4 把家族带到了 dense+MoE 双架构、128K–256K 上下文、原生多模态（含音频）和 Apache 2.0 权重许可的位置，这个库也随 v4.0.0 完成了对应。对 JAX 技术栈的团队，它就是正解；对其他技术栈，知道它的存在和边界，避免在选型时把它误当成"Gemma 的唯一官方入口"，就够了。

---

**相关资源：**

| 资源 | 链接 |
|------|------|
| GitHub | https://github.com/google-deepmind/gemma |
| PyPI | https://pypi.org/project/gemma/ |
| 文档站 | https://gemma-llm.readthedocs.io/ |
| Gemma 官网 | https://ai.google.dev/gemma |
| Gemma 4 model card | https://ai.google.dev/gemma/docs/core/model_card_4 |
| Gemma 4 技术报告 | https://arxiv.org/abs/2607.02770 |
| Hugging Face 权重 | https://huggingface.co/google |
