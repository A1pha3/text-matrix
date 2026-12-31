---
title: "ui-ux-pro-max-skill：用本地 BM25 检索与设计推理规则给编码智能体立界面规矩"
date: "2027-01-01T02:57:48+08:00"
slug: "ui-ux-pro-max-skill"
github_repo: "nextlevelbuilder/ui-ux-pro-max-skill"
github_repo_id: "R_kgDOQfttOw"
source_key: "gh:nextlevelbuilder/ui-ux-pro-max-skill"
description: "ui-ux-pro-max-skill 为 Claude Code、Cursor 等编码智能体提供离线设计知识检索，结合行业推理规则、设计令牌导出与交付检查清单约束界面生成。"
draft: false
categories: ["技术笔记"]
topics: ["coding-agent"]
tags: ["Agent Skills", "BM25 检索", "设计系统", "UI/UX", "设计令牌"]
---

编码智能体写界面最容易翻车的地方，往往不是语法错误，而是千篇一律的紫粉渐变、随手硬编码的颜色值，以及在窄屏和键盘操作下悄悄坏掉的排版。把整份前端规范塞进提示词既烧上下文，又很难保证模型在每次生成时真的照做。

nextlevelbuilder/ui-ux-pro-max-skill 的思路是把设计经验做成一个本地检索与规则引擎：智能体遇到界面任务时，调用纯 Python 标准库脚本查询风格、配色、字体和行业反模式，再拼出一份可持久化的设计系统与交付前检查清单。它不要求向量数据库，也不发网络请求，却能把“凭感觉写样式”变成“先查规则再落码”。

## 目录

- [它解决的核心问题与设计目标](#它解决的核心问题与设计目标)
- [安装方式与前置条件](#安装方式与前置条件)
- [三种触发方式与最小使用示例](#三种触发方式与最小使用示例)
- [从多域检索到设计系统的推理链路](#从多域检索到设计系统的推理链路)
- [持久化设计系统与存量项目换肤](#持久化设计系统与存量项目换肤)
- [常见错误与排查（FAQ）](#常见错误与排查faq)
- [质量门禁背后的取舍与适用边界](#质量门禁背后的取舍与适用边界)
- [自测练习与下一步进阶](#自测练习与下一步进阶)
- [参考资料](#参考资料)

## 项目速览

| 项目信息 | 内容 |
| --- | --- |
| 仓库 | [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) |
| Stars / Forks | 177,260 / 18,303（2027-01-01 核对） |
| 主要语言 | Python |
| 许可证 | MIT License |
| 最新 Release | v2.15.0（2026-08-13） |
| 最近代码提交 | 2026-12-29（分支 `main`） |
| 热度来源 | weekly 第 7 名 |
| 官方定位 | An AI skill that provides design intelligence for building professional UI/UX across multiple platforms. |

## 它解决的核心问题与设计目标

让大模型直接写页面，输出常常退化成平均审美：圆角卡片加玻璃拟态，按钮颜色散落在各个组件里，改一次品牌色要翻遍整仓库。真正缺的不是更多 CSS 片段，而是一套在生成前就被约束的设计决策，以及跨会话可复用的“唯一事实来源”。

ui-ux-pro-max-skill 的设计目标就是把这件事做成编码智能体可调用的技能包。仓库主体数据放在 [src/ui-ux-pro-max/data/](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/tree/main/src/ui-ux-pro-max/data) 下的 CSV 目录中（如 styles.csv、colors.csv、products.csv、ui-reasoning.csv），再由核心脚本 [src/ui-ux-pro-max/scripts/search.py](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/src/ui-ux-pro-max/scripts/search.py) 提供检索、推理和设计系统生成能力。

它的一个硬约束很值得注意：检索脚本只依赖 Python 3.x 标准库，不安装第三方依赖，也不发起网络调用。为什么坚持离线与纯词法检索？维护者在 `docs/journals/260812-1844-search-data-quality-planning.md` 里解释过，BM25 的保留是有意为之的架构约束；在扩充词表前必须先测量相关性，否则只会把噪声放大。

## 安装方式与前置条件

最省心的路径是通过 npm 包 `ui-ux-pro-max-cli` 安装全局 `uipro` 命令。README 特别提醒：不要再用旧的 `uipro-cli`，那批发布包里的资源已经过时。

```bash
npm install -g ui-ux-pro-max-cli

# 进入你的项目目录后，为指定智能体安装
cd ~/project
uipro init --ai claude
uipro init --ai cursor

# 先看一眼会写哪些文件，不落盘
uipro init --ai claude --dry-run
```

除了 Claude Code 和 Cursor，README 还列出 Windsurf、Codex CLI、Gemini CLI、Copilot、Kiro、Roo Code 等二十余种客户端。全局安装加 `--global` 参数，例如 `uipro init --ai claude --global` 会写入 `~/.claude/skills/`；卸载或刷新分别用 `uipro uninstall` 与 `uipro update`。

Claude Code 用户还可以走插件市场（两条命令都在 Claude Code 对话框里执行，不是 shell 命令）：

```text
/plugin marketplace add nextlevelbuilder/ui-ux-pro-max-skill
/plugin install ui-ux-pro-max@ui-ux-pro-max-skill
```

安装前用 `python3 --version` 确认本机有 Python 3。README 明确要求：缺 Python 时由人类用户自行安装，智能体不应擅自替你装软件。

## 三种触发方式与最小使用示例

技能装好后不一定要手动敲搜索脚本。README 区分了两种调用模式：多数客户端支持 Skill Mode，直接用自然语言提出“Build a landing page for my SaaS product”即可自动激活；Kiro、Roo Code、KiloCode 等属于 Workflow Mode，需要用 `/ui-ux-pro-max Build a landing page for my SaaS product` 斜杠命令触发。Trae 用户需先切到 SOLO 模式，Copilot 从 `.github/skills/` 发现技能并读取 `.github/copilot-instructions.md`。

如果想绕过对话、直接看推理引擎吐出的结果，可以运行 `search.py`。下面这组命令均来自官方 README，覆盖设计系统生成、令牌导出、单域检索和技术栈检索：

```bash
# 生成 ASCII 设计系统（-p 指定项目名）
python3 .claude/skills/ui-ux-pro-max/scripts/search.py "beauty spa wellness" --design-system -p "Serenity Spa"

# 导出 W3C 设计令牌 JSON 或 CSS 变量
python3 .claude/skills/ui-ux-pro-max/scripts/search.py "fintech dashboard" --design-system --tokens dtcg
python3 .claude/skills/ui-ux-pro-max/scripts/search.py "fintech dashboard" --design-system --tokens css

# 分域检索：风格、字体配对、图表、UX 规则、图标无障碍
python3 .claude/skills/ui-ux-pro-max/scripts/search.py "glassmorphism" --domain style
python3 .claude/skills/ui-ux-pro-max/scripts/search.py "error summary validation" --domain ux
python3 .claude/skills/ui-ux-pro-max/scripts/search.py "icon button accessible label" --domain icons

# 指定技术栈获取针对性建议
python3 .claude/skills/ui-ux-pro-max/scripts/search.py "form validation" --stack react
```

人类可读输出会把超长字段截断在 300 字符，程序处理时请统一加 `--json`，例如 `python3 .claude/skills/ui-ux-pro-max/scripts/search.py "SaaS" --domain style --json`，避免下游解析到半截字符串。

## 从多域检索到设计系统的推理链路

README 给出的生成流程分四步：接收需求后，并行做五个域的检索——产品类型（194 类）、可搜索 UI 风格（80 个可检索、51 个默认活跃）、配色（194 套）、落地页结构模式（34 种）和字体配对（74 组）；随后进入推理引擎做行业规则匹配、BM25 优先级排序、反模式过滤与 JSON 条件决策规则处理，最后产出结构模式、视觉风格、色板、字体、动效、避坑清单和交付检查表的组合。

这里最容易被误读的是“80 个可搜索风格”的口径。README 的风格分类表把它拆成三类：51 个 Active 参与常规推荐，29 个 Supplemental 只在明确指定变体或精确意图时返回，另有 9 个 Deprecated 退出常规排序并跳转到替代风格。落地页结构单独放在 34 模式的 landing 数据集里，不与视觉风格抢 BM25 排名——这个切分避免了“结构”和“皮肤”互相稀释权重。

技术栈数量则存在文档与清单不同步的迹象：README 正文与表格写的是 22 个技术栈（如 React、Next.js、Vue、SwiftUI、Flutter 等），但最近提交记录里有一条 `fix(manifests): advertise all 23 stacks and every supported platform (#854)`，而 2026-12-29 的提交还在修正 `STACK.md` 里过时的栈数量。以你本地 `uipro` 版本实际安装的数据和清单为准，别只背 README 上的静态数字。

| 检索或生成参数 | 作用与适用时机 | 使用边界 |
| --- | --- | --- |
| `--design-system` | 汇总模式、风格、色板、字体与反模式 | `--tokens` 和 `--preview` 必须搭配它使用 |
| `--domain style / product / ux / icons` | 精确检索单一知识域，支持 `--rtl` 过滤 | `--rtl` 仅允许配 `style` 或 `product` |
| `--stack react` 等 | 获取框架特定规范，区分新旧大版本 | 旧版关键词无 curated 数据时宁缺毋滥 |
| `--tokens dtcg / css` | 输出 W3C 令牌 JSON 或 `:root` CSS 变量 | 令牌只在主文件层级生成，`--page` 不生成 |
| `--persist` | 写入 `design-system/<项目>/MASTER.md` | 默认不覆盖已有文件，需更新时加 `--force` |

## 持久化设计系统与存量项目换肤

单次生成适合开新项目，真实团队协作更需要跨会话一致性。`search.py` 的 `--persist` 能把全局规范写进 `design-system/<项目 slug>/MASTER.md`，加 `--page "dashboard"` 时额外生成 `pages/dashboard.md` 覆盖文件，加 `--preview` 还能在旁边产出 `preview.html`。它的层级检索规则很简单：做具体页面时先查 `pages/<页面>.md`，存在就按它的覆盖规则执行，不存在就只读 `MASTER.md`。配合 `--tokens dtcg` 或 `--tokens css` 持久化时，令牌文件只会写在 Master 层级。

给已有 React 应用换主题时，README 给出的提示词模板强调一条关键纪律：先审计再迁移，保留组件结构和业务逻辑，复用已有的 `background`、`surface`、`foreground`、`primary`、`border`、`ring` 等语义令牌，把缺失角色按当前样式库版本补齐，然后小批量替换 `bg-blue-600` 或硬编码色值。只改全局 token 变量而不改组件里的硬编码类名，界面不会有任何变化——这是存量换肤最常见的失败原因。

Web 技术栈检索还有版本意识：直接查框架名默认返回当前活跃规范；显式写 `Svelte 4` 或 `Next.js 15` 这类旧版本号时，只返回带 `Status` 和 `Applies To` 标记的旧版 curated 行，没有匹配数据就返回空结果，绝不把不同代际的写法混在一起。

## 常见错误与排查（FAQ）

**1. 运行 `uipro` 提示 `unknown command 'uninstall'` 或 `unknown command 'update'`。**
原因是全局安装的 `ui-ux-pro-max-cli` 版本太旧，不包含这些子命令。按 README 执行 `npm install -g ui-ux-pro-max-cli@latest` 升级后再重试。

**2. `npm install -g ui-ux-pro-max-cli` 报权限错误。**
官方建议优先使用 Node 版本管理器；不想配全局权限就直接用 npx 免安装运行：`npx ui-ux-pro-max-cli init --ai claude`。

**3. Claude Marketplace 安装报 `Zip file contains a symbolic link`。**
这是 v2.5.1 之前版本因仓库内符号链接引起的已知问题。解决方法是改用 `npm install -g ui-ux-pro-max-cli` 加 `uipro init --ai claude` 的 CLI 安装路径。

**4. 给 Claude.ai 网页上传技能 ZIP 报 `Zip contains too many files (maximum 200)`。**
不要把整个 GitHub 仓库 ZIP 拖进去——它包含源码、CLI 资产、文档、预览和多套捆绑技能，天然超过 200 个文件上限，而且官方目前不单独发布手动上传用的 ZIP。Claude Code 请走插件市场或 CLI 安装；如果只想不全局安装运行 CLI，也可以参考 README 的 `npx ui-ux-pro-max-cli init --ai claude`。

**5. `uipro uninstall` 提示 `No installed AI skill directories detected`。**
通常是你站在另一个目录执行了卸载。要么 `cd` 回当初安装的项目根目录再运行，要么针对全局安装加 `--global` 参数卸载。

**6. Claude Code 提示 `response exceeded the ... output token maximum`。**
这不是搜索脚本坏了，而是单次回复 token 上限。先让模型把大文件拆小步增量写入；确有需要且模型支持时，在启动新会话前设置 `CLAUDE_CODE_MAX_OUTPUT_TOKENS`（README 示例为 `"64000"`），注意调高会增加延迟并压缩自动压缩前的有效上下文。

## 质量门禁背后的取舍与适用边界

这套仓库最有意思的工程细节，是它怎么对待“测试全绿”。[docs/journals/260812-1844-search-data-quality-planning.md](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/docs/journals/260812-1844-search-data-quality-planning.md) 记录了一个早期教训：当时 36 个单测和分域冒烟全过，但 122 个非产品关键词里有 37 个在自己所属领域零命中，规范化函数甚至把 `navigation` 处理成 `navigationigation`——测试只证明输出非空，没证明结果相关。

到了 v2.15.0，官方发布说明自报加入了覆盖 12 个领域、22 个栈和难负例的 90 条分级相关性语料，并重构了 BM25 路由、查询改写、低置信度弃答与拼写纠错。完成 overhaul 的日志 `docs/journals/260813-1800-search-data-overhaul-completion.md` 也记录：即便 148 个 Python 测试和 Playwright 全绿，对抗审查仍抓出了发布流水线只跑部分 Playwright、字体来源缺精确 revision 等 4 个发布级缺陷，随后才被固化为可执行的发布门禁。注意这些数字属于仓库自报与历史记录，相关性门槛本身仍被维护者标注为“暂定回归门禁”，尚待第二轮人工相关性评审。

它的适用边界同样清晰：检索给的是设计指导和令牌起点，不会替你自动重写应用；README 的 before/after 运维后台案例也明确标注为社区贡献的示意案例，不是官方性能基准。Basic 开源版聚焦 UI/UX 规则、风格、色板与推理；品牌识别、Logo、CIP、演示文稿与更完整的 Design Token 架构属于作者的 Premium 商业版范围，选型时别把两版的宣传图混为一谈。

## 自测练习与下一步进阶

可以做三个小练习检验是否掌握：

1. 用 `--dry-run` 分别跑项目级和 `--global` 安装，对比两者计划写入的目录差异，再确认正式安装后的 `.claude/skills/ui-ux-pro-max/scripts/search.py` 是否存在。
2. 对同一个行业词分别执行不带 `--json` 和带 `--json` 的 `--domain` 查询，观察长字段是否在普通输出里被 300 字符截断，并验证 `--design-system --tokens css` 导出的 CSS 变量结构。
3. 在已有项目里挑一个小页面，用 README 的换肤提示词要求模型先列出硬编码色值清单，确认它只改令牌引用、不碰组件行为，再检查键盘 focus 态与文字对比度。

下一步深入可以从两条线展开：读 [src/ui-ux-pro-max/data/styles.csv](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/src/ui-ux-pro-max/data/styles.csv) 与 `catalog-summary.json`，理解风格分类和元数据 provenance 是怎么组织的；另外仓库把表单错误恢复、Web 地图无障碍和中文输入法回车组合处理（IME composition）写进了 [docs/ime-composition.md](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/docs/ime-composition.md)，这类细节比单纯换配色更能拉开生产级界面的差距。维护者或贡献者可用 README 给出的离线校验命令 `npm --prefix cli run verify:data` 与 `npm --prefix cli run validate:catalog-summary` 验证数据快照与生成计数是否一致。

## 参考资料

- [nextlevelbuilder/ui-ux-pro-max-skill 仓库主页](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill)
- [UI UX Pro Max 官方网站](https://www.uupm.cc/)
- [search.py 核心检索脚本](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/src/ui-ux-pro-max/scripts/search.py)
- [搜索数据质量复盘文档](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/docs/journals/260812-1844-search-data-quality-planning.md)
- [安装参考文档](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/docs/INSTALL.md)
