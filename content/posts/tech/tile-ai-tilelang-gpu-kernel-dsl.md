---
title: "TileLang：用 100 行 Python 写出接近手调 CUDA 的 GPU Kernel——多后端 Kernel DSL 的设计解剖"
date: "2026-10-02T03:23:27+08:00"
lastmod: "2026-12-14T02:00:00+08:00"
draft: false
slug: "tile-ai-tilelang-gpu-kernel-dsl"
github_repo: "tile-ai/tilelang"
source_key: "gh:tile-ai/tilelang"
description: "TileLang 是构建在 TVM 之上的 Pythonic GPU/CPU/NPU kernel 领域语言：用 T.copy/T.gemm 这类 tile 级原语描述分块计算，编译器负责 pipeline、warp specialization、TMA 等底层优化，从 CUDA/ROCm/Metal 到华为昇腾 950 一个语言全覆盖，DeepSeek MLA 等生产级 kernel 已在仓库里。"
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["GPU", "编译器", "Python"]
---

# TileLang：用 100 行 Python 写出接近手调 CUDA 的 GPU Kernel

> **目标读者**：推理引擎开发者、注意力 kernel 作者、在国产加速卡上做算法移植的工程师
> **文章形态**：DSL 设计拆解 / 上手路径
> **证据来源**：tile-ai/tilelang 仓库 README、官方文档站 tilelang.com、GitHub Releases API（2026-12-13 取证）；文中版本号、目标名与命令均对齐到当时的 v0.1.16

## 学习目标

读完这篇，你应该能回答四个问题：TileLang 凭什么卡在 Triton 和 CUDA C++ 之间；它的 tile 级原语和真实编译管线长什么样；为什么国产加速卡团队会把它当成统一入口；以及自己的场景值不值得现在押注。

一个前置提醒：这是仍在高速演进的项目，API 每个小版本都在动。文中代码按 v0.1.16 的写法给出，升级前请读兼容性说明。

## 目录

- [学习目标](#学习目标)
- [目录](#目录)
- [为什么需要一门 tile 级 DSL](#为什么需要一门-tile-级-dsl)
- [语言核心：tile 级原语一览](#语言核心tile-级原语一览)
- [编译管线与多后端：TileLang-X 的架构赌注](#编译管线与多后端tilelang-x-的架构赌注)
- [调参：从人肉到 autotuning](#调参从人肉到-autotuning)
- [谁该认真看它](#谁该认真看它)
- [常见错误排查](#常见错误排查)
- [常见问题 FAQ](#常见问题-faq)
- [边界与采用建议](#边界与采用建议)
- [自测题](#自测题)
- [进阶方向](#进阶方向)
- [参考资料](#参考资料)

## 为什么需要一门 tile 级 DSL

高性能 GPU kernel 开发长期困在一个三角里：

- **CUDA C++**：性能天花板最高，但开发效率极低——一个 FlashAttention 级别的实现动辄数千行，shared memory swizzle、pipeline 深度、warp 编排全靠人肉，且锁死 NVIDIA。
- **Triton**：易用性大幅提升，但抽象层级偏「块级匿名函数」，对 pipeline、内存层级（SMEM/TMEM/寄存器）的控制力有限，切到 AMD/国产卡仍要重写。
- **TVM 等自动调度器**：自动化程度高，但对 SOTA kernel（稀疏注意力、block-scaled MMA 这类）的搜索空间表达能力不够。

为什么「tile 级抽象 + 显式循环」是甜点区？因为性能可预期性来自两件事：**你决定循环结构，编译器决定降级细节**。全自动调度器省掉了前者，代价是搜索空间覆盖不了前沿算子；纯 CUDA 把两者都揽在身上，代价是代码量爆炸。TileLang 选中间——你仍然显式写循环，但操作单位是分块（tile）而不是单个线程，内存层级搬运（`T.copy`）、矩阵乘（`T.gemm`）、归约（`T.reduce_max` 等）都是一等公民，software pipeline、warp specialization、TMA 异步拷贝这些过去必须手写的优化交给编译器。

一句话概括卖点：**用约百行 Python 表达原本数千行 CUDA 的算法结构，同时保留对性能关键决策的显式控制**。仓库里的证据是 DeepSeek 的 FlashMLA / MLA 解码 kernel——官方文档专门有「Write High Performance FlashMLA with TileLang on Hopper」这一节，紧凑的 TileLang 实现对齐手写方案，同一套语义还能落到 AMD MI300X。

## 语言核心：tile 级原语一览

先看一个当前版本能直接跑的分块 GEMM（来自官方 `examples/gemm/example_gemm.py`，已按 v0.1.16 写法校准）：

```python
import torch
import tilelang
import tilelang.language as T

@tilelang.jit
def matmul(A, B, block_M, block_N, block_K,
           dtype=T.float16, accum_dtype=T.float32):
    M, N, K = T.const("M, N, K")
    A: T.Tensor((M, K), dtype)
    B: T.Tensor((K, N), dtype)
    C = T.empty((M, N), dtype)

    # 用 Kernel 上下文显式写出 grid 与线程数
    with T.Kernel(T.ceildiv(N, block_N), T.ceildiv(M, block_M), threads=128) as (bx, by):
        A_shared = T.alloc_shared((block_M, block_K), dtype)        # SMEM
        B_shared = T.alloc_shared((block_K, block_N), dtype)
        C_local  = T.alloc_fragment((block_M, block_N), accum_dtype) # 寄存器累加
        T.clear(C_local)
        for k in T.Pipelined(T.ceildiv(K, block_K), num_stages=3):
            T.copy(A[by * block_M, k * block_K], A_shared)
            T.copy(B[k * block_K, bx * block_N], B_shared)
            T.gemm(A_shared, B_shared, C_local)
        T.copy(C_local, C[by * block_M, bx * block_N])
    return C

kernel = matmul.compile(M=1024, N=1024, K=1024,
                        block_M=128, block_N=128, block_K=32)
a = torch.randn(1024, 1024, device="cuda", dtype=torch.float16)
b = torch.randn(1024, 1024, device="cuda", dtype=torch.float16)
torch.testing.assert_close(kernel(a, b), a @ b, rtol=1e-2, atol=1e-2)
print(kernel.get_kernel_source())   # 想看降级后的 CUDA 源码，就这一步
```

几个关键点：

- **`T.alloc_shared` / `T.alloc_fragment`**：内存层级（shared memory / 寄存器片段）显式声明。你知道每份数据住在哪，编译器不会给你意外。
- **`T.Kernel(...)` + `T.Pipelined(..., num_stages=3)`**：前者定义 grid/block 映射，后者把 pipeline 阶数作为可调参数暴露出来——这正是 autotuning 能搜索的维度。
- **`T.gemm`**：自动映射到当前硬件的矩阵指令——NVIDIA 上是 WMMA/MMA/TCGEN5，AMD 是 WMMA/MFMA，Apple 上是 simdgroup / Metal 4 cooperative tensor，昇腾上是其 SIMD/SIMT 通道。warp 划分策略由 `policy=` 控制，枚举值是 `GemmWarpPolicy.Square`（默认）、`FullRow`、`FullCol`。
- **`T.copy`**：在新架构上会自动升级为 TMA 异步传输，老架构退化为 cp.async / 普通拷贝。v0.1.15 起还支持自动的 role-based warp specialization，把 TMA load、MMA、TMA store 分给专门的 warp 组。

除了这几件套，原语面还覆盖 `T.gemm_sp`（2:4 结构稀疏）、`T.gemm_blockscaled`（block-scaled MMA，含 SM120 path）、`T.reduce_max/min/absmax`、`T.Parallel`（嵌套并行循环）、cluster 同步原语，以及直接内嵌 CUDA 源码的逃生舱 `T.CUDASourceCodeKernel`。表达能力对标的是 CUTLASS 级 kernel，不是玩具。

一个必须提醒的坑：上面代码用的是 `@tilelang.jit` + `T.Kernel` 这套当前 API。网上和旧笔记里常见的 `@T.prim_func` + `T.Parallel(..., "SSR")` 写法已经过时，照抄会直接报错。v0.1.13 移除了一批遗留 API，升级前务必读兼容性说明。

## 编译管线与多后端：TileLang-X 的架构赌注

TileLang 正在演进为多后端编译器（官方称 **TileLang-X**），核心是一个模块化的后端抽象：

| 后端 | Target | 状态 | 备注 |
|------|--------|------|------|
| NVIDIA CUDA | `cuda` | **Primary** | SM70 → SM120；v0.1.16 另加 `sm_103a` / `sm_107a` |
| AMD ROCm/HIP | `hip` | Supported | CDNA/RDNA，gfx942/gfx950；v0.1.16 加 gfx1200 FP16/BF16 WMMA |
| 华为昇腾 950 | `ascend` / `pto` | Supported | 2026-09-30 随 v0.1.15 落地；v0.1.16 增 PTO 后端与 `tvm_ffi` 执行 |
| Apple Metal | `metal` | Supported | M 系芯片；Metal 4 cooperative tensor GEMM（M5，2026-07-28） |
| LLVM CPU | `llvm` | Experimental | CPU 也能跑同一语言写的 kernel |
| CuTe DSL / WebGPU | `cutedsl` / `webgpu` | Experimental | CUTLASS CuTe 路线 / Web 运行时 |
| 昇腾 A2/A3、MetaX、摩尔线程、海光、TANG | `ascendc` / `maca` / `musa` / `hcu` / `tang` | Ecosystem | 独立仓库适配，走 MLIR/厂商栈 |

这张表说明一件事：**国产加速卡生态已经把它当成了「一次编写、各家适配」的统一入口**——摩尔线程 MUSA、海光 DCU、MetaX、昆仑芯系的 TANG 都有官方或社区适配仓库。对被供应链不确定性困扰的团队，这是比单卡峰值性能更现实的吸引力。默认 `auto` target 能自动探测 CUDA、HIP、Metal、Ascend 设备。

编译流程：Python 原语 → TVM 的 TIRX IR（2026-05-20 完成迁移）→ 各后端 CodeGen（2026-06 起收敛到 backend registry 统一调度）。配套工程设施在同期密集补齐：带 Python 源位置的编译诊断（2026-07-28）、逐 pass 的 IR 变化追踪（IR Lower Trace）、pass 可视化、pass 级计时、编译产物跨主机缓存——这些「编译器开发体验」工具的完备度，是判断 DSL 项目能否被生产采用的可靠信号。v0.1.16 还加了进程式并行编译 `par_compile(..., executor="process")` 与多根目录缓存查询。

## 调参：从人肉到 autotuning

显式循环结构留出了 autotuning 的空间：block 尺度、pipeline 阶数等参数可以作为搜索空间交给 `@tilelang.autotune`，v0.1.10 起就支持自动调优，后续版本补上了流水线并行编译与多 GPU 并行基准测试。

上手路径建议这样走：先装好环境验证版本——

```bash
pip install tilelang
python -c "import tilelang; print(tilelang.__version__)"
```

（wheel 需要 glibc 2.28 / Python ≥ 3.10；AMD 机器要先装 ROCm 版 PyTorch 再装 tilelang。）然后跑一遍官方 `examples/gemm/example_gemm.py`，用 `kernel.get_kernel_source()` 看降级出的 CUDA 源码，建立「原语 → 代码」的直觉。之后再做 TileLang Puzzles——十个递进难度的交互式练习。写复杂 kernel 时，TileLang LSP（2026-08-04 开源）提供 buffer 形状 / dtype / scope 的 inlay hint 和精确诊断，把「DSL 写起来盲」的抱怨堵回去。

## 谁该认真看它

1. **推理/训练引擎开发者**：注意力变体（FlashAttention、线性注意力、DeepSeek 稀疏 MLA、扩散语言模型的 block-causal attention）在 examples/ 里有大量可抄的生产级实现，且天然多卡厂移植。
2. **国产加速卡上的算法团队**：昇腾/MUSA/海光等生态适配意味着你不需要为每家硬件维护一份 C++ 分支。
3. **编译器方向的研究者**：tile 级 DSL + 多后端 registry 是一个干净的实验平台，TVM 算术分析器里已集成 Z3 符号推理。

## 常见错误排查

- **`@T.prim_func` 或 `T.Parallel(..., "SSR")` 报错**：旧 API，已移除。改用 `@tilelang.jit` + `T.Kernel(...)` + `T.Pipelined(...)`，见上面的示例。
- **`TILELANG_CACHE_DIR` 损坏后编译报 `ValueError`**：v0.1.16 起损坏的缓存条目不再静默忽略，直接清掉对应目录再跑。多机共享缓存时注意设成 SGID 组可读。
- **ROCm 上装完 tilelang 却检测不到 AMD 卡**：PyPI 默认是 CUDA 版 torch。先用 `pip install torch --index-url https://download.pytorch.org/whl/rocm7.0` 装 ROCm 版，再装 tilelang，并用 `determine_target()` 验证返回 `hip`。
- **CUDA target 不带架构被拒**：v0.1.16 起拒绝无架构的 CUDA target，显式写出 `arch="sm_90"` 之类。
- **编译慢得离谱**：先用 `get_kernel_source()` 确认降级结果，再考虑 `par_compile(..., executor="process")` 与缓存复用，别盲目加大 autotune 搜索空间。

## 常见问题 FAQ

**Q：TileLang 和 Triton 到底该怎么选？**
A：常规 GEMM/注意力、只跑 NVIDIA、追求快速落地，Triton 生态更成熟。要做稀疏注意力、block-scaled 低精度 MMA、跨 SM 协作，或者一套代码覆盖 CUDA/ROCm/昇腾/Metal，TileLang 的显式 tile 原语和多后端更合适。

**Q：它真的能跑到接近手写 CUDA 吗？**
A：仓库的 FlashMLA、SM120 block-scaled GEMM 等示例给出了可比的实现，但「接近」取决于算子、架构和调参投入，不能当成对所有 kernel 的承诺。生产采用前请在自己的硬件上实测。

**Q：现在项目规模多大？**
A：截至 2026-12-13，仓库约 9,100 stars（9,117）、1,061 forks，最新稳定版 v0.1.16（2026-11-27），主语言 Python。节奏很快，API 仍在演进。

## 边界与采用建议

需要留意的：项目节奏快、API 仍在活跃演进（v0.1.13 移除了若干遗留 API，v0.1.15/v0.1.16 又引入了新的昇腾与 CuTeDSL 路径）；深层定制仍可能要落到 `T.CUDASourceCodeKernel` 或厂商栈。DeepWiki 上有社区维护的知识库可作补充文档，但一手信息以 README 与官方文档站为准。

对团队的现实建议是：先在非关键路径的一个算子上做 A/B，用 `get_kernel_source()` 建立可读性和性能的基线，再决定是否扩大采用面。

## 自测题

1. TileLang 的「显式」体现在哪两件事上？为什么它们共同带来性能可预期性？
2. `T.alloc_shared` 和 `T.alloc_fragment` 分别对应哪一级内存？为什么累加器要用 fragment？
3. 某 kernel 在 H100 跑通、切到 MI300X 报错，按本文的后端矩阵你会先查哪三处？
4. `@tilelang.autotune` 能搜索的维度来自代码里的哪类参数？

## 进阶方向

- 读官方文档的 Compiler Internals 一节，理解 `InjectFenceProxy` pass 与 Tensor Checks 如何在降级时保证正确性。
- 跟进 Ascend 950 的 `pto` 后端与 `T.SimdVF` 自动向量化，观察 SIMD/SIMT 混合编程的成熟度。
- 参与 TileLang Puzzles，把十个练习做完，再回头读 examples/ 里的 DeepSeek 系列 kernel。

## 参考资料

- 仓库 README（含 Latest News 与平台支持矩阵）：https://github.com/tile-ai/tilelang
- 官方文档站（0.1.16）：https://tilelang.com/
- 安装指南：https://tilelang.com/get_started/Installation.html
- v0.1.16 Release Notes：https://github.com/tile-ai/tilelang/releases/tag/v0.1.16
- FlashMLA on Hopper 教程：https://tilelang.com/deeplearning_operators/deepseek_mla.html
- TileLang Puzzles：https://github.com/tile-ai/tilelang-puzzles
- TileLang LSP / VS Code 插件：https://github.com/tile-ai/tilelang-vscode-edition
