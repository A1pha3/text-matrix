---
title: "OpenScreen：免费开源的屏幕录制与演示制作工具"
date: "2026-04-06T18:40:00+08:00"
slug: "openscreen-free-screen-recording-guide"
github_repo: "siddharthvaddem/openscreen"
source_key: "gh:siddharthvaddem/openscreen"
lastmod: "2026-10-05T00:00:00+08:00"
description: "对照归档前的最终版本 v1.5.0 拆解 OpenScreen：它拿什么对标每月 29 美元的 Screen Studio，三平台各自怎么装、原生捕获管线差在哪、快捷键和导出参数的真实默认值，以及停更之后该用哪个后继分支。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["Electron", "开源"]
---

# OpenScreen：免费开源的屏幕录制与演示制作工具

先说清楚一件事：**OpenScreen 已经归档，作者停止维护了。** 最终版本是 2026 年 6 月 6 日的 v1.5.0，仓库在当月中旬被标记为 archived。它留下的位置由两个后继项目接着：README 指向的社区分支 [getopenscreen/openscreen](https://github.com/getopenscreen/openscreen)（由核心贡献者接手，仍在活跃更新），以及作者本人在 v1.5.0 发布说明里推荐的 [webadderallorg/Recordly](https://github.com/webadderallorg/Recordly)。

这不妨碍它值得一篇拆解。归档前的 OpenScreen 冲到近 4 万 star、12 万次下载，证明"录个漂亮的产品演示"这个需求远比 Screen Studio 每月 29 美元的定价大。它的功能、架构和踩过的坑都还在原仓库里，装来用也没问题——只是选型时你需要知道：**现在新装机，第一选择应该先看两个后继项目，除非你需要本文描述的这套确切行为。**

## 读这篇能做什么

- 判断 OpenScreen、getopenscreen/openscreen 分支、Recordly 三者现在该用哪个；
- 在 macOS、Windows、Linux 上按各自推荐的方式装好，并知道装完要授哪些权限；
- 用真实的默认快捷键录一条带自动缩放的演示，按画质档和画幅导出；
- 遇到 Gatekeeper 拦截、Linux 沙盒报错、系统音频录不进、升级后权限失效这四类问题时，知道分别改哪里。

## 目录

- [一、项目现状：归档与两个后继](#一项目现状归档与两个后继)
- [二、它做什么，不做什么](#二它做什么不做什么)
- [三、核心功能](#三核心功能)
- [四、安装：三平台各自的推荐路径](#四安装三平台各自的推荐路径)
- [五、录制、编辑与导出](#五录制编辑与导出)
- [六、平台差异：一张表讲完](#六平台差异一张表讲完)
- [七、常见问题排查](#七常见问题排查)
- [八、开发者指南](#八开发者指南)
- [九、与 Screen Studio、OBS 怎么选](#九与-screen-studioobs-怎么选)
- [自测题](#自测题)
- [练习](#练习)
- [进阶路径](#进阶路径)
- [事实核验与数据口径](#事实核验与数据口径)

---

## 一、项目现状：归档与两个后继

OpenScreen 是 siddharthvaddem 在 2025 年 10 月建的个人项目，九个月后以 v1.5.0 收尾。作者在最终版本的发布说明里交代了缘由：这本是帮独立开发者做演示的业余项目，最后拿到 12 万次下载、近 4 万 star，"该做的都做完了"，所以主动结束。

截至本文核对日（2026-10-05），原仓库的状态：

| 指标 | 数值 | 来源 |
|------|------|------|
| Stars | 39,941 | GitHub API |
| Forks | 3,149 | GitHub API |
| 贡献者 | 99 位（不含匿名） | GitHub API 分页统计 |
| Release 数 | 13 个，最新 v1.5.0（2026-06-06） | GitHub API |
| 仓库状态 | **archived**，最后推送 2026-06-17 | GitHub API |
| License | MIT | GitHub API / LICENSE |
| 主要语言 | TypeScript 约 82%，C++ 约 9% | GitHub API languages |

两个后继的去向不同：

- **[getopenscreen/openscreen](https://github.com/getopenscreen/openscreen)**：原 README 顶部指向的"社区驱动分支"，由核心贡献者 EtienneLescot（原仓库第二大贡献者）牵头。归档后仍在更新，MIT 协议，规模约 3,600 star。想继续用 OpenScreen 这套东西的，从这里拿。
- **[webadderallorg/Recordly](https://github.com/webadderallorg/Recordly)**：作者在 v1.5.0 说明里点名推荐的后继，定位是"不需要剪辑技巧也能出成品演示视频"，Mac/Windows/Linux 全平台，归档时已有约 3.3 万 star、如今仍在推送。它是独立实现，不是 OpenScreen 的 fork。

原仓库的 issue 区还有人，但归档仓库不会有人修——发现 bug 想报，去分支仓库。

## 二、它做什么，不做什么

Screen Studio 把"录屏出精美演示"做成了订阅制产品，效果好但每月 29 美元。OpenScreen 的目标是这个场景里大多数人真正需要的那部分：录产品 demo、操作走查，发布到 X、Reddit 或 YouTube 之前自动把鼠标移动、缩放、背景都处理好。README 说得很直白：它不提供 Screen Studio 的每一个功能，但覆盖大部分核心能力。

具体而言，它管录、管剪、管导出这一整条线：

- 录制：指定窗口或整屏，麦克风与系统音频，摄像头画中画；
- 后期：自动/手动缩放、光标美化、文字与箭头注释、裁剪修剪、逐段变速；
- 导出：MP4 或 GIF，八种画幅，画质三档。

它不管的事也值得写明白，免得装完才发现：

- **不直播**。推流请用 OBS；
- **不是通用剪辑器**。时间轴只有裁剪、修剪、逐段速度三样，复杂剪辑去 Premiere 或 Final Cut；
- **不是生产级软件**。作者本人在 README 的警告框里写的是"side project that blew up; not production grade and you'll hit bugs"——一个业余项目意外走红，你会遇到 bug。归档之后这句话只会更成立。

## 三、核心功能

下面每一项都对照过归档时 main 分支的 README 与源码，不是宣传页转述。

**录制**：窗口录制（只抓目标应用，桌面杂物和敏感窗口不进画面）或全屏录制；音频可选麦克风、系统音频或两者；摄像头以画中画叠加，可拖位置、可镜像、可选形状遮罩（v1.4.0 起支持）。录制可暂停恢复，开始前有倒计时。

**自动缩放**：这是它和普通录屏软件拉开差距的地方。自动模式下缩放跟随光标移动触发，深度、时长、缓动曲线、聚焦位置（像素级坐标）都可调；手动模式在时间轴上逐个放缩放点。相机动画在 v1.5.0 重做过，支持自动聚焦跟踪光标。

**光标处理**：v1.5.0 的招牌更新。自定义光标大小与主题、点击动效，录制完成后还能对光标路径做平滑。注意这条只在 macOS 和 Windows 上完整可用，Linux 只捕获光标位置（原因见第六节）。

**自动字幕**：给配音生成字幕，用 transformers.js（`@xenova/transformers`）在设备本地跑语音识别，不上传、可离线。

**注释**：文字、箭头、图片三类，文字带动画预设；v1.5.0 加了注释 Tab 循环切换。

**时间轴**：裁剪、修剪、逐段变速（v1.4.0 起支持自定义速度值）；吸附参考线和音频波形辅助对齐；v1.4.0 起可用方向键逐帧移动播放头。v1.4.0 引入的模糊区域功能，在 v1.5.0 中已标记弃用。

**背景**：壁纸、纯色、渐变，或上传自己的图。

**导出**：MP4 或 GIF；画幅八种——16:9、9:16、1:1、4:3、4:5、16:10、10:16、native；画质三档——原画（source）、medium（短边 720）、high（短边 1080），码率按分辨率和画质档自动计算。这些参数来自 `src/lib/exporter/mp4ExportSettings.ts` 和 `src/utils/aspectRatioUtils.ts`。

**界面语言**：13 种，含简体与繁体中文，语言文件在 `src/i18n/locales/` 下可查。

## 四、安装：三平台各自的推荐路径

安装包都在 [GitHub Releases](https://github.com/siddharthvaddem/openscreen/releases) 页，但三个平台各有比手动下载更省事的方式。

### macOS：用 Homebrew

```bash
brew install --cask siddharthvaddem/openscreen/openscreen
```

brew 会按芯片（Apple Silicon 或 Intel）自动选构建，并且校验公证签名，Gatekeeper 不会拦。后续升级和卸载：

```bash
brew upgrade --cask openscreen
brew uninstall --cask openscreen   # 加 --zap 连应用数据一起清
```

偏好手动安装的，从 Releases 下载 `.dmg` 拖进应用程序文件夹。手动装绕不开 Gatekeeper 的处理办法见[第七节](#七常见问题排查)。

### Windows：用 winget

```bash
winget install SiddharthVaddem.OpenScreen
winget upgrade SiddharthVaddem.OpenScreen
winget uninstall SiddharthVaddem.OpenScreen
```

不想用包管理器就从 Releases 下 `.exe` 安装包。

### Linux：按发行版选包

每个版本发布四种包：

```bash
# Debian / Ubuntu / Pop!_OS
sudo apt install ./Openscreen-Linux-latest.deb

# Arch / Manjaro
sudo pacman -U Openscreen-Linux-latest.pacman

# 任意发行版
chmod +x Openscreen-Linux-*.AppImage
./Openscreen-Linux-*.AppImage
```

NixOS / Nix 用户可以不安装直接跑，或装进用户配置：

```bash
nix run github:siddharthvaddem/openscreen
nix profile install github:siddharthvaddem/openscreen
```

仓库还提供 NixOS 系统级 flake module（`openscreen.nixosModules.default`）和 Home Manager module（`openscreen.homeManagerModules.default`），开关都是 `programs.openscreen.enable = true;`。

### 装完必做：授权限

录屏工具不授权就录不了，这一步省不掉：

- **macOS**：「系统设置 > 隐私与安全性」里授予**屏幕录制**和**辅助功能**两项。macOS 14.2+ 首次录系统音频时会再弹一次音频捕获授权。
- **Windows**：开箱即用，无需额外授权。
- **Linux**：视桌面环境可能需要授予屏幕录制权限。

授权完成后启动应用，录 10 秒测试片段并回放，确认画面与声音都在，安装才算完成。

## 五、录制、编辑与导出

### 录制

首次使用在欢迎界面选定屏幕/窗口来源和音频配置，然后开始录制。录制中可以暂停恢复，缩放点随自动模式或快捷键加入。停止后进入时间轴编辑器。

### 编辑

时间轴上做四类事：裁剪画面区域（藏掉敏感信息或改构图）、修剪片段、逐段调速度、放缩放点和注释。吸附参考线和音频波形让修剪能对准节奏。界面改动会实时反映在预览里。

### 导出

导出对话框里选三样：格式（MP4/GIF）、画幅（八种）、画质（原画/medium/high）。没有 4K 档——最高就是原画。GIF 走单独的导出管线（`src/lib/exporter/gifExporter.ts`），适合嵌文档和 README 的短循环演示。

### 快捷键：默认值与自定义

快捷键全部可自定义（设置里有 ShortcutsConfigDialog，冲突会提示交换）。默认绑定如下，来自 `src/lib/shortcuts.ts` 的 `DEFAULT_SHORTCUTS`（Ctrl 在 macOS 上即 Cmd）：

| 动作 | 默认键 | 可自定义 |
|------|--------|---------|
| 打开应用（全局） | Ctrl/Cmd + Shift + O | 是 |
| 添加缩放点 | `Z` | 是 |
| 添加修剪点 | `T` | 是 |
| 添加速度点 | `S` | 是 |
| 添加注释 | `A` | 是 |
| 添加模糊 | `B` | 是 |
| 添加关键帧 | `F` | 是 |
| 删除选中 | Ctrl/Cmd + D | 是 |
| 播放/暂停 | 空格 | 是 |

固定不可改的：撤销 Ctrl/Cmd+Z、重做 Ctrl/Cmd+Shift+Z 或 Ctrl/Cmd+Y、Tab / Shift+Tab 循环切换注释、Delete/退格删除、左右方向键逐帧、Ctrl+滚轮缩放时间轴、Shift+Ctrl+滚轮平移时间轴。

## 六、平台差异：一张表讲完

编辑器和导出在三平台上完全一致——缩放、背景、运动模糊、裁剪修剪变速、注释、字幕、项目文件、导出、13 种语言都一样。差别全在**捕获**这一层：macOS 和 Windows 走原生管线，Linux 走浏览器管线。这也是仓库里 9% 的 C++ 代码的用处。

| 能力 | macOS | Windows | Linux |
|------|-------|---------|-------|
| 捕获管线 | ScreenCaptureKit（原生） | Windows Graphics Capture（原生） | 浏览器管线 |
| 窗口级干净捕获 | 支持 | 支持 | 走浏览器管线实现 |
| 光标捕获 | 完整（形状、点击、主题） | 完整（形状、点击、主题） | 仅位置（供自动缩放用） |
| 摄像头 | 原生捕获 | 原生捕获 | 走浏览器，仍可画中画 |
| 系统音频 | macOS 13+；14.2+ 需授权 | 开箱即用 | 需 PipeWire |

系统音频在 Linux 上的具体边界：Ubuntu 22.04+、Fedora 34+ 默认就是 PipeWire，直接可用；老的纯 PulseAudio 环境可能录不进系统音频，麦克风通常不受影响。

## 七、常见问题排查

**macOS 提示"应用已损坏"或被 Gatekeeper 拦截**（手动安装才有）。先在「系统设置 > 隐私与安全性」里给终端授予**完全磁盘访问权限**，再执行：

```bash
xattr -rd com.apple.quarantine /Applications/Openscreen.app
```

然后到「系统设置 > 隐私与安全性」授予屏幕录制与辅助功能权限。用 brew 装的不需要这一步——签名已公证。

**升级后权限失效，屏幕录制/辅助功能勾了还是录不了**。这是跨版本升级的已知问题：先卸载旧版，到「系统设置 > 隐私与安全性」里把 OpenScreen 的既有条目删掉（屏幕录制和辅助功能两处都删），重新安装，再按提示重新授权。

**Linux 启动报沙盒错误**：

```bash
./Openscreen-Linux-*.AppImage --no-sandbox
```

**录制时听不到系统音频**。按平台查：macOS 确认版本 13+，并检查屏幕录制权限；某些应用（如 Chrome）需要单独授权音频捕获；Linux 确认 PipeWire 在运行（`pactl info` 看输出里的服务端名称）。

**归档仓库发现 bug 怎么办**。原仓库不再受理修复，去 [getopenscreen/openscreen](https://github.com/getopenscreen/openscreen) 开 issue；Recordly 的问题去它自己的仓库。

## 八、开发者指南

环境要求钉得比较死：Node 22.22.1、npm 10.9.4（`package.json` 的 `engines` 字段）。

```bash
git clone https://github.com/siddharthvaddem/openscreen.git
cd openscreen
npm install
npm run dev        # vite 开发服务器
```

构建与检查命令，全部来自 `package.json` 的 `scripts`：

| 命令 | 做什么 |
|------|--------|
| `npm run build:mac` | 先编译 ScreenCaptureKit 原生 helper，再 `tsc && vite build && electron-builder --mac` |
| `npm run build:win` | 先编译 WGC helper，再构建 Windows 安装包 |
| `npm run build:linux` | 一次产出 AppImage、deb、pacman 三种包 |
| `npm run lint` / `lint:fix` | Biome 检查 / 自动修复 |
| `npm run test` | vitest 单元测试 |
| `npm run test:e2e` | Playwright 端到端测试 |

注意 macOS 和 Windows 的构建脚本会先跑原生 helper 编译（`scripts/build-macos-screencapturekit-helper.mjs`、`scripts/build-windows-wgc-helper.mjs`），这正是第六节原生捕获管线的来源；Linux 构建不需要这一步。

代码风格由 Biome 管（`biome.json`），提交时 husky + lint-staged 自动跑检查。仓库还有 `CONTRIBUTING.md` 和 561 个文件规模的完整工程配置（vitest 双配置、Playwright、i18n 一致性检查 `npm run i18n:check`）。

最后再提醒一次：**原仓库已归档，向它提 PR 不会再有人合并。** 想参与开发，去 getopenscreen/openscreen 分支仓库。

## 九、与 Screen Studio、OBS 怎么选

三个工具其实不在同一赛道，选型看你要什么：

- **要省心出成品、预算充足**：Screen Studio（每月 29 美元，专有软件）。OpenScreen 官方口径就承认自己不是它的完整克隆——功能覆盖的是"大多数人需要的核心部分"。
- **要免费、可白嫖商用、能自己改**：OpenScreen 或其分支。MIT 协议对个人和商业用途都免费，无水印、无付费档（README 原话："no paid tiers, premium features, upsells"）。归档后选 getopenscreen/openscreen 分支拿持续维护。
- **要直播推流、任意源录制**：OBS Studio。学习曲线陡，缩放效果要靠插件或脚本自己搭，但通用性和直播生态无可替代。

一句话版本：**录 demo 给人看，用 OpenScreen 这一支；直播，用 OBS；不差钱要最 polish 的效果，用 Screen Studio。**

## 自测题

**1. OpenScreen 现在还能用吗？新装机该怎么选？**

<details>
<summary>参考答案</summary>

能用。归档只是停止维护，v1.5.0 的安装包和全部功能都在。但新装机优先看两个后继：想继续 OpenScreen 这套体验用 getopenscreen/openscreen 分支；要"免剪辑出成品"的独立实现用 Recordly。只有在需要本文描述的确切行为时才装原版。
</details>

**2. macOS 上为什么推荐 brew 而不是手动下 dmg？**

<details>
<summary>参考答案</summary>

brew cask 按芯片自动选构建，且校验公证签名，Gatekeeper 不拦截；手动装的 dmg 没过公证校验时需要先给终端完全磁盘访问权限，再用 `xattr` 命令移除隔离属性，步骤多且容易漏。
</details>

**3. 同样录系统音频，三个平台的门槛分别是什么？**

<details>
<summary>参考答案</summary>

macOS 要求 13+（14.2+ 会弹音频捕获授权，12 及以下录不了系统音频）；Windows 开箱即用；Linux 依赖 PipeWire（Ubuntu 22.04+、Fedora 34+ 默认有，老的纯 PulseAudio 环境可能不行）。
</details>

**4. 为什么光标主题和点击动效在 Linux 上用不了？**

<details>
<summary>参考答案</summary>

macOS 和 Windows 走原生捕获管线，抓得到完整光标信息（形状、类型、点击）；Linux 走浏览器管线，只有光标位置——够自动缩放用，但撑不起主题和点击动效。
</details>

**5. 导出时能选 4K 吗？画质怎么算？**

<details>
<summary>参考答案</summary>

不能。画质三档：原画（source，跟随录制分辨率）、medium（短边 720）、high（短边 1080），码率按分辨率与画质档自动计算，实现在 `src/lib/exporter/mp4ExportSettings.ts`。想要高分辨率成片，录制源本身得够大，再选原画导出。
</details>

## 练习

**练习 1：录一条带自动缩放的产品演示**

1. 按第四节装好并授完权限；
2. 用窗口录制 + 麦克风录一段 2 分钟的功能走查；
3. 在时间轴加至少两个自动缩放点，一个文字注释；
4. 按 16:9、high 档导出 MP4。

验收标准：回放时缩放跟随操作焦点、无跳帧；导出文件短边为 1080；在播放器和网页里各放一遍，画质与声音正常。

**练习 2：不安装，先试用（Linux/Nix）**

```bash
nix run github:siddharthvaddem/openscreen
```

验收标准：应用窗口正常打开，能完成一次 10 秒的窗口录制并回放；退出后系统里没有残留安装项。

**练习 3：跑通开发环境**

1. 克隆仓库，确认 Node 版本是 22.22.1；
2. `npm install && npm run dev`；
3. 跑 `npm run lint` 和 `npm run test`。

验收标准：开发服务器正常启动；lint 无报错；vitest 全绿。

## 进阶路径

想基于 OpenScreen 二次开发或读懂它的实现，按依赖顺序读：

1. **捕获层**：`electron/` 与 `src/native/`，外加 `scripts/build-macos-screencapturekit-helper.mjs`（ScreenCaptureKit helper 的编译入口）——三平台捕获差异的根源都在这里；
2. **渲染层**：`src/` 下基于 pixi.js 8 的场景与滤镜（运动模糊、背景、光标叠加），动画调度用了 gsap；
3. **导出管线**：`src/lib/exporter/`，MP4 与 GIF 双管线、逐帧渲染器、流式解码，配了完整的单元测试，是全仓库最值得精读的目录；
4. **状态与快捷键**：`src/contexts/` 与 `src/lib/shortcuts.ts`；
5. **工程化**：vitest 单元与浏览器双测试配置、Playwright e2e、Biome、husky、i18n 一致性检查——个人项目里少见的完整工程配置。

改完代码想让它有人用：原仓库不接受贡献，发布到自己的 fork 或给 getopenscreen/openscreen 提 PR。

## 事实核验与数据口径

本文所有仓库数据（stars、forks、贡献者数、release 列表、归档状态）来自 2026-10-05 的 GitHub API 读数；功能与安装方式对照归档时 main 分支的 `README.md`；快捷键默认值、导出参数、构建脚本逐条对照 `src/lib/shortcuts.ts`、`src/lib/exporter/mp4ExportSettings.ts`、`src/utils/aspectRatioUtils.ts`、`package.json` 源码；后继项目状态（getopenscreen/openscreen、webadderallorg/Recordly）同日经 GitHub API 核实。归档仓库的代码不再变动，stars 等计数仍会缓慢变化，引用时请注明核对日期。原仓库的官网域名与 Discord 邀请链接在核对时无法访问，本文不再引用；使用中遇到问题优先走 GitHub Issues。
