---
title: "nv-uefi-unlocker：把显卡出厂阉割变成每次开机重放的易失补丁"
date: "2027-01-02T23:23:53+08:00"
slug: "nv-uefi-unlocker"
github_repo: "physicsdolphin/nv-uefi-unlocker"
github_repo_id: "R_kgDOVXjgVA"
source_key: "gh:physicsdolphin/nv-uefi-unlocker"
description: "基于 UEFI 预驱动的 NVIDIA 显卡解锁工具，在驱动加载前重放易失熔丝补丁，解除张量半速限制并回收被屏蔽的 TPC，不刷写 VBIOS，断电即复原，适合爱折腾的玩家。"
draft: false
categories: ["技术笔记"]
tags: ["NVIDIA", "UEFI", "Rust", "Tensor Core", "GPU 解锁"]
---

同一颗 GPU 芯片，出厂时被熔丝切成三六九等：Tensor 阵列半速运行、部分 TPC 整组屏蔽，这些刀法过去只能靠刷改版 VBIOS 去赌。nv-uefi-unlocker 给出另一条路——它是一个 Rust 写成的 UEFI 预驱动程序，在操作系统驱动加载之前，把解除限制的寄存器写序列重放一遍，让驱动睁眼看到的是一张已经复原完整算力的卡。

它的全部状态都是易失的：不烧 OTP、不写 flash，断电即回到出厂形态。这个约束既是安全边界，也定义了它的工程主线——每次引导都要完整重放、逐项读回验证，任何一步不符就整体回滚。兼容面覆盖 GTX 16 与 RTX 20/30/40，Pascal 也已实测开核，项目此刻正排在 GitHub Trending 日榜前列。

## 目录

- [它解开的是哪两道锁](#它解开的是哪两道锁)
- [为什么选 UEFI 预驱动这个时机](#为什么选-uefi-预驱动这个时机)
- [易失设计是约束，也是安全边界](#易失设计是约束也是安全边界)
- [各代显卡的能力边界](#各代显卡的能力边界)
- [从 U 盘到桌面：一条最小路径](#从-u-盘到桌面一条最小路径)
- [Pascal 与 40 系：两条不同的车道](#pascal-与-40-系两条不同的车道)
- [常见报错与排查](#常见报错与排查)
- [自测与动手验证](#自测与动手验证)
- [深入源码的下一步](#深入源码的下一步)
- [参考资料](#参考资料)

## 项目速览

| 项目信息 | 内容 |
| --- | --- |
| 仓库 | [physicsdolphin/nv-uefi-unlocker](https://github.com/physicsdolphin/nv-uefi-unlocker) |
| Stars / Forks | 10,724 / 713（2027-01-02 核对） |
| 主要语言 | Rust |
| 许可证 | GNU General Public License v2.0 |
| 最新 Release | v2.2.1（2026-12-07） |
| 最近代码提交 | 2027-01-02（分支 `main`） |
| 热度来源 | daily 第 1 名 |
| 官方定位 | UEFI pre-driver NVIDIA GPU unlocker ( SS+rebar+GPC/TPC etc.) for Windows Linux Hackintosh and all EFI-bootable system (Rust): SEC2 scrubber -> FWSEC/WPR2 -> signed Booter -> general-purpose arbitrary-PLM-attack falcgen-payload. Verified on most RTX 20 30 40 & GTX 16 10 Series. |

## 它解开的是哪两道锁

第一道锁是算力速率。20/30/40 系的 FEAT `SS0/SS1` 位把 FP16、BF16、TF32 的 FP32 累加张量路径压到出厂一半，40 系连 FP8 也一并钳制；16 系则是 `OPT_SM_SPEED_SELECT_*` 影子控制的算力选择。第二道锁是拓扑：整组 TPC、GPC 甚至 NVENC 被熔丝标记为 `[OFF]`，CUDA 核心数直接少一截。README 特别说明，FP16（累加）、INT8/INT16/INT32/FP32/FP64 本来就是全速，不在解锁范围——它修的是被砍掉的，不是本来就有的。

为什么值得区分这两类？因为它们的可回收性完全不同：速率位写回即可生效，而拓扑锁后面站着真实的晶圆缺陷分级——开核只回收健康的 `[OFF]` 单元，工厂标记 `[DEF]`（缺陷）的单元一律保留关闭。文档写得很直白：强开 `[DEF]` 会导致驱动崩溃或非法地址错误。

## 为什么选 UEFI 预驱动这个时机

解锁动作发生在引导链最前端：loader 是一个以 `x86_64-unknown-uefi` 为目标三元组编译的 EFI 应用，从 U 盘启动后先于 Windows、Linux 或任何系统的驱动执行。等专有驱动枚举设备时，它读到的熔丝影子已经是解开后的状态，于是把这张卡当作满血版本使用，随后 loader 链式引导进真正的操作系统。

选这个时机是取舍的结果。在系统内改，要面对驱动占用、电源状态和热插拔的一堆变数；在引导前改，环境足够干净，写完读回、确认无误再交棒。代价是每次开机都要重做一遍——这正是下一节的易失设计。

## 易失设计是约束，也是安全边界

所有解锁状态都不落盘：断电即复原，重启后由 loader 重放。这带来两个直接推论。其一，永远不需要恢复工具，出问题的兜底动作就是断电重开；其二，不刷 VBIOS 意味着没有变砖风险，这也是它敢把开放 Issue 当作实验记录板公开运营的底气。

工程克制最集中的体现是熔丝控制器纪律。`FUSECTRL` 的 `CMD_WRITE=2` 会永久烧写 OTP，与只读重感应的 `SENSE_CTRL=3` 仅一位之差，因此 Pascal 车道只允许向它写三个值：`0x04000000`、`0x04000003` 和 `0x00000000`，其余熔丝寄存器一律禁止写入。这条规则在构建期、镜像复解码和重放钩子三层独立强制——把不能失手变成失不了手。

还有一个容易踩的细节：S3 睡眠恢复不经过 loader，`tpc_unlock`、`gpc_unlock` 与 ReBAR 等拓扑改动在唤醒后会回到关闭状态。文档给出的用法是改用 S4 休眠或冷启动。

## 各代显卡的能力边界

能力矩阵是选卡的第一步。不同代际能开的锁不一样，逐卡细节以 docs/compatibility.md 为准，边界如下：

| 系列 | 张量半速解除 | TPC / GPC 开核 | ReBAR / 大 BAR1 |
| --- | --- | --- | --- |
| GTX 16（TU116/TU117） | 清 `OPT_SM_SPEED_SELECT_*` 影子 | `tpc_unlock` 回收健康 `[OFF]` TPC | loader XVE pair |
| RTX 20（TU10x） | FEAT `SS0/SS1`，最高约 2 倍 | `tpc_unlock`；支持 FLR 的卡可整 GPC 两段式 | BAR1 可扩至 64 GiB |
| RTX 30（GA10x） | FEAT `SS0/SS1` | 暂无法回收，现场读回为 `ResenseBlocked` | 原生 ReBAR，可扩窗 |
| RTX 40（AD10x） | FEAT `SS0/SS1`（含 FP8） | 仅 plain `[REC]` 切口走 OVR 复活 | 原生 ReBAR |
| Pascal（GP10x） | 不适用，无速率钳制 | 系统内 `--pascal-unlock` 已实测 | 无 ReBAR |

最出圈的案例是那块挂着 GTX 1650 名字的 TU106：v2.3.0-rc7 把整组 GPC0 与额外 TPC 全部复活，14 SM 变 36 SM（CUDA 核心 +157%），随 SM 恢复的还有整片 Tensor 阵列与 RT core——消费级 GTX 卡第一次摸到完整的 RTX 硬件能力（Issue #449 的实测记录）。

## 从 U 盘到桌面：一条最小路径

仓库把部署流程单独写成了 AGENTS.deploy.md，官方的建议是直接把这份指南交给你的编码代理，让它替你完成制盘与配置；手动路线则是克隆仓库、按 Wiki 的 GPU-Lookup 查自己的卡型，再按 FAQ 处理 USB 文件放置与 Secure Boot。

```bash
git clone https://github.com/physicsdolphin/nv-uefi-unlocker.git
cd nv-uefi-unlocker
# 部署指南与常见问题都在仓库内：
# AGENTS.deploy.md · docs/faq.md · docs/compatibility.md
```

`tx.ini` 是 loader 的配置入口。v2.3.0-rc8 的实机复测配置给了 ReBAR 自动化一个示例，路由选择与窗口扩缩全部交给自动回退：

```toml
# 取自 v2.3.0-rc8 发布说明的 TU106 实机复测配置
rebar = auto
rebar_route = auto
rebar_realloc = auto
acpi_widen = auto
```

收益预期要说清楚。README 的口径是官方自报：FP16/BF16/TF32 张量吞吐最高约 2.6 倍、FP8 最高约 1.9 倍、图像与视频生成提速 14%–75%、DirectML 推理算子最高 +94%，而 LLM 推理 prefill 最高 +19%、decode 只有 +5%——增益受功耗墙与精度路径制约，生成式负载的体感差异远大于 LLM。README 收录的同卡 A/B 记录里，RTX 2080 Ti 的 FP16 从 58.70 涨到 94.97 TFLOPS（+62%，300 W 墙、GSP 开启），是逐卡数据里条件标注最完整的一个点。

## Pascal 与 40 系：两条不同的车道

Pascal 没有 Turing 之后的 GSP/PLM 体系，走的是系统内易失覆盖：先做 Row 0/1 zero-sense 清掉覆盖门控，再把补丁后的 DEVINIT 脚本交给 PMU 执行，驱动重载可保留，断电复原。实机结果包括 GTX 1080 Ti 从 28 SM 开到 30 SM、Quadro P4000 从 14 SM 到 20 SM 并找回第二组 NVENC，8 卡 10 系服务器有 30/30 的批量记录。

```bash
# Windows：ssdiag 的 Pascal 车道（易失，重启或断电即复原）
ssdiag --pascal-unlock
# Linux：diag-unlock.py 孪生实现
diag-unlock.py --pascal-unlock
# 40 系 OVR 复活 plain [REC] 切口
ssdiag --ovr-race
```

两条车道都实行 allowlist 制度：设备 ID 与 `PMC_BOOT_0` 读出的 die 必须同时命中清单，新 SKU 要重新提取 ROM 并审计，不允许只改常量。40 系的 OVR 只能取消 plain `[REC]` 切口，`[OPT]`、`[DEF]` 与整 GPC 禁用不可回收——RTX 4050 从 20 SM 到 24 SM、4090 从 128 到 130，都是切口级别的增量。

## 常见报错与排查

几个高频报错在 README 与 Issue 里有现成答案。错误码 `0x89` 多为 staging 分配越界：RTX 2070 Super Max-Q 的案例是默认 staging 必失败，放置 `\tx-low-staging.txt` 标记文件后全链转绿；`0x91` 曾是 2080 Super 一代的拦路虎，修复链合入后同卡从 46 涨到 68 TFLOPS。TU106 版 GTX 1650 开核后在 legacy 驱动模式会报代码 43，目前需要 GSP 驱动模式——这不代表 Turing 全系都必须 GSP，同代 2070 的 legacy 路径已在系统内验证可用。戴尔魔改 RTX 3070 16GB 的前提是电源模式设为性能优先，否则黑屏。Pascal 侧，GP104 被整组熔丝关闭的 GPC 读回 `0xbadf20xx` 是 FLOORSWEPT（地板清扫）而非故障，strict 快照会把它记为不可校验槽位而不是报错。

排查的第一步永远是确认自己属于哪条车道：EFI loader 的事务对象只覆盖 Turing 之后的卡，Pascal 别去 U 盘里找答案，直接在系统内跑 `--pascal-unlock`。

## 自测与动手验证

三个判断题检验理解：其一，速率锁与拓扑锁的可回收性差异，根源是什么？其二，为什么 S3 唤醒后拓扑类解锁失效，而 S4 不会？其三，`FUSECTRL` 允许写入的三个值里，为什么唯独不能出现 `CMD_WRITE`？

动手部分建议从只读操作开始：先用 `ssdiag` 的只读扫描核对自家卡的熔丝与拓扑，再到 docs/compatibility.md 找同型号的实测记录，确认收益预期与功耗墙约束，最后才考虑制盘。任何一步读回不符，工具会整体回滚并在同一会话拒绝重试——这是设计使然，不是故障。

## 深入源码的下一步

代码结构按职责切得很干净：`loader/src` 是 EFI 应用主体，`tools/ssdiag` 是 Windows 侧诊断与 Pascal 实现，`tools/falcgen/src/bip3.rs` 是 BIP3 字节码的权威实现，`sim/` 提供离线仿真。想理解 Pascal 车道的全貌，从 docs/pascal-gp10x-unlock-architecture.md 读起最省力；工具箱按独立节奏发版，当前 ssdiag 已到 0.9.16。

版本节奏要留意：稳定版是 v2.2.1，主线在 v2.3.0-rc 预发布系列上快速迭代，追新前先读发布说明里的实机复测段落，再决定要不要跟着 rc 走。

## 参考资料

- [nv-uefi-unlocker 仓库主页](https://github.com/physicsdolphin/nv-uefi-unlocker)
- [常见问题 FAQ](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/main/docs/faq.md)
- [Pascal 易失开核架构总览](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/main/docs/pascal-gp10x-unlock-architecture.md)
- [Agent 部署指南](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/main/AGENTS.deploy.md)
- [Issue #449：TU106 版 GTX 1650 开核实测](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/449)
