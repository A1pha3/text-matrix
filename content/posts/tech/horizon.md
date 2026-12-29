---
title: "Horizon：把新闻摘要拆成可配置的 Processing Profiles，告别一把尺子打分"
date: "2026-12-29T18:09:53+08:00"
slug: "horizon"
github_repo: "Thysrael/Horizon"
github_repo_id: "R_kgDORUj52g"
source_key: "gh:Thysrael/Horizon"
description: "Horizon 用 Processing Profiles 把信息聚合拆成独立评分标准、阈值、去重与输出结构。本文拆解它的管线顺序、配额取舍、模型回退链和配置路径常见坑。"
draft: false
categories: ["技术笔记"]
topics: ["ai-agent"]
tags: ["Python", "信息聚合", "RSS", "LLM 工作流"]
---

做一个 AI 新闻摘要工具最省事的办法，是把所有订阅源塞进同一个提示词，让模型打个分再压成一段话。短期看能用，长期读就会腻：产品发布会、四千字的线上故障复盘和一条宏观市场快讯，被同一把尺子打分、按同一种篇幅压缩，最后每篇都只剩正确的废话。

Horizon 在 v2.0.0 里把这条路拆掉了，换成叫 Processing Profiles 的东西：每类内容拥有自己的评分标准、阈值、主题去重开关和输出区块结构，而且编辑规则写在 Markdown 与 JSON 文件夹里，不需要改 Python 代码。加上最近发布的 v2.1.0 补上了 Bluesky、GitHub Trending 和企业微信推送，它已经不只是一个 RSS 总结器，而是一条可以本地跑、也可以交给编码代理按阶段调用的个人信息加工管线。

## 目录

- [它解决的目标与为什么单一提示词不够](#它解决的目标与为什么单一提示词不够)
- [六个内置 profile 与路由方式](#六个内置-profile-与路由方式)
- [从抓取到投递：一条管线经过哪几道工序](#从抓取到投递一条管线经过哪几道工序)
- [三分钟跑起来的最小上手示例](#三分钟跑起来的最小上手示例)
- [模型选择与有序回退链怎么配](#模型选择与有序回退链怎么配)
- [不只想每天看邮件：MCP 与编码代理两种用法](#不只想每天看邮件mcp-与编码代理两种用法)
- [常见坑与错误排查](#常见坑与错误排查)
- [适用边界与采用建议](#适用边界与采用建议)
- [自测与动手练习](#自测与动手练习)
- [深入源码的下一步](#深入源码的下一步)
- [参考资料](#参考资料)

## 项目速览

| 项目信息 | 内容 |
| --- | --- |
| 仓库 | [Thysrael/Horizon](https://github.com/Thysrael/Horizon) |
| Stars / Forks | 23,193 / 3,013（2026-12-29 核对） |
| 主要语言 | Python |
| 许可证 | MIT License |
| 最新 Release | v2.1.0（2026-12-28） |
| 最近代码提交 | 2026-12-28（分支 `main`） |
| 热度来源 | daily 第 2 名、weekly 第 1 名 |
| 官方定位 | 📡 Your personal AI news radar. Less noise, more signal. / 用 AI 构建你专属的新闻雷达 |

## 它解决的目标与为什么单一提示词不够

Horizon 的官方定位是个人 AI 新闻雷达，一句话目标很朴素：信息源散落在订阅源、论坛与时间线里，而人的注意力有限，所以工具负责收集、筛选、去重，再把值得读的内容连同背景和社区讨论送到你面前。

这个目标真正难的地方不是「抓取」，而是「口味」。v2.0.0 的 Release 说明把问题说得很直白：1.x 时代每个条目都走同一个硬编码提示词、同一个 0–10 评分和同一个摘要格式。这套逻辑对突发科技新闻还行，对长文就不行——一篇 4,000 字的调试复盘会按产品发布会的尺子打分，开头几段被截断，最后缩成一小段简介。而且如果你想让自己的口味不同于默认提示词，过去只能改 Python 代码、维护一个自己的 fork。

Processing Profiles 就是为了把「编辑判断」从代码里拿出来。一个 profile 就是一组可复用的编辑规则：什么内容算相关、什么值得留下、最后写成什么样子。配置侧 `config.json` 只保留你个人的偏好（收哪些源、每个 profile 阈值多少、总量上限多少、发到哪里去），职责切分得很清楚。

## 六个内置 profile 与路由方式

仓库 `profiles/` 目录里内置了六个 profile，每个目录在源码树中占 4 个文件。它们不是简单的语气模板，而是各自定义了 0–10 分的评分细则和输出结构：

| 内置 profile ID | 对应内容类型 | 输出侧重点（README 定义） |
| --- | --- | --- |
| `tech-news` | 科技新闻与突发产品事件 | 具体事件与背景，按需补充历史报道、影响与社区讨论 |
| `tech-blog` | 工程深度长文 | 问题背景、解法方案与可迁移的经验教训 |
| `finance-news` | 财经与市场动态 | 市场/公司摘要与背景，按需附直接影响 |
| `ai-creator` | 内容创作者的选题素材 | 摘要，按需提炼时效钩子与内容角度 |
| `flightsim-news` | 飞行模拟器领域动态 | 版本发布、背景及对模拟飞行玩家的意义与社区讨论 |
| `science-news` | 科研与论文类信息 | 研究发现与背景，说明证据强度与局限，按需附讨论 |

条目进入哪个 profile 有三种方式：在 `config.json` 的某个信息源上直接写死 `"profile": "tech-news"`；把 `"profile"` 留空或写成 `"auto"`，让系统在所有 profile 里自动匹配；或者给一个候选数组（如 `["tech-news", "finance-news"]`），只在指定几个候选之间挑。匹配不出来的时候，落回 `processing.default_profile` 指定的兜底 profile。

`processing.profile_settings` 里为每个 profile 配两件你最关心的旋钮：`threshold`（0 到 10 的保留分数线，设成 `null` 表示不按分数过滤）和 `topic_dedup`（是否按主题合并重复报道，默认 `true`）。例如新闻类可以设 `threshold: 7.0` 并要求主题去重，而深度博客类可以放宽到 `4.0` 并关掉主题去重——好文章观点相似也值得分开读。启动时若 `profile_settings` 里写了不存在的 profile ID，Horizon 会直接拒绝启动，不会悄悄忽略拼写错误。

想定制自己的口味，官方做法是复制一个内置 profile 文件夹再改里面的 Markdown 提示词和 JSON 区块定义，不需要动 Python。发布构建时 `pyproject.toml` 还通过 `force-include` 把 `profiles/` 目录打包进 wheel 的 `src/_builtin_profiles` 位置，因此 `pip` 安装与源码运行都能拿到内置默认 profile。

## 从抓取到投递：一条管线经过哪几道工序

把各模块串起来看，一次完整运行的顺序比功能列表更容易理解：

1. **抓取（`src/scrapers`）**：从配置的源拉取最近 N 小时的候选条目。当前支持的源有 11 类：Hacker News、RSS/Atom、Reddit、Telegram、Twitter/X、Bluesky、Mastodon、GitHub、OpenBB、GDELT 与 Google News。其中 Bluesky、Mastodon 公共账号与关键词检索不需要登录，RSS 可选全文抽取。
2. **路由与评分**：每个候选匹配到一个 profile，按该 profile 的 0–10 标准打分，再过各自 `threshold` 筛掉低分内容。文档站单独有一篇 `scoring.md` 解释评分细节。
3. **主题去重与配额平衡**：按 profile 设置合并同一事件的重复报道，再应用 `digest` 配额。这里有个顺序细节：配额是在 profile 过滤之后、AI 富化（enrichment）之前应用的——先把不值得写的筛掉并分好名额，再花模型 token 去写长摘要，避免浪费生成成本。
4. **研究与富化（`src/ai` 与 `src/extractors`）**：按 profile 定义的区块提示词生成多语言摘要。如果需要补充上下文，它可以用历史简报检索（`history_search`）、网页背景搜索和社区讨论（HN/Reddit 的热门评论、X 的回复）来支撑「背景」「方案」这类区块。正文全文抽取默认内置 `trafilatura`，也可选 Firecrawl、Outcrawl 或 SpecStream 抽取器。
5. **本地化与投递**：Markdown 简报先落盘到 `<data-dir>/summaries/`（默认 `data/summaries/`），再按配置复制到 `docs/` 供 GitHub Pages 发布、通过 SMTP/IMAP 收发订阅邮件，或者推送到 Webhook 与微信渠道。界面固定文案内置了 `en`、`zh`、`ru`、`ar`、`fr` 五种语言；阿拉伯语和 `fa`、`he`、`ur` 标签在 Pages 与邮件里会自动使用从右往左排版。

### 不让一个话题刷屏：配额示例

如果你同时追 AI 和财经，最怕某天 AI 圈出个大新闻把当天日报全部占满。`digest` 区块可以按分类组限制条数：

```json
{
  "digest": {
    "max_items": 20,
    "category_groups": {
      "ai": {
        "limit": 5,
        "categories": ["ai-news", "ai-tools", "machine-learning"]
      },
      "finance": {
        "limit": 5,
        "categories": ["finance", "business", "equities"]
      }
    },
    "default_group": "other",
    "default_group_limit": 3
  }
}
```

总条数上限 `max_items` 是 20，AI 组最多 5 条、财经组最多 5 条，没归进这两组的其它主题落入 `default_group`，默认组上限 3 条。注意分类名来自你数据源或 profile 匹配出的类别标签，配置前最好对照现有 `config.json` 与文档确认分类字符串拼写一致，否则条目会落到默认组里。

## 三分钟跑起来的最小上手示例

本地运行要求 Python 3.11.5 及以上，官方推荐用 `uv` 管理环境。三步即可走通：

```bash
git clone https://github.com/Thysrael/Horizon.git
cd Horizon
uv sync
uv run horizon-wizard
uv run horizon
```

`uv sync` 按锁文件 `uv.lock` 安装基础依赖（其中已包含 `trafilatura`，基础安装就带 RSS 全文抽取能力）。`horizon-wizard` 是交互式配置向导，会问你的兴趣方向（比如 `"LLM inference"`、`"嵌入式"`、`"web security"`）并生成 `data/config.json`。如果你用 ChatGPT 订阅而不是 OpenAI API Key，符合资格的订阅可以在向导里选 `openai-chatgpt` 走官方 ChatGPT 登录流程，也可以先运行 `uv run horizon-chatgpt login` 和 `uv run horizon-chatgpt models` 选择模型。不想用向导则手工复制 `.env.example` 与 `data/config.example.json` 再改。

运行控制常用就这几个参数：`--hours N`（默认 24，往回抓多少小时）、`-d` / `--data-dir`（状态目录，默认 `data`）、`-c` / `--config`（显式指定配置文件）、`-l` / `--log-level`（默认 `WARNING`）。

这里有个很容易混淆的路径规则：`-d` 和 `-c` 不是一回事。`--data-dir` 改变的是摘要、订阅者名单以及默认 `<data-dir>/config.json` 所在的整个状态目录；而 `--config` 只改变从哪里读配置文件，不改变摘要写到哪里。两个同时传时，配置从 `--config` 读，产物仍写进 `--data-dir`。

更重要的是，`horizon`、`horizon-wizard`、`horizon-webhook` 和 `horizon-wechat` 用的是同一套路径解析逻辑。如果你在服务器上分开目录部署，四个命令传同一组 `-d` 就能对齐：比如先用 `uv run horizon-wizard --data-dir /srv/horizon` 生成配置，之后日常运行 `uv run horizon --data-dir /srv/horizon`，测试推送用 `uv run horizon-webhook --data-dir /srv/horizon`，它们读的是同一份配置。要避免「明明改了配置怎么没生效」，先看看是不是某次运行只传了 `-c` 而落盘目录还在默认 `data/`。

`pyproject.toml` 的 `[project.scripts]` 一共注册了 6 个命令入口，除了上面四个，还有主 MCP 服务 `horizon-mcp`（`src.mcp.server:main`）和订阅登录工具 `horizon-chatgpt`（`src.setup.chatgpt:main`）。需要声明额外依赖时，OpenBB 金融源用 `uv sync --extra openbb`（个别平台拉不到预编译 wheel 时，README 建议用 `uv pip install --only-binary=:all: openbb openbb-benzinga` 强制只用二进制包），测试开发依赖用 `uv sync --extra dev`。从 Docker 跑也可以：`docker compose run --rm horizon --hours 24`，需要额外依赖在构建时传逗号分隔的 `EXTRAS`（例如 `docker compose build --build-arg EXTRAS=openbb horizon`）。Dockerfile 里会校验 `EXTRAS` 格式（拒绝首尾逗号、连续逗号或带点/下划线开头的非法片段），并用 uid 10001 的非 root 用户 `horizon` 运行。

## 模型选择与有序回退链怎么配

`.env` 只放真正的密钥，JSON 配置里写环境变量名——`api_key_env` 的值永远是变量名而不是密钥本身，这是新人最容易填错的地方。比如 OpenAI 配置写 `"api_key_env": "OPENAI_API_KEY"`，然后在 `.env` 里写 `OPENAI_API_KEY=sk-your-key`。配置文件里任何字符串还支持 `${VAR_NAME}` 形式引用环境变量，适合给私有 RSS 地址、自定义 header 或 `base_url` 传秘密参数而不写进 JSON。

对于不同厂商 API 的小脾气，Horizon 做了两项实际兼容：当模型明确拒绝 `temperature` 参数时，客户端会自动去掉该参数重试，并在该客户端后续生命周期里都不再发送（包括内部 `temperature=0` 覆盖）；token 上限参数名不被接受时同理只在被拒后切换参数名。官方文档里 MiniMax 也给了区域区分：国际站 OpenAI 兼容端点是 `https://api.minimax.io/v1`，中国站是 `https://api.minimax.cn/v1`；若走 Anthropic 兼容协议，`provider` 仍写 `minimax`，但 `base_url` 写不带 `/v1` 的 Anthropic 端点（客户端会自己拼 `/v1/messages`）。

如果你希望主模型挂掉时自动换模型，新版推荐用 `ai.models` 列表做有序回退：

```json
{
  "ai": {
    "models": [
      {
        "provider": "deepseek",
        "model": "deepseek-v4-flash",
        "api_key_env": "DEEPSEEK_API_KEY"
      },
      {
        "provider": "openai",
        "model": "gpt-5-mini",
        "api_key_env": "OPENAI_API_KEY"
      }
    ],
    "temperature": 0.3,
    "languages": ["zh"]
  }
}
```

回退触发条件写得比较克制：空响应、限流、计费错误（HTTP 402）、服务端错误（HTTP 5xx）和连接失败这类可恢复错误，会把同一份 prompt 发给列表里的下一家，第一个非空响应胜出；其它错误直接停止请求，不会无意义地烧完整个列表。`ai.models` 至少要有一个条目，provider 可以重复出现。注意 `temperature`、并发、限流节流与语言列表放在 `ai` 外层，而 `base_url` 与 `extra_body` 要放在每个模型条目里面——放错层级就不会按你想的那样传给具体模型。旧的单模型写法以及 `provider_chain` 配置仍然兼容，不必急着迁移。

## 不只想每天看邮件：MCP 与编码代理两种用法

如果你已经在用 Claude Code、Codex 这类编码代理，Horizon 提供了两条接入路径，解决的问题不太一样。

一条是把它当成 Agent Skill 装进去：在 Node.js 22.20+ 环境下执行官方 README 给的 `npx skills add Thysrael/Horizon --skill horizon -g`，然后直接让助手帮你安装 Horizon、配置信息源或起草自定义 profile。

另一条是把它当成可调用的工具服务：运行 `horizon-mcp`（即 `uv run horizon-mcp`）启动 MCP server，让 AI 助手不只拿到最终那份简报，而是可以分阶段调用收集、筛选、摘要流程中的单个环节。区别在哪？用 Skill 时助手主要是在帮你「改配置与维护仓库」；用 MCP 时助手是在「按步骤驱动管线」，例如只让你关心的某几条新消息进入分析，或者在外部工作流里按需查询当次抓取结果。仓库目录里专门有 `src/mcp`（8 个文件）和对应文档说明集成方式。

定时自动跑方面，官方没有默认开启 GitHub Actions 工作流：仓库里放的是 `.github/workflows/daily-summary.yml.disabled`，需要定时推送时先填好配置，再把它重命名为 `daily-summary.yml` 才会生效。Docker 方式下 `docker-compose.yml` 默认 `command` 是 `["--hours", "24"]` 且 `restart: "no"`，适合单次 `docker compose run --rm` 跑完退出，要周期性运行应由外部定时器触发。卷挂载把宿主 `./data` 映射到容器 `/app/data`，`.env` 以只读 `:ro` 挂进去。

## 常见坑与错误排查

- **升级后启动报配置键不识别**：如果你是从 1.x 升上来的，v2.0.0 做了明确的不兼容调整——顶层的 `filtering` 和 `version` 键不再被接受。升级前先读迁移文档 `docs/upgrading.md`，把原来的过滤配置搬到 `processing.profile_settings` 里，不要指望旧字段继续静默生效。
- **把 API Key 直接粘进 `api_key_env` 导致鉴权失败**：`api_key_env` 只接受变量名。把明文 Key 粘进去后，程序会拿这串字符当环境变量名去环境里找同名变量，自然找不到对应密钥。Key 统一写进仓库根目录或运行目录的 `.env`（VS Code 本地调试请从仓库根目录启动，确保 `.env` 被正确加载），或者直接在 shell 环境里 export。
- **退出码 0 却以为所有推送都成功了**：Horizon 对「部分成功」的处理很人性化，但对自动化脚本有个细节要懂——`Completed with warnings` 保持退出码 0。例如本地 Markdown 简报已经写好，但某个 webhook 投递失败或复制到 GitHub Pages 失败，进程仍以 0 退出，不会推翻已经落地的本地成果。文档建议分开看运行末尾摘要里的 `Publication`（本地保存了哪些语言）与 `Delivery`（例如 `Webhook 2/3` 表示三条里成功两条）。只有致命错误（比如所有启用中的信息源都没能拉到有效内容）才返回非零退出码。所以接 CI 监控时除了查退出码，还要解析输出末尾的 `Delivery` 计数。
- **X / Twitter 源没有互动数据或授权报错**：README 写明了两种模式的差别——通过 Apify 抓用户时间线或关键词搜索时，能拿到热门回复（Top N replies）；而用 Playwright 加登录 cookie 的方式抓时间线不需要 Apify 费用，但默认基础安装和默认 `Dockerfile` 里**没有**装 Playwright 浏览器和系统依赖（`twitter` 可选 extra 需要 `uv sync --extra twitter` 并安装浏览器，Docker 里也要额外装系统包），关键词搜索也不走这条免费路径。按自己选的抓取路径核对依赖和权限，比盲猜为什么抓不到要省事。
- **模型接口报参数不支持**：新模型对 `temperature` 或 token 上限字段敏感时，Horizon 已经内置了「被拒后去掉参数重试且每个客户端最多重试一次参数调整」的自适应逻辑。如果你自己在 `ai.extra_body` 里塞了冲突字段，先去掉自定义 `extra_body` 再测；另外自定义 `base_url` 一定写完整兼容端点根路径（MiniMax Anthropic 协议除外，前面已说明不要带 `/v1`）。
- **想查信息源质量与重叠度**：官方设计文档 `docs/horizon-hub-design.md` 提出了用社区真实使用数据做源质量画像的方向（信噪比、AI 均分、重叠推荐），同时本地社区项目里也有第三方做的本地 Web 控制台 MastHead（能逐阶段跑管线并查看每条新闻为什么被保留、合并或丢弃）。这是第三方独立维护项目，不是官方安装包自带组件，选用时注意维护主体边界。

## 适用边界与采用建议

Horizon 适合「明确知道自己想跟踪哪几类信息、愿意花半小时调阈值和配额」的个人或小团队。它的 profile 与 JSON 配置模型给了很强的可控性，代价是你确实需要理解分类、阈值、主题去重和配额之间的关系，而不是装完就完全不闻不问。采用顺序建议是：先用向导生成默认配置、只挂两三个高质量 RSS 或 HN 源跑通 `uv run horizon`，确认模型与投递渠道稳定后，再逐步加源、调阈值和 `category_groups` 配额。

它不太适合两类场景。一是**零模型成本的纯静态 RSS 阅读器需求**：它的核心价值在 AI 评分、富化与讨论背景研究，每跑一次都要消耗模型 token（除非你关掉部分富化或减少源），只想按时间顺序刷原文标题的人用普通阅读器更轻快。二是**对实时秒级推送有硬要求的告警链路**：它的批次单位是 `--hours` 时间窗加摘要投递，且部分投递失败不会把退出码变成非零，不能把它当 PagerDuty 式的故障告警器用。许可证方面它是 MIT，二次开发与私有部署都友好。

## 自测与动手练习

1. **配置覆盖自检**：同一台机器上执行 `uv run horizon --data-dir /srv/test-a --config /tmp/conf-b.json`（示意路径），先不看答案写出「配置文件从哪里读」和「生成的 Markdown 摘要写到哪个目录」。然后检查 `horizon-webhook` 传入相同 `-d` 参数时会不会读到另一份默认配置。
2. **阈值与配额计算练习**：假设某个 `tech-news` 设了 `threshold: 7.0` 和 `topic_dedup: true`，某条候选打分 6.8，它还有没有机会靠后面的 `digest` 配额进入当天简报？如果另一条打分 8.2 但同主题已有更高分报道被合并，配额名额是留给被合并掉的那条还是剩下的幸存条目？结合「配额在 profile 过滤和去重之后应用」这一顺序作答。
3. **回退触发判断**：主模型返回 HTTP 400 参数校验错误、HTTP 402 余额不足、HTTP 503 服务不可用三种情况，哪些会触发切换到 `ai.models` 的下一个条目？答案分别是不会（不属于可恢复回退错误）、会、会。

## 深入源码的下一步

想继续读源码，建议按管线顺序看三个地方：先看 `src/orchestrator.py` 和 `src/main.py`，理清一次运行如何从配置解析走到 `Publication` 与 `Delivery` 汇总；再看 `src/processing/`（9 个文件）理解 profile 的发现、路由与区块渲染，对照根目录 `profiles/tech-news/` 里的实际文件看 schema 怎样落到代码对象上；最后看 `src/ai/analyzer.py` 与 `src/ai/client.py` 怎么处理模型回退和参数自适应。如果你打算自己写一个新的信息源抓取器，`docs/scrapers.md` 和 `src/scrapers/`（17 个文件）里的现有实现比凭空猜接口要快得多。

## 参考资料

- [Horizon 官方仓库](https://github.com/Thysrael/Horizon)
- [官方配置指南（Configuration Guide）](https://thysrael.github.io/Horizon/configuration)
- [v2.1.0 Release 说明](https://github.com/Thysrael/Horizon/releases/tag/v2.1.0)
- [v2.0.0 Custom Profiles 发布说明与迁移提示](https://github.com/Thysrael/Horizon/releases/tag/v2.0.0)
- [官方主页与社区信源分享站](https://www.horizon1123.top)
