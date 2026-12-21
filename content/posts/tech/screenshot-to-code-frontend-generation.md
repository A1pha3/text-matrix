---
title: "screenshot-to-code：80k Stars 的截图转代码项目，截图、Figma、录屏都能变成前端页面"
date: 2026-08-31T04:15:00+08:00
lastmod: 2026-10-06
slug: "screenshot-to-code-frontend-generation"
github_repo: "abi/screenshot-to-code"
source_key: "gh:abi/screenshot-to-code"
description: "abi/screenshot-to-code 用多模型视觉能力把截图、设计稿、Figma、网站录屏甚至一段文字描述转成干净可运行的前端代码，支持 HTML/React/Vue 等六种栈，80k Stars、MIT 协议。本文拆解其多模型分工、资产抽取与无头浏览器自检机制，并给出上手路径与排查指引。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["前端", "开源", "多模态"]
---

# screenshot-to-code：80k Stars 的截图转代码项目，截图、Figma、录屏都能变成前端页面

## 核心判断

**"截图转代码"这个需求本身不新鲜，这个项目能做到 8 万 Stars（2026-10-06 读数）的原因在于它把视觉生成做成了一个多模型协作的小系统，而不是单模型的一次性调用**：代码生成、资产抽取、图像编辑各由最擅长的模型负责，生成后还能在无头浏览器里渲染出来自己检查。

它由 abi（社交媒体上的 @_abi_）开发，MIT 协议，前端 React/Vite、后端 FastAPI。仓库创建于 2023 年 11 月 14 日，最初的 `llm.py` 只接 OpenAI 一家，正式模型常量是 `gpt-4-vision-preview`——项目靠 GPT-4 Vision 的截图转页面演示出圈，比 "vibe coding" 一词的诞生（2025 年初，Andrej Karpathy 提出）早了一年多。从那时到现在，项目经历了从"一次模型调用"到"带评测回路的小系统"的完整演进，这比 Stars 数字更值得看。

## 能力边界先讲清楚

支持的输入有三种（对应后端 `input_mode` 的 `image` / `video` / `text`）：截图、mockup、Figma 设计稿；**网站操作录屏**（把一段操作过程转成可交互的功能原型）；以及纯文本模式——不贴图，直接用一句话描述想要的界面，也能生成第一版布局。

支持的输出栈（六种）：

- HTML + Tailwind
- HTML + CSS
- React + Tailwind
- Vue + Tailwind（beta）
- Bootstrap
- Ionic + Tailwind（beta）

Vue 和 Ionic 两条栈在前端 `stacks.ts` 里标注 `inBeta: true`，生成质量不如前三条成熟栈稳定，正式产出优先用 HTML/React 栈。

默认模型阵容（README 列出）：Gemini 3 Flash Preview / 3.1 Pro Preview（官方标注为最佳）、GPT-5.5 / GPT-5.4 Mini、Claude Opus 4.6 / 4.8；图像生成走 Replicate 的 z-image-turbo。2026 年 7 月的提交里已经加入了 Gemini 3.6 Flash 变体（含定价与测试），README 的默认列表尚未同步。

## 多模型怎么分工

这是项目最核心的工程设计，直接体现在 API key 的配置表上：

| Key | 是否必需 | 解锁什么 |
|-----|---------|---------|
| `OPENAI_API_KEY` | 三选一 | GPT 系代码生成（GPT-5.5、GPT-5.4 Mini） |
| `ANTHROPIC_API_KEY` | 三选一 | Claude 系代码生成（Opus 5、Opus 4.8、Fable 5、Sonnet 4.6） |
| `GEMINI_API_KEY` | 三选一，**强烈推荐** | Gemini 系代码生成 + **从截图抽取真实资产**（复用原图里的 logo/图片）+ 视频模式必需 |
| `REPLICATE_API_KEY` | 强烈推荐 | 图像编辑、背景移除、图像生成；没有它，`edit_images` 和 `remove_backgrounds` 直接不可用 |

三个关键机制：

1. **资产抽取**：Gemini 负责把截图里的真实 logo 和图片抠出来复用，而不是让模型重新画一个近似物——这直接决定生成页面"像不像"原稿；
2. **截图预览自检（screenshot preview）**：装了 Chromium 后，agent 可以把自己生成的页面在无头浏览器里渲染出来，肉眼级检查自己的工作。Chromium 缺失时该工具直接跳过，设置对话框会显示可用性；
3. **按评测刷新模型组合**：模型池不是写死的。2026 年 7 月的提交记录里有 "Refresh text-create model mix from judged text evals"、"Add side-by-side compare viewer for eval outputs" 这样的条目——每次生成用哪几个模型，由自家评测集的跑分结果决定，README 也明确四把 key 配齐可以"每次生成对比多个模型"。

## 一次生成的内部流程

把"贴一张图，出一段代码"拆开看，它其实是一条首尾相接的流水线：

```mermaid
flowchart TD
    A["输入层<br/>截图 / mockup / Figma<br/>录屏 / 一句话描述"] --> B["模型路由<br/>按所选栈与可用 key<br/>挑选最优模型组合"]
    B --> C["代码生成<br/>多 provider 协作"]
    C --> D{"自检<br/>无头浏览器渲染预览"}
    D -->|不满意| E["追加修改 prompt<br/>换图 / 改栈 / 局部调整"]
    E --> C
    D -->|满意| F["输出代码<br/>复制 / 下载 / 迭代"]
```

前两步由"模型路由"落地：你选了什么输出栈、手里有几个 key，路由就据此从模型池里挑组合，而不是把每一次都交给同一个模型。生成环节里，Gemini 抽取出原图里的真实 logo 与图片作为可复用资产；需要换图、抠背景时，Replicate 的图像编辑能力接续上场。**自检**则是它和普通"一次性问答"的分界——代码写完后在无头浏览器里渲染成图，供人（也供下一轮生成）对照原稿核查还原度。

这也解释了为什么它是"小系统"而非"单次调用"：模型的强项被分到不同环节，再靠一条自检回路把它们串起来。缺了任何一个环节，体验都会明显退化——没有资产抽取，页面"神似形不似"；没有自检，还原度只能靠肉眼盯代码猜。

## 上手：两条路径

**托管版**（最快）：直接用官方托管产品 screenshottocode.com，零配置。

**本地运行**：

```bash
# 后端（Poetry 管理）
cd backend
echo "OPENAI_API_KEY=sk-your-key" > .env
echo "GEMINI_API_KEY=your-key" >> .env
echo "REPLICATE_API_KEY=r8_your-key" >> .env
poetry install
poetry run playwright install chromium   # 截图预览自检所需
poetry run uvicorn main:app --reload --port 7001

# 前端
cd frontend
pnpm install
pnpm dev
# 打开 http://localhost:5173
```

后端默认监听 7001 端口；要换端口，需同步修改 `frontend/.env.local` 里的 `VITE_WS_BACKEND_URL`。

**Docker 一把梭**：

```bash
echo "OPENAI_API_KEY=sk-your-key" > .env
docker-compose up -d --build
```

OpenAI/Anthropic/Gemini 的 key 也可以在前端设置对话框（齿轮图标）里填，但 **Replicate 的 key 只能写进 `backend/.env`**，前端填不了；网络受限环境可用 `OPENAI_BASE_URL` 配代理（路径须含 `v1`，例如 `https://xxx.xxxxx.xxx/v1`）。

## 常见问题排查

- **后端起不来**：官方 FAQ 把最常见的环境问题汇总在 [issue #3 的这条回复](https://github.com/abi/screenshot-to-code/issues/3#issuecomment-1814777959)，先对照检查，再考虑开新 issue；
- **Windows 下后端报 UTF-8 错误**：用 Notepad++ 打开 `.env`，把编码显式转为 UTF-8（默认记事本保存的编码常带 BOM）；
- **截图预览显示不可用**：确认执行过 `poetry run playwright install chromium`（Linux 上需 `--with-deps` 并装系统依赖）；装好后自动启用，设置对话框会实时显示状态；
- **想用 Ollama 跑本地模型**：官方明确"不推荐，生成质量差"，方案见 [issue #354 的这条回复](https://github.com/abi/screenshot-to-code/issues/354#issuecomment-2435479853)，仅适合离线尝鲜。

## 适用边界

- 生成的是**前端原型**，不是生产代码——拿它起稿、人来做工程化收尾，是合理用法；
- 单 key（尤其只有 OpenAI）时体验打折：没有 Gemini 就没有资产抽取和视频模式，没有 Replicate 就没有图像编辑与背景移除；
- Docker 部署适合使用而非开发（文件改动不触发重建）；
- 对复杂交互逻辑、状态管理的还原有限，强项在视觉布局与样式。

## 采用建议

前端与独立开发者：把它当成"从设计稿到第一版页面前端"的加速器，四把 key 配齐（尤其 Gemini + Replicate）再评价它的真实水平。团队场景：自部署 + 固定模型组合可以做设计走查的快速原型出口。

对想借鉴其架构的开发者，2026 年 7 月重构后的仓库把几条主线分得很清楚，值得按目录读：模型调用与 agent 编排在 `backend/llm.py` 与 `backend/agent/`，资产抽取管线在 `backend/asset_extraction.py`，无头浏览器自检在 `backend/preview_screenshot/`，"按评测刷新模型组合"的机制在 `backend/evals/`。多模型路由、资产复用、渲染自检这三件事的组合，是所有视觉生成类产品都可以套用的骨架。
