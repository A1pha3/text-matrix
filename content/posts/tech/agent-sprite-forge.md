---
title: "agent-sprite-forge：用质检管线把 AI 绘图收敛成 2D 游戏素材"
date: "2026-12-30T02:59:37+08:00"
slug: "agent-sprite-forge"
github_repo: "0x0funky/agent-sprite-forge"
github_repo_id: "R_kgDOSK6S5Q"
source_key: "gh:0x0funky/agent-sprite-forge"
description: "agent-sprite-forge 是一组面向编程智能体的 2D 游戏美术技能包，靠主图审批、像素网格对齐、调色板锁定与逐帧质检收敛模型输出，能导出 Godot 与地图数据，适合独立游戏开发者。"
draft: false
categories: ["技术笔记"]
topics: ["ai-agent"]
tags: ["像素精灵", "游戏美术", "Claude Code", "Codex", "Agent Skills"]
---

直接让图像模型画一套角色动作，最常见的结局是：单张海报很惊艳，连成动画就换脸、掉色、脚底打滑，切进引擎还要人工抠背景、对齐画布。agent-sprite-forge 的核心价值不是又写了一套绘图提示词，而是把模型出图夹进一条可测量、可局部重画的素材管线，先锁定一张主图，再把动作、呼吸、转向和地图拆成有契约的产物。

它本身就是一组给编程智能体使用的技能包，不需要额外订阅新的绘图服务：本地已登录的 Codex、Grok 或 Antigravity CLI 可以直接出图，Claude Code 负责指挥与验收，也可以配置 OpenAI、Gemini、xAI、BytePlus、fal.ai 的 API 密钥。对独立开发者来说，它真正省掉的是逐帧修边、对网格和写引擎导入配置的体力活。

## 目录

- [核心判断：把随机出图变成可局部重画的工序](#核心判断把随机出图变成可局部重画的工序)
- [动作从哪来：三条路线与官方对比数据的边界](#动作从哪来三条路线与官方对比数据的边界)
- [地图不是一张背景图，而是带数据的层](#地图不是一张背景图而是带数据的层)
- [最小上手示例：安装、自检与第一条提示词](#最小上手示例安装自检与第一条提示词)
- [常见坑与错误排查：先看退出码和版本](#常见坑与错误排查先看退出码和版本)
- [适用边界：什么必须留给人眼](#适用边界什么必须留给人眼)
- [自测与下一步深入方向](#自测与下一步深入方向)
- [参考资料](#参考资料)

## 项目速览

| 项目信息 | 内容 |
| --- | --- |
| 仓库 | [0x0funky/agent-sprite-forge](https://github.com/0x0funky/agent-sprite-forge) |
| Stars / Forks | 12,717 / 1,055（2026-12-30 核对） |
| 主要语言 | Python |
| 许可证 | MIT License |
| 最新 Release | v1.2.0（2026-12-29） |
| 最近代码提交 | 2026-12-29（分支 `main`） |
| 热度来源 | daily 第 1 名、weekly 第 4 名、monthly 第 23 名 |
| 官方定位 | Agent skills that turn a request into 2D game art: characters, moves, maps, and now whole games you can play in the browser. |

## 核心判断：把随机出图变成可局部重画的工序

2D 游戏素材的难点从来不在单张立绘，而在一致性：同一个角色在待机、奔跑、受击时要保持体型、配色和脚底基准线，像素风还要求所有帧落在同一张像素网格上。普通文生图一次给一整张结果，哪里不对往往只能整张重 roll，角色特征跟着一起漂。

agent-sprite-forge（简称 ASF）的设计目标就是把这件事拆成四步：你说需求并补充缺失信息，智能体规划尺寸、视角与动作；模型画第一张主图并由你点头批准；Python 工具链测量和修补背景、像素网格、尺寸、配色、节拍与脚部滑动；最后按引擎格式落盘。它的原则在 [工具与安装说明](https://github.com/0x0funky/agent-sprite-forge/blob/main/docs/tools.md) 里写得很清楚——工具只重画坏掉的那张图，而不是推翻整组资产。

整条流水线由五个技能目录协作完成。`generate2dmedia` 负责统一路由图像与视频生成请求，`generate2dsprite` 管主图和单张精灵加工，`video2dsprite` 管从视频或单图派生动作集，`generate2dmap` 管地图，`codeart2d` 则是代码直绘像素、矢量与特效的兜底路线。理解这五个角色的分工，比背提示词模板更重要。

## 动作从哪来：三条路线与官方对比数据的边界

ASF 早期所有动作都要先有一段视频片段，从 `v1.1.0` 开始分成了三条路线，对应不同的画质和成本取舍。第一条仍是视频路线：主图先生成动作视频，再用 `prepare_i2v_input.py` 和 `register_clip.py` 做构造式配准——把输入按记录的变换摆好，输出用逆变换还原回去，随后软抠像、循环测量（`gait_loop.py`）、重定节拍（`retime.py`）并打包透明通道素材。

第二条是无视频的关键帧路线，对应 [`docs/moves-things-directions.md`](https://github.com/0x0funky/agent-sprite-forge/blob/main/docs/moves-things-directions.md) 和 `painted_motion.py`：让图像模型直接设计起势、关键姿势和收势，再回到角色自身的像素点上重画干净，并补齐中间帧。它避开了视频压缩把锐利像素点涂抹开的损耗。`v1.2.0` 新加的 `living_idle.py` 则专门解决站立待机的死板问题，只重画身体呼吸，头脚保持原精灵的点不动，松散发尾与衣摆稍后跟随、眨眼单独处理（其指南见 [living-idle.md](https://github.com/0x0funky/agent-sprite-forge/blob/main/skills/generate2dsprite/references/living-idle.md)）。`pixel_motion.py` 与 `key_poses.py` 则负责把视频帧或姿势重新读回像素晶格和锁定调色板。

官方在 README 与 [`docs/which-ai.md`](https://github.com/0x0funky/agent-sprite-forge/blob/main/docs/which-ai.md) 里给过同一道「飞踢加奔跑」题目在不同 AI 组合下的用时，属于官方自报的单次对照，不是排名：

| 使用的模型组合 | 官方自报产出与耗时 | 角色分工与备注 |
| --- | --- | --- |
| 仅 Codex | 6 张图，13 分钟 | 自己指挥、自己画图 |
| 仅 Grok | 3 段视频，22 分钟 | 自己指挥，用视频模型驱动动作 |
| Claude Code + Codex | 12 张图，101 分钟 | Claude 指挥但自身不出图，全部交给 Codex 画 |
| Claude Code + Codex + Grok | 13 张图和 2 段视频，65 分钟 | 官方偏好组合：Grok 出运动参考，Codex 逐张重画，Claude 验收 |
| Antigravity | 2 张图，23 分钟 | 随后触发图像额度上限 |

读这组数字要同时带上作者声明的测试边界：每种组合只跑了一次，舞台、木桩、灯光、打击特效和慢动作都是作者后期加的。它能说明「多模型接力未必更省时间，Claude Code 单独指挥且没有 Grok 时迭代轮次会明显拉长」，但不能推出普遍的性能排名。Grok 单独出整套动作的路线在 `v1.1.1` 补进了指南，只用文字描述跳跃和砸地动作时改哪几句提示词，降低废片率。

## 地图不是一张背景图，而是带数据的层

很多 AI 画地图工具只给你一张漂亮俯视图，角色走上去要么穿墙，要么被树挡住时图层关系错乱。ASF 的 `generate2dmap` 把地图拆成数据与图层：先画无遮挡地面底图（ground-only base）和完整陈设参考图，再提取带锚点、占地脚印和去溢色的透明道具包（`extract_prop_pack.py` 输出 `prop_pack.v2`），最后按地面线对道具做前后排序预览（`compose_layered_preview.py`）。

碰撞、可达性和传送出口不来自对图片的猜测，而来自结构化数据：`map_bundle.py` 与 `map_nav.py` 校验 `map_bundle.v2`，单文件 HTML 预览里的 JavaScript 碰撞逻辑与 `map_nav` 保持镜像一致。导出目标里，Tiled 1.10 标注了重渲染验证，Godot 4.3+ 与 LDtk 1.5.3 可用，其中 LDtk 明确只做了关卡解析验证（parse level only），细节见 [`docs/maps.md`](https://github.com/0x0funky/agent-sprite-forge/blob/main/docs/maps.md)。

在更复杂的可玩原型上，HD-2D 战斗和带真实纵深的横版关卡依赖 Blender 4.2 或更新版本渲染舞台与拍摄，最后打包成一个可在浏览器玩的 HTML 文件；纯走路的活地图则由 `top_down.py` 处理风、水面和灯光等环境动态。作者演示用的游戏 HUNDRED BONES 里，断臂、换招和锻造逻辑都跑在这套管线上，但要注意作者自己强调的边界：这些可玩页面是网页原型而不是引擎工程，只在 Windows 一台机器的 Chrome 和 Edge 上试过。可玩原型的制作说明集中在 [`docs/playable-games.md`](https://github.com/0x0funky/agent-sprite-forge/blob/main/docs/playable-games.md)。

## 最小上手示例：安装、自检与第一条提示词

前置环境是 Python 3.10 或更新版本，依赖只有 `numpy>=1.26`、`Pillow>=10.1` 和 `scipy>=1.11` 三项（多数纯处理工具没有 scipy 也能跑，但可玩页面、关键姿势、可破坏部件、文字动作、旋转物件和八方向需要它）。涉及视频拆帧、WebM 透明通道与 MP4 封装时，`PATH` 上必须有带 libvpx-vp9 和 libx264 的 ffmpeg 5.1 或更新版本。

在 Codex、Grok 或 Antigravity 下，官方推荐的克隆安装方式如下（以 Codex 为例，另外两个分别换成 `--host grok` 和 `--host agents`）：

```bash
git clone https://github.com/0x0funky/agent-sprite-forge.git
cd agent-sprite-forge
python -m pip install -r requirements.txt
python tools/install_skills.py --apply --host codex
python tools/install_skills.py --check --host codex
```

如果你用 Claude Code，可以直接走插件市场安装，加 `--sparse` 的好处是只检出插件清单和技能目录，不把仓库里几十兆的展示图片和视频拉下来：

```bash
claude plugin marketplace add 0x0funky/agent-sprite-forge --sparse .claude-plugin skills
claude plugin install agent-sprite-forge@agent-sprite-forge
python -m pip install "numpy>=1.26" "Pillow>=10.1" "scipy>=1.11"
```

`tools/install_skills.py --apply` 会先备份已安装副本、写入 sha256 清单，之后用 `--check` 可以检查本地技能是否被改漂移。Antigravity 用户还可以用 `--dest <项目路径>/.agents/skills` 只装进单个项目。无论哪种方式，装完都要新开一个智能体会话，技能才会被加载。第一条提示词可以直接按 README 的模板改括号：

```text
Use $generate2dsprite to make a master still of [角色设定] for a 2D [横版动作] game, side view, facing
right. Show me three takes. Then use $video2dsprite to turn the one I approve into idle, run,
attack and hurt, and export it for Godot.
```

脚本层的接口契约也很统一：所有工具都从项目根目录以 `python` 加上技能目录下的脚本路径调用（形如 `scripts/<工具名>.py`），自带 `--help`，每次写新的输出文件夹而从不覆盖旧目录，结束时只打印一行 JSON。退出码 `0` 为正常，`1` 为失败，`3` 表示当前生成请求没有可用路线（例如没配 API 密钥、本地 CLI 也没登录），`4` 表示已经产出了结果但质检没过、留给你检查。理解 `3` 和 `4` 的区别，能避免把「没配密钥」和「图没画合格」混为一谈。

## 常见坑与错误排查：先看退出码和版本

如果你在 Windows PowerShell 或跨平台协作里遇到工具静默出错，先核对仓库版本。`v1.1.3` 一次性修了八个由用户反馈的实际问题，这些问题在旧版里都真实存在过：

- 切出来的十六帧顺序变成第 1、第 10、第 11、第 2 张：原因是文件名字符串排序没做自然序处理（第 10 帧排到了第 9 帧前面），影响审片、循环、节拍和导出。升级到 `v1.1.3` 及以上版本即可修复（对应 issue #27）。
- 局部修图像素外溢或工具中断：旧版修补图片可能改动其它像素点，读 JPEG 时还可能直接停下；`pixel_edit.py` 现在固定写出 PNG 并只动目标格（#28）。Windows PowerShell 5.1 保存的带字节序标记（BOM）的修改清单读不了的问题也在 #30 一并修复。
- 尺寸适配或边缘判定莫名报错：地面线对齐窗口超出画面范围的问题已在 #29 修复；如果你同时用了 `--reject-edge-touch` 和 `--allow-source-edge-touch`，旧版两者优先级不对，#10 已纠正。`pixel_reduce.py --upscale` 重名覆盖两张输出的隐患也在 #23 修掉。

第二类常见困惑是「明明登录了模型却报没有路线」或「出了结果但命令报错退出」。先运行 `python "<技能目录>/scripts/forge_doctor.py"` 看当前配置的密钥（只显示有无）和路由顺序；退出码为 `3` 时补 API 密钥或检查本地 Codex、Grok CLI 登录状态。退出码为 `4` 时不要反复重新生成烧额度，去它新建的那个输出目录看随附的质检（QA）报告——因为工具从不覆盖旧目录，每次产物的路径都要从打印的那行 JSON 里读。涉及 Claude Code 更新仓库版技能时，更新插件后同样要重开会话；手动克隆安装的用户则拉取代码后重跑 `install_skills.py --apply`。

## 适用边界：什么必须留给人眼

README 把三条限制写得相当坦率。第一，手部和脸部细节工具判不了，必须自己看——`painted_motion.py hands` 能辅助检查手部描述，但不能替代人眼对五官和手指数的验收。第二，`codeart2d` 是明确请求或最后的兜底方案，不应指望纯代码画出的像素精灵天然具备绘画模型的表现力。

第三，引擎与授权边界要看清。`export_engine.py` 生成的 Aseprite JSON 和 Godot SpriteFrames、AnimatedSprite3D 中，README 工具表明确标注了部分 Godot 导入尚未验证（imports not yet verified），进工程后要手动核对贴图与帧率；LDtk 导出也只验证了关卡解析。授权方面，仓库本体是 MIT 许可，但只覆盖仓库里的代码和文档，你用模型生成的图片和视频受对应模型服务商条款约束，也不要用提示词去临摹不属于你的角色。

另外，像素特效路线会调用第三方开源项目 pixelfx（需要自己单独克隆，不随仓库捆绑）。每次渲染都会生成一份 `CREDITS.txt`，你必须把它随帧保留并在游戏里给 pixelfx 及其上游素材署名，完整条款见 [`THIRD_PARTY_NOTICES.md`](https://github.com/0x0funky/agent-sprite-forge/blob/main/THIRD_PARTY_NOTICES.md)。更完整的已验证与未验证清单维护在 [`docs/known-limitations.md`](https://github.com/0x0funky/agent-sprite-forge/blob/main/docs/known-limitations.md) 中。

## 自测与下一步深入方向

动手跑通后，可以用下面三个点检查自己是不是真的理解了这条管线：

1. 只装技能目录里的 `generate2dsprite` 而不带其它四个目录，会发生什么？为什么？
2. 故意不登录任何本地 CLI 也不配 API 密钥运行生成命令，确认返回的退出码和单行 JSON 内容，判断它是 `3` 还是 `4`。
3. 找一张带水平拉条的 AI 精灵表格图，先用 `sheet_qc.py spill` 检查跨格溢出再切片，对比直接切片和先配准后切片的成品帧差异。

想继续往深处走，下一步建议直接读仓库里的三个共享模块：`shared/forge_pixelgrid.py`（整数像素网格缩减）、`shared/forge_palette.py`（OKLab 调色板与锁色）和 `shared/forge_matte.py`（软抠像与边缘去溢色）。如果把 ASF 接进自己的生产流程，优先研究 `export_engine.py` 与 `engine_export.py` 的产物契约（`animation.json` 3.0 的节拍、事件和命中停顿字段），再按你自己的引擎帧动画格式决定是直接用现成导出器还是写一层薄适配。

## 参考资料

- [agent-sprite-forge 仓库主页](https://github.com/0x0funky/agent-sprite-forge)
- [安装、技能与工具清单（docs/tools.md）](https://github.com/0x0funky/agent-sprite-forge/blob/main/docs/tools.md)
- [不同模型组合对照（docs/which-ai.md）](https://github.com/0x0funky/agent-sprite-forge/blob/main/docs/which-ai.md)
- [地图机制与导出说明（docs/maps.md）](https://github.com/0x0funky/agent-sprite-forge/blob/main/docs/maps.md)
- [已知限制说明（docs/known-limitations.md）](https://github.com/0x0funky/agent-sprite-forge/blob/main/docs/known-limitations.md)
