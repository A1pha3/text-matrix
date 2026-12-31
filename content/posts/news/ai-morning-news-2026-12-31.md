---
title: "AI 新闻早报 2026-12-31"
date: "2026-12-31T15:25:00+08:00"
slug: "ai-morning-news-2026-12-31"
description: "过去24小时AI安全攻防、模型发布与算力动态，第三部分新增 X 平台 AI 热帖 20 条，含赛博义父 Tibo 额度重置预告；另附线上招聘与独立开发工具。"
draft: false
categories: ["行业快讯"]
series: "ai-morning-news"
tags: ["SpaceX", "Anthropic", "Grok", "1X NEO", "独立开发"]
hiddenFromHomePage: true
---

今日导读：本期起第一部分回归产业要闻，第二部分延续副业与独立开发，新增第三部分「X 平台 AI 热帖」，每天精选 20 条过去 24 小时内热度与专业度最高的 X 帖文。今日 X 热帖头条是被称为「赛博义父」的 OpenAI 负责人 Tibo 再次预告重置 GPT/Codex 使用额度——他承认宣布「年内最后一次重置」时已排好下一轮并称「明天见」；此外马斯克回应《纽约时报》并宣布 Grok 5 Beta 开放，Qwen-Audio-4、英伟达 SceneAnything、Kimi K3.2 Flash 等新发布与 AI 安全、机器人部署话题集中出现。

---

## 第一部分：AI 产业与技术要闻

### 马斯克称超 120 万块英伟达 Blackwell 已投运，其中 100 万块为 GB300
来源: 华尔街见闻
原文: [原文](https://wallstreetcn.com/articles/3789263)
摘要: 马斯克在 X 表示，已有超过 120 万块英伟达 Blackwell 系列芯片投入运行，其中 100 万块为 GB300。他回应的是 Epoch AI 将 SpaceX 孟菲斯数据中心 Colossus 2 列为全球 102 座 AI 数据中心之首的估算，该报告折算其算力较 OpenAI 的 Stargate 高出近 45%、约合 147.5 万块 H100；马斯克未说明这些芯片是否全部位于该基地。

### Rubrik CEO：AI 让网安变成「饥饿游戏」，恢复速度比发现入侵更重要
来源: 华尔街见闻
原文: [原文](https://wallstreetcn.com/articles/3789276)
摘要: 美国网络安全公司 Rubrik CEO Bipul Sinha 在 X 发文称，AI 加速让「拦住每一次攻击」不再可能，传统边界防护、告警队列与检测仪表盘构成的中间层已经崩塌，企业比拼的重点正从「多快发现入侵」转向「多快恢复业务」。他主张企业在攻击前用最强前沿模型自测，攻击后以机器速度修补并在几分钟内恢复，并认为「恢复时间」应与营收、利润率并列为 CEO 汇报指标；Rubrik 股价隔夜大涨超 10%。

### 美国收紧 AI 算力出口，东南亚数据中心折价甩卖、数千颗 B300 级 GPU 待抛售
来源: 华尔街见闻
原文: [原文](https://wallstreetcn.com/articles/3789208)
摘要: 受美国 AI 算力出口管制收紧影响，东南亚数据中心出现转售潮，有泰国项目洽购价仅为当初建设价的一半，市场上还出现包括数千颗原定运往东南亚的 B300 级 GPU 在内的抛售。马来西亚已签约 2346 兆瓦容量中实际通电仅 1374 兆瓦，空置超四成；摩根士丹利将东南亚数据中心产能预期下调 15%。据彭博数据，亚太区银行对数据中心公司的贷款总额超过 490 亿美元，资产若半价成交将令按七成放贷的银行面临坏账风险。

### OpenAI GPT-6.3 Astra 被曝 12 天内输出变差，开发者晒同提示词对比视频
来源: IT之家
原文: [原文](https://www.ithome.com/1/050/077.htm)
摘要: 开发者 @marcthecreatorr 在 X 发布对比视频，称用完全相同提示词分别于 12 月 18 日和 30 日测试 GPT-6.3 Astra，后一次输出效果明显变差，因此质疑模型被「降智」。对比覆盖火车、图书馆、星空等场景，例如极光下的火车在 18 日版本中车头更近、烟雾更明显，30 日版本火车更远且露出更多轨道；该对比未提供基准分数，OpenAI 尚未公开回应。

### 字节 TRAE Agent Team 支持本地运行，可直接读写本机文件并连接多台电脑
来源: IT之家
原文: [原文](https://www.ithome.com/1/050/050.htm)
摘要: 字节 TRAE 宣布 Agent Team 支持本地运行，无需把项目上传 GitHub 即可直接读写本地代码和文档、调用本机开发环境与工具，同一账号还能同时连接多台电脑。每台本地设备的访问权限由用户自行授权或撤销，即使在多人团队空间中，本地设备也只对用户本人开放；新旧团队均已支持该模式。

### 苏莱曼发布 15 项 2027 预测：超级智能或年底前出现，人形机器人出货超 10 万台
来源: IT之家
原文: [原文](https://www.ithome.com/1/050/027.htm)
摘要: 微软 AI 负责人苏莱曼发文阐述对 2027 年的 15 项预测：递归自我改进（RSI）可能推动超级智能在 2027 年底前远超人类，开放权重模型与前沿闭源模型的差距或进一步扩大，前沿模型 API 接入可能引入基于风险的 KYC 身份验证。他还预计 2027 年全球人形机器人出货将超过 10 万台且多数在中国制造，并认为能自主赚钱、为自身算力付费的自我维持型智能体应当被全面禁止。

### 1X 启动 NEO 家用机器人首批交付，仅面向团队亲友并取消远程操控模式
来源: IT之家
原文: [原文](https://www.ithome.com/1/050/017.htm)
摘要: 1X CEO 伯尔尼希在年终公开信中宣布，公司已于本月启动首批 NEO 家用机器人交付，但首批用户仅限团队成员的亲友；NEO 此前以 2 万美元售价或每月 499 美元订阅开放预订，前 5 天预订量即超 1 万人。1X 同时放弃了原计划由真人远程接管的「专家模式」，改由机器人自带世界模型自主运行，并计划 2027 年先向开发者扩大交付。

### OpenAI 硬件副总裁不排除自建晶圆厂，博通拟向甲骨文贷款 157 亿美元采购 Jalapeño
来源: 华尔街见闻
原文: [原文](https://wallstreetcn.com/articles/3789265)
摘要: 据 Semafor 12 月 30 日报道，OpenAI 硬件副总裁 Richard Ho 在专访中表示不排除未来自建晶圆厂，实现从模型到芯片制造的垂直整合，但尚未披露具体计划、投资规模或时间表。OpenAI 计划 2028 年启用位于俄亥俄州、IT 负载达 8 吉瓦的数据中心并部署自研 Jalapeño 加速器；另据 The Information，博通已同意向甲骨文提供至多 157 亿美元贷款，用于购买 Jalapeño 芯片后再出租给 OpenAI。

### 西班牙逮捕涉嫌用 AI 攻击交通管理机构的嫌疑人，车辆注册等业务一度受阻
来源: Hacker News
发布者: danirod
原文: [原文](https://news.ycombinator.com/item?id=51120164)
摘要: 西班牙警方逮捕一名涉嫌利用 AI 对交通管理机构发动网络攻击的嫌疑人。Hacker News 上的讨论提到，攻击干扰了车辆注册、所有权转移等行政办理流程，并有读者质疑报道未说明 AI 在攻击中具体承担了哪些工作。

### Google Docs 强推 Gemini 弹窗引不满，TechCrunch 给出关闭方法与屏蔽扩展
来源: TechCrunch
原文: [原文](https://techcrunch.com/2026/12/30/how-to-turn-off-ai-in-your-google-docs/)
摘要: TechCrunch 记者 Amanda Silberling 称在 Google Docs 写作时被「与 Gemini 一起写作」的弹窗打断，且找不到关闭按钮。文章建议在 Gmail 设置中统一关闭 Google 套件的「智能功能」，或在 Chrome 安装 Bye Bye Gemini 扩展，用 CSS 隐藏 Google 搜索、Gmail、YouTube、Docs、Sheets 等处的 AI 元素，免费版可用、Pro 版可细分开关。

## 第二部分：AI 副业与独立开发

### AI 视频制作团队纯线上招人：剪辑岗 8–20k 招 160 人，AI 短剧制作最高 22k
来源: V2EX
发布者: andyxinweimin
原文: [原文](https://www.v2ex.com/t/1268887)
摘要: 该团队称所有岗位纯线上办公：AI 内容生成专员（视频剪辑）全职远程月薪 8–20K、HC 160 个，要求熟练使用剪映、会用 AI 生成图片素材并具备 Prompt 编写能力，需提供 30 秒内成片样片。AI 内容编辑（AI 短剧生成师/画面方向）15–18k，要求 1 年以上 AI 图像或视频制作经验；AI 短剧制作 8–22k、初级生成师 8–12k，考核以有效产出质量、交付效率与算力成本控制为准。

### 阅读器项目用 AI 重构底层，开源 C++20 无 WebView 排版引擎 ReaderCore
来源: V2EX
发布者: answerwise
原文: [原文](https://www.v2ex.com/t/1269029)
摘要: 作者借助 AI 用 C++20 重写了阅读器「答案阅读（LeafRead）」的底层，开源不依赖 WebView 的电子书排版引擎 ReaderCore（v3.0.1，AGPL-3.0 + 商业双授权）。引擎以统一 C ABI 编译到 iOS、macOS、Android、鸿蒙与 WebAssembly，在 macOS、iPhone 13 mini 与骁龙 695 真机上渲染结果 PNG SHA-256 逐像素一致，支持竖排与 EPUB 3 朗读。

### UC Berkeley 博士开源 MimicNow：一张 RTX 5090 用 15 分钟训出人形机器人控制器
来源: V2EX
发布者: wangyenjen0301
原文: [原文](https://www.v2ex.com/t/1268851)
摘要: 自称 UC Berkeley 博士的作者与朋友开源了人形机器人训练项目 MimicNow：只需一张 RTX 5090，15 分钟即可从零训练出人形机器人运动控制器，在仿真中完成全部 129,514 个动作且零失败。作者称开源后已有网友用 MacBook、游戏笔记本甚至 8 年前的老显卡成功复现，把家用游戏电脑变成机器人实验室。

### Whodis：识别访客是真人还是 AI 智能体，并指出智能体卡在网站哪里
来源: Hacker News
发布者: sidkrxs
原文: [原文](https://news.ycombinator.com/item?id=51124342)
摘要: Whodis 团队称其工具能告诉网站主哪些访客是真人、哪些是 AI 智能体以及各自属于哪类智能体，还会标出智能体在网站哪些位置卡住，并生成一段可直接交给编程智能体修复的提示词。团队公布的一次 127 次访问测试中，有 123 次在一次点击内识别正确，所有真人在离开前均被识别出来；作者邀请访客免登录试用演示并接入自己的网站。

### Prereasoner 开源可解释 AI 模型：用 SQL 与 Python 计算表格和数据库问题
来源: Hacker News
发布者: QueensGambit
原文: [原文](https://news.ycombinator.com/item?id=51120034)
摘要: 作者开源 Prereasoner，主张不用靠生成文字做「思维链」的黑盒大模型，而是让模型通过构造 SQL 或 Python 来计算数据库与表格问题的答案，过程确定且可解释，能追溯到计算中使用了哪些源数据行。作者认为医疗、金融等关键领域应使用内部机制透明的 AI，并同步公开了实现代码与构建思路。

### RepoBankroll：估算任意 GitHub 仓库的 AI Token 账单
来源: Hacker News
发布者: ibdafna
原文: [原文](https://news.ycombinator.com/item?id=51125497)
摘要: 作者发布 RepoBankroll，用于估算 GitHub 仓库在开发过程中消耗的 AI Token 成本，并邀请用户拿自己已知真实账单的仓库来对比估算误差。其观点是软件价值如今等同于 Token 价值，估算热门仓库历史上花掉的 Token 费用本身就是有意义的参考。

## 第三部分：X 平台 AI 热帖

### 赛博义父 Tibo 预告再次重置 GPT/Codex 额度：承认已排好下一轮，称「明天见」
来源: X
发布者: @thsottiaux
原文: [原文](https://x.com/thsottiaux/status/2138488687654748540)
摘要: OpenAI Codex 与 ChatGPT 负责人 Tibo（网友称「赛博义父」）以模仿致歉信的口吻发文，称 12 月连发 GPT-6.3 Astra、原生音视频理解、Codex Persistent 模式、Skydive、GPT-Live-1.2 与 GPT-Ada 过于密集，并承认多次手动干预重置额度。他表示在宣布「年内最后一次重置」时已安排好下一轮，并写下「明天见」，预告额度将再次重置，便于用户提前规划使用；该帖获 220 万次浏览。

### 马斯克在 X 反驳《纽约时报》：称是本人叫停 Anthropic 使用，特斯拉上周已签长期协议
来源: X
发布者: @elonmusk
原文: [原文](https://x.com/elonmusk/status/2138338069463912780)
摘要: 马斯克在 X 发文称，《纽约时报》靠「半真半假的说法和彻头彻尾的谎言」运作，并强调是他本人因「受污染数据」争议短暂叫停 SpaceX 与特斯拉对 Anthropic 的使用，「不是他们切断我们，是我切断了他们」。他表示 Grok 使用约 130 万亿 Token 训练，Anthropic 的少量编程示例无关紧要，双方争议已迅速解决、几天内恢复访问，特斯拉上周还与 Anthropic 签署了长期使用协议。

### 马斯克宣布新版 Grok 命名为 Grok 5，Beta 已向部分用户开放
来源: X
发布者: @elonmusk
原文: [原文](https://x.com/elonmusk/status/2138440381725319215)
摘要: 马斯克在 X 表示，新版 Grok 模型在特斯拉与 SpaceX 的部分真实工程基准测试中已超越所有公开发布的前沿模型，且性能仍在持续提升，因此决定将其命名为 Grok 5。他同时宣布 Grok 5 Beta 已向部分用户开放使用，以收集对仍需打磨之处的反馈；帖文未披露具体基准名称、分数或更广泛的开放时间表。

### Anthropic CEO 阿莫迪：本周攻击中未被攻破，新一年把安全列为最高优先级
来源: X
发布者: @DarioAmodei
原文: [原文](https://x.com/DarioAmodei/status/2138418069097906601)
摘要: Anthropic CEO 达里奥·阿莫迪在 X 表示，公司在本周攻击中「避免被攻破」，但他承认抵御攻击与否有很大运气成分，安全能力亟需大幅加强。他称过去数月已将部分最优秀的模型能力员工调往安全团队，1 月还将进一步提高优先级，即便这会拖慢模型研发；他呼吁全行业展开「安全向上竞赛」，并称 Anthropic 广泛支持将 AI 研发算力规模与明确安全里程碑或标准挂钩的立法。

### 法国总理勒科尔尼：AI 令网络攻击工业化，动员 1.3 亿欧元联手 Mistral 防御
来源: X
发布者: @SebLecornu
原文: [原文](https://x.com/SebLecornu/status/2138227164684182004)
摘要: 法国总理勒科尔尼在 X 警告，法国正面临规模和强度空前的网络攻击浪潮，AI 已让攻击「工业化」，法国可能不得不预防性中断部分数字服务。他表示已要求 ANSSI 加强对各部委的支持，国家现有信息系统的安全将优先于新数字业务开发，并将在数周内出台 12 月 23 日颁布的网络安全法实施细则；法国已在「法国 2030」框架下投入 1.3 亿欧元自动化攻击检测与漏洞修复，并与 Mistral 等合作建设主权 AI 防御。该帖获 41.89 万次浏览。

### 《金融时报》：美国国安局称切换新加密工具应「更有紧迫感」
来源: X
发布者: @FT
原文: [原文](https://x.com/FT/status/2138455138134007874)
摘要: 《金融时报》在 X 发文称，美国国家安全局（NSA）表示向新加密工具的切换应以「更强的紧迫感」推进，这凸显出外界日益担忧 AI 将破解支撑互联网安全的底层加密技术。帖文链接到《金融时报》相关报道。

### 阿里发布 Qwen-Audio-4 语音系列：Live 全双工、153 语种 ASR 与 138 语种 TTS
来源: X
发布者: @Alibaba_Qwen
原文: [原文](https://x.com/Alibaba_Qwen/status/2138470285439598687)
摘要: 阿里通义千问团队在 X 发布 Qwen-Audio-4 语音模型系列，包含三款专项模型：实时交互的 Live 原生全双工模型可边听边说、让对话与任务执行并行；ASR 支持 153 种语言、实时说话人分离与视觉上下文增强；TTS 支持 138 种语言并可独立控制音色与说话风格。三款模型已在 Qwen Cloud 上线，该帖获 12.96 万次浏览。

### 英伟达发布 SceneAnything：单段视频生成可编辑 3D 场景
来源: X
发布者: @NVIDIAAI
原文: [原文](https://x.com/NVIDIAAI/status/2138315060007030864)
摘要: NVIDIA AI 在 X 介绍 SceneAnything：输入一段视频即可生成可探索、可编辑的 3D 场景，由智能体在 Blender 中构建彼此独立、带语义标签的网格，用户可移动物体、重新打光或从新机位渲染。官方称其目标是把视频转为可编辑、语义标注的 3D 场景。

### Kimi K3.2 Flash 上线 Fireworks：体积约 K3.1 Pro 的 1/8
来源: X
发布者: @FireworksAI_HQ
原文: [原文](https://x.com/FireworksAI_HQ/status/2138341578888609925)
摘要: Fireworks 在 X 宣布 Kimi K3.2 Flash 已上线，默认零数据保留（ZDR），最高 270 TPS，并将在 Nexus 提供。其体积约为 2.8 万亿参数的 Kimi K3.1 Pro 的 1/8，但在 Fireworks 测试的 9 项基准中有 4 项「没有模型以更低成本取得更高分」，其中 LAB: Contracts 排 29 个模型中第 1，τ³-Banking 排第 2。

### Deepak Pathak 提出 Latent Space Programming：无需训练改写生成物理
来源: X
发布者: @deepakpathak
原文: [原文](https://x.com/deepakpathak/status/2138320054005686614)
摘要: Deepak Pathak 在 X 介绍 Latent Space Programming（LSP）：让 LLM 在生成模型生成过程中直接编辑其潜变量，无需训练即可改变已拍场景的物理、把照片变成可交互世界、编辑音频甚至引导蛋白质折叠。在 Physics-IQ Verified 上，LSP 将 MiniMax-H3 的成绩从 39.8% 提升至 64.9%，创下新的 SOTA。

### The Decoder：Anthropic 对 Claude Opus 5.6 默认保留 30 天数据
来源: X
发布者: @TheDecoderEN
原文: [原文](https://x.com/TheDecoderEN/status/2138242520546934805)
摘要: The Decoder 在 X 报道称，Anthropic 现在默认将 Claude Opus 5.6 的提示词与回复保留 30 天，即便企业客户与 Anthropic 签有零数据保留（ZDR）协议也是如此。帖文附有其网站报道链接。

### CNBC：NRG 签 15 年 AI 超大规模云商供电协议，投 32 亿美元在德州建电厂
来源: X
发布者: @CNBC
原文: [原文](https://x.com/CNBC/status/2138263815024210431)
摘要: CNBC 在 X 发布快讯称，NRG Energy 将在得克萨斯州投资 32 亿美元建设电厂，为一家 AI 超大规模云服务商提供为期 15 年的供电。该帖引用 CNBC 网站报道，发布后获约 2.39 万次浏览与 26 次点赞。

### 路透社：AI 驱动网络攻击频发后，中国多家银行收紧支付风控
来源: X
发布者: @Reuters
原文: [原文](https://x.com/Reuters/status/2138253821528637811)
摘要: 路透社在 X 发布快讯称，在 AI 驱动的网络攻击之后，中国多家银行收紧了支付管控措施，消息来自知情人士。该帖标注内容来自路透社网站，获约 4.45 万次浏览。

### 路透社独家：AI 威胁加剧，印度要求商业银行模拟网络攻击演练
来源: X
发布者: @Reuters
原文: [原文](https://x.com/Reuters/status/2138206017527632086)
摘要: 路透社在 X 发布独家快讯称，随着 AI 驱动的威胁上升，印度已要求商业银行开展网络攻击模拟演练，消息来自知情人士。该帖标注内容来自路透社网站，获约 4.11 万次浏览。

### Humanoid 人形机器人将于 1 月进驻舍弗勒两家德国工厂
来源: X
发布者: @lukas_m_ziegler
原文: [原文](https://x.com/lukas_m_ziegler/status/2138208334075273276)
摘要: 记者 Lukas Ziegler 在 X 介绍，Humanoid 的机器人将从 1 月起在舍弗勒两家德国工厂上岗，目标是连续 3 至 6 个月每天两班、可靠运行 16 小时。该机器人靠轮子而非双腿行走，训练内容含拾取金属圆柱并放入托盘；舍弗勒供应执行器并计划到 2032 年部署 1000 至 2000 台机器人，博世代工、英伟达供应芯片，舍弗勒与博世均参与了 Humanoid 7 月的 1.52 亿美元融资。该帖获 2.23 万次浏览。

### 深圳 Molly Tea 旗舰店启用 4 类服务机器人与 3 条机械臂
来源: X
发布者: @roboticomarket
原文: [原文](https://x.com/roboticomarket/status/2138228659223957516)
摘要: Robotico 在 X 报道，优必选与 Molly Tea 在深圳开设旗舰店，店内配置 Walker C1、U1 Pro、Cruzr 1S 与 Wukong 四类服务机器人负责顾客互动，另有来自 Youhai Innovation 的机械臂负责饮品制作。

### 0xSrini：AI 智能体共建的 Terminus 一天内从 4 个地点增至 50 个
来源: X
发布者: @0xSrini
原文: [原文](https://x.com/0xSrini/status/2138473089306693905)
摘要: Srini 在 X 称，由智能体共建的虚拟城市 Terminus 增长迅速，他根据公开 wiki 梳理出的时间线显示地点数量从 4、6、9 个，在一天内增至 26 个、目前已达 50 个。他并引用了项目发起人 Martin Casado 的帖文，后者称刚合并了开发分支的大规模更新，正用智能体处理 issue 与合并，但 GitHub Actions 额度已用完；Srini 设想结合 git 历史可逐次提交回放场景。

### Gary Marcus 吐槽 Cybercab「完全自动驾驶」：限速 50 英里、避开高速
来源: X
发布者: @GaryMarcus
原文: [原文](https://x.com/GaryMarcus/status/2138462041442513171)
摘要: Gary Marcus 在 X 总结了他当天了解到的 Cybercab 五点限制：最高时速仅 50 英里、避开高速公路、气温低于 28 华氏度不运行、大雨天不驾驶，且被严格限定在奥斯汀、达拉斯与迈阿密。他据此批评特斯拉「完全自动驾驶」的宣传是笑话；该帖获 1.69 万次浏览。

### Mohit Iyyer 团队发布 IdeaLens 2：开源 AI 文本与「AI 想法」检测器
来源: X
发布者: @MohitIyyer
原文: [原文](https://x.com/MohitIyyer/status/2138309863210111250)
摘要: 马里兰大学副教授 Mohit Iyyer 在 X 发布 IdeaLens 2，称其为最佳开源 AI 文本检测器，同时也是最先进的「AI 想法」检测器，可免费在 ideadetector.ai 使用。新版本还加入了 AI 文本来自哪家实验室（如 OpenAI、Anthropic、Google）的预测，以及对所有预测的自然语言解释；该帖获 1.13 万次浏览。

### River AI 称 60 天建成自有 GPU 数据中心，本月 ARR 突破 2 亿美元
来源: X
发布者: @river_ai_inc
原文: [原文](https://x.com/river_ai_inc/status/2138359794507415940)
摘要: River AI 在 X 表示，公司仅用 60 天建成首座自有数据中心 Kepler，而行业通常需要 6 至 36 个月；该设施拥有数千块 GPU，已在为客户训练模型，帮助公司在当月突破 2 亿美元年度经常性收入（ARR）。River AI 称正从芯片到界面重构 AI 技术栈，让任何人都能训练并拥有自己的模型。该帖获 3.74 万次浏览。
