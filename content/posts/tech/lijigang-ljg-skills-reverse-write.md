---
title: "ljg-skills 拆解：把高阶思维拆成可执行工序的中文技能集"
subtitle: "21 个技能共享的不是一份模板，而是一套工程语法——触发词写进 description，判据藏进正文后台，成文只交结果"
date: 2026-08-16T03:20:00+08:00
lastmod: 2026-10-06T00:00:00+08:00
draft: false
slug: "lijigang-ljg-skills-reverse-write"
github_repo: "lijigang/ljg-skills"
source_key: "gh:lijigang/ljg-skills"
description: "21 个 SKILL.md、一份 Claude Code 插件清单、一条 skills CLI 安装路径——ljg-skills 把论文阅读、本质提炼、写作、圆桌讨论这些高阶思维拆成可机械检查的工序。本文核对它的仓库结构、SKILL.md 语法与推演后台，并追踪发文后两个月的形态变化：ljg-plain 退役，四个新技能入场。"
categories: ["技术笔记"]
tags: ["Claude Code", "SKILL.md", "Agent Skills", "Vercel skills", "ljg-skills", "AI 写作", "成文契约"]
keywords: ["ljg-skills", "lijigang", "Claude Code skills", "Agent Skills", "Vercel skills CLI", "SKILL.md", "markdown", "agentskills.io"]
toc: true
---

## 一句话判断

ljg-skills 是 lijigang 的个人思维工具集：发文时（2026-08-16）21 个技能，两个半月后的现在是 24 个（7,444 stars / MIT，2026-10-06 读数）。它把论文阅读、本质提炼、降秩分析、写作、圆桌讨论这些通常被视为"靠语感"的能力，逐一拆成有触发词、有工序、有验收标准的流水线。

它真正值得拆的不是任何一个技能本身，而是 21 份 SKILL.md 共享的那套工程语法：frontmatter 四个字段统一，触发词全部写进 description，Workflow Routing、Gotchas、Examples 这类工程段落高频复用——以及最特别的一条，相当一部分技能把推演判据写在正文后台，要求成文时对读者不可见。

先说清一个时点问题：本文写作时仓库是 v1.17.96、21 个技能；2026-10-03 作者退役了 ljg-plain，新增 ljg-explain、ljg-map、ljg-mechanism、ljg-teach，版本走到 v1.17.118。下文以发文时点的 21 个技能为基准讲结构，涉及变化处单独标注。

---

## 系统地图：技能怎么分工

21 个技能按"读 → 想 → 写 → 出"组织：

| 阶段 | 技能 | 干什么 |
|---|---|---|
| 读 | ljg-read / ljg-paper / ljg-book / ljg-qa / ljg-blind | 伴读、论文阅读、拆书、Q-A 链提问、盲区扫描 |
| 想 | ljg-is / ljg-rank / ljg-constraint / ljg-think / ljg-learn / ljg-word / ljg-plain | 本质提炼、降秩、找约束、追本、八维解剖、单词精通、白话改写 |
| 写 | ljg-writes / ljg-classic / ljg-roundtable / ljg-relationship | 写作引擎、古文精读、圆桌讨论、关系分析 |
| 出 | ljg-card / ljg-present / ljg-push / ljg-invest / ljg-structure | PNG 铸卡、演讲铸造、双分支推送、投资分析、母题结构风洞 |

2026-10-03 之后，ljg-plain 从这张表里消失，"想"阶段补进 ljg-explain、ljg-map、ljg-mechanism、ljg-teach 四个新技能。白话纪律本身不用替它担心——反翻译腔、反填充这些约束本来就不只活在 ljg-plain 里，ljg-writes 和 ljg-blind 的正文都带着同款条款（下文会看到），退役动的是目录，不是文风。

**几个可以当场验证的定位证据**：

- 仓库根没有主项目代码，全部内容在 `skills/` 下的技能目录里，每个目录一份 `SKILL.md`
- README 给出的安装方式是 `bunx skills add lijigang/ljg-skills`，用的是 Vercel Labs 的 [skills CLI](https://github.com/vercel-labs/skills)（现 33k stars）
- `.claude-plugin/marketplace.json` 和 `plugin.json` 符合 Claude Code 插件规范，版本号随每次推送自动加一
- 双分支设计：`master` 输出 org-mode（Emacs/Denote 用户），`md` 分支输出 Markdown（Obsidian/VSCode/Notion 用户），README 明说两条路径功能完全相同

---

## 共享语法：一套模板，还是一套语法

读遍 21 份 SKILL.md，会发现它们共享的不是一份填空模板，而是一套更松也更有意思的语法。

**统一的是 frontmatter**。每份 SKILL.md 都以四个字段开头：`name`、`description`、`user_invocable`、`version`。其中 name 和 description 是 Anthropic Agent Skills 标准的必需字段——description 会在启动时预加载进系统提示词，供模型判断何时触发；后两个是作者自己加的。触发条件全部写进 description 正文，用统一的句式：

```yaml
description: "…… USE WHEN 用户说 '/ljg-is', 'X 的本质是什么', 'The One', …
NOT FOR 追问原因（用 ljg-think）、寻找母题或因果结构（用 ljg-structure）…"
```

USE WHEN 列触发词，NOT FOR 直接指定该让位给哪个兄弟技能。路由决策前置到了触发层——用户还没进入流程，分工已经完成。这也是为什么 ljg-is 的 Gotchas 里会有一条"不要把三个技能混用"：`ljg-is` 找"A 到 B"，`ljg-think` 追"为什么"，`ljg-structure` 找"什么关系反复生成结果"。

**不统一的是正文结构**。逐份统计发文时的 21 份 SKILL.md：

- 9 份有 Workflow Routing（流程路由表）
- 11 份有 Gotchas（反模式清单）
- 10 份有 Examples
- 只有 ljg-paper 有名叫"后台讲解引擎"的小节
- 只有 ljg-writes 的小节直称"成文契约"（ljg-is 叫"输出契约"，ljg-card 叫"交付合同"，ljg-classic 叫"快速合同"——同一种意识，各自命名）
- ljg-plain 通篇是"格式约束/红线/工具箱/执行/验收"，ljg-learn 和 ljg-roundtable 则短到只有 Usage 和 Instructions 两段

所以准确的说法是：这些技能共享一门语法——统一的元数据、统一的触发词写法、反复出现的工程段落、高度一致的中文白话文风——但每个技能按自己的工序取用段落。模板是死的，语法是活的；这个仓库选了后者。

---

## 白话纪律：ljg-plain 的九条红线

ljg-plain 在 2026-10-03 退役了，但它的 SKILL.md 是理解整个仓库文风的最短入口，值得留档细看。它开头写着：

> 让人 grok。
> 不规定怎么写。规定不能怎么写。下限锁死，上限放开。不同主题有不同的最佳写法——类比、故事、问答、递进的例子、一个长场景——由内容决定形式。

"不规定怎么写，规定不能怎么写"是整个仓库做产品的姿态。接着是九条红线，每条必须过，顺序即优先级：

```text
1. 口语检验（最高法则）——读出声来，你会这样跟一个聪明的朋友说话吗
2. 零术语——聪明的 12 岁孩子能复述
3. 短词优先——「进行分析」→「看」
4. 一句一事——每句只推进一步
5. 具体——名词看得见，动词有力气
6. 开头给理由——不铺垫、不背景、不「自古以来」
7. 不填充——删开场白、拐杖词、夸大象征
8. 信任读者——跳过软化、辩解、手把手引导
9. 诚实——想不清楚就说想不清楚，「大概 70%」比「可能」诚实
```

红线之后的执行规则只有一句：扫完列修改清单（哪句触发什么，改前→改后），清单不写入文件。把"什么是好文章"这个主观判断压成九条否决项加一张修改清单，这就是这个仓库的方法论——用红线替代品味。

这套纪律不只活在 ljg-plain 里。ljg-writes 的"姿态与语言"一节写着"外科医生的手，朋友的口""每个动词是一次判断，「放」「搁」「摆」不是一回事""砍机械连词、形容词通胀、软化词和翻译腔"；ljg-blind 的自检单里有"翻译腔查了吗？名词化、「是…的」句、可省的连词，扫一遍"和"切痕风金属比喻查了吗？「这一刀」「钉死」「砸实」一个不留"。白话、反翻译腔、反元修辞，是跨技能的通用约束。

---

## 后台工序：判据藏起来，只交结果

这个仓库最特别的设计：好几个技能把推演判据写进 SKILL.md，同时明文要求成文时不许露出来。工序是写作者的内功，读者只看到成品。

**ljg-paper 是唯一明叫"后台讲解引擎"的技能**。它在正文里画了这张图：

```text
x_t --[在 R_t 中运行 f_t]--> 结果
                               ↓
                         E_t 检查结果
                               ↓
                         证据或缺口出现
                               ↓
                       更新 x / R / f / E
                               ↓
                            x_{t+1}
```

`x` 是此刻摆在眼前的情况，`R` 是理解它所用的关系和边界，`f` 是实际的处理动作，`E` 是判断结果对不对的尺度。一篇论文的贡献不一定是"提出新概念"——它可能改写 `R`，换掉 `f`，让 `E` 看见原来漏掉的差异，或者打开原本进不去的 `x`。SKILL.md 给了对应表：

| 论文主要贡献 | 后台主要看哪里改变 |
|---|---|
| 解释 / 理论 | `R`：哪些关系、边界或因果位置被重新安排 |
| 方法 / 干预 | `f`：处理动作怎样改变 |
| 测量 / 评测 | `E`：旧判断漏掉什么 |
| 资源 / 系统 | 可行的 `x` 或 `f`：原来做不到的范围怎样被打开 |

**ljg-writes 把"思考"拆成流水线**。它的工序图：

```text
最小案例 -> 零号模型运行 -> 一个可观察缺口
         -> 一个概念补位 -> 同案重跑 -> 下一个缺口
         -> 整体回收 -> 迁移与边界
```

先用读者最自然的「零号模型」处理一个够小的案例，让这个简陋解释真的运行一次，把失败落成可观察结果；然后每次只引入一个承重概念，放回同一案例重跑。开头就交代了纪律："零号模型、缺口追踪、概念补位、案例重跑与迁移验收在内部完成；成文仍是一篇自然推进的文章，不展示脚手架。"

它的成文契约四条同样可机械检查：概念可指认（承重抽象词能落到普通话和可见现象）、关系可运行（读者能说清谁在什么条件下作用于谁）、案例可映射（场景不是气氛装饰，角色与因果能对应原观点）、判断可迁移（换掉人物和材料，关系仍成立）。SKILL.md 自己补了一句："四项是内部约束，不要把文章写成教学清单。"

**ljg-is 的骨架是一组等式**，而且它不藏——结构式本身就出现在交付的笔记里：

```text
完整定义 = （限定条件）本质
本质 = 最小的、有方向的状态变化
The One = 本质的最小可迁移结构式
```

Taxi 的「安全、舒适、按需」都是括号里的限定条件；本质是「把人从 A 点送到 B 点」，再压成结构式 `(X, S0) -> (X, S1)`。这个技能挂着 14 条 Gotchas，是全仓库最长的反模式清单，几条典型的：不要把完整定义当本质、不要用优点清单收尾、不要停在抽象名词（「服务」「价值」「连接」没有方向也没有完成态）、不要为了显得深而伪数学（结构式是关系签名，够用时不加积分求和）。隐藏的只有验证环节——SKILL.md 写明「其他检查属于内部推理，不增加阅读负担」。

**ljg-rank 的七步工序**每步带判据：铺现象（10 个以上，光铺不解释）→ 列候选 → 递归下沉 → 合并同源 → 砍 → 反生成 → 预测加变更双测。它对判据的态度写在明面上："判据是事后才能验的事，挖 rank 的力气全在过程里。"

同样是"把思考写成文件"，深度各有取舍：ljg-paper 和 ljg-writes 把工序整个藏在后台，读者只见成品；ljg-is 把等式亮在成品里，藏掉的只是验证细节。共同点是判据都落在可检查的文件里，而不是留在作者的语感中。

---

## 任务流：一场圆桌怎么走完

拿动态感最强的 ljg-roundtable 走一遍全流程。它是"主持人邀请 3-5 位真实人物逐轮交锋，每轮收一张 ASCII 结构图，散场全文存档"的协议，六步：

1. **定议题**——用户给了直接用；只说"圆桌"没带议题，先问一句
2. **请人**——按议题挑 3-5 位真实人物（不许虚构），每位给四样：姓名、MBTI、一句话立场、为什么请他。挑人有三条标准，其中一条是"至少一位行外人"
3. **开场**——主持人亮名单和请人理由，抛出定义问题：「议题核心概念指什么？哪些要素少不了？」
4. **讨论循环**——每轮三步：发言（谁说话看走势定，不排班，每段必须接前面的话）、综述（主持人点出本轮最深的一个争议点 + 画一张 ASCII 图 + 引出下一层问题）、等指令
5. **收场**——用户下「止」后：全局总结 + 完整知识网络图 + 开放问题
6. **存档**——讨论全文写进 org 文件，一字不差：发言、ASCII 图、综述全部原文照录，不摘要、不压缩、不改写

指令菜单固定四档：`可 / 止 / 深入此节 / 引入新人物`。节奏完全在用户手里——他不是讨论的听众，是按拍板键的人。

主持人行为约束也写在明处：不站队；每轮只追一个争议点，追到底；参会者说得客气绕开分歧时要点破，"表面共识等于没讨论"；综述时把各方底牌摊开——站在什么假设上，推理链在哪里分岔。

另一个带工程关卡的产出链是 ljg-card。它的截图脚本 `capture.ts`（Playwright 渲染 HTML 出 PNG）在按快门前过三道检查：等 `document.fonts.ready` 字体加载完毕；遍历图片资源，`naturalWidth === 0` 即判定损坏并报错；检查每个 `<img>` 的 alt 文本，语义性 alt 缺失直接抛异常拒绝出图。"图片损坏就报错，alt 缺失就拒绝"——视觉输出这条链上没有"看起来差不多就行"。

---

## 工程化程度：数字与两个时点

发文时点（v1.17.96，2026-08-14 提交）与本文复核时点（v1.17.118，2026-10-06）的仓库口径：

| 口径 | 发文时 | 2026-10-06 复核 |
|---|---|---|
| skills/ 技能数 | 21 | 24（plain 退役，+explain/map/mechanism/teach） |
| SKILL.md | 21 | 24 |
| git 跟踪文件 | 87 | 135 |
| Workflows/ 流程文档 | 7 | 9 |
| TypeScript 文件（含测试） | 12 | 26 |
| 插件版本 | v1.17.96 | v1.17.118 |
| stars | 约 6.9k | 7,444 |

三个观察：

**技能是文档为主、代码为辅的**。TS 脚本集中在有外部输出的技能上：ljg-card 的截图与校验链（capture/audit/build-fixtures 及配套测试）、ljg-classic 的渲染与校验（RenderClassic/ValidateClassic）、ljg-is 和 ljg-book 各自的笔记校验器（ValidateNote/validate_note）。注意归属：RenderClassic 和 ValidateClassic 属于 ljg-classic，ValidateNote 属于 ljg-is——脚本跟着任务走，不是谁都能复用的公共库。两个半月里 TS 文件从 12 涨到 26：ljg-present 补了整套 deck 构建链（BuildDeck/DeckData/EmbedAssets），ljg-push 加了 org→md 转换器，ljg-paper 有了自己的校验器；测试文件同期从 3 个涨到 9 个——新功能照加，验证密度同步抬升。

**输出落点统一**。14 个技能在 SKILL.md 里明确要求交付物写入 `~/Documents/notes/`，org 分支遵循 Denote 命名规范（时间戳 + 关键词 + 标签）。工具的所有产物都落回个人笔记库，这个仓库没有云、没有账号、没有数据库。

**README 自身就是方法论样本**。发文时 99 行，安装命令带参数表，21 个技能每个一句话说清干什么——「ljg-rank：给一个领域，找出背后不可再少的独立生成器」。这份 README 的写法本身就能当 SKILL.md description 的教学示例，这大概是它 stars 增长的重要来源：读者未必装它，但读它有收获。

---

## 适合谁、谁可以等等

**适合**：

- 想搞懂 Skills 协议怎么落地的 Agent 工程师——这是一个完整、真实、高频迭代的个人样本，frontmatter、插件清单、双分支、自动版本号、README 硬门一应俱全
- 受够了"AI 味"文字的写作者——ljg-writes 加 ljg-is 的组合是把"想清楚再写"工程化的最短路径，红线和契约可以直接抄走
- Emacs/Denote 或 Obsidian 用户——双分支各自照顾，交付物全部落本地笔记库

**可以等等**：

- 只想用 AI 写几篇博客的人——装 21 个技能的学习成本远超收益，直接用对话式 AI 加几句提示词更划算
- 想找开箱即用产品的人——这是作者自用的工具集，Push.sh 里硬编码着他自己的路径（`$HOME/code/ljg-skills`、`$HOME/.agents/skills`），同步流程默认你会改
- 找 benchmark 的人——仓库没有评测数据，技能好不好只有作者本人和 star 数的间接背书

**从哪里开始**：先读 README 加 ljg-writes、ljg-is 两份 SKILL.md（仓库的骨架）；再用 `bunx skills add lijigang/ljg-skills -g -a codex --skill ljg-is -y` 装一个跑一遍；有兴趣深挖，看 ljg-paper 的后台讲解引擎和 ljg-push 的 Push.sh——后者会告诉你双分支同步的真实复杂度：README 一致性硬门（新技能没写进 README 直接中止推送）、本地到仓库的 diff 检测、master 推送、org→md 自动转换加残留审计、md 分支再推一次。

---

## 收尾判断：SKILL.md 正在成为内容资产格式

读完这个仓库，最站得住的判断是：把主观能力封装成可执行协议，这件事是被验证可行的——21 份 SKILL.md 就是 21 次验证，每次迭代都有版本号可查。

放大到生态看，几个独立演进的东西正在靠近同一个形态：Anthropic 的 Agent Skills（2025-10 发布，2025-12 起以开放标准形式放在 agentskills.io）、Vercel Labs 的 skills CLI（一条 `bunx skills add` 命令跨工具安装）、OpenAI 自家仓库里也在用 `.agents/skills/` 目录布局。ljg-skills 的四字段 frontmatter 与这些约定完全兼容——name 和 description 是标准必需字段，作者自加的 user_invocable 和 version 是个人扩展。

给做 AI 产品的人三件可以带走的东西：

1. **触发词写进元数据，分工在入口完成**——USE WHEN 和 NOT FOR 让技能在启动时就互相让位，这是比运行时路由便宜得多的协调
2. **用否决项替代品味**——九条红线、四条契约、14 条 Gotchas，全是"什么不行"而非"什么是好"；知识因此可以继承，而不是跟着某个人的语感走
3. **判据写进文件，读者只见结果**——ljg-paper 明写"后台讲解引擎"，ljg-writes 要求"不展示脚手架"，判据属于维护者，成品属于用户；两者都落在可复核的文件里

这个仓库不回答"AI 能不能替代思考"。它演示的是另一件事：思考的工序可以被写下来，写下来的工序可以被机器执行，被执行的结果可以被人检验。三个环节各自平凡，连起来就是新东西。

---

## 附录：仓库关键事实卡

| 项 | 发文时（2026-08-16） | 复核时（2026-10-06） |
|---|---|---|
| 仓库 | github.com/lijigang/ljg-skills | 同左 |
| 创建时间 | 2026-03-08 | 同左 |
| Stars | 约 6.9k | 7,444（forks 842） |
| 协议 | MIT | 同左 |
| 技能数 / SKILL.md | 21 / 21 | 24 / 24 |
| 插件版本 | v1.17.96 | v1.17.118 |
| git 跟踪文件 | 87 | 135 |
| TS 文件（含测试） | 12 | 26 |
| 双分支 | master（org-mode）/ md（Markdown） | 同左 |
| 安装 | `bunx skills add lijigang/ljg-skills`（skills CLI，支持 `#md` 后缀装 Markdown 版） | 同左 |
| 插件规范 | marketplace.json + plugin.json（Claude Code 插件） | 同左 |
| 视觉输出 | ljg-card 四模式：长图 `-l` / 多卡 `-m` / 漫画 `-c` / 白板 `-w`，Playwright + Chromium 截图 | 同左 |
| 输出落点 | `~/Documents/notes/`（14 个技能显式声明，org 分支遵 Denote 命名） | 同左 |
| 已知局限 | 无 benchmark；同步脚本硬编码作者本机路径 | 2026-10-03 ljg-plain 退役 |

---

## 参考资料

- 仓库主页：https://github.com/lijigang/ljg-skills
- 双分支同步脚本：https://github.com/lijigang/ljg-skills/blob/master/skills/ljg-push/Tools/Push.sh
- 插件清单：https://github.com/lijigang/ljg-skills/blob/master/.claude-plugin/marketplace.json
- Vercel Labs skills CLI：https://github.com/vercel-labs/skills
- Anthropic：Equipping agents for the real world with Agent Skills：https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills
- Agent Skills 开放标准：https://agentskills.io
- Claude Code 插件文档：https://code.claude.com/docs/en/plugins
- Denote 文件命名：https://github.com/protesilaos/denote
