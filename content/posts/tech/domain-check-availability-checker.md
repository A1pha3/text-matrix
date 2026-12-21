---
title: "domain-check 上手：从一条命令到 CI 与 AI Agent"
date: "2026-04-14T22:25:00+08:00"
lastmod: "2026-10-09T12:00:00+08:00"
slug: "domain-check-availability-checker"
github_repo: "saidutt46/domain-check"
source_key: "gh:saidutt46/domain-check"
description: "domain-check 的上手手册：安装后一条命令查 1,200+ TLD，RDAP 优先、WHOIS 兜底，五种输出格式适配终端与脚本。覆盖 v1.1.0 新增的 RFC 10023 待售域名检测、批量与生成模式、CI 参数、MCP 接入与 UNKNOWN 状态处理。"
draft: false
categories: ["技术笔记"]
topics: ["ai-agent"]
tags: ["域名", "Rust", "MCP"]
relatedPosts: ["/posts/tech/domain-check-universal-domain-checker-guide/"]
---

# domain-check 上手：从一条命令到 CI 与 AI Agent

给新产品起名的那天，你大概会在注册商的搜索框里重复这样的动作：输入 `myapp`，看 `.com` 被占了，换 `myapphq`，再看 `.io`，再换。要查的名字和 TLD 一多，这个循环就是纯粹的体力活。`domain-check` 把它压成一条命令：Rust 写的 CLI 工具，一个基础名跨 1,200+ TLD 一次查完，RDAP 优先、WHOIS 自动兜底，默认 20 路并发，结果实时流式输出。

它的边界同样清楚：只判断"这个名字在这些 TLD 下有没有被注册"，不做子域名发现，不查历史记录，也不会替你下单。想要 `example.com` 下的子域名，用 `subfinder`；查注册变更历史，用 DomainTools 这类商业服务。

本文按"装起来 → 查起来 → 接进脚本和 Agent"的顺序写，所有命令以 v1.1.0（2026-10-08 发布）实测口径为准。想看双协议机制、版本演进和采用判断的深度拆解，见本站另一篇[深度解读](/posts/tech/domain-check-universal-domain-checker-guide/)。

## 安装与验证

三种方式按场景选：

```bash
# macOS / Linux，首选，v1.0.3 起收录在 homebrew-core，随版本自动更新
brew install domain-check

# 有 Rust 工具链的跨平台安装
cargo install domain-check

# CI/CD 里直接下载预编译二进制（Linux x86_64 示例）
curl -L https://github.com/saidutt46/domain-check/releases/latest/download/domain-check-linux.tar.gz | tar -xz
```

装完先验证版本，再跑一次真实查询确认网络路径通：

```bash
domain-check --version   # 应显示 1.1.0
domain-check example.com # 单域名查询
```

看到 `example.com TAKEN` 就说明 RDAP 链路正常。AI Agent 用的 MCP 服务器是独立的包，安装见[下文](#接入-ai-agentmcp-服务器)。

## 基本查询：一条命令的主线

日常用法围绕"一个基础名 + TLD 展开"，传完整域名（如 `test.com`）则原样查询、不做展开：

```bash
# 单个域名
domain-check example.com

# 基础名跨多个 TLD：查 myapp.com、myapp.org、myapp.io、myapp.ai
domain-check myapp -t com,org,io,ai

# 用预设查一圈：startup 预设展开为 com,org,io,ai,tech,app,dev,xyz 八个 TLD
domain-check myapp --preset startup --pretty

# 全部 1,200+ TLD（需要联网加载 IANA bootstrap）
domain-check brand --all --batch

# 已注册的域名顺带看注册商和日期
domain-check mycompany.com --info
```

`--list-presets` 可以列出全部 11 个内置预设（`startup`、`tech`、`finance`、`country` 等）。预设名大小写不敏感；配置文件里定义的同名自定义预设会覆盖内置版本——如果 `--preset startup` 的结果和预期不符，先检查配置里是不是定义过同名预设。

## 看懂输出：五种格式

同一个结果有五种出口，按下游选：

**默认**——每域名单行，终端直接看：

```text
myapp.com TAKEN
myapp.io AVAILABLE
myapp.dev TAKEN
```

**`--pretty`**——按状态分组，带汇总栏：

```text
domain-check v1.1.0 — Checking 8 domains
Preset: startup | Concurrency: 20

── Available (3) ──────────────────────────────
  rustcloud.org
  rustcloud.ai
  rustcloud.app

── Taken (5) ──────────────────────────────────
  rustcloud.com
  ...

8 domains in 0.8s  |  3 available  |  5 taken  |  0 unknown
```

**`--json`**——脚本解析用。关键字段：`available` 是 true/false/null 三态（null 即 UNKNOWN），`method_used` 记录实际走的协议（`rdap`/`whois`/`bootstrap`/`unknown`）：

```json
[
  {
    "domain": "example.com",
    "available": false,
    "method_used": "rdap",
    "check_duration": { "secs": 0, "nanos": 234567890 }
  }
]
```

**`--csv`**——表头 `domain,available,registrar,created,expires,method`，v1.1.0 起末尾新增 `for_sale,for_sale_price,for_sale_uri` 三列，适合导表格。字段以实际输出为准，README 里的旧示例已滞后于源码。

**`--info`**——附带注册人、日期与状态码，买域名前的尽调用它：

```bash
domain-check google.com --info
# google.com TAKEN (Registrar: MarkMonitor Inc., Created: 1997-09-15, Expires: 2028-09-14)
```

`--info` 的到期日有一层额外用途：区分"从未注册"和"上一次注册即将到期"——两者的抢注机会和风险完全不同。

## 查"已注册但待售"的域名（v1.1.0 新功能）

v1.1.0 最值得试的新能力：对已注册的域名额外查一次 RFC 10023 `_for-sale` DNS 记录。域名持有人可以发布这条记录声明"此域名可购买"，附要价和联系方式——`--for-sale` 把它读出来。

```bash
# 这个域名已被注册，但在售吗？
domain-check example.nl --for-sale

# 批量扫一遍，只看在售的
domain-check candidates --preset startup --for-sale --only-for-sale
```

命中的结果会带一个 `(for sale: EUR 999 · https://…)` 这样的后缀，含要价（`fval=`）和联系方式（`furi=`），`--info` 和 JSON 的 `for_sale` 对象里是完整字段。

用之前知道三件事：

- **默认关闭**。每个已注册域名多一次 DNS 查询（最多 3 秒），大批量场景按需开启，或用配置文件 `[defaults] for_sale = true` 常开。
- **数据标注为"未验证、仅供参考"**。要价是卖家自报的，工具不会替你核实。
- **记录内容按不可信数据处理**。控制字符和双向文本覆盖会被剥离，链接只以纯文本展示且不会被自动打开，协议白名单是 `http`/`https`/`mailto`/`tel`。

## 批量与生成：从几个名字到几千个

```bash
# 从文件读域名列表
domain-check --file required-domains.txt --json

# 通配符模式：app0 到 app9，先 dry-run 预览，不发网络请求
domain-check --pattern "app\d" -t com --dry-run

# 前后缀组合：get、try 前缀 × hub、ly 后缀 × com、io
domain-check myapp --prefix get,try --suffix hub,ly -t com,io --dry-run
```

模式支持三种通配符：`\d` 展开为 0-9；`\w` 展开为 a-z 加连字符，但连字符不会出现在生成的名字首尾；`?` 是前两者的并集。注意这不是完整正则。组合数量容易失控（三个 `\w` 加 `-t com` 就是近两万个域名），所以：

- 先 `--dry-run` 看生成的域名列表和数量，确认后再真查；
- 超过 5,000 个域名时，交互终端会先请求确认，`--yes` 或 `--force` 跳过；管道和 CI 等非交互环境本来就不会提示；
- 大批量配合 `--streaming`（结果完成一个输出一个）或 `--batch`（收集完统一输出，spinner 等待）。要实时反馈选前者，要稳定排序选后者。

## 并发与超时：默认值和什么时候调

默认并发 20、上限 100（`-c/--concurrency`）。gTLD（`.com` 这类）的 RDAP 服务对并发比较宽容，批量跑可以拉高；一些小注册局几个并发就可能返回 429，遇到大量 UNKNOWN 先降并发（经验值：降到 10-20）再排查。

超时没有对应的 CLI flag——这是有意设计，只能走配置文件或环境变量：

```bash
DC_TIMEOUT=15s domain-check --file domains.txt --json
```

默认超时 5 秒（库内 RDAP 与 WHOIS 分别是 3 秒和 5 秒）。慢注册局多的批次调大这个值，比调高并发更能减少 UNKNOWN。

CI 里要可复现的行为，用显式 flag 固定：`--batch --json --yes --no-bootstrap`。其中 `--no-bootstrap` 关掉联网加载 IANA 注册表，只查内置的 32 个硬编码 TLD——覆盖率降了，但每次跑的行为完全一致，适合回归测试。

## 配置：一个文件加 15 个环境变量

配置文件按 `./domain-check.toml` → `~/.domain-check.toml` → `~/.config/domain-check/config.toml` 的顺序查找，项目级覆盖用户级：

```toml
[defaults]
concurrency = 25
preset = "startup"
pretty = true
timeout = "8s"
bootstrap = true
for_sale = false   # 常开待售检测改为 true

[custom_presets]
my_startup = ["com", "io", "ai", "dev", "app"]

[generation]
prefixes = ["get", "my"]
suffixes = ["hub", "ly"]
```

所有 CLI 选项几乎都有 `DC_*` 环境变量对应（共 15 个，v1.1.0 新增 `DC_FOR_SALE`），CI 里不用维护配置文件：

```bash
DC_CONCURRENCY=50 DC_PRESET=startup DC_TLD=com,io,dev \
DC_PRETTY=true domain-check myapp
```

生效优先级从高到低：CLI 参数 > 环境变量 > 项目配置 > 用户全局配置 > XDG 配置 > 内置默认。`--verbose` 能看到实际加载了哪份配置。两个例外值得知道：`--pattern` 被刻意排除在配置之外（官方理由：模式是每次探索性的输入，不适合做持久默认值），超时也没有 CLI flag（见上节）。

## 接入 AI Agent（MCP 服务器）

MCP 服务器是独立的 crate，把同一套引擎暴露成工具给 AI Agent 调用：

```bash
cargo install domain-check-mcp

# 接入 Claude Code（Cursor、Codex CLI、Gemini CLI 等同理）
claude mcp add domain-check -- domain-check-mcp
```

接入后直接用自然语言问："Is coolstartup.com available?" 或 "Check mybrand across the startup preset"。6 个工具全部只读：`check_domain`（单域名）、`check_domains`（批量，单批上限 500）、`check_with_preset`（按预设查一圈）、`generate_names`（模式生成，上限 100,000 个名字）、`list_presets`、`domain_info`。v1.1.0 起前三个工具多了可选的 `check_for_sale` 参数，`domain_info` 总是附带待售信息。

对 Agent 工作流来说，价值在于闭环：让模型起名的同时自己查可用性，把被注册的候选过滤掉再给你名单。工具无副作用，Agent 自主调用没有风险；错误以工具内容返回（而非协议错误），Agent 能读到错误并自行调整。

排查接不上时：先 `which domain-check-mcp` 确认在 PATH 里，再用 MCP Inspector 手动走一遍工具列表（`npx @modelcontextprotocol/inspector domain-check-mcp`），能列出 6 个工具说明服务正常，问题在客户端配置。日志走 stderr（stdout 留给 JSON-RPC），调试开 `RUST_LOG=domain_check_mcp=debug`。

## 三种结果状态：AVAILABLE、TAKEN、UNKNOWN

UNKNOWN 不是 bug，是协议层的诚实表达——RDAP 超时、WHOIS 限流、注册局响应异常都会产生它。批量查询里看到 UNKNOWN，把它当"再试一次"的信号：

```bash
# 把 UNKNOWN 的域名筛出来重跑
domain-check --file domains.txt --json --yes \
  | jq -r '.[] | select(.available == null) | .domain' > retry.txt
domain-check --file retry.txt --json --yes
```

背后有一条值得知道的版本史：v1.0.2 之前，RDAP 404 会被直接判定为"可用"，但个别注册局对已注册的域名也返回 404，造成假阳性。修复后 RDAP 404 只算"不确定"，要 WHOIS 复核、且双协议都指示可用才报 AVAILABLE。所以现在 **AVAILABLE 是强结论，UNKNOWN 才是需要处理的**。细节见深度解读篇。

WHOIS 兜底路径的解析质量因注册局而异。引擎内置了 18 种"域名可用"的文本模式（"no match"、"not found"、"status: free" 之类）和限流识别，覆盖不了的小众注册局会老老实实返回 UNKNOWN——遇到这种情况可以提 issue，作者会补模式。

## 排查速查

**结果大量 UNKNOWN**：先用 `--debug` 看卡在哪个协议；调大超时（`DC_TIMEOUT=15s` 或配置文件 `[defaults] timeout`）、降低并发；CI 里固定行为用 `--batch --json --yes`。注意没有 `--force-rdap` 这样的 flag——协议控制只有 `--no-whois`（关回退）和 `--no-bootstrap`（关引导）两个开关。

**批量检查慢**：确认并发是不是默认的 20（`-c 100` 拉满）；`--streaming` 让结果边查边出；用 `--preset` 或 `-t` 收窄 TLD 范围，比全量 `--all` 快一个量级；超 5,000 条记得 `--yes`。

**自定义预设没生效**：确认配置文件在三个查找位置之一，`--list-presets` 看预设是否被加载；同名自定义预设会覆盖内置预设。

**MCP 连不上**：见上节末尾的三步排查。

## 什么时候不用它

| 需求 | 用什么 | 原因 |
|------|--------|------|
| 找 `example.com` 的子域名 | `subfinder` / `amass` | 爬证书透明度日志和被动 DNS，domain-check 不做这个 |
| 字典式枚举短域名 | `massdns` | DNS 解析比 RDAP/WHOIS 查询快两个数量级 |
| 历史注册记录 | DomainTools / WhoisXML API | domain-check 只看当前状态 |
| 自动注册域名 | 注册商 API | domain-check 只查不下单 |
| DNS 解析问题排查 | `dig` | 可用性检查不等于解析诊断 |

一个判断标准：问题形如"这个名字在哪些 TLD 下可用"就用 `domain-check`；是"这个域名下有哪些子域名"用 `subfinder`；是"这个域名历史上归谁"用 DomainTools。

最后一条边界：任何基于 RDAP/WHOIS 的检查都只是初步过滤——可用性是查询时刻的快照，注册局保留、溢价、商标争议都不在检查范围内。要花钱的决策，最终以注册局官方查询为准。

## 相关资源

- GitHub 仓库：[saidutt46/domain-check](https://github.com/saidutt46/domain-check)
- CLI 完整参考：[docs/CLI.md](https://github.com/saidutt46/domain-check/blob/main/docs/CLI.md)
- 自动化指南：[docs/AUTOMATION.md](https://github.com/saidutt46/domain-check/blob/main/docs/AUTOMATION.md)
- 常见问题：[docs/FAQ.md](https://github.com/saidutt46/domain-check/blob/main/docs/FAQ.md)
- MCP 服务器配置：[domain-check-mcp/README.md](https://github.com/saidutt46/domain-check/blob/main/domain-check-mcp/README.md)
- Rust 库文档：[docs.rs/domain-check-lib](https://docs.rs/domain-check-lib)
- 本站深度解读：[Domain Check：RDAP 优先的域名可用性检查引擎](/posts/tech/domain-check-universal-domain-checker-guide/)——双协议机制、11 个预设完整清单、版本演进与采用建议
