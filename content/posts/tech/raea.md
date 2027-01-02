---
title: "raea：让编码代理用 TypeScript 在本地 GPU 渲染视频、动效与 3D"
date: "2027-01-02T23:23:54+08:00"
slug: "raea"
github_repo: "shinyobjectz/raea"
github_repo_id: "R_kgDOVOrBtQ"
source_key: "gh:shinyobjectz/raea"
description: "raea 是面向编码代理的本地渲染引擎，用 Solid 与 Three.js 把视频、动效与 3D 写成 TypeScript 场景，在你的 GPU 上完成渲染、光追与音频编排。"
draft: false
categories: ["技术笔记"]
topics: ["coding-agent"]
tags: ["TypeScript", "Three.js", "视频渲染", "AI 编码代理", "光线追踪"]
---

做一条广告最磨人的从来不是渲染，而是变体：换个开头、改个价格、换种尺寸，十二支片子就要把同样的活干十二遍。raea 的思路是把整个场景写成 TypeScript 代码，让编码代理去执行修改——它随安装自带 skill，也能通过 MCP 接进 Claude Code 或 Codex，你只需要对着画面说出要改什么。

引擎跑在你自己的 GPU 上，不依赖云端账号：Mac、Linux、Windows 各有一条安装脚本，视频渲染、光线追踪、音频与拟音全部本地完成。官方在 M5 Pro 上的自报基准里，十二支 4K 广告首渲 36.5 秒，改一个价格全量重渲只要 7.9 秒。

## 目录

- [它替你省掉的是哪种劳动](#它替你省掉的是哪种劳动)
- [安装与前置条件](#安装与前置条件)
- [最小示例：一个文件画完一支片](#最小示例一个文件画完一支片)
- [变体、缓存与可复现渲染](#变体缓存与可复现渲染)
- [光线追踪：先问能不能画](#光线追踪先问能不能画)
- [接上你的编码代理](#接上你的编码代理)
- [音频与拟音：一段乐谱驱动一部片](#音频与拟音一段乐谱驱动一部片)
- [常见问题与排查](#常见问题与排查)
- [自测与练习](#自测与练习)
- [适用边界与下一步](#适用边界与下一步)
- [参考资料](#参考资料)

## 项目速览

| 项目信息 | 内容 |
| --- | --- |
| 仓库 | [shinyobjectz/raea](https://github.com/shinyobjectz/raea) |
| Stars / Forks | 10,752 / 757（2027-01-02 核对） |
| 主要语言 | TypeScript |
| 许可证 | Other |
| 最新 Release | v0.3.3（2027-01-02） |
| 最近代码提交 | 2027-01-02（分支 `main`） |
| 热度来源 | daily 第 7 名、weekly 第 6 名 |
| 官方定位 | Render Anything Engine: tell your AI what to make. Videos, motion graphics, 3D and games in TypeScript, with Solid and Three.js, rendered on your own GPU. macOS, Linux and Windows. |

## 它替你省掉的是哪种劳动

战役类视频的本质是复读：同一批素材，不同的开头、报价与画幅。raea 把每个部分只渲染一次，在各变体间复用——官方基准说明里，一支 12,084 帧的战役它只画了 2,062 帧。对比数据同样是官方自报：同机型 M5 Pro 上，十二支 4K 广告 raea 用 36.5 秒，对照的两款工具分别是 12 分 8 秒与 14 分 22 秒。基准页写明了测量方法，也列出了这种优势不适用的场景，比如素材本就互不相同的单支片子。

它的设计目标因此很集中：把变体劳动变成代理可以执行的代码改动。这套机制的入口是一个命令行：引擎与命令都叫 `raea`，场景是普通文件，代理能读、能改、能执行，审批权留在你手里。

## 安装与前置条件

macOS（Apple 芯片）与 Linux（x86_64）一条脚本：

```sh
curl -fsSL https://raea.io/install | sh
```

Windows 10/11 在 PowerShell 里执行 `irm https://raea.io/install.ps1 | iex`。三个前置条件值得先记下：Linux 用系统 FFmpeg 与音频栈，缺了要 `sudo apt install ffmpeg libasound2t64 libpipewire-0.3-0`；NVIDIA 卡的设备节点默认对沙箱渲染可见，`RAEA_NVIDIA=0` 可在 Bubblewrap 里隐藏，托管工作区则要求显式 `RAEA_NVIDIA=1`；视频编码按 VAAPI 探测结果失败时依次回退 NVENC 与软编码，驱动与 Vulkan 库需要预先装好。Windows 安装包到 0.3.3 尚未签名，企业环境要先过安全合规这一关。

## 最小示例：一个文件画完一支片

README 的 flight.tsx 是最好的起点——一只戴飞行镜的黑猫，从护目镜到云层全部由这一个文件画出：

```tsx
const progress = roll === "off" ? 0 : ramp(frame, 14, 82);
const wide = sin(PI * progress) ** 2;
camera.position.set(0, 2.3, 12.8 + 10 * wide);
plane.rotateX(-2 * PI * easeInOut(progress));
```

`progress` 在第 14 到 82 帧之间从 0 走到 1，同一变量既控制机身滚转，也控制相机后拉，让两个动作严格同步。渲染与改参数各一条命令：

```sh
raea render flight.tsx flight.mp4 --in rays=on
raea render flight.tsx cruise.mp4 --in rays=on,roll=off
```

第二条在保留眨眼的同时关掉滚转——`--in` 选择变体，这正是它处理十二个版本的基本单位。改完代码想即时看效果，`raea page flight.tsx` 会在浏览器里随保存刷新。

## 变体、缓存与可复现渲染

`--in` 选一组因子组合，`--all` 把项目里全部组合与尺寸展开渲染；`--at` 直接抽单帧出 PNG，适合先验一帧再跑全片；`--no-cache` 跳过缓存做干净对比。中断的渲染重跑时会复用已完成的片断——至多两秒的段落存在工作区的 `.pieces` 目录里，输出文件名换了也不影响复用。

缓存是有条件的：同一段 3D 是否可复用，取决于场景、剪辑、选中的因子、CSV 值、身份数据与光追设置；导入文件与字体按路径、大小和修改时间参与判定，部分直接文件与环境读取会禁用复用。做基准对比或引入外部输入时，明确用 `--no-cache` 更稳妥。

视频导出默认留在 GPU 上：Mac 与 Intel 显卡的 Linux 从源素材到成片不出显存，其它系统走 FFmpeg，耗时会相应变长。想玩交互内容，把示例游戏存成 game.tsx 后 `raea play game.tsx` 即可在窗口里运行；`raea page flight.tsx site` 还能把场景构建成直接在浏览器播放的静态网站，交付物从视频文件扩展成了可部署的页面。

| 子命令 | 用途 |
| --- | --- |
| `raea render` | 渲染视频或单帧，支持 `--in`、`--all`、`--at` |
| `raea page` | 浏览器实时预览，随保存刷新 |
| `raea play` | 以窗口运行交互场景或游戏 |
| `raea check` | 渲染前校验光追兼容性，支持 JSON 输出 |
| `raea serve` | 在浏览器打开工作区协作视图 |
| `raea audio` / `raea foley` | 乐谱渲染与运动拟音 |
| `raea migrate` | 只读扫描 0.2 旧项目并报告迁移点 |

## 光线追踪：先问能不能画

`rays: true` 打开实时光追，反射、玻璃、软阴影都来自同一份 Slang 着色器源码（`sdk/rays/rays.slang`）：有硬件光追的芯片走 Metal 或 Vulkan，其余平台退到 WebGPU，再由随引擎分发的 Open Image Denoise 网络清噪——macOS 15 上它跑在神经引擎，NVIDIA 卡用矩阵单元。0.3.1 的官方自报数字：Windows RTX 4070 上，一部玻璃钟测试片的单帧耗时从 2.1 秒降到 0.07 秒。

光追有硬边界：场景里若有不兼容的物体或材质，`raea check scene.tsx --in rays=on --json` 会指出第一个受影响的帧、物体、材质与后端。处理办法只有换受支持材质或关掉 rays——换视频编码器救不了不支持的着色器，这是文档明确写死的结论。

## 接上你的编码代理

对接是两条命令的事：

```sh
claude mcp add raea -- raea mcp     # Claude Code
codex mcp add raea -- raea mcp      # Codex
```

装好后代理同时获得随引擎分发的 skill，知道怎么组合上面的子命令。README 给的任务样例很能说明分工：把这些素材剪成 15 秒广告配字幕，试三种开头，9:16 和 1:1 各出一版——挑选、拼接、命名这些确定性劳动交给代理，你看网格里并排的 24 个版本，指向画面写评论让它改。

`raea serve` 打开的工作区还有一套围绕审阅的设计：剪辑按台词走，引擎听得出谁在说哪句，代理挑的是句子而不是时间码，字幕跟着切点走；对画面暂停、圈点、写评论，代理回答的是改动前后的差异。这些反馈沉淀在同一份工程里，下一个变体直接受益。

## 音频与拟音：一段乐谱驱动一部片

0.3.2 起 Render Anything Audio 内置于 SDK：乐谱可以驱动影片、游戏或导出可编辑 MIDI，乐器来自 Tone.js，采样用 `sampleBank` 映射声部，自定义音色库用 `--library` 挂载。拟音按运动描述生成，0.3.3 把内置音效从 229 个扩到 769 个：

```sh
raea help score > score.tsx
raea audio score.tsx --out session --stems
raea render score.tsx score.mp4
raea foley --note "ceramic cup on a wooden counter" --takes 3 --out cups
```

四条命令跑完，`session/mix.wav` 是配乐混音，`cups/listen.html` 里试听三个拟音候选。全程本地执行，无需下载模型，也没有 Python 环境。

## 常见问题与排查

最大的版本断层在 0.2 与 0.3 之间：0.3 是彻底重写，不能运行 0.2 及更早的 React 项目。`raea migrate [FOLDER]` 用只读方式扫描旧素材、React 场景、命令与项目文件，退出码 0 表示无迁移点、1 表示有迁移工作、2 表示扫描出错；真要回退，安装脚本支持 `RAEA_VERSION=0.2.0`。桌面应用、手调 3D 部件、拖拽时间线、Bevy 插件与 Blender 联动等能力目前只在 0.2 分支，迁移前先盘点这些依赖。

渲染类问题先跑 `raea check`：光追不兼容会报得清清楚楚。输出异常则查 GPU 驱动与编码器——文档明确提示，GPU 驱动与硬件或 FFmpeg 编码器都会影响输出，跨机器比对要在相同硬件上解码帧逐帧看。

## 自测与练习

三个问题过一遍：`--in` 与 `--all` 的分工是什么，哪个会展开全部尺寸？光追不兼容时，换视频编码器为什么救不了？`raea migrate` 退出码为 1 时该做什么？

练习建议从 README 原例开始：保存 flight.tsx，渲染一次带 rays 的版本，再把红色机漆改成 `#6236ff` 重渲，观察 `raea page` 里的增量变化——同一支十秒广告在 0.3 上 2.1 秒渲完（官方自报，0.2 是 5.3 秒），试错的迭代成本足够低。

## 适用边界与下一步

raea 的甜区是结构化重复：战役、多版本、批量尺寸。单支完全手作的艺术片，复用优势帮不上忙；0.3 也自述仍属实验阶段，关键项目先留好 0.2 回退路径。许可证是 FSL-1.1-ALv2——除竞品外可自由使用，每个版本两年后自动转 Apache 2.0，商用集成前值得读一遍条款。

想读引擎内部，sdk/README.md 逐个目录讲了构成；本地开发用 Bun（要求 1.4.2 以上）加系统 FFmpeg，`bun run check` 一条命令跑完格式、类型与全部单元测试。

## 参考资料

- [raea 仓库主页](https://github.com/shinyobjectz/raea)
- [Render Anything 官网](https://renderanything.ai)
- [4K 渲染基准与测量方法（官方）](https://renderanything.ai/4k-render-benchmark)
- [flight.tsx 示例场景](https://github.com/shinyobjectz/raea/blob/main/.github/readme/flight.tsx)
- [SDK 结构说明](https://github.com/shinyobjectz/raea/blob/main/sdk/README.md)
