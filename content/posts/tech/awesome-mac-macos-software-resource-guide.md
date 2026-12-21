---
title: "awesome-mac 解读：115K Stars 收录 1300 多款软件，但清单连一条 brew 命令都不给"
date: "2026-04-12T02:29:31+08:00"
lastmod: "2026-10-06"
slug: awesome-mac-macos-software-resource-guide
github_repo: "jaywcjlove/awesome-mac"
source_key: "gh:jaywcjlove/awesome-mac"
description: "jaywcjlove 维护的 awesome-mac 已收录 1300 多条 macOS 软件条目、持续更新至 2026 年 10 月。它只提供名字、一句话简介和链接，不评分、不对比、不带安装命令。本文核对仓库实况，拆解它的分类体系与 AI Tools 等活跃分类，并给出从清单到 Homebrew 安装的完整用法。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["macOS", "开发工具"]
---

# awesome-mac 解读：115K Stars 收录 1300 多款软件，但清单连一条 brew 命令都不给

打开 [awesome-mac](https://github.com/jaywcjlove/awesome-mac) 的 README，每一条收录长这样：软件名、一句话简介、官网或仓库链接，再加一两个小图标标记开源、免费或 App Store 来源。没有评分，没有横向对比，没有安装命令。115K Stars 的数字容易让人以为这是一份"装机必备大全"，实际它是一张分类地图——把 macOS 软件生态按 20 多个顶级分类摆开，选择成本留给你自己。

这张地图的价值不在"每条都好"，而在两件事：分类体系足够完整，从 IDE 到壁纸工具都有落脚点；维护足够活跃，最近一次推送在 2026-10-05，AI Tools 这类新分类跟得上生态变化。用它的正确姿势是按场景翻分类、挑出候选，再把安装交给 Homebrew——清单自己不包办这一步。

> 时效声明：Stars、Forks、许可证来自 GitHub API，分类与收录内容来自 `master` 分支 README，均截至 2026-10-06 抓取。文中出现的 `brew install` 命令是本文按 Homebrew 官方 cask 索引补写的，清单本身不带命令，安装前可用 `brew info <cask>` 核对名称。

## 项目坐标（2026-10-06 核对）

| 字段 | 值 |
|------|------|
| 仓库 | [jaywcjlove/awesome-mac](https://github.com/jaywcjlove/awesome-mac)，默认分支 `master`，最近推送 2026-10-05 |
| Stars / Forks | 115,454 / 9,139 |
| 收录规模 | 1300 多条（按 README 条目行数计），25 个左右顶级分类，Utilities 下再分 12 个子类 |
| 许可证 | CC0-1.0（仓库 `LICENSE` 文件与 GitHub API 一致） |
| 语言版本 | 英文为主，另有中文、日文、韩文版 README |
| 姊妹清单 | [命令行应用](https://github.com/jaywcjlove/awesome-mac/blob/master/command-line-apps.md)、[awesome-swift-macos-apps](https://github.com/jaywcjlove/awesome-swift-macos-apps) |

许可证有一处值得一提的不一致：README 末尾的 License 段挂着 CC BY 4.0 徽章，而仓库根目录的 `LICENSE` 文件和 GitHub API 都写着 CC0-1.0。徽章是历史遗留，引用这份清单时按 CC0 处理即可——它不要求署名，也不禁止商用。

维护活跃度是这个体量的 awesome 清单里少见的。115K Stars 的仓库很容易滑向"收录即终点"，awesome-mac 的提交记录一直延续到现在，AI Tools 分类里 Claude、Codex 的周边工具还在持续加入。把它当作仍在有人打理的索引，比当作静态古董更符合实况。

## 清单的收录格式：三个图标，没有第四句话

每条收录的构成是固定的：**名字 + 一句话 + 链接 + 图标**。图标有三种：Open-Source Software 标开源（链接指向仓库），Freeware 标免费，App Store 标商店分发。这个格式决定了清单能给你什么、不能给你什么：

| 清单提供 | 清单不提供 |
|---------|-----------|
| 按场景切好的分类体系 | 评分、排序、编辑推荐 |
| 开源/免费/App Store 来源标记 | 版本号与更新时间 |
| 每条一句话简介 | 安装命令（brew 不出现在任何条目里） |
| 四种语言版本 | 软件之间的横向对比 |

所以从清单里挑软件，依据只有两个：分类是否对口，一句话简介是否命中需求。挑完之后的核实和安装，清单留给生态——这也是下一节 Homebrew 出场的理由。

## AI Tools：清单里最活跃的分类

2024 年之前 awesome-mac 没有独立的 AI 分类，模型客户端散落在其他分类里。现在 AI Tools 是独立顶级分类，收录 50 多条，构成有明显规律，围绕两条线：

**本地优先的模型客户端**。[Cherry Studio](https://www.cherry-ai.com/)、[Chatbox](https://chatboxai.app)、[Jan](https://jan.ai/)、[Witsy](https://github.com/nbonamy/witsy) 这一批都是桌面端多模型客户端，接自己的 API key 或跑本地模型，大部分开源。这一条线对应的需求是"不把对话数据交给网页端"。

**Claude Code 与 Codex 的用量监控**。[CodexBar](https://codexbar.app) 在菜单栏显示 OpenAI Codex 和 Claude Code 的用量，[Usage4Claude](https://github.com/f-is-h/Usage4Claude) 监控配额窗口，[TokenMeter](https://priyans-hu.github.io/tokenmeter/) 追踪费用和活动热力图。编码 agent 的订阅配额成为稀缺资源之后，"盯着用量"本身长出了一小类工具。

这个分类的迭代速度远快于其他分类——条目换来换去是常态，围绕 Claude Code 与 Codex 的周边工具占了大头。引用时注明抓取日期，别把三个月前的分类清单当现状。

## 主流分类的取舍判断

清单有 20 多个顶级分类，日常使用频率高度集中。下面按"清单里实际有什么、怎么挑"过一遍常用分类，软件均为清单真实收录。

**开发者工具**。IDEs、Version Control、Databases、Virtualization 四个子类覆盖了开发工作的主战场。IDE 的挑选逻辑是主力 IDE 加轻量编辑器：[VS Code](https://code.visualstudio.com/) 靠插件生态覆盖大多数语言，JetBrains 系（IntelliJ IDEA、DataGrip）吃深度重构和数据库场景。数据库客户端跟着技术栈走——[TablePlus](https://tableplus.io) 支持多数据库，[Postico](https://eggerapps.at/postico/) 专攻 PostgreSQL，Redis 有官方的 [Redis Insight](https://redis.io/insight/) 和开源的 [Medis](https://getmedis.com)。虚拟化子类里 [OrbStack](https://orbstack.dev/) 被标记为免费软件，官方对它的描述是"轻量级 Linux 虚拟机，跑未修改的 Docker engine"；[UTM](https://mac.getutm.app/) 管 QEMU 虚拟机，[Parallels Desktop](https://www.parallels.com/) 和 [VMware Fusion](https://www.vmware.com/) 是商业全功能方案。

**终端应用**。这个分类里两条技术线并行：GPU 加速渲染是一条线，[Ghostty](https://github.com/ghostty-org/ghostty)、[Alacritty](https://github.com/jwilm/alacritty)、[kitty](https://github.com/kovidgoyal/kitty)、[WezTerm](https://wezfurlong.org/wezterm/) 都在这条线上，长日志滚动和多窗格场景下差异肉眼可感；AI 集成是另一条线，[Warp](https://www.warp.dev) 内置命令补全和 agent 模式，[Wave](https://github.com/wavetermdev/waveterm) 在终端里嵌了文件预览和浏览器。[iTerm2](https://www.iterm2.com) 依然是功能最全的保守选择，分屏、热键窗口、profile 管理都有。

**窗口管理**。清单把平铺式和吸附式放在同一个分类里，但它们的迁移成本完全不同。吸附式（[Rectangle](https://github.com/rxhanson/Rectangle)、[Magnet](https://magnet.crowdcafe.com/)）保留鼠标拖拽习惯，几分钟上手；平铺式（[Amethyst](https://ianyh.com/amethyst/)、[yabai](https://github.com/koekeishiya/yabai)、[AeroSpace](https://github.com/nikitabobko/AeroSpace)）来自 Linux 的 i3 传统，要背快捷键、重排工作流，没接触过平铺的用户慎入。另外 [AltTab](https://alt-tab-macos.netlify.app) 和 [DockDoor](https://dockdoor.net) 解决的是窗口切换，与布局管理互补。

**安全工具**。这个分类里 Objective-see 一家的工具链占了十来个位置：出站防火墙 [LuLu](https://objective-see.com/products/lulu.html)、持久化检查 [KnockKnock](https://objective-see.com/products/knockknock.html)、安装拦截 [BlockBlock](https://objective-see.com/products/blockblock.html)、摄像头麦克风监控 [OverSight](https://objective-see.com/products/oversight.html)、勒索行为检测 [RansomWhere?](https://objective-see.com/products/ransomwhere.html)，全部开源。普通用户的合理配置是一个密码管理器加 LuLu——macOS 自带的 Gatekeeper、XProtect 和 TCC 已经覆盖大部分日常威胁，第三方工具主要补"哪个应用在偷偷联网"这类出站审计。

**下载与云存储**。下载分类以 BitTorrent 客户端（[qBittorrent](https://www.qbittorrent.org/)、[Transmission](https://www.transmissionbt.com/)）、下载管理器（[Motrix](https://motrix.app/)、[Free Download Manager](https://www.freedownloadmanager.org/)）和视频下载（[Downie](https://software.charliemonroe.net/downie.php) 支持上千个站点）为主。云存储分类收录的是 [Dropbox](https://www.dropbox.com/)、[NextCloud](https://nextcloud.com/)、[Seafile](https://www.seafile.com/)、备份向的 [Arq](https://www.arqbackup.com/)——iCloud Drive 和 OneDrive 这类系统级方案不在清单里，它们本来也不需要被推荐。

**密码管理**。清单里没有 LastPass，主流选择是三选一：[1Password](https://1password.com/) 体验最好但订阅制，[Bitwarden](https://bitwarden.com) 开源且有免费档，[KeePassXC](https://keepassxc.org/) 把数据完全留在本地、兼容 KeePass 格式。自托管需求的下一步是 [Keeweb](https://keeweb.info/) 和 [MacPass](https://macpass.github.io/)。

这些判断的共同点是：清单负责把候选摆上桌，取舍依据（付费模式、数据归属、迁移成本）得自己带进来。这正是"1300 多条不替你做选择"的另一面。

## 从清单到安装：生态补位

清单的 Package Managers 分类收录了 [Homebrew](https://brew.sh/) 本身，以及两个图形化前端：[Applite](https://aerolite.dev/applite) 一键安装更新卸载 cask，[Cork](https://corkmac.app) 用 SwiftUI 实现了完整的 Homebrew 功能。命令行的标准工作流是三步：README 里挑软件 → `brew search` 确认 cask 名 → `brew install --cask` 安装。

```bash
brew search iterm2          # 确认 cask 名称存在
brew install --cask iterm2 visual-studio-code
brew install git lazygit    # 命令行工具不带 --cask
```

cask 名称与软件名并不总是一致——GitHub Desktop 的 cask 叫 `github`，CleanShot X 叫 `cleanshot`，Docker Desktop 已从 `docker` 更名为 `docker-desktop`。安装前 `brew info` 一下，比装错省时间。

批量迁移或多台机器保持一致，用 Homebrew 官方的 Brewfile 机制：

```ruby
# Brewfile
brew "git"
brew "lazygit"
cask "iterm2"
cask "visual-studio-code"
cask "orbstack"
cask "raycast"
cask "rectangle"
cask "1password"
```

```bash
brew bundle --file=./Brewfile      # 按 Brewfile 安装
brew bundle dump --file=./Brewfile # 从现有机器导出
```

`brew bundle dump` 能把一台已配好的机器上的所有 formula 和 cask 导出成 Brewfile，新机器直接 `brew bundle` 复现——这比手写安装脚本可靠，因为它反映的是真实安装状态而不是记忆。

## 任务流案例：新 Mac 从清单到能跑项目

把前面的判断串成一个具体场景：一台全新的 Apple Silicon Mac，目标是能跑一个 Python 后端加 React 前端的项目。

**第一步：装 Homebrew。** 在系统自带 Terminal 里执行官方安装脚本，完成后按提示把 `eval "$(/opt/homebrew/bin/brew shellenv)"` 写入 `~/.zprofile`，后续终端会话才能找到 `brew`。

**第二步：装终端和编辑器。**

```bash
brew install --cask iterm2 visual-studio-code
```

关闭系统 Terminal，改用 iTerm2。VS Code 里装 Python 和 ESLint 插件，覆盖前后端语言服务。

**第三步：装版本控制和容器。**

```bash
brew install git lazygit
brew install --cask orbstack docker-desktop
```

`git` 和 `lazygit` 是 formula（命令行工具），其余是 cask（GUI 应用）。OrbStack 提供 `docker` 命令行和 Docker engine；装 Docker Desktop 是给需要图形界面的场景，两者选一即可。

**第四步：装数据库。**

```bash
brew install postgresql redis
brew install --cask tableplus
```

命令行版本让项目能通过 `psql`、`redis-cli` 直连，TablePlus 负责可视化查询。

**第五步：装效率三件套。**

```bash
brew install --cask raycast rectangle 1password
```

Raycast 替代 Spotlight，Rectangle 管窗口布局，1Password 管账号密码。这三样是使用频率最高的效率工具。

**第六步：克隆项目并验证。**

```bash
git clone <repo-url> && cd <project>
docker compose up -d
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cd frontend && npm install
```

整个流程的耗时大头是下载，取决于网络而不是操作。走 Homebrew 的意义不在快，而在卸载和升级走同一套流程——手动下载的 `.app` 拖进 Applications 之后，残留的配置和缓存就没人管了。

## 故障排查

**Homebrew 安装失败**：安装命令卡住或报 `curl: (7) Failed to connect`，先测网络 `curl -I https://github.com`。网络受限时用清华 TUNA 镜像，按其官方帮助页的写法把两个 git 远程变量写入 `~/.zprofile`：

```bash
export HOMEBREW_BREW_GIT_REMOTE="https://mirrors.tuna.tsinghua.edu.cn/git/homebrew/brew.git"
export HOMEBREW_CORE_GIT_REMOTE="https://mirrors.tuna.tsinghua.edu.cn/git/homebrew/homebrew-core.git"
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

bottles 下载源的替换（`HOMEBREW_API_DOMAIN`、`HOMEBREW_BOTTLE_DOMAIN`）随 Homebrew 版本变化较快，以 [TUNA 官方帮助页](https://mirrors.tuna.tsinghua.edu.cn/help/homebrew/)为准，本文不照抄具体值。注意自 brew 4.0 起 API 安装已是默认行为，网上教程里的 `HOMEBREW_INSTALL_FROM_API=1` 多数情况是多余的。

**Cask 提示应用已存在**：报 `Error: It seems there is already an App at '/Applications/XXX.app'`，先删旧版再装：

```bash
rm -rf "/Applications/XXX.app"
brew install --cask xxx
```

**brew 命令找不到**：Apple Silicon 的 Homebrew 在 `/opt/homebrew/bin`，Intel 在 `/usr/local/bin`。把对应路径的 `brew shellenv` 写入 `~/.zprofile` 后重开终端，再跑 `brew doctor` 看剩余问题。

**Cask 装的应用提示"已损坏"**：这是 Gatekeeper 的隔离标记，清除它：

```bash
xattr -cr "/Applications/XXX.app"
```

这条命令去掉 `com.apple.quarantine` 属性。只对来源可信的软件使用——它同时绕过了 macOS 的来源校验。

## 谁不需要这份清单

- 只用 Mac 收发邮件、浏览网页的用户：系统自带应用够用，不需要 Homebrew，更不需要 1300 条清单。
- 开发环境在 Linux 服务器上、本机只做 SSH 终端的用户：装好终端和 SSH 客户端即可。
- 公司有统一软件审批流程的员工：先走 IT 审批，清单里的开源工具不代表可以自行安装。

## 结语

awesome-mac 是一张维护到 2026 年 10 月、1300 多条收录的分类地图。它的诚实之处在于不越界：不评分、不排序、不替你安装。把挑选成本当成使用它的一部分，把安装交给 Homebrew，这份清单的价值才兑现得了。

| 资源 | 链接 |
|------|------|
| GitHub 仓库 | https://github.com/jaywcjlove/awesome-mac |
| 中文版 README | https://github.com/jaywcjlove/awesome-mac/blob/master/README-zh.md |
| 命令行应用子清单 | https://github.com/jaywcjlove/awesome-mac/blob/master/command-line-apps.md |
| Homebrew | https://brew.sh |
