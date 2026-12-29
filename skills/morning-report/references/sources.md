# 数据源与候选补充指南（2026-12-29 逐源实测校准）

## 核心分工

- **发现候选**：由 `scripts/discover.py` 统一抓取 RSS / Atom / sitemap / 官方 JSON API，自动并发、重试、解析命名空间、跨天 URL 去重和标题事件聚类。无需手工逐个 curl RSS。
- **确认事实**：候选源列表页/RSS 摘要**不是事实来源**。标题、数字、发布时间、作者一律以 `verify_pages.py check-urls`（无头 Chrome 打开原文页）或 `WebFetch` + `record-manual` 打开原文页的结果为准。

以下源表与 `scripts/sources.py` 一一对应。标注「已下线/避开」的源**不要再写进采集脚本或手工重复踩坑**。

## 第一部分：AI 产业与技术要闻（key: `ai_main`）

| 来源 | 类型 | 状态与特点 | 注意事项 |
| --- | --- | --- | --- |
| 量子位 `qbitai.com/feed` | RSS | ✅ 主用（中文一手 AI 报道） | 若发布时间超 24h 会被页面核验自动剔除 |
| TechCrunch AI | RSS | ✅ 主用（海外融资/产品） | 文章页 `datePublished` 标准，核验快 |
| Google DeepMind | RSS | ✅ 辅用（官方研究/模型） | 只有 24h 内新文章才入池 |
| OpenAI | RSS | ✅ 辅用（官方模型/产品） | 全量历史 feed 很大（1500+ 条），脚本已按窗口过滤 |
| IT之家 | RSS | ✅ 辅用（中文快讯，需选题） | 已按标题 AI 关键词过滤掉汽车/手机促销；发布时间位于 `.info`（`YYYY/MM/DD HH:MM:SS`），脚本已适配；**单站占比硬上限 50%** |
| Anthropic sitemap | sitemap | 🟡 辅用 | 只有 `lastmod` 在窗口内的非栏目 slug 入池；若无新文，用 WebSearch 查 `site:anthropic.com/news` 补 |
| Hugging Face Blog sitemap | sitemap | 🟡 辅用 | 仅近 36h 更新的 `huggingface.co/blog/*` 入池，更新慢时为空属正常 |
| 华尔街见闻 API | JSON API | ✅ 辅用（中文财经×AI 视角） | 已按标题 AI 过滤；跳过 VIP `/premium/` 文章；SPA 渲染页脚本会自动等待完整加载 |
| Hacker News topstories | 官方 Firebase API | ✅ 辅用（社区热点雷达） | 按标题筛 AI；`url` 已指向外部原文页，self-post 用 HN `/item?id=` 页；HN 时间戳是 UTC，脚本自动转北京时间 |

**已废弃**：`jiqizhixin.com/rss`（2026-12-29 实测返回 HTML「数据服务」落地页，非 RSS）、`36kr.com/feed`（返回反爬 HTML 挑战页）。如确需引用机器之心或 36kr 的具体报道，用下方 WebSearch 找到文章详情页 URL，再送 `check-urls` 或 `WebFetch` 核验。

## 第二部分：AI 副业与独立开发（key: `ai_hustle`）

| 来源 | 类型 | 状态与特点 | 注意事项 |
| --- | --- | --- | --- |
| V2EX 酷工作 `v2ex.com/feed/jobs.xml` | Atom | ✅ 主用（AI 岗位/外包预算） | Atom `<link>` 带 `#reply` 锚点已自动剥除；**发布时间取 `<published>`，不是 `<updated>`**（后者是最后回复时间）；帖子页有 Cloudflare，走 WebFetch + `record-manual` |
| V2EX 分享创造 `v2ex.com/feed/create.xml` | Atom | ✅ 主用（2026-12-29 新挖到：50 条全为 24h 内首发的作者自荐产品/工具/出海项目） | 比 `ideas.xml`（创意讨论版，多为旧帖顶新回复）贴题得多；发帖时间 0.2–5h 新鲜度极高，核验走 WebFetch + `record-manual` |
| V2EX 创意 `v2ex.com/feed/ideas.xml` | Atom | 🟡 辅用（`ideas` 讨论版） | 实测 50 条里常只有 1 条是 24h 内首发（其余为老帖新回复顶起）；`published` 超 24h 直接不选 |
| Show HN | 官方 Firebase API `showstories.json` | ✅ 主用（独立开发者首发产品） | **若链接指向 GitHub 仓库或工具主页（无文章 `datePublished`）**，原文链接用该 Show HN 的**讨论帖页** `https://news.ycombinator.com/item?id=<id>`（该页有精确发布时间与作者，首楼即作者介绍；可同时打开 GitHub README 核实功能细节） |
| Product Hunt `producthunt.com/feed` | Atom | 🟡 辅用（产品趋势参考） | `<link>` 常指向长期产品页 `/products/...` 且有 403 反爬，页面发布日期难核时**直接弃用，不强收** |

**Reddit 补充（重要）**：`reddit.com/r/*/.rss` 直连在 2026-12-29 实测返回 `404` 或 `429`，已**不再**列入自动 RSS。要用 Reddit `r/SideProject`、`r/Entrepreneur`、`r/indiehackers` 的真实案例，用 WorkBuddy `WebSearch`（`freshness: "d1"`）发现帖子 URL，再用 `WebFetch`（或 `check-urls` 试开 `old.reddit.com` / 原帖 URL）核验并 `record-manual` 录入。Reddit 帖写 `发布者: <真实用户名>`。

## 财经第一部分：全球宏观与财经要闻（key: `finance_macro`）

| 来源 | 类型 | 状态与特点 | 注意事项 |
| --- | --- | --- | --- |
| 华尔街见闻 API | JSON API | ✅ 主用（中文宏观/市场/政策） | **接口 `limit` 最大 30**（传 40/50 会返回空 `data`，脚本已固定 30 并用 `next_cursor` 翻 4 页）；只引用 `wallstreetcn.com/articles/<id>` 文章页，**禁止把 `/livenews/` 快讯流入口或列表当原文链接** |
| CNBC Top News | RSS | ✅ 主用（海外宏观/地缘/美股） | 标准 `datePublished`，无头 Chrome 秒核 |
| CNBC Economy / Finance | RSS | ✅ 辅用 | 按标题宏观关键词过滤 |
| MarketWatch Top Stories | RSS | 🟡 辅用（美股与商品观点） | 页面对自动化访问常返回 401，须用 `WebFetch` 核过才能保留；核不了就换 CNBC/WSCN |

**WebSearch 补充建议源**：东方财富具体文章页（`finance.eastmoney.com/a/<id>.html`，可公开访问、核验稳定）、财联社/证券时报/第一财经具体文章页、Reuters/Bloomberg 具体报道页（注意部分有付费墙，读不到正文就换可公开读到的转载或别家一手源）。金十/新浪快讯列表页**不能**作原文链接（新浪 RSS 早已 404 下线）。

## 财经第二部分：Web3 与加密货币（key: `web3`）

| 来源 | 类型 | 状态与特点 | 注意事项 |
| --- | --- | --- | --- |
| The Block | RSS `theblock.co/rss.xml` | ✅ 主用（机构/监管/市场） | 链接形如 `/news/<分类>/<slug>`，质量高、发布时间准 |
| Decrypt | RSS `decrypt.co/feed` | ✅ 主用（综合/政策） | 偶发 Cloudflare 挑战，不行走 WebFetch |
| The Defiant | RSS `thedefiant.io/feed` | ✅ 主用（DeFi/链上） | 偶有 CF 挑战，页正文段落偏短但时间标准 |
| PANews | sitemap `panewslab.com/sitemap.xml` | ✅ 主用（中文 Web3 快讯） | 取 `news:title` 与 `/zh/articles/` 中文链接；sitemap 的 `lastmod` 会批量刷新，**必须以文章页 `datePublished` 为准** |
| 区块客 Blocktempo | RSS `blocktempo.com/feed` | ✅ 主用（中文链上/市场分析） | 偶发代理 502，脚本自动重试 |
| Blockworks | RSS `blockworks.co/feed` | 🟡 辅用 | 偶发 502，非必到源 |
| Cointelegraph | RSS `cointelegraph.com/rss` | ⚠️ 限用（持续更新型重灾区） | 仅 URL 去重不够，**必须严格核 `datePublished` 且跨天事件查重**；同主题优先用 The Block/Decrypt 等独立报道替代 |

**Web3 补充**：CoinDesk 官方 RSS 实测 `429`，但可用 WebSearch `site:coindesk.com` 发现文章 URL 后走核验流程。Web3 部分硬要求 ≥3 个不同网站域名，禁止单源刷屏。

## 行情数据（`quotes.py`）

- **加密行情**：CoinGecko `coins/markets`（含 24h 与 7d 涨跌）。**注意**：旧文档用的 `simple/price` 接口不支持 `7d_change` 参数，这正是过去 7d 涨跌靠编造的原因；现在 7d 只在真实拿到时才显示该列，否则自动省略。价格与涨跌由脚本实时获取并格式化。
- **宏观行情**：美股三大指数、费半、日经 225（新浪）+ 上证、恒生（腾讯）+ 纽约黄金、WTI 原油、在岸人民币（腾讯）。所有涨跌幅均做「价格反算自校验」，偏差超 0.35 个百分点自动剔除异常项。
- 若某次 `quotes.py` 返回 exit 1（部分接口不可用），正文里**只放成功拿到的表**（或稍后重跑一次），**严禁模型凭记忆补点位或补价格**。

## WebSearch 补充查询模板（全部加 `freshness: "d1"`）

按需选用（把 `YYYY-MM-DD` 换成当天日期或直接语义描述今天）：

- AI 官方与一手：`OpenAI OR Anthropic OR Google DeepMind new model announcement today`
- 中文 AI 热点：`AI 大模型 发布 融资 今天`、`site:36kr.com AI 融资`、`site:jiqizhixin.com 模型 发布`
- 芯片与算力：`NVIDIA GPU AI 芯片 数据中心 最新消息`
- AI 监管与安全：`AI 监管 法案 安全 今天` 或 `AI regulation policy today`
- 副业与独立开发：`site:v2ex.com/t AI 上线 工具` / `site:reddit.com/r/SideProject AI` / `site:reddit.com/r/Entrepreneur AI 收入`
- 全球宏观与地缘：`Federal Reserve interest rates today`、`oil gold geopolitics market today`（也可加 `allowed_domains: ["wallstreetcn.com"]` 搜中文权威解读）
- Web3 政策与机构：`SEC crypto ETF regulation today`、`bitcoin treasury stablecoin regulation today`

搜到的是聚合页、专栏首页、话题标签页时**不要直接收**，只取具体文章详情页 URL 进入 Step 3 核验。
