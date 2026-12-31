---
title: "MinerU：把复杂 PDF 与 Office 文档转成可定位引用的结构化语料"
date: "2027-01-01T02:57:47+08:00"
slug: "mineru"
github_repo: "opendatalab/MinerU"
github_repo_id: "R_kgDOLZpAvQ"
source_key: "gh:opendatalab/MinerU"
description: "MinerU 4.5 面向大模型与智能体工作流解析 PDF、扫描件与 Office 文档，输出 Markdown 和结构化 JSON，支持分档推理、文档库分页读取与原文定位。"
draft: false
categories: ["技术笔记"]
topics: ["ai-agent"]
tags: ["PDF 解析", "OCR", "版面分析", "多模态文档", "Markdown"]
---

把 PDF 喂给大模型，最麻烦的不是把文字抠出来，而是三件事同时成立：双栏和跨页表格不被读乱，公式与图注各归其位，模型给出的每句结论还能指回原文件的页码或区块。传统纯文本抽取器一旦碰到扫描件、折页大图或嵌套表格就会丢失结构；而只用视觉大模型整页硬啃，成本和速度又常常压不住批量语料库。

MinerU 在 4.5 这一代给出的答案是一条分层流水线：底层用 DocVortex 处理原生 Office 与文档几何，上层按任务难度选择四档解析能力，再向上提供一次性转换的 `mineru-kit` 和带缓存检索的文档库 `mineru`。它既可以给人类批量转 Markdown，也可以通过技能包和 CLI 让智能体按页阅读长文档。本文按项目导读的方式梳理它的架构分工、四档取舍、最小用法与真实版本迭代里暴露出来的坑。

## 目录

- [定位与设计目标：从“转成文本”转向“可引用的语义块”](#定位与设计目标从转成文本转向可引用的语义块)
- [架构拆解：MinerU、DocVortex 与四类服务各管什么](#架构拆解minerudocvortex-与四类服务各管什么)
- [解析档位与官方基准数据怎么读](#解析档位与官方基准数据怎么读)
- [最小上手：一次性转换、Python SDK 与文档库三条路](#最小上手一次性转换python-sdk-与文档库三条路)
- [坐标协议与版本升级：4.5.6 之后为什么裁图错位了](#坐标协议与版本升级456-之后为什么裁图错位了)
- [常见错误与排查（FAQ）](#常见错误与排查faq)
- [自测与下一步进阶](#自测与下一步进阶)
- [参考资料](#参考资料)

## 项目速览

| 项目信息 | 内容 |
| --- | --- |
| 仓库 | [opendatalab/MinerU](https://github.com/opendatalab/MinerU) |
| Stars / Forks | 90,425 / 7,262（2027-01-01 核对） |
| 主要语言 | Python |
| 许可证 | Other |
| 最新 Release | mineru-4.5.8-released（2026-12-30） |
| 最近代码提交 | 2026-12-30（分支 `master`） |
| 热度来源 | daily 第 4 名、weekly 第 4 名 |
| 官方定位 | Transforms complex documents like PDFs and Office docs into LLM-ready markdown/JSON for your Agentic workflows. |

## 定位与设计目标：从“转成文本”转向“可引用的语义块”

早期 PDF 解析工具的核心指标是字符准确率，但到了检索增强生成和智能体工作流里，真正的瓶颈变成了结构保真与证据回溯。一段从双栏论文里抽出来的纯文本，左栏末尾可能接着右栏中间的一句话；一张跨页财务表如果断成两截，大模型就会把下一页的行错配到上一页的表头。

MinerU 的设计目标正是围绕这类问题展开的：把 PDF、OFD、扫描图片以及 Office 文档转换为面向大模型的 Markdown 与结构化 JSON，同时保留版面块、坐标和原文定位信息。根据 [pyproject.toml](https://github.com/opendatalab/MinerU/blob/master/pyproject.toml)，它要求 Python `>=3.11,<3.15`，核心包自带 ONNX Runtime 与 llama.cpp，支持本地 CPU 推理，模型在首次使用时下载。

在开源授权上有一点需要先留意：它不再是单纯的 Apache 2.0，而是采用 [MinerU Open Source License](https://github.com/opendatalab/MinerU/blob/master/LICENSE.md)，官方说明为“基于 Apache 2.0 并附带额外条件”。商用或再分发前应当阅读仓库根目录的 `LICENSE.md` 原文，不要默认它等同于标准 Apache 2.0。

## 架构拆解：MinerU、DocVortex 与四类服务各管什么

读源码或查报错前，先分清仓库里几个名字相近的组件能省很多时间。`docs/next/architecture.md` 把职责边界写得相当明确：

- **DocVortex**：拥有原生格式解析、PDF 基础访问、schema、确定性后处理、素材管理、七种通用渲染器与导出。像 Word、WPS、iWork、EPUB 这类本身就有文档结构的格式，由 DocVortex 原生解析，不必先转成 PDF。
- **MinerU 主包**：负责 OCR、视觉语言模型（VLM）、Hybrid 混合路径、模型生命周期、可选 LLM 增强、tier 档位策略、CLI/API/Gradio/Doclib，以及 Content List V1/V2 协议。依赖方向是单向的：MinerU 调用 DocVortex 的公开接口，不反向耦合。
- **统一分析门面**：`MinerUParser` 准备好本地输入后调用 `backend/analyze.py` 的统一同步/异步门面。PDF 按 effort 与 `parse_mode` 走原生或推理路径；确定性的 MiddleJson 生成后才会执行 MinerU 可选增强，ModelJson 只在内部流程使用。

[docs/next/architecture.md](https://github.com/opendatalab/MinerU/blob/master/docs/next/architecture.md) 还给出了四类服务端组件的对比，最容易混淆的是 V1 API 与 Doclib HTTP 接口并不互通：

| 服务组件 | 代码入口 | 状态与职责范围 |
| --- | --- | --- |
| V1 API Server | `mineru/parser/api_server.py`、`mineru/tasks/` | 上传、逐文件执行、结果 Files 与租约；任务和索引在当前进程内 |
| Router | `mineru/kit/router/` | worker 发现、认证、调度、公共 ID 映射、源缓存与结果租约 |
| file-parse | `mineru/kit/file_parse/` | 用 SQLite 保存 request_id 及上游引用，支持有条件恢复 |
| Doclib server | `mineru/doclib/app.py`、`server.py`、`client.py` | 本地文档身份、路径、解析缓存、索引与运行时设置；走 `/api/v1` |

Doclib 客户端不是写死端口连接，而是通过 endpoint 文件发现本机的 Unix Domain Socket 或 loopback TCP。理解这一点后，就会明白为什么“API 服务在跑”不等于“`mineru read` 能读到缓存”。

## 解析档位与官方基准数据怎么读

MinerU 4.5 把解析质量与速度拆成了 `flash`、`basic`、`standard` 和 `advanced` 四档。官方在 README 里给出了档位指南链接，在线 Demo 也能免费试档：HuggingFace Space 受 ZeroGPU 限制只开放 `flash` 和 `basic`，ModelScope 演示站则四档全开。

按 README 的官方自报数据（全部使用 OmniDocBench 1.6 评分器计算）：

- `standard` 在标准集 OmniDocBench 1.6 上为 95.71，在退化集 Real5-OmniDocBench 上为 95.07（下降 0.64 分），在 Wild-OmniDocBench 上为 91.85。官方特意注明 Real5 与 Wild 使用的是 1.5 版本的真值（GT），不能直接与用 v1.5 评分器的榜单横向比分数。
- `basic` 在 OmniDocBench 1.6 上为 93.07，完整小模型组合体积控制在约 400 MB。官方自报相对 4.4 版本的速度提升为：Windows/Linux ONNX GPU 约 3 倍，Mac Torch GPU 约 2 倍，ONNX CPU 约 1.3 倍以上。

这些数字能说明两件事：一是官方把主要模型压缩力气花在了让小模型接近大模型的表格解析能力上；二是退化测试（旋转、透视、模糊等）下的分数掉幅确实不大。但它们推不出你本机处理一份三百页扫描 PDF 的真实耗时——端到端延迟还取决于 PDF 页面渲染、模型首次加载、CPU/GPU 硬件代际以及你选的输出格式。选型时最稳妥的做法是拿自己业务里最难的十页样张，在 `basic` 和 `standard` 上各跑一次对照。

原生格式输入有一个实用的边界需要记牢：4.5.7 起 Flash 档可以直接处理未加密且兼容 Microsoft Office 格式的 `.wps`、`.et`、`.dps` 文件，以及未加密的现代单文件 Pages、Numbers 和 Keynote；LaTeX 支持不超过 8 MiB 的 UTF-8 单文件（`.tex`、`.latex`），解析时不会执行 TeX 命令，也不会加载外部文件。遇到加密文档或跨多个外部文件的 TeX 工程，别指望 `flash` 直接吞下。

## 最小上手：一次性转换、Python SDK 与文档库三条路

日常临时转几份文件，用 `mineru-kit parse` 最省心——它处理本地文件不需要先启动文档库服务，默认解析 PDF 全部页面，第一次运行会自动拉取所需模型。官方给出的隔离安装流程如下：

```bash
pip install uv
uv venv .mineru --python 3.12
source .mineru/bin/activate
uv pip install -U "mineru>=4.0,<5"
mineru-kit parse document.pdf -o document.md --tier standard
```

如果希望有一个浏览器界面来对照原文审阅解析结果，可以加装 `webui` 扩展并启动（它对应独立的 `mineru-webui` 包，把核心 wheel 体积从 3.8 MB 压到了 1.1 MB）：

```bash
uv pip install -U "mineru[webui]>=4.0,<5"
mineru-kit webui
```

写 Python 代码集成时，直接用 SDK 同步解析即可，不必拉起常驻服务。下面这段代码与官方 README 的 Python SDK 示例一致，一次解析同时导出 Markdown 与结构化 JSON：

```python
from pathlib import Path

from mineru import parse

if __name__ == "__main__":
    result = parse("document.pdf", tier="standard")
    Path("document.md").write_text(result.markdown(), encoding="utf-8")
    Path("document.json").write_text(result.to_json(), encoding="utf-8")
```

如果场景变成了“让智能体在几千份合同里查条款并引用页码”，就该切换到文档库命令 `mineru` 了。先执行 `mineru server start` 启动 Doclib，但要注意两个默认行为：

1. 本地解析服务初始处于未启用状态。先用 `mineru server status --json` 检查 `standard` 或 `basic` 是否可用；原生 Word 等文档直接使用本地 `flash`，不依赖这个开关。
2. `mineru parse report.pdf --json` 默认只请求前 10 页。想继续往后读，要从返回结果的 `content.next_request` 里取出非空的 `page_range` 和 `after`，分别作为下一次 `parse` 的 `--pages` 与 `--after` 传回去。`read "<locator>"` 只读已缓存内容，不会替你触发新解析；确认需要整本 Markdown 时再用 `mineru parse report.pdf --pages all -o report.md`。

想省掉给智能体解释这些参数的功夫，可以直接安装官方维护的技能包：`npx skills add opendatalab/MinerU --skill mineru --global --yes`。技能定义文件位于 [skills/mineru/SKILL.md](https://github.com/opendatalab/MinerU/blob/master/skills/mineru/SKILL.md)，它会引导代理分批读页、核对表格公式并引用原页码。没有 `npx` 环境时，手动把该文件存为代理全局技能目录下的 `mineru/SKILL.md` 效果相同。

## 坐标协议与版本升级：4.5.6 之后为什么裁图错位了

如果你的下游代码依赖解析结果里的边界框坐标去裁图，4.5.6 是一次需要留意的协议变更。从该版本的 Release 说明看，Middle JSON 升到了 2.1：包括算法在内的视觉块，其一级 `bbox` 现在覆盖“主体加上同页已绑定且有坐标的说明文字（题注、脚注）”。

这么做的好处是整组定位和引用更完整——图、表和对应的图注在页面上连成一个可点击的整体；副作用则是：如果你的裁图脚本还读最外层的 `bbox`，就会把图注一起裁进去。官方给出的迁移规则是：自行裁图改读 `block.body.bbox`；而 Content List V1/V2、Structured Content 以及文档库截图接口仍然沿用主体框。具体字段结构可以在 [output_files 参考文档](https://github.com/opendatalab/MinerU/blob/master/docs/zh/reference/output_files.md) 里核对。

已入库的旧文档不必全部重跑：Doclib 可以直接读取支持的历史缓存；单独落盘的旧 Middle JSON 则可以用原始 Model JSON 2.0 和素材重新生成，或者干脆重新解析源文档。SDK、服务端和 WebUI 一起升级，能避免两端协议对不齐。

## 常见错误与排查（FAQ）

**FAQ 1：横向表格转正后，页码 `089` 被读成了 `680`。**
这是混合方向扫描件的典型问题，官方在 4.5.8 中专门修过（对应 issue #6003）：页面里的横放表格被旋转扶正时，页码可能跟着被转歪。修复逻辑是在转正后回到原图核对疑似被转歪的页码。如果旧版本出现这种字符误读，优先把 `mineru` 升到 4.5.8，并用 `pip install -U "mineru==4.5.8"` 升级。

**FAQ 2：升级后 WebUI 打不开或报依赖版本不匹配。**
4.5.8 的 `webui` 扩展在 `pyproject.toml` 里精确钉住了 `mineru-webui==4.5.8`。只升级主包 `mineru` 而留着旧版 `mineru-webui`，很容易出现前端或接口不一致。使用 WebUI 时两个包必须一起升到同一版本，例如执行 `pip install -U "mineru[webui]==4.5.8"`；4.5.8 还要求 `docvortex>=0.11.2,<0.12`（继承自 4.5.7 的依赖约束），让包管理器一起解析依赖比单独 `--no-deps` 覆盖更稳妥。

**FAQ 3：在 Windows 上用 `mineru[torch]` 或 `mineru[full]`，GPU 没有跑起来。**
基础包（ONNX Runtime 路径）本身已经支持 Windows 上的 NVIDIA、AMD、Intel GPU（含核显）加速，不需要额外装 CUDA 工具包。只有当你切到 `mineru[torch]` 或 `mineru[full]` 走 NVIDIA CUDA 推理时，才必须另外安装 CUDA 以及 CUDA 版 PyTorch。想通过 WSL2 使用 vLLM 的话，官方要求必须在 WSL2 环境内部安装 `mineru[full]`，并且明确建议大多数 Windows 用户直接用原生 Windows 安装。

**FAQ 4：文档库命令执行了，但 PDF 没有解析结果或 `read` 返回空。**
先分清三个命令的职责：`mineru parse` 负责请求解析，`mineru read` 只读取已缓存内容（[docs/next/architecture.md](https://github.com/opendatalab/MinerU/blob/master/docs/next/architecture.md) 明确写了 `read` 不自动新建解析），`mineru search` 只搜索已建索引的文本。遇到读取为空时按顺序排查：`mineru server status --json` 看解析服务是否启用 → 对目标文件跑 `mineru parse` → 翻页读完后再用 `read` 或 `search`。Word 文档更新过批注后想让旧缓存刷新，可用 `mineru parse report.docx --force` 强制重解析并更新搜索索引。

**FAQ 5：分享导出的 Word / Keynote Markdown 时担心泄露隐私。**
4.5.7 的发行说明专门加粗提醒过：导出的内容默认包含批注作者、已解决的批注和 Keynote 演讲者备注（隐藏幻灯片会被跳过）。把文件发外部或喂给外部模型前，先检查导出文本里有没有不想公开的批注讨论记录。

## 自测与下一步进阶

可以用下面三个小任务检验你是否真正吃透了 MinerU 4.5 的工作方式：

1. 拿一份带双栏和跨页表格的论文 PDF，分别用 `mineru-kit parse report.pdf -o report.md` 和 `mineru parse report.pdf --json` 跑一遍，观察两者默认页数范围和是否需要后台服务的差别。
2. 在导出的 Middle JSON 里找一个带图注的图片块，对比一级 `bbox` 与 `block.body.bbox` 的高度差，确认后者正好对应图像主体而不含图注。
3. 故意只启动 `mineru server start` 却不解析任何文件，直接对目标文件执行 `mineru read`，验证“`read` 只读缓存”这一行为，并写出正确的触发解析命令。

后续深入建议沿两条线推进。一条是面向服务端工程：阅读 [docs/next/architecture.md](https://github.com/opendatalab/MinerU/blob/master/docs/next/architecture.md) 中关于模型运行时所有权与租约设计的部分，理解为什么“取消后的迟到结果不能改写终态”是服务端并发解析里必须守住的底线；另一条是面向数据管线：把 Python SDK 的异步入口 `parse_async()` 或自托管 API 客户端 `MinerUApiParser` 接进你的批处理队列，为 `standard` 与 `basic` 建立基于自家文档样本的小型评测集，而不是只凭公开榜单的零点几分差做决定。

## 参考资料

- [opendatalab/MinerU 仓库主页](https://github.com/opendatalab/MinerU)
- [MinerU 官方文档站](https://opendatalab.github.io/MinerU/)
- [MinerU 4.x 解析档位指南](https://github.com/opendatalab/MinerU/discussions/5709)
- [当前架构与实现归属文档](https://github.com/opendatalab/MinerU/blob/master/docs/next/architecture.md)
- [MinerU Open Source License](https://github.com/opendatalab/MinerU/blob/master/LICENSE.md)
