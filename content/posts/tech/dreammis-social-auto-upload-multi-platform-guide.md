---
title: "SocialAutoUpload 深拆：CLI 已铺到 10 个平台，打磨成主线的仍是 4 个"
date: "2026-05-31T10:20:00+08:00"
lastmod: "2026-10-09T14:30:00+08:00"
slug: "dreammis-social-auto-upload-multi-platform"
github_repo: "dreammis/social-auto-upload"
source_key: "gh:dreammis/social-auto-upload"
description: "对照 2026 年 10 月的 main 分支拆解 SocialAutoUpload 的真实形状：功能矩阵 11 个平台，CLI 接入 10 个，配齐 skill、CLI 文档与验收路径的仍是抖音、快手、小红书、Bilibili 四条主线。从系统地图、能力矩阵、CLI 设计、账号文件机制到 Agent 集成逐层拆开，并给出按平台分批的采用顺序。"
summary: "广度与深度分层：CLI 覆盖 10 个平台，skill 与验收文档集中在抖音、快手、小红书、Bilibili。先跑通这 4 条主线，再按需扩到视频号、百家号、YouTube 等其余 CLI 平台。"
draft: false
categories: ["技术笔记"]
topics: ["ai-agent"]
tags: ["社交媒体", "Python", "AI Agent", "开源"]
toc: true
---

# SocialAutoUpload 深拆：CLI 已铺到 10 个平台，打磨成主线的仍是 4 个

SocialAutoUpload 把「多平台内容发布」这件事拆成了三层：`uploader/` 承接各平台底层自动化，`sau` CLI（命令行界面）把登录、检查、上传、定时发布收敛成统一命令，`skills/` 和一份 Bootstrap Prompt 把入口限制住、让 Agent（AI 智能体）少走弯路。它容易让人高估的地方在 README 第一屏：功能矩阵列出 11 个平台，star 数 15k+。但把仓库拆开看，广度和深度并不在一个水平线上——CLI 接入了 10 个平台，而配齐 skill、平台文档和验收路径的，仍然只有抖音、快手、小红书、Bilibili 这 4 条主线。

本文回答三个问题：现在真正跑得稳的是哪一层；项目为什么把 CLI 和 skill 放在比 Web 更靠前的位置；如果只想尽快跑通一条发布链路，第一步从哪里开始。所有事实对照 2026-10-09 的 main 分支（最新提交 `0012d2c`，2026-09-02）、README 功能矩阵和 `docs/` 下的四份官方文档核对，配置默认值直接引自仓库源码，不引用二手总结。

## 项目坐标（2026-10-09 核对）

| 字段 | 值 |
|------|------|
| 仓库 | [dreammis/social-auto-upload](https://github.com/dreammis/social-auto-upload)，默认分支 `main` |
| Stars / Forks | 15,362 / 2,611（GitHub API 当日读数） |
| 提交数 | 326，最新提交 2026-09-02 |
| 建仓时间 | 2023-12-04 |
| License | MIT |
| 平台覆盖 | 功能矩阵 11 个平台；`uploader/` 下 12 个平台目录（含新旧两套小红书实现） |
| 官方文档站 | [sap-doc.nasdaddy.com](https://sap-doc.nasdaddy.com/)（README 自述「已落后」，以仓库内 `docs/` 为准） |

作者在 README 的「近况说明」里交代过节奏：2026 年 3 月起项目进入一轮密集重构，重心是更隐蔽的自动化方案（换成 Patchright 驱动）、补齐图文能力、CLI 化和 skill 化。理解了这个背景，就能理解为什么仓库里同时存在三层新旧程度不同的入口。

## 系统地图：先看层次，再看平台

「支持 11 个平台」这个数字本身不提供信息。提供信息的是仓库里几条容易混在一起的路径怎么分。

```mermaid
flowchart LR
  User[运营者 / Agent] --> Bootstrap[Agent Bootstrap Prompt]
  User --> CLI["sau CLI（Click，10 个平台）"]
  Bootstrap --> Skills["skills/（4 个主线平台）"]
  Skills --> CLI
  CLI --> Uploader["uploader/（12 个平台目录）"]
  Uploader --> Main4["4 条主线<br/>抖音 / 快手 / 小红书 / Bilibili"]
  Uploader --> Rest["其余 CLI 平台<br/>视频号 / 百家号 / 支付宝 / 微博 / 虎扑 / YouTube"]
  Legacy["examples/ + 历史 Web（sau_backend*）"] -. 历史示例 / 调试入口 .-> Uploader
```

| 层级 | 负责什么 | 当前覆盖 | 什么时候用它 |
| ---- | ---- | ---- | ---- |
| `uploader/` | 各平台底层自动化：登录、页面操作、上传流程 | 12 个平台目录 | 研究平台细节、补平台能力、调试底层行为 |
| `sau` CLI | 统一命令入口，基于 Click 做子命令路由 | 10 个平台 | 日常执行登录、检查、上传、定时发布 |
| `skills/` | 给 OpenClaw、Codex、Claude Code 等 Agent 的平台操作封装 | 4 个主线平台 | 把发布任务交给 Agent，不手敲命令 |
| `examples/` 与历史 Web | 历史直连示例、旧 Web 实现（`sau_backend.py`、`sau_backend/`、`sau_frontend/`） | 部分平台仍有示例 | 仅当 CLI 主线不可用，或回看旧实现时触碰 |

进入细节之前，有两件事值得先记住。第一，小红书在 `uploader/` 下同时存在 `xhs_uploader` 和 `xiaohongshu_uploader` 两个目录，CLI 只引用后者；`conf.py` 里的 `XHS_SERVER` 只和旧流程相关。第二，历史 Web 的定位写在 `docs/legacy-web.md` 里：作为过去阶段的实现保留，不承诺可直接运行，也不保证与当前 `uploader/`、CLI 同步——把它当参考代码，而不是当产品。

## 能力矩阵：不是每个「✅」都代表同一种实现

README 的功能矩阵标了不少勾，但把每个勾拆到实现层面，深浅差异很具体。下表照抄 README 矩阵，备注列是官方原话：

| 平台 | 视频 | 图文 | 定时 | CLI | Skill | README 备注 |
| ---- | ---- | ---- | ---- | ---- | ---- | ---- |
| 抖音 | ✅ | ✅ | ✅ | ✅ | ✅ | 当前主线重构最完整 |
| 快手 | ✅ | ✅ | ✅ | ✅ | ✅ | 浏览器自动化，CLI/Skill 初版已接入 |
| 小红书（浏览器版） | ✅ | ✅ | ✅ | ✅ | ✅ | 浏览器自动化，CLI/Skill 已接入 |
| Bilibili | ✅ | ❌ | ✅ | ✅ | ✅ | 运行时自动准备 `biliup` |
| 视频号 | ✅ | ❌ | ✅ | ✅ | ❌ | 浏览器自动化，对应 `tencent_uploader` |
| 百家号 | ✅ | ❌ | ❌ | ✅ | ❌ | 浏览器自动化 |
| 支付宝生活号 | ✅ | ❌ | ❌ | ✅ | ❌ | 浏览器自动化，支持生活号视频 |
| 微博 | ✅ | ❌ | ❌ | ✅ | ❌ | 浏览器自动化，标题最多 30 字 |
| 虎扑 | ✅ | ❌ | ❌ | ✅ | ❌ | 浏览器自动化，标题 4–40 字 |
| TikTok | ✅ | ❌ | ✅ | ❌ | ❌ | 当前示例走 Chrome 版实现 |
| YouTube | ✅ | ❌ | ❌ | ✅ | ❌ | 浏览器自动化（Studio），支持加入播放列表/可见性 |

矩阵里有三条架构分界线，每条的失败模式和排障方式都不一样。

**Bilibili 走协议上传，其余全部走浏览器自动化。** Bilibili 的上传不打开浏览器：CLI 首次运行时自动从 `biliup` 的 GitHub Release 拉取对应平台的二进制，后续运行自动检查上游更新。这条路不存在「页面改版导致脚本失效」的问题，也不依赖 Chromium 运行环境；代价是受限于 `biliup` 自身的协议兼容性——B 站接口一变，要等上游适配。登录走二维码，需要在真实终端里执行，Agent 不能代劳。

**YouTube 明确放弃了官方 API。** README 解释了原因：未通过 Google 合规审核的 API 项目，上传的视频会被强制锁为私享、无法改公开，对个人和单频道场景不实用；浏览器自动化没有这个限制。所以 YouTube 的登录是交互式的——在浏览器里完成 Google 账号登录，没有二维码；上传会等进度到 100% 再点发布，因为浏览器上传靠窗口开着传，传一半就发布会卡在中途。`--playlist` 适合连载追更，`--visibility` 可选 `public`/`unlisted`/`private`。

**TikTok 是唯一没有 CLI 的平台。** 它只有 `examples/upload_video_to_tiktok.py` 这条 Chrome 版示例路径，不在 `sau` 命令体系内。

### 图文上传的各平台限制

图文上传只有抖音、快手、小红书三家支持，限制各不相同（引自 `docs/CLI.md`）：

| 平台 | 图片数量 | GIF | `--note` | 备注 |
| ---- | ---- | ---- | ---- | ---- |
| 抖音 | 最多 35 张 | 不支持 | 必填 | |
| 快手 | 支持多张，无明确上限 | — | 必填 | 不要把同一路径重复传多次 |
| 小红书 | 支持多张，无明确上限 | — | 可选 | `--title` 建议始终显式传入，不依赖默认值 |
| Bilibili 及其余平台 | 不支持图文 | — | — | 只走视频路径 |

这些限制来自平台自身而非项目。批量脚本里值得做前置校验，别等浏览器已经打开、文件传到一半才被平台拒绝。

## CLI 统一了什么，保留了什么

`sau` 做的不是把 10 个平台压成一套参数表，而是把公共动作收敛了，同时保留平台差异。

公共约定有四条。元数据上，视频统一用 `--file`、`--title`、`--desc`、`--tags`，图文统一用 `--images`、`--title`、`--note`、`--tags`。命令形状上，每个平台都是 `login`、`check`、`upload-video`（部分平台加 `upload-note`）同一套子命令。运行模式上，`--headless`、`--headed`、`--debug` 拆成独立维度；都不传时默认 `headless=True` 无头运行。封面上，`--thumbnail` 等同于 3:4 竖版封面，抖音和视频号还支持 `--thumbnail-landscape`（4:3 横版）与 `--thumbnail-portrait`（3:4 竖版）双比例同时设置。

平台特有参数只在自己适用的地方出现：

```bash
# 抖音独有：商品链接，以及短视频二次验证的 verify_code.txt 机制
sau douyin upload-video \
  --account creator \
  --file videos/demo.mp4 \
  --title "示例标题" \
  --desc "示例简介" \
  --tags 自动化,内容矩阵 \
  --product-link https://example.com/item \
  --product-title 示例商品 \
  --schedule "2026-11-01 21:30"
```

```bash
# Bilibili 独有：分区 ID 必填
sau bilibili upload-video \
  --account creator \
  --file videos/demo.mp4 \
  --title "示例标题" \
  --desc "示例简介" \
  --tid 249 \
  --tags 自动化,测试 \
  --thumbnail covers/demo.png
```

```bash
# YouTube 独有：播放列表与可见性；被墙地区需在 conf.py 配置 YT_PROXY
sau youtube upload-video \
  --account creator \
  --file videos/demo.mp4 \
  --title "示例标题" \
  --desc "示例简介" \
  --tags test \
  --playlist "我的系列" \
  --visibility public
```

定时发布的覆盖面值得单独记：抖音、快手、小红书的视频和图文、Bilibili 与视频号的视频支持 `--schedule`，传了就自动切定时策略，不传默认立即发布；百家号、支付宝生活号、微博、虎扑、YouTube 当前不支持。另外两个容易漏的平台约束：微博标题最多 30 个字、封面图建议小于 5 MB；虎扑标题要求 4–40 个字。

### 为什么用 Click 而不是手写命令行解析

`sau_cli.py` 是 CLI 的主入口和唯一主要实现文件，基于 Click 做子命令路由。这个选择对应三个现实约束：每个平台的子命令集不同（抖音有 `upload-note`，Bilibili 没有）；同一平台的操作共享账号上下文（`--account` 在所有子命令间传递）；参数需要平台级校验（图文图片数量、Bilibili 的 `--tid` 必填）。Click 的嵌套命令组正好承接：每个平台是一个 group，新增平台只需要加一个 group 注册进入口，不动已有的分发逻辑。`sau.exe` 是安装后在 Windows 虚拟环境里自动生成的包装入口，本质上还是调用 `sau_cli.py`。

### 账号状态是 Playwright storage_state 文件，不是配置项

`--account` 接一个自由命名的账号名，CLI 把它解析成一个文件：`<运行时目录>/cookies/<平台>_<账号名>.json`，内容是 Playwright 的 storage_state（浏览器登录状态的导出格式，含 cookie 与本地存储）。登录一次，浏览器状态就持久化在这份文件里；后续 `check` 读取同一份文件验证 cookie 有效性，失效时自动回到扫码登录流程。

这套机制对矩阵运营的价值很直接：同一个账号名在不同平台下是两份独立文件（文件名含平台前缀），互不覆盖；想并发跑不同账号的任务，给不同 `--account` 就行。注意别把它误解成「在 `conf.py` 里配置账号」——当前的 `conf.py` 只放全局配置（`LOCAL_CHROME_PATH`、`LOCAL_CHROME_HEADLESS`、`DEBUG_MODE`、YouTube 代理 `YT_PROXY` 等），不放账号。

## 安装：坑不在下载，在顺序

官方安装文档把步骤收敛成了一条线，照抄即可：

```bash
git clone https://github.com/dreammis/social-auto-upload.git
cd social-auto-upload

# Linux / macOS（Windows PowerShell 下激活命令是 .venv\Scripts\activate）
uv venv
source .venv/bin/activate

# 安装主线依赖，注册 sau 命令入口
uv pip install -e .

# 安装 Chromium（国内先指镜像）
PLAYWRIGHT_DOWNLOAD_HOST="https://npmmirror.com/mirrors/playwright" patchright install chromium

# 生成配置
cp conf.example.py conf.py

# 验证：主线四平台 + 总入口
sau --help
sau douyin --help
sau kuaishou --help
sau xiaohongshu --help
sau bilibili --help
```

三个容易忽略的点。第一，`pyproject.toml` 是主依赖声明文件，`requirements.txt` 只用于历史兼容路径，普通用户不需要优先碰它。第二，`uv pip install -e .` 不只是装依赖——它在虚拟环境的 `bin/` 下注册 `sau` 命令入口，装完不用再敲 `python sau_cli.py`；装完如果 `sau` 找不到，优先检查虚拟环境是否激活、这一步是否执行过。第三，`patchright install chromium` 是主线安装步骤，不是可选项——当前浏览器自动化已经全面跑在 Patchright 上。

## Patchright 的正确定位

流传的说法里常有「微软出品的 Playwright 分支」，这不准确。Patchright 是 [Kaliiiiiiiiii-Vinyzu/patchright](https://github.com/Kaliiiiiiiiii-Vinyzu/patchright)（Apache 2.0 许可）的独立项目，官方 README 的自我定位是：Playwright 的 patched（打过补丁的）且 undetected（不被检测）版本，可以作为 Playwright 的 drop-in replacement 使用；它只给 Chromium 系浏览器打补丁，不支持 Firefox 和 WebKit。

对 SocialAutoUpload 来说，有三件事要分开看：

1. Patchright 提供的是「更不容易被识别为自动化」的浏览器驱动层，不是「绝对检测不到」的免死金牌
2. 项目重构计划里「更隐蔽、更稳定的自动化方案」一条，落地路径就是把自动化底座换成 Patchright
3. 上传是否稳定，仍然取决于页面结构变化、账号状态、IP 信誉、操作节奏和平台风控策略——Patchright 只解决其中一层

把它理解成「贴近这个场景需求的底座替换」，比理解成「从此不怕风控」更符合实际。

## 一次完整任务流过系统的全过程

拿「让 Agent 把一条短视频发到小红书，设为 21:30 定时发布」举例。主线路径上每一步实际发生的事：

```text
 1. 用户把仓库 + docs/agent-bootstrap.md 一起交给 Agent
 2. Agent 读 Bootstrap Prompt → 按 uv 路线安装 → 走 docs/install.md
 3. 安装完成，验证 sau --help 和 4 个主线平台入口
 4. 用户提供：账号名、素材路径、标题、描述、标签、定时时间
 5. Agent 调用：
    sau xiaohongshu upload-video \
      --account creator \
      --file videos/demo.mp4 \
      --title "测评｜这个工具到底值不值得用" \
      --desc "用了两周的真实体验" \
      --tags 自媒体,自动化,工具测评 \
      --schedule "2026-11-01 21:30"
 6. sau_cli.py 解析参数，定位到 xiaohongshu_uploader
 7. uploader 启动 Patchright Chromium，加载 cookies/xiaohongshu_creator.json
 8. 浏览器后台打开小红书创作者中心 → 填表单 → 设定时 → 提交
 9. 成功返回上传确认与定时发布时间；失败时错误定位到账号状态 /
    文件 / 参数 / 页面变化，而不是某段临时脚本的选择器失效
```

这条路径的实际收益不是「省了一次点击」，而是失败可定位：账号没登录、文件格式不对、参数非法还是页面改版，错误会落在其中一类上，而不是让用户对着 Agent 现写的临时脚本找哪行 `querySelector` 失效了。对批量运营，能定位失败位置比「理论上全自动」值钱。

## Agent 集成：Bootstrap Prompt 把什么砍掉了

这个项目对 Agent 用户最有价值的文档不是 README，是 [Agent Bootstrap Prompt](https://github.com/dreammis/social-auto-upload/blob/main/docs/agent-bootstrap.md)。它做的事一句话能说完：**先把搜索空间砍小，再让 Agent 去执行。**

提示词正文定了 10 条规则：

1. 默认把仓库根目录视为当前工作目录
2. 优先用 `uv` 管理 Python 环境，不回退到旧的 `requirements.txt`
3. 优先使用主线 CLI：`sau`
4. 文档优先级：`docs/install.md` → `docs/CLI.md` → `docs/update.md`
5. 平台操作参考 `skills/` 下的 4 个 skill（每个 skill 都带 `references/cli-contract.md`）
6. 不走历史 `examples/` 和旧 Web 路径，除非 CLI 主线不可用
7. 登录二维码要直接展示图片，不能只回一个路径
8. Bilibili 登录不在非交互环境强行代跑，改为指导用户在本地终端执行
9. 安装完成后先验证 `sau --help` 和 4 个主线平台的 `--help`
10. 完成后明确输出：实际执行了哪些命令、哪些验证通过、项目是否处于「可继续登录/上传」状态、建议的下一步

第 10 条最容易被忽略，也最关键——它逼 Agent 交验收报告，而不是报一句「装好了」。Agent 最怕的不是命令少，而是入口太多、历史路径太多、文档优先级不清；这份 Prompt 把「该先做什么」写死在第一条消息里，直接绕开了自由探索仓库时期出错概率最高的那一段。

为什么不按平台拆 4 套独立 Prompt？官方文档的解释是：项目已经有统一 CLI 主线，用户第一次把仓库交给 Agent 时，更需要它知道主入口在哪、该走哪条路、哪些是历史路径，而不是每个平台一套提示词。等 bootstrap 完成、进入执行阶段，再按目标选平台。这比维护 4 份 Prompt 成本低，也更难用错。

## 第一次验收：先过这 4 个检查点

别上来就传素材。先把 4 步跑通，能筛掉大部分「其实还没装好就开始怀疑平台风控」的误判：

1. `sau --help` 和 4 个主线平台的 `--help` 正常返回——环境、入口、可执行脚本对上了。
2. 先跑 `login` 和 `check`，再跑 `upload-*`。账号状态没校验通过就上传，错误只会往后拖。
3. 第一次上传选最小样本：一条短视频或一组图片，带明确的 `--schedule` 时间，便于分清问题出在参数、账号、页面还是定时逻辑。
4. Bilibili 登录不要在 SSH 或 Agent 非交互环境里执行，二维码可能渲染不全。在本地真实终端跑 `sau bilibili login`，或直接打开当前目录下生成的 `qrcode.png` 扫码。

## 常见踩坑与排障

以下按出现概率排序，均给出官方文档口径的解法。

**Chromium 下载失败。** 国内网络访问官方 CDN 慢或超时。设置镜像后重装：

```bash
export PLAYWRIGHT_DOWNLOAD_HOST="https://npmmirror.com/mirrors/playwright"
patchright install chromium
```

**Bilibili 首次运行拉不到 biliup。** 首次执行 `sau bilibili ...` 时会自动从 GitHub Release 下载二进制，后续运行自动检查更新。网络不通时，官方文档给的替代方案是用 `https://gh-proxy.com/` 或 `https://gh-proxy.org/` 辅助访问对应 release 地址，例如：

```text
https://gh-proxy.org/https://github.com/biliup/biliup/releases/download/v1.1.29/biliupR-v1.1.29-aarch64-linux.tar.xz
```

手动下载后放到 `PATH` 或项目根目录，重新运行命令即可。

**抖音发布触发短信二次验证。** 程序优先读取项目根目录下的 `verify_code.txt`；本地交互式终端运行时也可以直接按提示输入。Agent、自动任务、远程桥接场景走写文件的方式，验证通过后程序会自动清理该文件。如果是登录环节卡死，官方文档另给了一条手动通道：在带 VNC 的环境里用浏览器登录抖音创作者中心，执行 `bash export_douyin_cookie.sh --account <account_name>` 导出 cookie，再用 `sau douyin check` 验证可用性。

**登录后 check 失败。** 三种常见原因：账号文件里的 cookie/session 过期，重新 `login` 即可；平台风控触发验证码、当前会话被标记，等一段时间再登录或切 IP；`--account` 传入的名字与 `cookies/` 目录下的文件对不上——账号文件名规则是 `<平台>_<账号名>.json`，对照文件名排查。

**上传成功但平台看不到。** 定时发布的内容不会立即出现在作品列表，到设定时间才公开。先用 `check` 确认发布状态，不要重复上传。

**YouTube 登录没有二维码。** Google 账号登录必须在浏览器里交互完成；youtube.com 被墙的地区，chromium 不吃系统代理，需要在 `conf.py` 里显式设置 `YT_PROXY = "http://127.0.0.1:7890"`。

**海外环境登录不了小红书创作者后台。** 官方给了一个环境变量，把域名切到 RedNote，登录、cookie 校验、视频与图文发布同时生效：

```bash
SAU_XHS_CREATOR_BASE_URL=https://creator.rednote.com sau xiaohongshu login --account <account_name>
```

以上条目均对照 `docs/` 官方文档给出。这个仓库仍处在重构节奏中，遇到与本文描述不符的行为，以 README 功能矩阵和 `docs/install.md`、`docs/CLI.md` 为准，再回头核对 `sau_cli.py` 与 `uploader/` 源码。

## 谁该优先用它，谁可以先等等

适合上手的情况：

- 同一条视频或图文要分发到多个平台，发布动作定期重复
- 已经在用 Agent（Claude Code、Codex、OpenClaw）做内容生产，想把「生成内容」和「分发内容」接成一条链
- 不满足于一次性脚本，想把登录、检查、上传、定时发布沉淀成可复用的命令

可以先观望的情况：

- 偶尔在一两个平台手动发内容——安装和维护成本高于收益
- 核心平台是 TikTok——它只有 Chrome 版示例脚本，没有 CLI，所有能力要自己从 `examples/` 和 `tk_uploader` 起步
- 需要 Agent 全自动托管非主线平台——视频号、百家号、支付宝、微博、虎扑、YouTube 有 CLI 但没有 skill，交给 Agent 时缺少现成的操作契约，出错要自己读源码
- 想要完整的后台管理面板——Web 端代码保留在仓库里，但官方明确不保证可运行、不保证与主线同步

## 采用顺序：从最稳的路径开始

1. 按官方文档把 `uv`、`sau` 和 Patchright 装到可验证状态（`sau --help` + 4 个主线 `--help`）
2. 主线四平台各跑一遍 `login` → `check` → 一次最小上传，把账号文件和定时发布链路跑顺
3. 需要更多平台时，按需扩到视频号、百家号、YouTube 等其余 CLI 平台——它们的命令形状与主线一致，学习成本很低
4. 准备交给 Agent 时，把 [Bootstrap Prompt](https://github.com/dreammis/social-auto-upload/blob/main/docs/agent-bootstrap.md) 作为第一条消息，不让模型自由探索整个仓库
5. 最后才考虑读 `uploader/` 源码补平台能力，或给非主线平台自己写 skill

这个顺序的逻辑是：主线四平台的 skill、文档、边界处理都被打磨过，先在它们身上建立对项目的信任和排障手感，再把手感迁移到只有 CLI 的新平台。反过来——从 TikTok 或历史 Web 起步——等于跳过项目所有打磨成果，直接啃最硬的部分。

## 结论

SocialAutoUpload 当前的价值不在这句简介——「支持 11 个平台」——而在它的分层：底层 `uploader/` 铺开覆盖面，`sau` CLI 统一动作，`skills/` 和 Bootstrap Prompt 把 Agent 的入口限制住。深度按这个顺序递减：4 条主线平台被打磨得最透，10 个平台有 CLI，1 个平台（TikTok）还停在示例脚本。

把它当成「全平台、全能力、全可视化都已经完工」的产品，会高估它的收敛程度；把它当成「围绕 4 条主线把上传动作做成可调用能力、同时向 10 个平台铺 CLI」的工程化项目，判断就清楚了。对内容矩阵、AI 创作工作流和 Agent 集成场景，这条路比每次重新写浏览器脚本稳得多——前提是从主线四平台开始，而不是从覆盖面数字开始。

## 参考资料

- [项目 README](https://github.com/dreammis/social-auto-upload)
- [安装说明 docs/install.md](https://github.com/dreammis/social-auto-upload/blob/main/docs/install.md)
- [CLI 使用说明 docs/CLI.md](https://github.com/dreammis/social-auto-upload/blob/main/docs/CLI.md)
- [Agent Bootstrap Prompt docs/agent-bootstrap.md](https://github.com/dreammis/social-auto-upload/blob/main/docs/agent-bootstrap.md)
- [历史 Web 版本说明 docs/legacy-web.md](https://github.com/dreammis/social-auto-upload/blob/main/docs/legacy-web.md)
- [Patchright](https://github.com/Kaliiiiiiiiii-Vinyzu/patchright)
- [biliup](https://github.com/biliup/biliup)
