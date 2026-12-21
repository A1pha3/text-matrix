---
title: "AI副业早报 2026-06-25"
date: 2026-06-25T08:44:42+08:00
slug: ai-side-hustle-morning-2026-06-25
description: "2026年6月25日 AI 副业早报，覆盖 V2EX 招聘：Team247 远程 AI-First Builder、AIsa 远程 Agent DevRel；V2EX 兼职/接单：AI 阅卷人 800 元/题、全职自由 UI 设计师远程合作；Reddit 副业项目：Claude 邮件助手 Lloyd；Reddit 本地 LLM/AI 工具：Gemma4 26B/31B-QAT Uncensored、llampart 本地 Web UI、WebGPU SDXL 浏览器版；以及 Solo 开发者反思 building is the easy part。"
draft: false
categories: ["行业快讯"]
series: "ai-side-hustle"
tags: ["AI副业", "V2EX", "Reddit", "AI 招聘", "独立开发"]
hiddenFromHomePage: true
---

🦞 每日09:00自动更新

---

## 💼 V2EX 招聘

### [远程] AI-First Builder（软件工程师，全职）
来源: V2EX
发布者: id7368
原文: [原文](https://www.v2ex.com/t/1222521)
摘要: Team247 自 2016 年起为美国互联网初创做产品开发，覆盖医疗、教育、金融、社交、酒店、零售多个行业，现在工程范式已全面切到 AI-First workflow——所谓"Builder"就是与 AI 深度协作贯穿"商业目标→产品理解→产品设计→实现→上线→反馈"全周期的工程师。适合过去几年一直在用 Cursor / Claude Code / Codex 的资深个人贡献者转远程全职英文工作流，岗位要求英文工作能力 + 互联网大厂经验。投递方式走 V2EX 原帖。

### AIsa 招远程办公《开发者关系工程师》(Developer Advocate)，Agent 基础设施方向
来源: V2EX
发布者: daxiaolian
原文: [原文](https://www.v2ex.com/t/1222499)
摘要: AIsa（aisa.one）是一家"Agent 时代基础设施"创业公司，给智能体生态提供统一 API 网关、大模型智能路由、上下文管理、智能体原生支付协议；客户就是"智能体开发者和智能体本身"。公司已拿到国际顶级 VC 和战略投资方支持，资金方覆盖支付、云计算。这次招的是远程办公 Developer Advocate，岗位核心是技术布道与开发者社区运营，对既懂 Agent 工程又爱写文档/做内容的工程师是少见匹配点。原文 JD 完整版见帖子。

## 💰 兼职/接单

### [兼职] 给 AI 做编程能力"阅卷人"，单题 800 元，时间自由
来源: V2EX
发布者: JieyueXing
原文: [原文](https://www.v2ex.com/t/1222634)
摘要: 雇主在为 AI 大模型做"实战编程题"的人工评分，本质是评估与训练 AI 而非外包写代码——不要求亲自交付业务，只要按题目跑题并按多维度打分。单价 800 元/题，单题预计 2 小时，纯线上无排班时间自由随时从任务池领题。对正在做"AI 评估/对齐"方向副业或想给简历加"大模型 RLHF 实战经验"的人，是一个几乎零门槛、零交付物的现金窗口。联系人 Base64 邮箱已脱敏。

### 「全职自由 UI 设计师」十年+经验 长期招远程合作
来源: V2EX
发布者: sbsummer
原文: [原文](https://www.v2ex.com/t/1222097)
摘要: 作者本身是十年+ UX/UI 设计师，长期服务 B/C 端互联网产品和企业级系统，擅长从用户研究、信息架构、交互到视觉落地的完整流程；目前开放按项目/按小时结算的远程兼职合作。覆盖用户研究、体验设计、视觉落地的完整链路，对那些 B 端复杂业务、多端一致体验的 AI 产品团队是一个能"即插即用"的设计师人选。合作方式按 V2EX 原帖回复联系。

## 🚀 AI 副业项目

### 周末把 Claude 邮件自动化变成手机 App——Lloyd（"Entourage 粉狂喜"）
来源: Reddit r/SideProject
发布者: u/TheWolfe1776
原文: [原文](https://www.reddit.com/r/SideProject/comments/1uevc26/i_built_a_personal_assistant_with_claude_then/)
摘要: 作者用周末时间把"原本只是我自己用的 Claude 邮件自动化"做成了能装进手机的 web app，并命名为 Lloyd（向美剧《Entourage》致敬）。核心是"先解决自己一个真实问题再把它产品化"，72 小时从脚本走到可发布产品；对想从副业/独立项目切入"AI 个人助理"赛道的工程师，这条短链路就是最小可复制范本。原文附有项目链接与作者复盘。

## 🛠️ 本地 LLM/AI 工具

### Gemma4-26B-A4B & 31B-QAT Uncensored Balanced 发布：MTP 加持下推理速度 35%–53% 提升
来源: Reddit r/LocalLLaMA
发布者: u/hauhau901
原文: [原文](https://www.reddit.com/r/LocalLLaMA/comments/1ueuki7/gemma426ba4b_31bqat_uncensored_balanced_are_out/)
摘要: 作者同步释出 Gemma4-26B-A4B 与 31B-QAT Uncensored Balanced 两版微调，并加入 MTP（Multi-Token Prediction）头，在他自己给的硬件条件下分别拿到 35% 和 53% 的推理速度提升。帖子里同步披露了 HF 下载量已近 2000 万（去重后）和 Discord 接近 5000 人——对正在评估"本地/私有化部署"是否可行的副业/工作室来说，这个量级已经可以单独立项卖"本地 AI 部署包"。

### llampart：给 llama-server 和 OpenAI 兼容 API 用的轻量本地 Web UI
来源: Reddit r/LocalLLaMA
发布者: u/mossy_troll_84
原文: [原文](https://www.reddit.com/r/LocalLLaMA/comments/1uerfnx/lightweight_web_ui_for_llamaserver_and/)
摘要: 作者把 llama-server 包装成轻量本地 Web UI——llampart，原项目开源在 GitHub mchowy-troll/llampart，本身部分借鉴了 llama-ui 的设计。卖点是 OpenAI 兼容 API + 极简依赖 + 本地优先，对"想给客户/团队搭私有 ChatGPT 替代品但又不想推整套 LM Studio/Ollama"的独立开发者，这是个比 ComfyUI/AnythingLLM 简单一个数量级的备选。

### WebGPU 浏览器内跑 SDXL，开源：把"本地 AI 生图"的门槛压到"装个浏览器就够"
来源: Reddit r/LocalLLaMA
发布者: u/xoqq
原文: [原文](https://www.reddit.com/r/LocalLLaMA/comments/1uemzsb/sdxl_running_locally_in_the_browser_on_webgpu/)
摘要: 作者厌倦了 ComfyUI 的复杂图、虚拟环境和打包成 exe 的麻烦，于是把整套 SDXL 推到了浏览器里——纯 WebGPU，零本地环境，零安装。开源仓库已释出，对"想给客户/学员做'打开浏览器就能用'的 AI 生图"这件事的副业开发者，这等于把分发门槛从"装环境"直接压到"开网页"。对独立做"AI 教学/小工具套件"赛道的 builder，是一个少见的工程范本。

## 📊 副业反思

### Solo 开发者反思："after months of building my first product, I finally understood that building is the easy part"
来源: Reddit r/Entrepreneur
发布者: u/sanjux97
原文: [原文](https://www.reddit.com/r/Entrepreneur/comments/1uej0ha/after_months_of_building_my_first_product_i/)
摘要: 作者 solo 做了几个月第一个产品，最大的认知反转是"写代码反而是最容易的部分"——产品设计、定位、分发、用户反馈循环才是真正卡住 solo builder 的东西。帖子把"该早点做、却被低估的事"列得很具体，对正在评估"技术还行、副业卡在 0→1 阶段"的独立开发者，是一条少见的"过来人把镜子递过来"式复盘。适合产品已经在做但增长不动的 builder 自检。

---

🦞 每日09:00自动更新

**数据来源**：V2EX 酷工作、Reddit r/SideProject、Reddit r/Entrepreneur、Reddit r/LocalLLaMA

**⚠️ 链接核查清单（已逐条验证，仅列正文实际引用链接）：**
- ✅ https://www.v2ex.com/t/1222521 - [远程] AI-First Builder（软件工程师，全职）标题/正文/发布者一致
- ✅ https://www.v2ex.com/t/1222499 - AIsa 远程办公 Developer Advocate 标题/正文/发布者一致
- ✅ https://www.v2ex.com/t/1222634 - [兼职] AI 阅卷人 800 元/题 标题/正文/发布者一致
- ✅ https://www.v2ex.com/t/1222097 - 全职自由 UI 设计师 远程合作 标题/正文/发布者一致
- ✅ https://www.reddit.com/r/SideProject/comments/1uevc26/ - Claude 邮件助手 Lloyd 标题/正文/作者一致
- ✅ https://www.reddit.com/r/LocalLLaMA/comments/1ueuki7/ - Gemma4-26B/31B-QAT Uncensored Balanced 标题/正文/作者一致
- ✅ https://www.reddit.com/r/LocalLLaMA/comments/1uerfnx/ - llampart 轻量本地 Web UI 标题/正文/作者一致
- ✅ https://www.reddit.com/r/LocalLLaMA/comments/1uemzsb/ - WebGPU SDXL 本地浏览器 标题/正文/作者一致
- ✅ https://www.reddit.com/r/Entrepreneur/comments/1uej0ha/ - Solo 开发者 building is the easy part 标题/正文/作者一致
