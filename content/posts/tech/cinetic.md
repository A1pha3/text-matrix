---
title: "cinetic：把产品宣传片交给编码代理，成片与可改源码一起交付"
date: "2026-12-31T02:59:11+08:00"
slug: "cinetic"
github_repo: "Leonxlnx/cinetic"
github_repo_id: "R_kgDOUxXGPw"
source_key: "gh:Leonxlnx/cinetic"
description: "cinetic 是面向编码代理的动态设计技能，从创意简报出发编写脚本、驱动画面与配乐并检查导出，交付视频的同时保留可修改源码，本文讲解安装与实战。"
draft: false
categories: ["技术笔记"]
topics: ["coding-agent"]
tags: ["Remotion", "Claude Code", "动态设计", "视频生成", "Codex"]
---

让编码代理做产品宣传片，最容易翻车的环节不是生成某段动画，而是它交回来的东西改不动：要么是一段渲染完就无法追溯的视频，要么是一堆彼此脱节的模板片段。cinetic 把这件事拆成了两层：上层是教代理做导演的方法与约束，下层是能测量字体轮廓、对齐语音波形、检查成片节奏并导出画面的本地脚本。

这意味着你拿到的除了 MP4 成片，还有继续改一句文案、换一组配色就能重渲的工程代码。它的当前主力形态是 Cinetic Studio，安装到 Claude Code、Codex 等代理环境即可使用；仓库里同时保留着面向既有项目的 Cinetic 2 Remotion 套件。本文按新项目的视角走一遍安装、最小示例、语音对齐与常见报错，并标出许可与版权上容易踩到的边界。

## 目录

- [核心机制：先解决导演判断，再谈特效数量](#核心机制先解决导演判断再谈特效数量)
- [安装与运行环境：按代理入口选对命令](#安装与运行环境按代理入口选对命令)
- [最小示例：从颜色对照短片跑通本地渲染](#最小示例从颜色对照短片跑通本地渲染)
- [组合实战：用波形对齐台词，再量出拖沓段落](#组合实战用波形对齐台词再量出拖沓段落)
- [常见报错与排查（FAQ）](#常见报错与排查faq)
- [适用边界与许可红线](#适用边界与许可红线)
- [自测与下一步进阶](#自测与下一步进阶)
- [参考资料](#参考资料)

## 项目速览

| 项目信息 | 内容 |
| --- | --- |
| 仓库 | [Leonxlnx/cinetic](https://github.com/Leonxlnx/cinetic) |
| Stars / Forks | 16,282 / 1,047（2026-12-31 核对） |
| 主要语言 | TypeScript |
| 许可证 | MIT License |
| 最新 Release | v3.1.0（2026-12-26） |
| 最近代码提交 | 2026-12-26（分支 `main`） |
| 热度来源 | weekly 第 13 名、monthly 第 2 名 |
| 官方定位 | Cinematic launch films and motion design from code, directed by your coding agent. |

## 核心机制：先解决导演判断，再谈特效数量

很多自动视频方案把时间线切成固定的模板格子，把产品文案填进去就导出。cinetic 的判断正好相反：发布片与模板视频之间的差距主要在导演方法，而不是特效数量。这个取舍在 2.0 的发行说明里被直接写明，到了 3.x 的 Studio 又往前推了一步——从一句开放简报出发，代理先决定故事、视觉规则和每个镜头承担的信息，再调用本地工具把字距、基线、遮罩和节奏变成可测量的数据。

新形态的目标很明确：让不会手搓关键帧的人也能通过对话迭代画面，同时不让迭代锁死在某个在线编辑器里。根据 [README 与技能说明](https://github.com/Leonxlnx/cinetic/blob/main/skills/cinetic-studio/SKILL.md)，Studio 交付的是影片加可编辑工程，默认横屏规格为 1920 × 1080、60 fps，尺寸与时长都可以在简报里显式指定。

仓库里并存两条路线，选型前先认清差别：

| 对比维度 | Cinetic Studio（新片首选） | Cinetic 2 Remotion 套件（存量项目） |
| --- | --- | --- |
| 技能目录与调用 | `skills/cinetic-studio`，用 `$cinetic-studio` 触发 | `skills/cinetic`，技能名为 `cinetic` |
| 主要语言与运行时 | 本地工具用 Python 3.10+ 与 FFmpeg | Node 22+、FFmpeg 6+ 与 Remotion 无头 Chromium |
| 工作方式 | 导演方法加 Python 排版、特效、声音与审片脚本 | 基于 Remotion 场景库与 React 组件渲染 |
| 安装命令中的技能名 | `--skill cinetic-studio` | `--skill cinetic` |

如果你的仓库里已经有用旧版套件搭好的工程，不必为了追新重写，继续沿用 `cinetic` 即可；全新简报则优先让代理使用 Studio。

## 安装与运行环境：按代理入口选对命令

在默认分支上安装 Studio，最直接的办法是在终端执行技能安装命令。它会把 `cinetic-studio` 复制到受支持代理的技能目录；如果偏好手动管理，也可以把仓库里的 `skills/cinetic-studio` 目录原封不动复制过去，保持目录名与内部结构不变。

```bash
npx skills add Leonxlnx/cinetic --skill cinetic-studio
```

使用 Codex CLI 的用户可以改走插件渠道，这样 Studio 和 Cinetic 2 Remotion 套件会一起装进环境：

```bash
codex plugin marketplace add Leonxlnx/cinetic
codex plugin add cinetic@cinetic
```

Claude Code 用户则在会话里逐条执行下面两条斜杠命令：

```text
/plugin marketplace add Leonxlnx/cinetic
/plugin install cinetic@cinetic
```

安装技能只是给代理装上“导演手册”和脚本目录，真正出片还依赖本机工具链。Studio 的本地绘图、音频与审片工具要求 Python 3.10+，导出 MP4 需要带 libx264 的 FFmpeg 以及 ffprobe；如果要逐帧导出浏览器 Canvas 画面，还需要额外安装 Python Playwright 和本地 Chromium 浏览器。官方在 [安装说明](https://github.com/Leonxlnx/cinetic/blob/main/README.md#install-studio) 中给出的 Python 依赖清单如下：

```bash
python -m pip install numpy scipy skia-python uharfbuzz opencv-python-headless
```

只打开交互式 HTML 预览不需要 Python 和 FFmpeg，用普通浏览器就能播放；但一旦要把结果落成 MP4，编码器和字体 shaping 库就是硬前提。

## 最小示例：从颜色对照短片跑通本地渲染

刚装完环境，建议先用仓库自带的 `graphic_study.py` 跑一条无声对照短片，而不是直接丢给代理一个二十秒的大简报。这个小实验的画面语义很克制：同一个词拆成两份完全相同的样本，背景颜色互换，让观众判断哪个蓝看起来更浅。它能在十几秒内验证字体加载、文字轮廓测量、帧渲染和 H.264 编码四个环节。

下面的命令假设你在克隆下来的仓库根目录执行；`fonts/Medium.ttf` 只是 README 使用的占位路径，请换成你本机拥有使用权、常规或中等字重的无衬线字体文件路径：

```bash
git clone https://github.com/Leonxlnx/cinetic.git
cd cinetic
python -m pip install numpy scipy skia-python uharfbuzz opencv-python-headless
python skills/cinetic-studio/scripts/graphic_study.py --font "fonts/Medium.ttf" --sheet out/Blue.png
python skills/cinetic-studio/scripts/graphic_study.py --font "fonts/Medium.ttf" --movie out/Blue.mp4 --height 540 --samples 2
```

第一条命令只输出联系表 `out/Blue.png`，不碰 FFmpeg，适合先确认排版与字体轮廓是否正确；第二条再输出视频。`--height 540` 用来降低预览分辨率以加快试片，`--samples` 控制运动帧上的最大曝光采样数，官方在 [Studio field guide](https://github.com/Leonxlnx/cinetic/blob/main/docs/studio.md) 中建议快速验证时设为 1，需要观察运动模糊时再调高。

当你想把它改成自己的产品逻辑，可以照着 [Jump 示例](https://github.com/Leonxlnx/cinetic/blob/main/examples/jump/ink.py) 的思路做最小修改：把墨水颜色常量从 `Cobalt` 换成 `Coral`，先渲一张静帧确认色板，再渲整段跳跃散墨的动画。一次只动一个变量，是判断“问题出在字体还是出在动效参数”的最快办法。

## 组合实战：用波形对齐台词，再量出拖沓段落

一句话口播配字幕，手工对时间轴既慢又容易在改稿后全部错位。Studio 3.1 把这一步放进了技能目录自带的 `assets/phrasing.html`：直接用浏览器打开它，载入你的录音，用 `|` 把一句台词拆成若干词组，再拖动各组到波形上的对应起点。改完点 **Copy Python** 能拿到可继续编辑的文字动画代码，点 **Save HTML** 则会导出一个 2.5 秒、文字遮罩已烘焙进去的独立 HTML 镜头。

这里有个工程细节容易忽略：Save HTML 保存的是无声镜头。官方文档说明它可以直接送进 Canvas 渲染器逐帧合成，但配音要单独混音，不能指望导出的 HTML 自带音轨。当你想让某个时间点的重音与画面动作对齐时，可以在 Phrasing 里先把不同起点存成两版，在输入框外按 A 键对比同一时刻的差异。

画面节奏的问题则交给 `fx_preview.py` 和 `tempo.py`。`fx_preview.py` 能在浏览器里播放九种特效测试板，或者输出表格图与 MP4；`tempo.py` 吃进去的是你的粗剪视频，输出一份节奏 JSON。它找出视觉活动偏低的窗口和一段形成反差的对照片段，供剪辑者决定是否剪掉停顿：

```bash
python skills/cinetic-studio/scripts/fx_preview.py --html out/moves.html
python skills/cinetic-studio/scripts/fx_preview.py --sheet out/FX.png --movie out/FX.mp4
python skills/cinetic-studio/scripts/tempo.py out/FX.mp4 --out out/pace.json --tail 1
```

节奏数据只测量“画面动了多少”，不替人决定哪里该留白。一段安静的停顿可能是为了让观众读完一行关键文案，删与不删应当由你结合对照播放来定。

## 常见报错与排查（FAQ）

**FAQ 1：运行 `graphic_study.py` 出图正常，加 `--movie` 后失败。**
联系表 PNG 只需要 NumPy、skia-python 和 uharfbuzz，而 MP4 输出额外依赖带 libx264 的 FFmpeg。先在终端确认 `ffmpeg` 可用且编码器列表包含 libx264；只用浏览器看 `studies.html` 或 `phrasing.html` 的话，根本不会走到这一步。

**FAQ 2：字体加载失败，或者 `p` 字母的封闭字碗渲染变形。**
脚本的 `--font` 参数接收的是本地字体文件路径，不是系统字体家族名。`launch_study.py` 的 Threadway 示例对字形还有具体要求：官方建议选 `p` 和 `P` 只有一个封闭字碗的字体，换字重或换字体后先跑 `--sheet` 检查排版是否依然装得下原来的对话。

**FAQ 3：跑完 `fx_preview.py` 找不到 `moves.html` 或 `out/` 目录。**
README 示例默认把输出写进 `out/moves.html`，而 field guide 里的部分示例直接写当前目录的 `moves.html`。排查时以你命令行里实际传入的 `--html`、`--sheet`、`--movie` 路径为准，并先 `mkdir -p out` 建好输出目录再执行。

**FAQ 4：无头浏览器渲染一半崩溃或系统卡死。**
这是 Cinetic 2 Remotion 路径的典型显卡加速问题。加 `CINETIC_GL=swangle` 切到 CPU，保持预览默认的半尺寸渲染，长片按帧区间切开分别渲染后用 `mux` 合并，必要时调低 `CINETIC_CONCURRENCY`（默认 2）。

## 适用边界与许可红线

cinetic 不是输入一句话就交付不可变营销大片的云端黑盒，它更像给编码代理配的一套导演工作台。它的设计目标是用短促、可验证的镜头承载一个核心判断，而不是把所有产品卖点塞进两分钟幻灯片。如果你需要的是固定企业 VI 模板下零代码改字的批量化产线，它的开放工程路线反而比纯模板工具更费调整时间。

许可上有三件事必须分开看：

- 技能本身的代码采用 MIT 许可证，但 README 明确声明官方发布片及其第三方素材与技能包分离，不能因为代码开源就直接把发布片素材拿来商用。
- Studio 声音目录链接到的录音各自遵循原授权条款。选音乐或音效前要看单条录音的许可，并在片尾加上要求的 credits；Remotion 套件里可用 `node scripts/sfx.mjs credits > CREDITS.md` 生成清单。
- 旧版套件依赖 Remotion 引擎。按官方 [setup 文档](https://github.com/Leonxlnx/cinetic/blob/main/docs/setup.md) 说明，Remotion 对个人以及不超过 3 人的公司免费，更大规模的公司需要单独购买 Remotion 公司许可证。

## 自测与下一步进阶

动手之后，可以用下面三个问题检查自己是否真正掌握了这套工作流：

1. 当 `--sheet` 渲染正常但 `--movie` 失败时，你能否不看源码就说出最该先查的外部依赖？（提示：区分 Python 排版库与 FFmpeg 编码器。）
2. 把 `launch_study.py` 的 `--samples` 从 1 调到更高后，画面哪一部分会变化，为什么预览阶段反而推荐先用 1？
3. 在 `studies.html` 里按数字键 1 到 4 切换 Palette、Time zones、Undo 和 Stagger 四个交互实验，打开 Type only 或 Artwork only，看单层元素是否还能独立表达意思。

想继续深入，有两条很实在的下一步路线。一是做发行质量自检：在仓库根目录运行 `python evals/studio.py`，它会在隔离副本上测试合成器、文字、音频对比、编码与导出审片流程；加 `--pack cinetic-studio.zip` 还能把测试过的目录打包到新路径。二是拆读官方成片工程：从 `examples/launch` 的编辑图与声音提示入手，对照 [README](https://github.com/Leonxlnx/cinetic) 提供的 3.1 发布片工程压缩包（`Cinetic-3.1-Source.zip`），看十个章节如何在独立的人声、配乐与音效轨之间交接，再尝试把你自己的 20 秒产品简报交给代理完整走一遍。

## 参考资料

- [Leonxlnx/cinetic 仓库主页](https://github.com/Leonxlnx/cinetic)
- [Cinetic Studio 技能定义 SKILL.md](https://github.com/Leonxlnx/cinetic/blob/main/skills/cinetic-studio/SKILL.md)
- [Studio field guide：docs/studio.md](https://github.com/Leonxlnx/cinetic/blob/main/docs/studio.md)
- [Cinetic 2 Remotion setup：docs/setup.md](https://github.com/Leonxlnx/cinetic/blob/main/docs/setup.md)
- [版本变更记录 CHANGELOG.md](https://github.com/Leonxlnx/cinetic/blob/main/CHANGELOG.md)
