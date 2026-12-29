# 核验闭环、去重矩阵与踩坑速查（v3.0）

本文件解释「为什么这些规则必须机器执行」，以及遇到卡点时的标准处理方法。写作时按 SKILL.md 流程走即可，遇到异常再查这里。

## 1. 24h 时间窗的四道防线（层层收紧，发布时刻为准）

1. **发现预筛（`discover.py`）**：RSS/Atom 取真实首发时间（Atom 优先 `published`，V2EX 禁用 `updated` 当发布时间）；sitemap 只收带 `lastmod`/`publication_date` 且非栏目 slug 的 URL（防止 Anthropic 频道落地页混入）；预筛放宽到 24h+1.5h 余量，保证不漏边界新文。
2. **原文页实核（`check-urls`）**：Playwright 打开原文页后，按可信度提取 `JSON-LD datePublished` → `meta article:published_time` 等 → V2EX `span[title]` → HN `span.age[title]`（UTC 自动转 +08:00）→ `time[datetime]` / `relative-time` → 正文信息栏日期（如 IT之家 `YYYY/MM/DD HH:MM:SS`）。`age_hours` 必须在 `-1.0` 到 `24.0` 之间才算 `ok`。
3. **反爬补核防作弊（`record-manual`）**：
   - 必须提供页面真实标题与 ≥60 字正文摘录（证明确实读了正文，不是只扫一眼搜索结果摘要）；
   - 精确 `--published-at` 模式要求当前 age 严格 `< hours`；相对时间 `--age-hours` 模式额外强制预留 12 分钟发布余量；
   - 强制查跨天 URL 历史黑名单（手动录入也不允许重发旧链接）。
4. **终稿与发布前实时重算（`verify-md --check-links` / `publish.py`）**：所有终稿链接按已核到的 `pub_epoch` 在**当前时刻**重新计算 age，杜绝写稿后隔了半小时导致超 24h 的「时间漂移漏网」。

**GitHub 仓库主页防坑**：仓库主页的 `relative-time` 是最近一次 commit 时间——一个 3 个月前的项目今天改了一行 README，commit 时间就是 5 分钟前，但它**不是 24h 内发布的新闻**。脚本直接把 GitHub 仓库主页判为 `non_article_page` 拒收；Show HN 项目请改用其 **HN 讨论帖页** `https://news.ycombinator.com/item?id=...` 作为原文链接（或另行核验媒体报道文章页）。

## 2. 三层去重矩阵

| 层级 | 机制 | 机器强制度 |
| --- | --- | --- |
| 跨天 URL 去重 | 扫全部 `content/posts/news/*.md` 的 `[原文]` 链接，URL 归一化（去 `www.`、去 `utm_*`/`ref`、去 `#` 锚点、去尾斜杠）；增量缓存记录 `(mtime_ns, size)`，未变文件不重读；排除目标日期当天文件防自我锁死 | `discover` 预剔 + `check-urls` 标 `cross_day_duplicate` + `verify-md` FATAL（三重拦截） |
| 事件级去重（防一稿拆多条） | 标题 token（英文词+数字+中文二元组）Jaccard ≥0.36 聚成 `cluster_id` 提醒；终稿 Jaccard ≥0.42 判同事件 FATAL；主体集中度告警（单主体英文专名占单部分标题 >40% 且 ≥3 条时 WARN 提醒主编收敛） | 候选聚类提示 + `verify-md` 硬拦截 |
| 当日两份早报互去重 | AI 新闻早报与财经新闻早报之间 URL 与标题相似度交叉比对（例如美联储降息、英伟达财报既属宏观又影响 AI） | `verify-md --files A B` 同时传两文件时 FATAL 强检 |

**主编裁量原则**：若两件新闻属于同一主体、同一天发布的同一份财报/公告/ keynote，**把信息合并进一条摘要**，比拆成两三条更专业。宁可每个部分 5 条高密度独立事件，也不要 8 条换皮复读。

## 3. 反爬协同标准作业程序（SOP）

实测（2026-12-29）各站在隔离无头 Chrome 中的表现：

- **直接秒过**：IT之家、华尔街见闻（SPA 需等 3–5s 注水，脚本已智能轮询）、CNBC、TechCrunch、The Block、Decrypt（大部分）、PANews、支持中心/官方博客。
- **Cloudflare 挑战不放行（`status == blocked`，2.5s 早退不傻等）**：V2EX 帖子页（`请稍候…`）、部分 MarketWatch（401）、个别 The Defiant / Decrypt 文章。
  1. 先判断该条是否值得保留（不值得直接换 `ok` 列表里的候选，别为凑数死磕）。
  2. 值得保留 → 并行调用 WorkBuddy `WebFetch` 工具打开该 URL，提问「提取标题、发布者用户名、发布时间（或 X 小时 X 分钟前原文）、正文关键数据与内容」。V2EX 若 WebFetch 只给了相对时间 + 页脚服务器时间，优先用相对时间换算 `--age-hours`（不要用页脚时间本身当发帖时间——页脚是当前时间！）。
  3. 跑 `record-manual` 录入；exit 0 才允许写进 `.md`；正文摘要写 `body` 里实际收录的内容，V2EX 把核到的用户名写进 `发布者:`。
- **绝对禁止**：为了绕过反爬去修改用户系统代理、杀掉或重启用户正在用的浏览器、手工开 CDP 连接共享 Chrome 批量开 tab 不关闭。隔离 headless Chrome 每次跑完自动销毁。

## 4. Git 与部署踩坑速查

| 症状 / 坑 | 根因 | 正确处理（已由脚本固化） |
| --- | --- | --- |
| Hugo 本地/线上构建把早报整篇漏掉 | frontmatter `date` 晚于构建时刻（例如填了计划 08:00 或当晚 23:59），Hugo production 默认排除未来页 | `publish.py` 在提交前把今天的 `date` 自动重算为当前北京时间 -5min 并加双引号；`verify-md` 强检 `date > now` 为 FATAL |
| 旧 `morning-news-verify.sh` 漏检未来时间 | 旧脚本 `cut -dT -f1` 只比 `YYYY-MM-DD` 字符串，同天晚间未来时间直接漏过；且允许 8 条链接失败、串行 curl 极慢 | 新 `verify-md` 解析完整 ISO datetime 对比 `now`；链接终验用并发 Chrome + 实时 age 重算 |
| `python3 scripts/frontmatter_lint.py` 报 `No module named 'yaml'` | 系统 `python3`（WorkBuddy 托管 Python）未装 PyYAML | `publish.py` 自动用 `uv run --offline --with pyyaml python scripts/frontmatter_lint.py ... --target <指定文件>` 跑增量 lint |
| `pre-commit` 钩子修改文件或提交卷入脏文件 | 用户工作区有其它任务未提交修改；或用了 `git add -A` / `git commit -a` | `publish.py` 只 `git add -- <显式文件>` 和 `git commit -m <msg> -- <显式文件>`（不加 `--no-verify`）；提交后核对 `diff-tree` 文件清单 ⊆ 允许集合；rebase 用 `-c rebase.autoStash=true` 保护脏工作区 |
| 线上验证误判 404 | 文章 URL 少了 `/news/`（写成了 `https://txtmix.com/posts/<slug>/`） | 真实 permalink 是 `https://txtmix.com/posts/news/<slug>/`（section `posts/news` + slug） |
| push 成功但线上还是旧页面 | Cloudflare Pages 直连 GitHub main 自动构建需 2–6 分钟，push 成功 ≠ 已部署完成 | `publish.py` 每 20s 轮询线上页面，直到 HTTP 200 且含本 slug 与日期（默认超时 480s）；超时如实报告「部署确认中」 |
| 跑 Python 全库校验把沙箱卡死 | 旧 `validate_article_end.py` 的 `resolve_content_file` 每查一个引用就全库 `rglob` 读取 2200+ md（O(N²) 数万次 open），耗尽会话 broker 8192 文件记录上限 | **不要在本地会话里全量跑 `validate_article_end.py` 或全站 `check_internal_links.py`**（CF Pages 云端 Linux 会跑，本地 push 的是 main 已有校验通过的代码 + 纯增量早报）。本地用 `publish.py --build-check`：Go 版 Hugo 构建（不占 Python broker）+ 只检查本次新页面 HTML 存在与链接渲染 |
| 临时文件写 `/tmp` 报 `operation not permitted` | 沙箱环境限制 `/tmp` 写入 | 统一写工作区内 `.workbuddy/tmp/morning-report/`（脚本 `runtime_dir()` 已自动创建，且 git 忽略） |
| `.py` 脚本在 git 里消失了 | 仓库 `.gitignore` 有 `skills/morning-report/*.py` 兜底排除 | 正式脚本全部放在 `skills/morning-report/scripts/` 子目录，`.gitignore` 已显式加白名单 `!skills/morning-report/scripts/` |
| 公众号跨发报 `ret=64562`（链接域名限制） | 正文含 `[文本](#锚点)` 内部链接经渲染后变微信非白名单链接组件 | 快讯正文**禁止任何 `#` 锚点内链**（`verify-md` 强检），全文仅两部分靠 Hugo 自动 TOC 即可 |

## 5. 自检与回归测试

修改 `scripts/` 下任何脚本后，先跑离线单测（秒级，不联网）：

```bash
python3 skills/morning-report/scripts/test_morning_report.py
```

然后用 `quotes.py --mode all` 做一次真实行情连通测试。确认测试通过再更新 `SKILL.md` 版本号。
