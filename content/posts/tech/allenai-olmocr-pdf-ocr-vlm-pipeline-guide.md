---
title: "olmOCR：用 7B VLM 把 PDF 线性化成 LLM 训练语料"
date: "2026-07-01T21:03:00+08:00"
lastmod: "2026-09-13T00:00:00+08:00"
slug: "allenai-olmocr-pdf-ocr-vlm-pipeline-guide"
github_repo: "allenai/olmocr"
source_key: "gh:allenai/olmocr"
description: "Ai2 的 olmOCR 是一个把 PDF、扫描件、图片转成自然阅读顺序 Markdown/纯文本的 7B VLM 工具链：v1 用大模型离线标注数据微调小模型，v0.4.0 引入 RLVR（6 类单元测试当奖励 + 合成数据），在 olmOCR-Bench 上拿到 82.4 总体分（7B 模型，百万页 200 美元以内），模型、训练代码与推理代码全部开源。本文拆它的 prompt 结构、结构化解码、训练配方、多节点 S3 队列、bench 设计，以及在 LLM 训练数据准备里的位置。"
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["OCR", "VLM", "PDF", "vLLM"]
draft: false
---

# olmOCR：用 7B VLM 把 PDF 线性化成 LLM 训练语料

做 LLM 预训练或 SFT 数据准备时，几乎都会被 PDF 卡住：arXiv 论文双栏加公式，PyMuPDF 提出来的纯文本读不通；旧扫描件没有文字层，tesseract 认错或漏掉；财报、杂志的多列表格和嵌入图表，页眉页脚还干扰阅读顺序。传统 OCR 管"识别字符"不管"理解版面"，单字准确率再高，跨段落、跨栏、跨页的自然阅读顺序也很难还原。

Ai2（Allen Institute for AI）的答案是换一条路：直接用 7B 视觉语言模型把整页渲染图当输入，端到端输出"自然阅读顺序"的纯文本或 Markdown。这就是 olmOCR。它不做发票、车牌这类狭义 OCR，目标是给 LLM 训练语料线性化 PDF，把零散文档变成干净的 token 流。

## 定位与核心数字

| 维度 | 内容 |
|---|---|
| 仓库 | allenai/olmocr，19.5k stars / 1.6k forks（GitHub API 2026-09-13 验证） |
| 定位 | 把 PDF / 扫描件 / 图片线性化为干净 Markdown 的 7B VLM 工具链 |
| 模型 | allenai/olmOCR-2-7B-1025-FP8，7B 参数，默认 FP8 |
| 许可证 | Apache-2.0 |
| 成本 | 百万页低于 200 美元（v1 论文成本分析：L40S 约 176 美元、H100 约 178 美元） |
| olmOCR-Bench 总评 | 82.4 ± 1.1 |
| 开源范围 | 模型权重 + 训练代码 + 推理代码 + 数据 + bench |

与 Mistral OCR 这类 API 服务的差别在于：权重、训练代码、推理代码全开源。你可以微调自己的版本，也可以从 v0.2.0 起的干净训练代码重新训练一个针对自己 PDF 分布的领域模型。

成本账同样值得先看。同一份论文表里，走 GPT-4o Batch API 转一百万页要 6,240 美元以上，olmOCR 约 176 美元，差距来自模型规模与推理引擎：7B 模型 + vLLM 多卡扩展，和调用闭源大模型的 token 计费不在一个量级。

## 一张图看懂四层流水线

olmOCR 的仓库按研究项目工程化的方式分层。下面这张图把一页 PDF 从输入到输出的路径，以及训练侧怎么喂回模型，放在一起看。

```mermaid
flowchart TD
    A["PDF / PNG / JPEG"] --> B["poppler-utils 渲染位图"]
    B --> C["Prompt：整页图像（v2 起无 anchor）"]
    C --> D["7B VLM（vLLM，默认 FP8）"]
    D --> E["结构化输出（guided YAML）"]
    E --> F["Dolma 文档 / Markdown"]
    G["SFT基线（Qwen2.5-VL 基座）"] --> D
    H["RLVR：单元测试奖励"] --> G
    I["合成 HTML 渲染数据"] --> G
```

| 层 | 关键内容 | 职责 |
|---|---|---|
| 数据层 | poppler-utils | PDF → 高分辨率位图渲染 |
| 推理层 | vLLM + guided decoding | 加载 FP8 模型，生成结构化输出 |
| 训练层 | SFT + RLVR + 合成数据 | 训练与微调流水线 |
| 部署层 | CLI / S3 多节点 / Beaker / Docker | 单机到百万级批处理 |

## 核心机制：VLM 怎么"读"一页 PDF

核心是把"读 PDF"建模成"图→文"任务，而不是逐字符识别。

### 页面渲染与 anchor text 的兴衰

olmOCR 依赖 `poppler-utils` 把 PDF 渲染成位图，分辨率由 `--target_longest_image_dim` 控制最长边。喂给模型什么，v1 和 v2 走了两条路。

v1 的答案是 document anchoring，也是整个方案里最反直觉的一点：born-digital PDF 内部本来就带着文字坐标，直接放弃它、让模型从位图里凭空读，是浪费。v1 用 pypdf 抽出文字块和坐标，拼进 prompt 当 anchor text——它只是"待校对的原稿"，不要求完整可靠。有了这份 hint，任务从"从图像里抠字符"降级成"理解版面 + 对着原稿校对"；v1 论文的消融显示它在推理端的直接增益有限（anchored 与否只差约 1 分），主要价值在提升标注数据的准确率。纯扫描件没有文字层时，prompt 里这段留空，模型退回纯视觉阅读。

v0.4.0 的 olmOCR 2 把这份 hint 撤了：推理 prompt 只含整页图像，`--target_anchor_text_len` 参数的帮助文本明确写着"新模型不使用"。anchor 当初要解的版面还原问题，v2 改用训练来解决。

系统依赖：

```bash
sudo apt-get update
sudo apt-get install poppler-utils ttf-mscorefonts-installer msttcorefonts \
  fonts-crosextra-caladea fonts-crosextra-carlito gsfonts lcdf-typetools
```

### Prompt 结构

prompt 不是"OCR 这张图"这种开放指令，而是一份规定输出格式的工程 prompt。v1 版本把版面规则也写死在里面：页眉页脚只在首次出现时输出一次、空页输出空、多列布局按自然阅读顺序、公式用 LaTeX 记法、表格输出 Markdown。

到了 olmOCR 2，这些规则从 prompt 里撤出，搬进了训练数据——训练集 mix-1025 统一了公式记法，表格改用 HTML 格式。现在的 prompt 只剩输出契约：公式转 LaTeX，表格转 HTML，图表用 `![描述](起始x,起始y,宽,高)` 标注位置，输出以一段 YAML front matter 开头。

把格式写进 prompt 而不是交给模型临场发挥，原因一直没变：下游是批量脚本，输出格式一不稳定，后处理代码就要跟着改。

### 结构化输出（guided decoding）

`--guided_decoding` 启用后，vLLM 约束模型的输出必须符合一个 YAML 结构，把"页面属性"和"正文内容"拆成两个 token 流。模型先判断这页是不是表格、是不是纯图表、方向要不要旋转，再写 `natural_text`：

```yaml
primary_language: "en"
is_rotation_valid: true
rotation_correction: 0
is_table: false
is_diagram: false
natural_text: |
  <自然阅读顺序的正文>
```

这样做的直接好处是后处理方便：下游脚本可以解析出 `is_diagram: true` 的页直接跳过，不必再跑一遍模型。方向判断是早期版本的高频错误源，v0.3.0 的模型发布专门修了自动旋转检测，也修了空白页幻觉——空文档不再被脑补出内容；v0.4.0 继续沿用这套结构化输出。

### 推理后端

默认本地 vLLM。README 的版本记录显示，v0.1.75 起推理管线从 SGLang 切到 vLLM（Docker 镜像同步升到 CUDA 12.8），v0.2.1 起默认 FP8——README 口径是跑得更快、单文档重试明显变少。也支持任何 OpenAI 兼容端点，`--server` 指向远程 vLLM、Cirrascale、DeepInfra、Parasail 等已验证的供应商。本地单卡最低 12 GB 显存（RTX 4090 / L40S / A100 / H100），另需约 30 GB 磁盘。

大规模跑的时候，工程细节比模型本身更影响吞吐。v1 论文里的推理管线包含重试、旋转修正、重复处理和降级回退四层防护：单页解码失败会带着随机种子重试；检测到旋转就按角度修正后重跑；输出出现长串重复文本时回退到更保守的采样参数。这些逻辑大多不用改代码，通过 `--max_page_retries`、`--pages_per_group` 这类参数控制。

## 训练流水线：从 SFT 到 RLVR

v0.2.0 起开源了清理过的训练代码，这才是仓库里值得单独看的部分。

### v1：大模型标注，小模型服务

v1 的做法是 teacher-student。训练集 olmOCR-mix-0225 有 26 万页，来自 10 万+ 抓取的 PDF，覆盖图形、手写、低质量扫描；标注不是人做的，而是让 GPT-4o 按结构化输出格式把页面转成文本当 ground truth，再用这份数据微调 7B 学生模型（基座是 Qwen2-VL-7B-Instruct）。这也是"7B 打平闭源大模型"的成本结构来源：贵的大模型只用于离线标注一次，线上推理跑的是便宜的小模型。

### v2：单元测试当奖励

v0.4.0 引入 RLVR（可验证奖励的强化学习）。OCR 这任务难做强化学习，因为"输出对不对"没有稳定的奖励信号——编辑距离这类传统度量会惩罚合法但不同的写法：浮动图注放图前还是图后都算对，公式换个等价写法也算对，编辑距离却照样扣分。

olmOCR 2 的做法是把判对错拆成一组成/败的二进制单元测试，用 GRPO 训练：同一页采样 28 个候选输出，奖励就是通过的测试比例，按组内相对优势更新策略。

| 测试类型 | 检查什么 |
|---|---|
| 文本存在性 | 关键短语、公式是否精确出现在输出里 |
| 文本不存在性 | 页眉、页脚、页码这类噪声是否被误收进正文 |
| 自然阅读顺序 | 句子/段落的先后是否符合人类阅读顺序 |
| 表格准确性 | 单元格的相对位置与数值是否正确 |
| 数学公式准确性 | 用 KaTeX 渲染模型输出与参考公式，比较视觉结构 |
| 基线鲁棒性 | 无长重复 n-gram、无非目标语言字符 |

论文给的配方很朴素：先在 olmOCR-mix-1025 上做一 epoch SFT（基座换成 Qwen2.5-VL-7B），再在合成数据集 olmOCR-synthmix-1025（论文正文写作 olmOCR2-synthmix-1025）上做一 epoch RL，然后用 6 个不同随机种子重复 RL——3 个用 token 级、3 个用序列级重要性采样——最后对 6 个 checkpoint 做权重平均（souping）。效果上，olmOCR 2 在 olmOCR-Bench 拿到 82.4，比半年前的初版（68.2）高 14.2 分，提升最集中的正是单元测试盯得最紧的公式、表格和多列版面。

### 合成数据怎么规模化

单元测试需要 ground truth 才能判对错。olmOCR-Bench 的原始测试用例全部靠人工创建和校验，论文说这花了数小时的工作量，撑不起 RL 训练的规模。团队的做法是把"造测试"流水线化：先从真实 PDF 里采样难例页面（arXiv 数学论文、旧扫描、多列版式），然后让通用 VLM（`claude-sonnet-4-20250514`，约 0.12 美元一页）迭代三轮——分析版面、把页面渲染成语义化 HTML、对照原图精修。测试用例直接从 HTML 语义标签里自动提取：`<header>`、`<footer>` 变成"不该混进正文"的检查，KaTeX 公式变成公式测试，随机抽单元格变成表格测试。

最终数据集 olmOCR-synthmix-1025 只有 2,186 页，却产出 30,381 条测试用例；渲染出的页面图像配上 HTML 源码，同时充当 SFT 与 RL 的监督信号。这个设计让转换模型的幻觉伤不到测试本身——测试只依据 HTML 输出生成，就算 VLM 认错了字，测试仍然成立。

## 一次转换怎么流过系统

以本地 GPU 为例，从安装到拿到结果：

```bash
# 干净环境（README 要求，避免依赖冲突）
conda create -n olmocr python=3.11
conda activate olmocr

# 本地 GPU 推理（含 PyTorch，约 2GB+）
pip install olmocr[gpu] --extra-index-url https://download.pytorch.org/whl/cu128

# 推荐装 flashinfer 提速
pip install https://download.pytorch.org/whl/cu128/flashinfer/flashinfer_python-0.2.5%2Bcu128torch2.7-cp38-abi3-linux_x86_64.whl

# 下载示例 PDF 并转换
curl -o sample.pdf https://olmocr.allenai.org/papers/olmocr_3pg_sample.pdf
olmocr ./localworkspace --markdown --pdfs sample.pdf

# 查看结果
cat ./localworkspace/markdown/sample.md
```

流程是：`poppler-utils` 逐页渲染位图 → vLLM 加载 FP8 模型（权重默认从 Hugging Face 拉取）→ 逐页生成结构化 YAML → 把 `natural_text` 写成 Markdown 文件，同时按 Dolma 格式落到 workspace。没有 GPU 时用 `--server` 指向远程 vLLM 或外部供应商，装轻量版 `pip install olmocr` 即可（省掉约 2 GB 的 PyTorch 依赖）。

## olmOCR-Bench：它测的和它测不了的

olmOCR-Bench 是仓库自带的一套评测，覆盖 7,000+ 测试用例、1,400 篇文档，按 8 类版面铺开：arXiv、老扫描数学、表格、老扫描、页眉页脚、多栏、密集小字、干净基线。它故意把"文档特征维度"铺开，而不是只给一个干净的英文印刷体基准。

README 公布的 v0.4.0 结果：

| 系统 | 规模 | 总评 |
|---|---|---|
| Mistral OCR API | 闭源 | 72.0 ± 1.1 |
| Marker 1.10.1 | 开源 | 76.1 ± 1.1 |
| MinerU 2.5.4* | 开源 | 75.2 ± 1.1 |
| DeepSeek-OCR | 开源 | 75.7 ± 1.0 |
| PaddleOCR-VL* | 开源 | 80.0 ± 1.0 |
| Infinity-Parser 7B* | 7B | 82.5 ± ? |
| Chandra OCR 0.1.0* | 开源 | 83.1 ± 0.9 |
| **olmOCR v0.4.0** | **7B** | **82.4 ± 1.1** |

两个值得注意的点：带 \* 的模型用了非公开训练数据或额外微调，olmOCR v0.4.0 是完全开源的一方；7B 级别模型整体打平甚至压过部分更大的商用模型，这是"小而专"的红利。

分项数字比总分更有信息量。olmOCR v0.4.0 的强项集中在老扫描数学（82.3）、表格（84.9）、页眉页脚（96.1）和多栏（83.7）——正是 RL 训练和单元测试盯着的版面；弱项在老扫描（47.7）和密集小字（81.9）。低分辨率扫描是所有模型共同的洼地：Mistral 只有 29.3，Marker 33.5。换句话说，v0.4.0 相对 v0.3.0 的约 4 分提升不是均匀撒的，而是定向补在公式、表格、多列上。

不能从这张表推出来的东西同样重要。总分是英文文档的整体分，推不出中文、手写、极低分辨率扫描的表现；它衡量的是"整页文本还原质量"，不等于"下游 LLM 训练收益"。具体到你的 PDF 分布，得拿你自己的样本跑一遍才知道。

## 部署：四种路径

**本地 GPU**：上面本地转换的流程就是最常用的一种，适合单机批处理。跑大批量时如果报 `too many open files`，先 `ulimit -n 65536`。

**远程 vLLM / 外部供应商**：无本地 GPU 时用 `--server` 指向远程端点，README 已验证 Cirrascale（$0.07/$0.15 每百万输入/输出 token）、DeepInfra（$0.09/$0.19）、Parasail（$0.10/$0.20）。服务端模型名要和 `--model` 一致：

```bash
vllm serve allenai/olmOCR-2-7B-1025-FP8 --max-model-len 16384
```

**S3 多节点**：要处理百万级 PDF 时，olmOCR 支持从 S3 读 PDF、用 S3 桶协调多节点。第一个节点建队列并开始转换，后续节点自动 join 同一个队列：

```bash
# 第一个节点
olmocr s3://my_s3_bucket/pdfworkspaces/exampleworkspace \
  --pdfs s3://my_s3_bucket/jakep/gnarly_pdfs/*.pdf

# 后续节点自动领取任务
olmocr s3://my_s3_bucket/pdfworkspaces/exampleworkspace
```

**Docker**：最省心，但要拉大镜像。带模型的镜像约 30 GB：

```bash
docker pull alleninstituteforai/olmocr:latest-with-model
docker run --gpus all \
  -v $(pwd):/workspace \
  alleninstituteforai/olmocr:latest-with-model \
  -c "olmocr /workspace/output --markdown --pdfs /workspace/sample.pdf"
```

Beaker 是 Ai2 内部集群方案，对外用户一般用 S3 多节点就够了；需要按批调度 GPU 时，`--beaker` 标志可以在集群里拉起指定数量的 worker。

## 常见问题与排查

**显存不够**：模型是 FP8 量化，单卡最低 12 GB。再低就放弃本地，装轻量版 `pip install olmocr`，`--server` 指向远程供应商。

**报 too many open files**：文件描述符不够，先 `ulimit -n 65536` 再跑。

**输出全是空白**：v0.3.0 修过空白文档幻觉；如果页面本身是纯图表，会被解析为 `is_diagram: true` 跳过，属正常行为，不是故障。

**服务端模型名对不上**：`--server` 模式下，服务端 vLLM 的模型名必须与 `--model` 一致（例如都是 `allenai/olmOCR-2-7B-1025-FP8`），否则请求会失败。

**中文或特殊字体渲染异常**：系统依赖步骤里的 Caladea / Carlito 等字体是给页面渲染用的，缺字体会直接影响位图质量和识别效果。

## 适用边界与采用建议

**适合**：面向 LLM 预训练/SFT 的数据团队，需要统一 PDF 线性化器保证语料一致性；学术研究组把 arXiv 旧文批量线性化喂给本地 RAG；需把内部合同、报告做成"语义检索"的出版社、法务、咨询。

**谨慎**：手写体虽然列在支持范围内，但模型主要针对印刷文档优化，手写/草书这类退化样本的可靠性没有量化保证；极低分辨率扫描、跨页大表格、极小语种。olmOCR-Bench 是英文文档基准，中文等语种的水准要单独验证。

**不建议**：单文件临时转换——用现成截图对话工具更省事；高 QPS 商用 OCR——它是研究工具，不是带 SLA 的服务。

## 结语

olmOCR 不是又一个"OCR 工具"，它把"PDF 线性化"从工具问题升级成了模型问题：用 7B VLM 端到端还原阅读顺序，再用单元测试把"读得对不对"变成可验证、可训练的奖励信号。在你只需要快速转几个文件时它重了些，但如果你要系统性地把一批 PDF 变成 LLM 训练语料，权重、训练、推理全开源这一条，让它值得放进评估清单。

---

**仓库**：<https://github.com/allenai/olmocr>
**在线 demo**：<https://olmocr.allenai.org/>
**论文 v1**：[olmOCR: Unlocking Trillions of Tokens in PDFs with Vision Language Models](https://arxiv.org/abs/2502.18443)
**论文 v2**：[olmOCR 2: Unit Test Rewards for Document OCR](https://arxiv.org/abs/2510.19817)
**模型权重**：[allenai/olmOCR-2-7B-1025-FP8](https://huggingface.co/allenai/olmOCR-2-7B-1025-FP8)
**训练数据**：[olmOCR-mix-1025](https://huggingface.co/datasets/allenai/olmOCR-mix-1025)、[olmOCR-synthmix-1025](https://huggingface.co/datasets/allenai/olmOCR-synthmix-1025)
