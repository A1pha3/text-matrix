---
title: "Sherlock：一个用户名，排查 400+ 社交网络账户"
date: "2026-04-05T11:30:00+08:00"
lastmod: "2026-10-06T00:00:00+08:00"
slug: "sherlock-osint-tool-social-media-investigation"
github_repo: "sherlock-project/sherlock"
source_key: "gh:sherlock-project/sherlock"
description: "Sherlock 用一个用户名并发排查 400+ 社交网络的账户存在性。本文基于 v0.16.2 源码与官方文档核实全部命令、判定机制与站点清单，覆盖安装、用法、代理与误报处理。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["OSINT", "网络安全", "开源", "社交媒体", "信息收集"]
relatedPosts: ["/posts/tech/tools/sherlock-social-media-osint-tool/"]
---

# Sherlock：一个用户名，排查 400+ 社交网络账户

手里有一个用户名，想知道它在多少个社交平台上被注册过——Sherlock 干的就是这件事。输入一个名字，它并发请求四百多个站点的用户页，把能确认存在的账户列出来。在 OSINT（Open Source Intelligence，开源情报）的信息收集流程里，这一步叫用户名枚举：很多人在多个平台复用同一个用户名，顺着这个名字往往能拼出一个人的在线足迹。

项目由 Siddharth Dushantha 于 2018 年 12 月创建，MIT 协议，现在由 Sherlock Project 组织维护（Paul Pfeister、Matheus Felipe、Sondre Karlsen Dyrnes），GitHub 上 93,000+ star（2026-10 查询），PyPI 最新版本 0.16.2。它是命令行工具，不查内容、不登录、不绕过任何认证——只回答"这个用户名在某平台是否被占用"。

## 判定逻辑：三种策略，两种特殊状态

每个站点在清单里声明自己的判定方式（`errorType`），Sherlock 怎么读结果全由它决定。按 2026-10-06 的站点清单统计：

| 判定策略 | 站点数 | 机制 | 判"存在"的条件 |
|----------|--------|------|----------------|
| `status_code` | 327 | 优先发 HEAD 请求，省下整个响应体 | 状态码 2xx，且不在该站的 `errorCode` 列表里 |
| `message` | 127 | GET 全文，找"用户不存在"文案 | 响应正文里找不到 `errorMsg` |
| `response_url` | 27 | 禁止重定向 | 原始 URL 直接返回 2xx |

同一套请求里还内置了两道防线，避免把噪音当结果：

- **WAF 识别**：响应命中 Cloudflare、AWS CloudFront、PerimeterX 等 bot 检测页的指纹时，该站点标记为"被拦截"，不计入结果。这类站点换出口 IP 后再查，往往就能出结果。
- **格式预检**：站点可以用 `regexCheck` 声明用户名格式。不匹配的名字直接标记跳过，连请求都不发。

每次查询的结果一共五种状态（源码 `result.py` 里的 `QueryStatus`）：`CLAIMED`（账户存在）、`AVAILABLE`（未注册）、`UNKNOWN`（请求失败）、`ILLEGAL`（用户名格式不符）、`WAF`（被 bot 检测拦截）。默认只打印 `CLAIMED` 的站点，加 `--print-all` 才能看到其余四种。

## 站点清单是活的

Sherlock 的站点数据在 `data.json` 里，但默认不用包内的那份——每次运行都从 `data.sherlockproject.xyz` 拉最新清单。站点增删、判定方式修正，都不需要你升级工具。

三个开关控制数据来源：

```bash
sherlock user123 --local              # 改用包内置清单，离线或锁定版本时用
sherlock user123 --json my-sites.json # 加载自定义清单（本地文件或在线 JSON）
```

`--json` 还接受上游 PR 号，可以直接测试别人提交、尚未合并的新站点。另外官方维护一份误报排除清单（exclusions 分支上的 `false_positive_exclusions.txt`），默认生效；`--ignore-exclusions` 会跳过它——结果可能变多，误报也会变多。

清单本身在新陈代谢。仓库里有一份 `docs/removed-sites.md`，专门记录因改版而无法可靠判定的站点，比如接口全部返回 500 的、无论查什么都提示"不存在"的。宁可移除，也不给不可信的结果——这是这个项目对误报的态度。

## 安装

官方支持三种方式（对应版本 0.16.x，要求 Python 3.9+）：

```bash
# PyPI 安装（推荐 pipx；pip、uv 也可以）
pipx install sherlock-project

# Docker
docker run --rm -t sherlock/sherlock user123

# Fedora
sudo dnf install sherlock-project
```

社区还维护着 Homebrew（`brew install sherlock`）、Kali 与 ParrotOS 的 apt、BlackArch 的 pacman、Debian 13+ 和 Ubuntu 22.10+ 的包。这些包不由 Sherlock Project 直接支持，更新节奏可能滞后。

一个已知的坑写在官方 README 里：ParrotOS 和 Ubuntu 24.04 的第三方包当前是坏的，这两个系统的用户请改用 pipx/pip/uv 或 Docker。

Docker 有个细节：容器内没有工作目录检测，想把结果文件保存到宿主机，需要挂载卷并显式指定输出路径：

```bash
docker run --rm -t -v "$PWD/results:/opt/sherlock/results" \
  sherlock/sherlock -o /opt/sherlock/results/out.txt user123
```

## 基本用法

```console
$ sherlock user123
[*] Checking username user123 on:

[+] GitHub: https://www.github.com/user123
[+] Docker Hub: https://hub.docker.com/u/user123/
[+] Instagram: https://instagram.com/user123
...
[*] Search completed with 12 results
```

一次查多个用户名，直接并列：

```bash
sherlock user1 user2 user3
```

终端默认只显示命中的账户。要落盘得显式指定格式——`--txt` 把命中的 URL 写进 `user123.txt`（多用户名时每人一个文件），`--csv` 生成 `user123.csv`（列依次是 username、name、url_main、url_user、exists、http_status、response_time_s），`--xlsx` 生成 Excel 文件。单用户名用 `-o` 指定输出文件，多用户名用 `-fo` 指定输出目录。

一个实用的变体语法：用户名里的 `{?}` 会分别替换成 `_`、`-`、`.` 各查一遍——

```bash
sherlock 'john{?}doe'   # 相当于同时查 john_doe、john-doe、john.doe
```

## 常用参数速查

以下参数全部对照 v0.16.x 的 `sherlock --help` 与源码核实：

| 参数 | 作用 |
|------|------|
| `--site SITE` | 只查指定站点，可重复出现 |
| `--proxy URL` | 走代理，如 `socks5://127.0.0.1:1080` |
| `--timeout N` | 单请求超时秒数，默认 60 |
| `--print-all` | 未找到、失败、被拦截的站点也输出 |
| `--print-found` | 只输出命中项；导出 csv 时同步过滤行 |
| `--nsfw` | 把默认隐藏的 NSFW 站点纳入查询 |
| `--browse` | 用默认浏览器打开所有命中结果 |
| `--local` | 用内置站点清单，不访问在线版 |
| `--json FILE` | 加载自定义清单（文件、URL 或上游 PR 号） |
| `--txt` / `--csv` / `--xlsx` | 结果导出为对应格式 |
| `--ignore-exclusions` | 跳过官方误报排除清单 |
| `--dump-response` | 把 HTTP 响应原样打到终端，排查单站问题 |
| `--no-color` | 关闭终端着色 |
| `--verbose` | 输出调试信息与每个请求的耗时 |

两个"没有"值得点名：

- **没有 `--threads`**。并发线程数在源码里写死为 20（基于 requests-futures 的线程池），不可调。
- **没有 `--tor`**。0.14 时代的 Tor 开关在 0.16 已移除，需要 Tor 就用 `--proxy socks5://127.0.0.1:9050` 指向本地 Tor 的 SOCKS 端口。

网上流传的 `--force-depth`、`--exclude`、`--list`、`SHERLOCK_PROXY` 环境变量之类写法，在当前版本里都不存在，照抄只会报错。

## 自定义站点清单：给 data.json 加一个站

想添加新站点，改的就是 `data.json`。字段由 `data.schema.json` 约束，其中 `url`、`urlMain`、`errorType`、`username_claimed` 四项必填：

| 字段 | 说明 |
|------|------|
| `url` | 用户页地址，`{}` 是用户名占位符 |
| `urlMain` | 站点首页 |
| `urlProbe` | 可选；探测存在性用的独立 URL（有的站点用户页和探测页不同） |
| `errorType` | `message` / `status_code` / `response_url` 三选一 |
| `errorMsg` / `errorCode` | 与 errorType 配套的判定依据 |
| `regexCheck` | 用户名格式正则，不匹配直接标记 ILLEGAL |
| `request_method` / `request_payload` | 自定义请求方法（GET/POST/HEAD/PUT）与请求体 |
| `headers` | 自定义请求头 |
| `isNSFW` / `tags` | 成人内容等标记（NSFW 默认不查） |
| `username_claimed` | 一个确定被占用的用户名，供测试比对 |

写好先在本地验证，再给上游提 PR：

```bash
sherlock --json my-site.json user123 --site MyNewSite --dump-response
```

`--dump-response` 会把原始 HTTP 响应打出来，是排查"为什么这个站判定不对"最直接的工具。贡献流程和站点编写规范见官方文档的 Contribute 板块。

## 局限性与误报处理

**只回答存在性，不保证准确。** 判定依据是 HTTP 响应特征：状态码、页面文案、重定向。站点一改版，判定就可能失真——官方用误报排除清单缓解，但人工复核仍是必要步骤：对关键结论，点开 `[+]` 给出的 URL 确认页面真的存在。

**登录墙与动态渲染是硬边界。** 需要登录才能看到用户页、或全靠 JavaScript 渲染的站点无法可靠判定，这类站点多已被移出清单（见 `removed-sites.md`）。

**IP 容易被 WAF 拦截。** 结果里出现 "Blocked by bot detection" 就是撞上了 bot 检测。有效对策是换出口 IP（`--proxy`），而不是重试——并发不可调，重试只会加重拦截。

**不覆盖中文主流平台。** 微博、知乎、微信公众号都不在站点清单里，别拿它排查国内平台。

## 法律与使用边界

工具中立，用法自负，MIT 协议只约束代码不约束行为。常见的正当场景：渗透测试（有书面授权）中的信息收集、检查自己的用户名暴露面、企业监测品牌被冒用、执法与数字取证。反过来，未授权追踪特定个人、骚扰或人肉搜索，在多数司法辖区涉嫌违法，与工具无关。用它查自己一个用户名的足迹，是最没争议的入门方式。

## 常见问题

**Q：为什么我的输出和网上教程的不一样？**
A：教程多半过时了。老教程写的是 `python3 sherlock.py` 这种脚本式运行，现在按官方方式安装后直接运行 `sherlock` 命令；`--tor` 等参数也已移除。以 `sherlock --help` 为准。

**Q：怎么得到 JSON 格式的结果？**
A：没有原生 JSON 导出——`--json` 是加载自定义站点清单用的，方向正好相反。要结构化数据用 `--csv` 或 `--xlsx`。

**Q：能当 Python 库 import 吗？**
A：不能。`sherlock-project` 是 CLI 工具，包内模块不是公开 API，没有稳定的编程接口。自动化场景用 subprocess 调 CLI，配合 `--csv` 解析结果。

**Q：怎么只查某几个站点？**
A：`--site` 可重复：`sherlock user123 --site github --site instagram`。

**Q：整个查询要跑多久？**
A：取决于网络和最慢的那批站点。默认单请求超时 60 秒、并发 20 线程；`--timeout` 调小、`--site` 缩小范围都能明显提速。

**Q：结果显示"不存在"，但我知道账户在，为什么？**
A：可能是 WAF 拦截（加 `--print-all` 能看到被拦截项）、站点改版导致判定失效，或该站点在误报排除清单里被跳过。换代理出口重试，并人工访问确认。

## 总结

Sherlock 把"用户名枚举"这件事压缩成了一条命令：三种判定策略覆盖不同类型的站点，WAF 识别和误报排除清单压住噪音，在线站点清单让四百多个站点的维护跟用户彻底解耦。它的能力边界同样清楚——只回答存在性，不碰登录墙，不碰动态渲染，中文平台不在射程内。

安装只要一行 `pipx install sherlock-project`，先拿自己的用户名跑一遍，看看你的在线足迹比想象中大多少。

## 参考资料

- 仓库：[sherlock-project/sherlock](https://github.com/sherlock-project/sherlock)
- 官方文档：[sherlockproject.xyz](https://sherlockproject.xyz/)（含 [Installation](https://sherlockproject.xyz/installation)、[Usage](https://sherlockproject.xyz/usage)、[Supported sites](https://sherlockproject.xyz/sites)）
- PyPI：[sherlock-project](https://pypi.org/project/sherlock-project/)
- 站点清单：[sherlock_project/resources/data.json](https://github.com/sherlock-project/sherlock/blob/master/sherlock_project/resources/data.json)（schema 见同目录 `data.schema.json`）
- 移除站点记录：[docs/removed-sites.md](https://github.com/sherlock-project/sherlock/blob/master/docs/removed-sites.md)
