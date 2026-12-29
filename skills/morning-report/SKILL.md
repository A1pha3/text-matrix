---
name: morning-report
description: 为 text-matrix（txtmix.com）生成两大类每日整合早报：AI 新闻早报（内分「AI 产业与技术要闻」+「AI 副业与独立开发」两部分）、财经新闻早报（内分「全球宏观与财经要闻」+「Web3 与加密货币」两部分）。触发词："做早报""写早报""生成早报""AI 早报""AI 新闻早报""AI 副业早报""副业早报""财经早报""经济财经早报""Web3 早报""加密货币早报""morning report"。强制 24h 时间窗、真实原文页核验、跨天 URL 与事件级去重、无头 Chrome/WebFetch 协同验证、确定性发布与线上 HTTP 200 确认。
metadata:
   version: 3.0.0
   tags: ["morning-report", "news", "hugo", "verification", "workflow", "workbuddy"]
---

# Morning Report Skill（v3.0 · 两大类整合早报）

## 产品定义（2026-12-29 起生效）

每日行业快讯从旧 4 篇整合为 **2 篇**，每篇内部严格分 **两个部分**：

| 早报 | slug / 文件名 | title | series | 内部两部分 |
| --- | --- | --- | --- | --- |
| AI 新闻早报 | `ai-morning-news-YYYY-MM-DD` | `AI 新闻早报 YYYY-MM-DD` | `ai-morning-news` | ① AI 产业与技术要闻（原 AI 早报）<br>② AI 副业与独立开发（原 AI 副业早报） |
| 财经新闻早报 | `financial-morning-news-YYYY-MM-DD` | `财经新闻早报 YYYY-MM-DD` | `financial-morning-news` | ① 全球宏观与财经要闻（原经济财经早报）<br>② Web3 与加密货币（原 Web3 早报） |

- 文件路径：`content/posts/news/<slug>.md`（文件名 = slug）。
- 线上 URL：`https://txtmix.com/posts/news/<slug>/`（**注意带 `/posts/news/` 前缀**，不要再猜成 `/posts/<slug>/`）。
- 历史旧系列（`ai-side-hustle`、`web3-morning-news` 等）保留归档，**禁止再新建 `ai-side-hustle-morning-news-*` 或 `web3-morning-news-*` 等旧拆分文件**。

### 任务路由（兼容旧叫法）

| 用户输入信号 | 执行目标 |
| --- | --- |
| 「做早报」「写早报」「全部早报」「生成今天的早报」（未指定单一类） | 依次生成 **2 份完整早报**（AI 新闻早报 + 财经新闻早报） |
| 「AI 早报」「AI 新闻早报」「AI 早报和副业」（定时任务 `ai` 目标） | 只生成 **AI 新闻早报**（含两部分；第一部分、第二部分都照常做，不可只写产业部分） |
| 「副业早报」「AI 副业」「副业午报」（单独提到副业） | 仍生成 **AI 新闻早报**（保证两部分完整，额外为第二部分补充检索高质量副业/独立开发候选） |
| 「财经早报」「经济早报」「财经新闻」 | 只生成 **财经新闻早报**（含宏观与 Web3 两部分） |
| 「Web3 早报」「加密货币早报」「币圈早报」（单独提到 Web3） | 仍生成 **财经新闻早报**（保证两部分完整，额外为第二部分 Web3 补充候选与行情核验） |
| 指定日期（如「补做 12 月 28 日的早报」） | 生成对应日期早报，`date` 落在该日期（非未来时间），其余校验与去重规则不变 |
| 用户给了已有早报文件要修稿 | 把现稿当候选清单而非事实来源，逐条重新 `check-urls` 核验；不合格条目删除或替换，重写为两部分结构 |

## 风格铁律：准确、专业、优雅、有品味

1. **准确**：数字、价格、时间、公司名、链接全部可追溯到**本次实际打开过的原文页正文**；禁止模型记忆填价、禁止标题脑补因果。
2. **专业**：财经与工程语言，术语首次出现可括注英文（如「首次代币发行（ICO）」）；不堆砌感叹号与口号。
3. **优雅**：每部分内部按重要性降序，像主编编排版面而不是流水线堆料；排版干净，无 emoji 刷屏、无重复 slogan、无加粗轰炸。
4. **有品味**：宁可少写一条空话，也不写「重大利好」「未来可期」「或将引领」「这句话的分量」等空泛或评论腔套话；摘要负责给事实与关键数字，判断点到为止。

## 自包含工具链（scripts/ 下正式脚本，全部随 git 追踪）

所有路径均相对**当前仓库根目录**执行，脚本内部自动定位仓库与运行目录（`.workbuddy/tmp/morning-report/`，已被 `.gitignore` 忽略）。**不存在也不需要任何 `~/.openclaw/...` 路径。**

| 脚本 / 子命令 | 作用 |
| --- | --- |
| `discover.py` | 4 部分多源候选发现（实测可用 RSS/Atom/sitemap/官方 API，自动跳过已死源），预筛 24h、跨天 URL 去重、事件簇 `cluster_id` 预分组、单源候选上限 |
| `quotes.py` | 真实行情表生成：加密 24h+7d（CoinGecko）、美股三大指数+费半+亚太+黄金+原油+人民币汇率（新浪/腾讯，涨跌幅自校验），直接产出可粘贴 Markdown 表 |
| `verify_pages.py check-urls` | 用**隔离的无头 Chrome**（Playwright `channel=chrome`，独立 context，`finally` 关闭）并发打开原文页，提取精确发布时间（换算北京时间）、作者、正文摘录（≤2200 字/条）与跨天去重，写入证据包 JSON 与 6h 验证缓存 |
| `verify_pages.py record-manual` | 浏览器遇 Cloudflare 拦截时（如 V2EX），先由 Agent 用 WorkBuddy `WebFetch` 核真，再录入真实标题/作者/发布时间/正文；脚本强制复核 24h 窗口+余量、作者、正文长度与跨天去重，防作弊 |
| `verify_pages.py verify-md` | 终稿确定性 QA：frontmatter、两部分结构、隐私禁词、裸 URL、加粗、套话、来源多样性、主体集中度、事件近似去重、跨早报 URL/事件查重，加 `--check-links` 复核全部原文链接（命中缓存秒过，按时间戳实时重算 age） |
| `publish.py` | 安全发布收口：自动刷新 `date`（今天文章设为当前北京时间 -5min）→ 终稿自检 → `frontmatter_lint` → 只提交显式文件（正常走 pre-commit）→ `fetch` + `rebase --autostash` + `push`（永不 force、不碰工作区其他脏文件）→ 轮询线上 URL 直到 HTTP 200 |

**关于浏览器安全**：v3.0 已**彻底删除 `tab-guard.mjs`**。核验脚本每次启动独立的 headless Chrome 实例，绝不连接用户的浏览器 CDP 端口、绝不关闭任何外部 tab、退出自动关闭进程，不存在 tab 泄漏内存耗尽问题，严禁再手工运行任何清 tab 或重启浏览器脚本。

## 标准执行流程

### Step 0 — 确认日期与目标

```bash
TZ=Asia/Shanghai date "+%Y-%m-%d %H:%M:%S %Z"
```

确认目标日期 `YYYY-MM-DD` 和本次要出哪一份（`ai` / `finance` / 两份）。加载 `references/templates.md`；如需扩充来源或排查特殊站点，再按需加载 `references/sources.md`、`references/verification-and-pitfalls.md`（**不要一次性把所有参考文件全读进来**）。

### Step 1 — 候选发现与行情采集

单出 AI 新闻早报：
```bash
python3 skills/morning-report/scripts/discover.py --report ai --pool 40
```

单出财经新闻早报（含两部分候选 + 两套真实行情表）：
```bash
python3 skills/morning-report/scripts/discover.py --report finance --pool 40
python3 skills/morning-report/scripts/quotes.py --mode all --json-out .workbuddy/tmp/morning-report/quotes-$(TZ=Asia/Shanghai date +%F).json
```

两份一起出时，两个 `--report` 分开跑或用 `--part` 传全部 4 个部分（候选池按部分独立分桶）。读取终端摘要和 JSON 里的候选列表。

### Step 2 — 按需 WebSearch 补候选（保证信息广度，不做单源复读机）

发现以下情况时，调用 WorkBuddy **`WebSearch`（`freshness: "d1"`）** 补充当日新鲜候选：
- AI 主线只有评论/八卦或单一口碑话题，缺模型发布、芯片、融资、监管等硬新闻；
- 副业部分 V2EX 候选纯闲聊多、真实项目/招聘不足 → 补充搜索 `site:v2ex.com/t AI 做了` / `site:reddit.com/r/SideProject AI` / `site:reddit.com/r/Entrepreneur AI`（Reddit 直连 RSS 常 429，用 WebSearch 找帖再核）；
- 财经宏观或 Web3 缺重大政策、央行、地缘、ETF/机构事件 → 用关键词 + `allowed_domains`（如 `wallstreetcn.com`、`reuters.com`、`bloomberg.com`、`coindesk.com`）找具体文章页。

把搜到的具体文章 URL 写入 `.workbuddy/tmp/morning-report/extra-<part>.txt`（一行一个），合并进候选发现：
```bash
python3 skills/morning-report/scripts/discover.py --part ai_main --extra-urls-file .workbuddy/tmp/morning-report/extra-ai_main.txt --pool 40
```
（合并模式会重新输出 JSON；也可直接把 URL 清单传给 Step 3 的 `check-urls`。）

### Step 3 — 原文核验（硬约束：未通过核验的证据不进稿）

1. **选候选送核**：根据候选列表（标题、评分、`cluster_id` 簇标记）挑选 URL：
   - 同一 `cluster_id`（`cluster_size > 1` 的事件簇）**最多挑 1–2 个不同域名的链接送核**（多源交叉选最好的一条，别把同事件 4 篇报道全送核后全写进正文）；
   - 同一公司/主体同一事件的不同角度报道，只挑信息最全的 1 条送核；
   - 每部分挑 **12–20 条** 候选送核（预留超窗、付费墙、反爬淘汰的余量），保证核验后每部分仍有充足合格条目可选。
2. 把挑好的 URL 写入 JSON 数组文件（如 `.workbuddy/tmp/morning-report/to-verify-ai.json`），运行：
   ```bash
   python3 skills/morning-report/scripts/verify_pages.py check-urls \
     --input .workbuddy/tmp/morning-report/to-verify-ai.json \
     --concurrency 5 \
     --out .workbuddy/tmp/morning-report/evidence-ai.json
   ```
3. **处理 Cloudflare `blocked` 拦截**（典型 V2EX 帖子页、部分 MarketWatch）：
   - 先只挑确实值得收录的 `blocked` URL（例如副业部分的高价值 V2EX 帖），用 **WorkBuddy `WebFetch` 工具**（可一次并行多个 URL）提取：真实标题、发布者、发布时间（或「X 小时 X 分钟前」相对时间）、正文核心内容（含薪资/数字/条件）。
   - 然后调用 `record-manual` 录入证据：
     ```bash
     # 有精确时间（注意 V2EX 页脚服务器时间 ≠ 发帖时间，优先用相对时间或推算发帖时刻）：
     python3 skills/morning-report/scripts/verify_pages.py record-manual \
       --url "https://www.v2ex.com/t/xxxxxxx" --title "真实标题" --author "真实用户名" \
       --published-at "2026-12-29 14:20" --body "正文关键内容与数据（>=60字）"
     # 只有「23 小时 20 分钟前」这类相对时间时，用 --age-hours（脚本自动要求余量）：
     python3 skills/morning-report/scripts/verify_pages.py record-manual \
       --url "https://www.v2ex.com/t/xxxxxxx" --title "真实标题" --author "真实用户名" \
       --age-hours 23.33 --body "正文关键内容与数据（>=60字）"
     ```
   - **`record-manual` 返回 exit 1（超窗 / 缺作者 / 正文过短 / 历史重发）→ 该条一律不得写入早报**，换其他合格候选。
   - WebFetch 也打不开或拿不到明确发布时间的条目 → 直接丢弃（铁律：无法确认 24h 内发布时间的一律不发）。
4. **写摘要前 Read 证据包 JSON**（`evidence-*.json` 与 `webfetch-evidence-YYYY-MM-DD.json`）：每条摘要只能使用 `body_text`、`published_at`、`author` 里已经出现的事实与数字。

### Step 4 — 撰写与确定性自检

按 `references/templates.md` 写入 `content/posts/news/<slug>.md`。要点：
- frontmatter 的 `date` 先填当前北京时间 -5 分钟（双引号包裹 `"+08:00"`），`publish.py` 发布前还会自动精确重算一次。
- 全文**恰好两个 `##` 标题**（`## 第一部分：...` 和 `## 第二部分：...`），**不要写其它 `##`**，不要写 H1。
- 财经早报的行情表放在对应部分开头第一条 `###` 之前，上方用粗体行 `**市场行情速览**` / `**加密货币行情速览**`（不要用 `###`），表下保留 `quotes.py` 的 `*行情（...报价，HH:MM）*` 脚注。
- 写完立即自检（两份一起出时把两个文件一起传给 `--files`，会额外查跨早报 URL/事件重复）：
  ```bash
  python3 skills/morning-report/scripts/verify_pages.py verify-md \
    --files content/posts/news/ai-morning-news-YYYY-MM-DD.md content/posts/news/financial-morning-news-YYYY-MM-DD.md \
    --target-date YYYY-MM-DD --check-links
  ```
- 出现 `❌ [FATAL]` 必须修掉重跑，直到 `✅ 全部通过`。警告（WARN）逐条审阅，合理才保留（例如刻意聚焦的小主题，但单站占比与条数等硬 FATAL 不可绕过）。

### Step 5 — 发布与线上确认

| 场景 | 执行方式 |
| --- | --- |
| **定时自动化任务（automation）无人值守运行** | 默认直接发布上线：`python3 skills/morning-report/scripts/publish.py --files <本次目标文件> --build-check` |
| **交互对话用户说「做早报 / 写早报」** | 默认发布上线：同上命令（`--build-check` 跑本地 Hugo production 构建确认产物页存在后再 push，并轮询线上 HTTP 200） |
| 用户明确说「先别发 / 只要草稿 / 本地看看」 | 加 `--no-commit`（如需本地构建验证再加 `--build-check`），**绝不执行 git 写操作** |
| 用户明确说「先本地 commit 不 push」 | 加 `--no-push` |

`publish.py` 的安全边界：
- 只提交显式传入的早报文件，绝不 `git add -A`、绝不 `git commit -a`；提交后校验 commit 文件集合与传入集合完全一致。
- 不绕过 `.githooks/pre-commit`（绝不加 `--no-verify`）；push 前 `fetch` + `rebase`（带 `autoStash`，保护用户工作区未提交的其它修改），永不 `--force`。
- push 后轮询 `https://txtmix.com/posts/news/<slug>/`（默认最多 8 分钟，Cloudflare Pages 构建通常需 2–6 分钟）。只有返回 HTTP 200 且 HTML 含本 slug 与日期时才宣布「已上线」。若等待超时，如实汇报「已 push（commit `<hash>`），Cloudflare Pages 仍在构建/部署确认中」。

## 十条不可协商的硬铁律

1. **逐条原文核真**：每条都必须经过 Playwright `ok` 或 WebFetch + `record-manual` 通过；摘要只写原文里有的数字、事实与时间。禁止凭模型记忆写新闻、编链接、编发布时间。
2. **24h 时间窗（按发布上线时刻计）**：只收过去 24h 内发布的内容；无法确认发布时间的条目一律丢弃。终验按时间戳实时重算 age，杜绝「写稿时 23.9h、发出去变 24.2h」。
3. **跨天 URL 不重发 + 当日两份不撞车**：与所有非今日历史早报已用 `[原文]` 链接零重复；当日 AI 早报与财经早报之间也不共用 URL、不写同一事件（`verify-md` 强检）。
4. **事件级去重**：同一事件（同一财报/同一公告/同一次发布）即使不同媒体、不同 URL、不同角度，全篇只收 1 条（选一手来源或最完整的一条）。严禁把同一份财报拆成 5 条充数。同一英文主体在单部分标题中出现占比 >40% 会被脚本告警，须人工收敛。
5. **来源多样性**：每部分至少覆盖 3 个不同网站域名，单一域名占比 ≤50%（≥4 条时 `verify-md` 强检）；AI 产业部分中英文来源都要有，Web3 部分必须 ≥3 个新闻域名（不得退回 CoinTelegraph 单源）。
6. **V2EX 验真身**：V2EX 条目必须核实真实帖子页标题、正文与**真实用户名**，写 `发布者: <真实用户名>`；严禁编造 `t/xxxx` 链接与发帖人。
7. **原文页而非入口页**：原文链接只能是具体文章页、帖子详情页（V2EX `/t/<id>`、HN `/item?id=`、官方公告详情页），禁止栏目页、标签页、快讯流首页、GitHub 仓库主页（仓库主页的 commit 时间不代表发布时间，Show HN 项目改用 HN 讨论帖页 URL 作原文）。
8. **隐私与成稿美学（对齐 `hugo-writer` §7）**：正文只呈现新闻本身，严禁出现 CDP/9222/9224/Playwright/Chrome/API URL/`coingecko.com`/`抓取`/`备用数据`/`限流`/`重试`/`核验清单`/`已逐条验证`/`数据来源` 汇总段/`原文链接（` 汇总/本地绝对路径/`.workbuddy`/`.openclaw`/`cron`/`飞书`/`git push` 等内部痕迹。行情脚注仅写来源站点名+报价时间。
9. **frontmatter 与 date 铁律**：`categories: ["行业快讯"]`、`draft: false`、`hiddenFromHomePage: true`、`series` 与 slug 前缀一致、`tags` 2–5 个具体名词（禁「新闻/早报/财经/市场」空泛词）、`description` 50–100 字纯文本、`date` 双引号包裹完整 `+08:00` 时间戳且早于构建时间（禁写计划发布时刻，防 Hugo future-dates 整篇排除）。
10. **诚实汇报与上线确认**：不拿「文件已写」冒充「已上线」，不拿「已 push」冒充「线上 HTTP 200」。来源不足就精简并加面向读者的一行说明，绝不凑数。

## 完成汇报模板（向用户汇报时）

- **产物与链接**：早报标题、文件名、线上 URL（及 HTTP 200 状态 / commit 短哈希 / 或「未发布（用户要求草稿）」说明）。
- **结构与来源**：第一部分 N 条（M 个来源）、第二部分 N 条（M 个来源）；整体覆盖多少网站域名。
- **筛选透明度**：候选核验总数、保留数、主要淘汰原因计数（超 24h 窗口 / 历史 URL 重发 / 同一事件合并 / 反爬或付费墙无法核真）。
- **特殊说明**：是否有部分条数偏少走了「精简说明」；是否触发过线上构建确认超时（若超时给出已确认 push 的 commit 哈希）。
- 定时自动化运行时，最终回复保持紧凑（10–20 行内），不要粘贴整篇正文或内部调试日志。
