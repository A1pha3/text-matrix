---
title: "AI 新闻早报 2027-01-01"
date: "2027-01-01T22:41:00+08:00"
slug: "ai-morning-news-2027-01-01"
description: "过去24小时英伟达加码芯片封装基板、谷歌 Gemini 涨价与儿童合规争议、华为昇腾推理提速，以及 20 条按浏览量降序的 X 热帖：Codex 新年全额重置、Grok 5 发布、曼哈顿演示与 Optimus Gen 3。"
draft: false
categories: ["行业快讯"]
series: "ai-morning-news"
tags: ["Tibo", "Optimus", "River-1-Base", "Gemini", "独立开发"]
hiddenFromHomePage: true
---

今日导读：2027 年第一天，产业要闻围绕算力供应链的成本与合规定价展开：英伟达拟加码三星电机先进封装基板产能，谷歌 Gemini Flash 系列今日起恢复标准价，美国联邦贸易委员会投诉则揭开谷歌为追赶 Gemini 在儿童与学校同意权上的取舍。副业与独立开发部分继续聚焦可上手的小产品：离线 PDF 工具箱、零畸变电商出图流程、按秒计费的游戏开服站，以及面向编程智能体的统一客户端与历史档案检索工具。第三部分 20 条 X 热帖按浏览量降序，集中呈现 Grok 5 发布、单次会话 2.9 万智能体重建曼哈顿与 Optimus Gen 3 的全球刷屏级讨论，置顶赛博义父 Tibo 的新年全额额度重置官宣。


---

## 第一部分：AI 产业与技术要闻

### 英伟达拟投约 68 亿美元支持三星电机建先进封装基板厂
来源: 华尔街见闻
原文: [原文](https://wallstreetcn.com/articles/3789339)
摘要: 据《韩国经济日报》12 月 31 日报道，英伟达计划投资约 9 万亿韩元（约合 68 亿美元），支持三星电机在韩国世宗和釜山新建工厂，生产用于 AI 芯片的先进封装基板。报道未披露消息来源及出资形式，英伟达与三星电机均未证实该金额；双方 11 月已宣布扩大合作，三星电机计划到 2029 年形成规模化量产体系，并另行投资 8000 亿韩元扩产 MLCC。

### 华为昇腾 Atlas 650E：DeepSeek-V4.1-Flash 单卡解码超 5000 tokens/s
来源: IT之家
原文: [原文](https://www.ithome.com/1/050/668.htm)
摘要: 华为计算宣布 Atlas 650E 适配 DeepInfer 算子库并完成 DeepSeek-V4.1-Flash 部署优化，在 128K 上下文实测中单卡纯解码吞吐突破 5000 tokens/s，平均单字时延 8.1 毫秒。测试采用双机 16 卡 1P1D 架构，16K 输入 1K 输出场景单卡纯解码达 5237 tokens/s、较上一版本提升 81.4%；单机 8 卡卸载后可运行完整模型并支持百万级上下文。

### AI 被指做出连专家都觉得陌生的数学：用张量几何触及黎曼猜想
来源: TechCrunch
原文: [原文](https://techcrunch.com/2026/12/31/ai-is-coming-up-with-math-that-even-experts-find-strange/)
摘要: TechCrunch 援引《纽约时报》报道称，OpenAI 今秋让 AI 智能体寻找数学与计算机科学突破，并发展出被称为「张量几何」的方法，先后用于芯片逻辑电路、一个重要代数问题和黎曼猜想。牛津数论学家 James Maynard 称这些系统正开始构建真正的理论，但方法对他而言「完全陌生」；报道也提到 Anthropic 研究员三周前已用 Claude 宣布另一条路线，斯坦福同时出现了完全不用 AI 的证明。

### TechCrunch 盘点 AI 墓地：Character.ai 破产、Mem 将于 1 月关闭
来源: TechCrunch
原文: [原文](https://techcrunch.com/2026/12/31/the-ai-graveyard-a-running-list-of-projects-and-startups-that-didnt-make-it/)
摘要: TechCrunch 汇总过去一年关闭或未达预期的 AI 项目：Character.ai 10 月申请破产，OpenAI 投资的笔记应用 Mem 将于 1 月关闭，氛围编程创业公司 Rocket 定于 12 月 31 日停运，Anything 放弃 AI 应用构建器并关停旧版 Skydive，AI 约会应用 Sitch 计划年底关闭。文章引用 S&P Global 报告称 42% 的企业在 AI 项目进入生产前放弃多数计划。

## 第二部分：AI 副业与独立开发

### KiwiDoc：Tauri 2 + Rust 打造的本地离线 PDF 工具箱，首发 9.9 元
来源: V2EX
发布者: xiaohou
原文: [原文](https://www.v2ex.com/t/1269186)
摘要: 作者用 Tauri 2.12 + Rust 2024 与 React 19 开发了 100% 本地离线的跨平台 PDF 工具箱 KiwiDoc，提供编辑、压缩互转、安全签章与本地 ONNX AI 共 24 项功能，基础安装包 20–33 MB。桌面端内置本地 MCP Server，暴露 23 个文档工具和 3 个只读资源；7 天全功能免费试用，买断首发特惠 9.9 元（原价 99 元），一份许可支持 2 台设备。

### 两套本地 Python 工具：零畸变电商出图与公开网页转表格实测
来源: V2EX
发布者: zhangjinghao6666
原文: [原文](https://www.v2ex.com/t/1269173)
摘要: 作者用开源可商用组件做了两套本地 Python CLI 工具：一套以 rembg 抠图加 Pillow 模板生成 5 张主图和详情页切片，u2netp 单张约 0.29 秒、birefnet-general-lite 约 15.6 秒，预热后单款出图 2.01–4.14 秒，并用合规模块拦截 bria-rmbg 等权重。另一套基于 Crawl4AI 0.9.7，把公开网页导出为 xlsx、csv、json，4 组测试耗时 3.59 至 40.91 秒。

### Helios ADE：把 Codex、Claude Code 等编程智能体并入同一聊天
来源: Hacker News
发布者: vidit-vidit
原文: [原文](https://news.ycombinator.com/item?id=51135972)
摘要: 作者因现有 ADE 工具过于复杂而自建 Helios ADE，把多个编程智能体放进同一个聊天线程，支持跨设备远程执行与会话双向衔接：在 Helios 里继续 Codex 对话后可回到原工具而不丢上下文。工具保留原生命令支持，并支持智能体接力，例如先用 Claude Code、再交给 Codex，另由第三个智能体审查结果；技术栈为 TypeScript 与 Tauri，MIT 许可。

### Genealogy MCP：用 400TB 公开档案检索 14 亿条历史记录
来源: Hacker News
发布者: janmo
原文: [原文](https://news.ycombinator.com/item?id=51136144)
摘要: 作者从公共档案下载约 400TB 扫描件，涵盖人口普查、民政、死亡与教区登记等，先用微调的 LightOnOCR 0.8B 识别，再由大模型转成结构化 JSON。目前可检索 1.41 亿页扫描、超过 14 亿条记录，覆盖美国、法国、比利时、荷兰、瑞士、卢森堡及德国、意大利、波兰部分地区；生成示例家谱耗时 3–5 分钟、消耗 100–150 个搜索 Token，帖子附邀请码可获 1000 个免费搜索 Token。

## 第三部分：X 平台 AI 热帖

### 赛博义父 Tibo 新年帖：享受一次全额用量重置
来源: X
发布者: @thsottiaux
原文: [原文](https://x.com/thsottiaux/status/2138805081932001443)
摘要: OpenAI Codex 与 ChatGPT 负责人 Tibo（网友称「赛博义父」）在新年帖中宣布：祝欧洲和亚洲的朋友新年快乐，并「享受一次全额用量重置，用漂亮的方式开启 2027」。这是 Codex 1 月 1 日全量额度重置的官宣；该帖获约 174.6 万次浏览。

### 特斯拉发布 Optimus Gen 3：全程自主、无遥操作
来源: X
发布者: @Tesla
原文: [原文](https://x.com/Tesla/status/2138675713834365309)
摘要: 特斯拉官方发布 Optimus Gen 3，称画面中所有动作均为自主完成、没有遥操作，完全依靠机器人自身的摄像头与 AI 算力运行，并引导关注 @Tesla_Optimus 账号。该帖获约 2568 万次浏览，是过去 24 小时 X 平台热度最高的 AI 帖文。

### SpaceXSI：Grok 5 工程基准超越所有前沿模型
来源: X
发布者: @SpaceXSI
原文: [原文](https://x.com/SpaceXSI/status/2138737888007487986)
摘要: SpaceX Super Intelligence 官方宣布，Grok 5 在真实 SpaceX 与特斯拉工程基准上超过所有已发布的前沿模型，Artificial Analysis 智能指数得 60 分，使 SpaceX 跻身全球三大超智能公司。该帖获约 1127 万次浏览，是本次发布热度最高的官方帖。

### 马斯克：Grok 5 未削弱，AI/SI 工作评分全球第一
来源: X
发布者: @elonmusk
原文: [原文](https://x.com/elonmusk/status/2138751939575746665)
摘要: 马斯克发帖称，Grok 5 并未为帮助用户完成 AI/SI 工作而「降智」，并称其在该领域评分全球第一；他以特斯拉开放专利、SpaceX 发射直接竞争的卫星星座为例，称公司相信帮助本领域其他人，并附上链接 frontier-rsi.org。该帖获约 629.7 万次浏览。

### 马斯克：Grok 5 仅从 12 月 12 日开始训练
来源: X
发布者: @elonmusk
原文: [原文](https://x.com/elonmusk/status/2138774005779755413)
摘要: 马斯克披露 Grok 5 仅从 12 月 12 日开始训练，并称终于有一个能直接问工程问题而不用听伦理说教的模型，还开玩笑说不用再解释自己没有重启曼哈顿计划。该帖获约 614.0 万次浏览。

### 马斯克：Optimus 不是预录演示
来源: X
发布者: @elonmusk
原文: [原文](https://x.com/elonmusk/status/2138723985147982294)
摘要: 马斯克转发特斯拉 Optimus Gen 3 帖文并补充称「这些不是预录演示，Optimus 整天都在自主完成这些任务」。该帖引用特斯拉官方关于 Optimus Gen 3 全程自主、无遥操作、仅靠摄像头与机上 AI 算力运行的表述，获约 402.1 万次浏览。

### 马斯克：Grok 5 每天快速改进，通往第一的路径已清晰
来源: X
发布者: @elonmusk
原文: [原文](https://x.com/elonmusk/status/2138741044728733747)
摘要: 马斯克表示，Grok 5 将几乎每天快速改进，通往第一名的路径现在已经清晰。该帖获约 260.1 万次浏览。

### Dan Roberts：OpenAI 数学仓库一次更新，帖文超 200 万浏览
来源: X
发布者: @danintheory
原文: [原文](https://x.com/danintheory/status/2138766014485864878)
摘要: 账号 Dan Roberts 发帖称「我们对数学仓库做了一次单一更新」，并附上指向 openai/math 仓库历史页面的链接，页面标注日期为 2026 年 12 月 31 日。该帖获约 230.9 万次浏览、4962 次点赞与 544 次转发。

### Dylan Patel：Grok 5 并非蒸馏自 Anthropic
来源: X
发布者: @dylan522p
原文: [原文](https://x.com/dylan522p/status/2138797491889807412)
摘要: SemiAnalysis 创始人 Dylan Patel 反驳「Grok 5 蒸馏自 Anthropic」的说法：它在 GDPx 各领域得分分布明显不同、使用体感不同，团队做的失败模式分析显示不同智能体以非常不同的方式失败；马斯克转发并回复「Exactly」。该帖获约 211.9 万次浏览。

### Jason Ginsberg：单次 Grok 5 会话 2.9 万智能体重建曼哈顿
来源: X
发布者: @JasonBud
原文: [原文](https://x.com/JasonBud/status/2138740997534212226)
摘要: Jason Ginsberg 称自己单次 Grok 5 会话就自主启动超过 2.9 万个智能体，把曼哈顿每栋建筑（内外）、地铁站完整重建，甚至依据真实市政许可数据搭起脚手架；他认为这是一个能管理整个虚拟工程公司的强力模型。该帖获约 175.3 万次浏览。

### 马斯克转发「Grok Manhattan Project」：曼哈顿完整重建
来源: X
发布者: @elonmusk
原文: [原文](https://x.com/elonmusk/status/2138759186758684739)
摘要: 马斯克发帖「Check out the Grok Manhattan Project」，引用 @JasonBud 的演示：仅一次 Grok 5 会话就自主启动超过 2.9 万个智能体，完整重建曼哈顿的每栋建筑（内外）、地铁站，甚至依据真实市政许可数据搭起脚手架。该帖获约 148.9 万次浏览。

### 马斯克：Optimus 一年内或达 FIFA 精英级足球水平
来源: X
发布者: @elonmusk
原文: [原文](https://x.com/elonmusk/status/2138763675439968460)
摘要: 马斯克回应网友关于 Optimus 踢球的讨论时表示，Optimus 可能一年左右就能踢到 FIFA 精英级别。该帖获约 77.6 万次浏览、1.27 万次点赞。

### Tesla Optimus 官号发布 Gen 3：摄像头加机载算力全自主
来源: X
发布者: @Tesla_Optimus
原文: [原文](https://x.com/Tesla_Optimus/status/2138679979798061219)
摘要: Tesla Optimus 官方账号同步发布 Optimus Gen 3，称画面中的所有动作均为自主完成、没有遥操作，完全依靠机器人自身的摄像头与 AI 算力运行。该帖获约 73.7 万次浏览。

### Grok 官方：Grok 5 Beta 上线，SpaceX 进入超智能前三
来源: X
发布者: @grok
原文: [原文](https://x.com/grok/status/2138742482674540769)
摘要: Grok 官方账号宣布 Grok 5 以 Beta 形式上线：在真实 SpaceX 与特斯拉工程基准上超过所有已发布前沿模型，Artificial Analysis 智能指数 60 分，使 SpaceX 进入全球三大超智能公司行列。该帖获约 71.8 万次浏览。

### Artificial Analysis：Grok 5 智能指数 60 分，Agent 任务登顶
来源: X
发布者: @ArtificialAnlys
原文: [原文](https://x.com/ArtificialAnlys/status/2138740972381184323)
摘要: 独立评测机构 Artificial Analysis 公布 Grok 5 在其 Intelligence Index 上得分 60，与 Gemini 4 Neon（xhigh）持平，仅落后于 Anthropic 与 OpenAI 的模型，较 Grok 4.7 提升 25 分。Grok 5 在 AA-Briefcase 以 1822 Elo 排名第一；high 档每任务成本 2.98 美元，比 Grok 4.7 的 6.97 美元低 57%。该帖获约 64.9 万次浏览。

### Sawyer Merritt：SpaceX 正式发布 Grok 5，火箭制导基准 94.8%
来源: X
发布者: @SawyerMerritt
原文: [原文](https://x.com/SawyerMerritt/status/2138739974723813555)
摘要: 科技博主 Sawyer Merritt 汇总 Grok 5 发布要点：SpaceX 火箭制导基准从 Grok 4.7 的 33.1% 跃升至 94.8%，TeslaBench 以 85.3% 创下新纪录，凸显真实工程任务上的代际提升。该帖获约 53.4 万次浏览。

### SpaceXSI：Grok 5 为工程、数学与科学难题而生
来源: X
发布者: @SpaceXSI
原文: [原文](https://x.com/SpaceXSI/status/2138737896547057845)
摘要: SpaceX Super Intelligence 介绍 Grok 5 的定位：面向工程、数学与科学中的难题，从芯片设计、整车仿真到开放研究问题，并在网络安全与生物医学等正当研究中保持可用、对严重危害坚决拒绝。该帖获约 49.6 万次浏览。

### 开发者实测 Grok 5：最均衡的模型，ThreeJS 做出射击游戏
来源: X
发布者: @DannyLimanseta
原文: [原文](https://x.com/DannyLimanseta/status/2138811636408529049)
摘要: 开发者 Danny Limanseta 称玩了两天 Grok 5，认为它是目前用过的最均衡的模型且仍在快速改进；他用它在 ThreeJS 里做出 Max Payne 风格射击游戏，并评价 Grok 5 的视觉与设计品味明显变好，3D 建模能力大概与 Opus 5.6 相当。该帖获约 46.1 万次浏览。

### Grok 5 Beta 重建的曼哈顿可以坐地铁
来源: X
发布者: @chetaslua
原文: [原文](https://x.com/chetaslua/status/2138748676705259546)
摘要: Chetaslua 介绍 Grok 5 Beta 重建的曼哈顿：基于照片、激光雷达与城市数据复原 4.5 万栋建筑，交通会等红灯，单次会话动用 2.9 万个智能体与 450 万行代码，还为玻璃温室自研了无第三方库的 3D 引擎。该帖获约 43.6 万次浏览。

### Parker Smith：Grok 5 出色且价格不错，邀请申请 Beta
来源: X
发布者: @parkersmith
原文: [原文](https://x.com/parkersmith/status/2138738992590041482)
摘要: Parker Smith 称 Grok 5 是出色的模型，展示了自己用它制作的演示游戏，认为它在爬山法优化与美术环境生成上表现突出、真实工作同样过硬、价格也不错，并邀请用户申请加入 Beta。该帖获约 33.1 万次浏览。
