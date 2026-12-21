---
title: "yoinks：把 yt-dlp 包进一个体面的终端界面"
date: "2026-10-03T03:52:00+08:00"
slug: "yoinks-terminal-video-downloader"
github_repo: "pablostanley/yoinks"
source_key: "gh:pablostanley/yoinks"
description: "pablostanley 开源的终端视频下载工具 yoinks（约 7.5K Stars，TypeScript，MIT），基于 yt-dlp 支持 YouTube、X、TikTok 等 1,800+ 站点，用 Ink 做出全屏 React 终端 UI，自动管理 yt-dlp/ffmpeg 依赖。适合怕广告下载站的普通用户。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["CLI", "TypeScript", "开源", "终端", "工具"]
---

# yoinks：把 yt-dlp 包进一个体面的终端界面

> **目标读者**：需要保存视频内容的普通用户、终端工具爱好者、想研究 Ink 全屏 TUI 的前端开发者
> **文章形态**：项目导读 / 快速上手
> **证据来源**：pablostanley/yoinks README、npm registry 与 GitHub API（2026-12-10 复核）

## 目录

- [项目概览](#项目概览)
- [它实际解决了什么问题](#它实际解决了什么问题)
- [快速上手](#快速上手)
- [一个完整的使用示例](#一个完整的使用示例)
- [实现拆解：为什么前端开发者应该看一眼](#实现拆解为什么前端开发者应该看一眼)
- [常见问题 FAQ](#常见问题-faq)
- [常见错误与排查](#常见错误与排查)
- [边界与风险](#边界与风险)
- [自测题](#自测题)
- [进阶方向](#进阶方向)
- [参考资料](#参考资料)

## 项目概览

yoinks 的自我介绍直白到近乎挑衅："yoink any video. paste. yoink. done."——粘贴链接、选格式、拿文件，没有弹窗、没有假下载按钮、没有可疑跳转。它是一个终端视频下载工具，覆盖 YouTube、X/Twitter、Instagram、Threads、TikTok 在内的 1,800+ 站点，出自设计师 Pablo Stanley 之手（开源插画库 Humaaans、Open Peeps 的作者）。

项目 2026 年 7 月 16 日创建，截至 2026-12-10 约 7,490 Stars / 618 Forks，TypeScript，MIT 协议。npm 最新版为 0.3.1（2026-07-17 发布），仓库无正式 GitHub Release，代码提交停在 2026-07-17，README 的 Roadmap 大半未勾选。这些信号放在一起，对成熟度的判断就比较清楚了：能用，但处于早期维护节奏，别指望它跟得上 yt-dlp 的反爬更新速度。

## 它实际解决了什么问题

yt-dlp 早已是视频下载的事实标准，为什么要再包一层？答案不在能力而在**可及性**。yt-dlp 的命令行参数体系面向的是熟练用户；而搜索"视频下载"的普通人得到的是满是广告陷阱的下载站。yoinks 的定位就在这两者之间：

- 能力层完全复用 yt-dlp——1,800+ 站点的支持、格式选择、音频提取都来自它；
- 体验层做了三件事：全屏居中的终端 UI（Ink 渲染）、键盘 + 鼠标双交互（↑/↓ 或 j/k 选格式，yoink 按钮可点击）、零配置依赖管理。

依赖管理值得一提：首次运行时自动下载独立 yt-dlp 二进制到 `~/.yoinks/bin`，不需要系统装 Python；如果你已经装过 yt-dlp，它会直接用现成的。ffmpeg 从 PATH 找，找不到就用捆绑的 `ffmpeg-static` 兜底。对目标用户来说，这意味着 `npm install -g yoinks` 之后不用再装任何东西。

## 快速上手

```sh
# 安装（Node 18+）
npm install -g yoinks
# 或者不装直接试
npx yoinks

# 两种用法
yoinks https://youtu.be/dQw4w9WgXcQ   # 直接进格式选择器
yoinks                                 # 交互式提示输入链接
yoinks --theme light                   # 指定起始主题
```

进入格式选择器后，↑/↓（或 j/k、数字键）选分辨率——列表带预估文件大小——也可以选纯音频 mp3。回车开始下载，文件落在 `~/Downloads`，完成后终端打印完整路径。`esc` 返回，`^c` 退出，退出时会恢复终端的滚动缓冲区（full-screen TUI 的礼貌细节，很多工具不管这个）。格式列表、yoink 按钮、页脚提示都能用鼠标点，点 logo 回主界面。

主题处理也见心思：默认 `auto` 主题直接读终端自身的前景/背景色，跟随明暗主题而不靠猜测；`^t` 可在 auto / light / dark 间循环切换，单次启动也可以用 `--theme` 指定起始值。

## 一个完整的使用示例

把一次真实操作拆开看，更容易判断它适不适合自己。假设要把一段 YouTube 视频存成 1080p，并单独抽一份 mp3：

```sh
npx yoinks "https://www.youtube.com/watch?v=VIDEO_ID"
# 屏 1：粘贴/确认 URL
# 屏 2：格式列表，每行标分辨率与预估体积，末行是 audio-only mp3
# 方向键选 1080p → 回车 → 进度条 → 打印 ~/Downloads/<标题>.mp4
```

想拿音频，就在格式列表里选 `audio-only mp3`，yoinks 调 ffmpeg 从视频流里抽出音轨。这里有个容易踩的点：高分辨率格式往往是**视频流与音频流分离**的，合并步骤依赖 ffmpeg；如果系统里没有 ffmpeg，`ffmpeg-static` 兜底会接管，但首次拉取可能慢一些。

保存到哪儿、叫什么名字目前不能改——`-o` 输出目录参数还在 Roadmap 上没实现，文件名由 yt-dlp 根据标题生成。要接进自己的脚本流水线，得清楚这个边界。

## 实现拆解：为什么前端开发者应该看一眼

从工程角度，yoinks 最有意思的部分是 UI 栈的选择：**Ink——用 React 写终端界面**。全屏居中布局、可点击的按钮与页脚提示、跟随终端主题，这些都是浏览器里 React 的常规操作，被原封不动搬进了终端。

几个提交把这类的典型麻烦暴露得很清楚：

- `fix: stop centering from collapsing spacer rows on odd leftover`——剩余行数为奇数时，yoga 给每个子元素算出小数 y 坐标并各自取整，导致某行的间隔被挤没、另一处又多出空行。修法是把居中落到单个包裹盒上，只取整一次。
- `fix: eliminate layout shift between phases`——各阶段内容高度不同，重新居中会让 logo 跳动；改成固定高度的 stage，并把 logo 和间隔条设为 `flexShrink=0`。
- 点击命中不是手算单元格矩形，而是对渲染后的帧做命中测试（`lib/click-map.ts`），这样按钮、格式行、页脚提示都能点。

构建用 tsup 打包到 `dist/`，`npm run dev` 支持改即重建，`npm run typecheck` 做类型检查——一个结构干净的小型 TypeScript CLI 项目。依赖很轻：Ink 7、React 19、ink-select-input、ink-spinner、ffmpeg-static。

## 常见问题 FAQ

**需要装 Python 吗？** 不需要。yoinks 首次运行会把独立 yt-dlp 二进制下到 `~/.yoinks/bin`，全程不碰系统 Python。已装 yt-dlp 的话会直接复用。

**支持哪些站点？** 底层是 yt-dlp，官方口径是 YouTube、X/Twitter、Instagram、Threads、TikTok 等 1,800+ 站点。某个具体站点能不能下，取决于 yt-dlp 当时的支持状态，不由 yoinks 决定。

**能跳过格式选择器、脚本化下载吗？** 目前不行。`--best` / `--mp3` 这类参数仍在 Roadmap 未勾选状态；要无人值守批处理，直接用 yt-dlp。

**下载到一半想换主题？** 按 `^t` 在 auto / light / dark 间循环，只对当前会话生效；下次启动想换个起点，用 `--theme`。

**有播放列表支持吗？** 还没有，多视频的 playlist / thread 支持同样在 Roadmap 上。

## 常见错误与排查

- **装不上或 `yoinks: command not found`**：先确认 Node ≥ 18（README 与 npm 包 `engines` 都是 `>=18`）。全局安装遇到权限问题，可改用 `npx yoinks`，不必写入全局目录。
- **首次运行卡在下载 yt-dlp**：yoinks 会联网拉二进制到 `~/.yoinks/bin`。网络受限时，可自行安装 yt-dlp 到 PATH，它会直接复用，跳过这一步。
- **高分辨率视频只有画面没声音 / mp3 提取失败**：视频流与音频流分离，合并和抽音轨都要 ffmpeg。检查 `which ffmpeg`；缺失时确认 `ffmpeg-static` 兜底是否正常，或手动装一个 ffmpeg。
- **某个链接报"不支持"或解析失败**：先判断是不是 yt-dlp 本身的问题——yoinks 不绕过站点限制，也不做反爬对抗。这类错误通常要等上游 yt-dlp 更新。
- **`^c` 后终端显示错乱**：正常退出应恢复滚动缓冲区；若异常中断导致终端状态残留，执行 `reset` 复位即可。

## 边界与风险

**明确不覆盖**：下载速度、站点兼容性实测（本文未实测，不做推断）。

1. **维护节奏**：代码提交停在 2026-07-17，Roadmap 里 `--best`/`--mp3` 脚本化参数、输出目录 `-o`、播放列表支持、剪贴板自动识别、自更新 yt-dlp 二进制、curl 安装脚本均未完成。需要无人值守脚本化下载的场景，现阶段直接用 yt-dlp 更稳。
2. **合规边界**：README 自己说得很清楚——这是个人存档工具，下载内容可能违反平台服务条款，"只下载你有权保存的东西，善待创作者"。这不是免责套话，是使用这类工具前应当真正读的一句话。
3. **本质是封装**：如果你已经熟练使用 yt-dlp，yoinks 提供的增量只有 UI，价值判断因人而异。

**适合人群**：想远离广告下载站、又不想学 yt-dlp 参数的普通用户；想看 Ink 全屏 TUI 实战案例的前端开发者。两类人都能各取所需。

## 自测题

1. yoinks 的 yt-dlp 二进制首次运行时放在哪个目录？系统已经装了 yt-dlp 会怎样？
2. 为什么高分辨率视频的合并或 mp3 提取离不开 ffmpeg？
3. 想把它接进无人值守的批处理脚本，当前版本的哪三个 Roadmap 项没完成会挡路？
4. `auto` 主题和 `--theme light` 的区别是什么？

<details>
<summary>参考答案</summary>

1. 下到 `~/.yoinks/bin`，不需要系统 Python；系统已有 yt-dlp 时直接复用，不重复下载。
2. 高分辨率格式通常视频流与音频流分离，合并与抽音轨都要 ffmpeg；系统 PATH 没有时用 `ffmpeg-static` 兜底。
3. `--best` / `--mp3` 跳过选择器的参数、输出目录 `-o`、播放列表支持都未完成，脚本化场景应直接用 yt-dlp。
4. `auto` 读取终端自身前景/背景色、跟随系统明暗；`--theme light` 强制用浅色调色板作为本次启动的起始值，`^t` 仍可在会话内切换。

</details>

## 进阶方向

- 想看 Ink 布局的坑：顺着上文三个 fix 提交读源码，理解等宽字符网格上"小数坐标各自取整"为什么会毁掉对齐。
- 想做终端 UI：研究 `lib/click-map.ts` 的命中测试思路——把点击映射到渲染帧，而不是手算每个单元格矩形。
- 想参与项目：Roadmap 未勾选项就是现成的贡献入口，尤其是 `-o` 输出目录与 `--best` / `--mp3` 脚本化参数。
- 想上生产：直接学 yt-dlp 的 CLI 与 Python API，yoinks 的定位是交互入口，不是自动化底座。

## 参考资料

- GitHub 仓库：https://github.com/pablostanley/yoinks
- npm 包（版本 0.3.1）：https://www.npmjs.com/package/yoinks
- yt-dlp：https://github.com/yt-dlp/yt-dlp
- Ink（React for CLIs）：https://github.com/vadimdemedes/ink

---

**仓库信息**：[pablostanley/yoinks](https://github.com/pablostanley/yoinks) · TypeScript · MIT · 约 7.5K Stars / 618 Forks · npm 0.3.1 · 创建于 2026-07-16 · 无正式 Release（npm 包已发布）
