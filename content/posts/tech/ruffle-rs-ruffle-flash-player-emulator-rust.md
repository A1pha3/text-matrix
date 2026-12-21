---
title: "Ruffle：用 Rust 重写 Flash 播放器的七年，AVM2 验证器与优化器是关键"
date: "2026-12-03T03:40:00+08:00"
slug: "ruffle-rs-ruffle-flash-player-emulator-rust"
github_repo: "ruffle-rs/ruffle"
source_key: "gh:ruffle-rs/ruffle"
description: "Ruffle 是一个用 Rust 编写的 Adobe Flash Player 模拟器，2026 年 12 月已有 1.9 万 Star、1217 Fork，支持桌面端与基于 WebAssembly 的网页端。本文拆解它的多渲染后端架构、AVM2 字节码验证与优化流水线、SWF 解析器设计，以及七个年头仍未完工这一事实对采用决策的实际含义。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["Rust", "模拟器", "逆向工程"]
---

## 先给判断

Ruffle 值得写，不是因为它是"最后一个 Flash 播放器"，而是因为它是**目前唯一在活跃开发、以现代语言重写、并且公开全部验证与优化细节** 的 Flash 兼容实现。别的项目要么停在维护状态，要么只做到"能跑起来"而不解释为什么能跑。Ruffle 把 Adobe AVM2 虚拟机那套"先验证、再优化"的两阶段流水线完整复刻了下来，并且把它写成了公开文档——这份文档本身就是理解 Flash 运行时设计的最好材料。

同时要泼一盆冷水：**它没有完工，而且大概率永远不会以"完工"收尾。** 仓库自己的 README 第一句就是 "it's still not finished by any means"。截至 2026 年 12 月，它有 5829 个 open issue，release 通道只有 nightly，没有任何 stable tag。这个事实不是细节，它直接决定了你该怎么用它。

所以本文的判断是：把 Ruffle 当作**网页存档生态的基础设施**去评估，而不是当作一个"装上就能玩所有 Flash 游戏"的产品。它真正的价值在架构和存档兼容性，在"覆盖所有 Flash 内容"这件事上它明确失败。

## 项目坐标

| 维度 | 数据 |
|------|------|
| 全名 | `ruffle-rs/ruffle` |
| 描述 | A Flash Player emulator written in Rust |
| Stars / Forks | 19,024 / 1,217 |
| 主要语言 | Rust（870 万字节）+ ActionScript（82 万字节） |
| 许可 | MIT OR Apache-2.0（双许可） |
| 创建时间 | 2019-04-25 |
| 最近提交 | 2026-12-02 |
| 官网 | https://ruffle.rs |
| 发行节奏 | 仅 nightly，每天一个（`nightly-2026-12-02`） |

几个容易被忽略的信号：

- **Open issue 5829 个**，但仓库有 100+ 贡献者。这不是"没人维护"，而是"用户提交的海量 Flash 内容兼容性问题在持续涌入"。每个 SWF 文件都可能暴露一个新差异。
- **没有 stable release**。`gh release list` 只能看到 `Nightly YYYY-MM-DD` 这种预发布标签。想要可复现的版本，用户必须自己记下具体日期的 nightly。
- **官网 demo 是最省事的体验入口**：打开 https://ruffle.rs/demo/ ，点 "Select File" 选一个本地 SWF 就能跑，不需要装任何东西。

## 系统地图：十个 crate 怎么分工

Ruffle 是一个 Cargo workspace，根 `Cargo.toml` 里列了 34 个成员。真正需要理解的是这十个顶层 crate——它们构成了从字节码到画面的完整链路：

```
                SWF 文件（字节流）
                        │
                        ▼
              ┌─────────────────┐
              │  swf            │  SWF 格式解析：标签(tag) → 结构体
              └─────────────────┘
                        │
              ┌─────────────────┐
              │  core           │  虚拟机：AVM1 / AVM2 解释器
              │  ├─ avm1/       │  ActionScript 1 & 2
              │  ├─ avm2/       │  ActionScript 3（含验证器+优化器）
              │  └─ display_object/  显示列表、场景图
              └─────────────────┘
                        │  绘制指令
        ┌───────────────┼───────────────┐
        ▼               ▼               ▼
 ┌────────────┐  ┌────────────┐  ┌────────────┐
 │ render/    │  │ render/    │  │ video/    │
 │  wgpu      │  │  webgl     │  │  software  │
 │  （桌面）  │  │ （网页）   │  │  external  │
 └────────────┘  └────────────┘  └────────────┘
        │               │               │
        └───────┬───────┴───────────────┘
                ▼
        ┌───────────────┐
        │  flv          │  Flash Video 解码
        │  wstr         │  Flash 兼容字符串实现
        └───────────────┘
```

外加三个工具型 crate：`scanner`（批量解析 SWF 做兼容性测试）、`exporter`（把 SWF 渲染成 PNG 截图）和 `frontend-utils`。

### 渲染后端为什么有这么多

`render/` 下面挂着六个 crate（`canvas`、`naga-agal`、`naga-pixelbender`、`pixel_bender`、`webgl`、`wgpu`），这不是过度设计，而是被运行环境逼出来的：

| 后端 | 面向 | 说明 |
|------|------|------|
| `render/wgpu` | 桌面端 | `desktop/Cargo.toml` 里通过 `egui-wgpu` 接入，是桌面版的默认路径 |
| `render/webgl` | 网页端 | `web/README.md` 明确说 WebGL "very accurate, hardware-accelerated and very fast" |
| `render/canvas` | 网页端降级 | WebGL 并非普遍可用，且很多隐私类浏览器/扩展默认禁用 WebGL |
| `render/naga-agal` | AGAL 着色器转译 | 把 Flash 自带的 AGAL 着色器语言翻译成 naga 能吃的中间表示 |
| `render/pixel_bender` | Pixel Bender 语义 | Flash 的像素级着色器机制，对应 `core/src/pixel_bender.rs` |
| `render/naga-pixelbender` | Pixel Bender 转译 | 依赖 `naga` 的 `wgsl-in` feature，把 Pixel Bender 着色器送进 WGSL 管线 |

**关键设计点**：网页端默认是 "polyfilling"——Ruffle 以扩展形式注入，自动检测并替换页面上嵌入的 Flash 内容，网站方不需要做任何改造。README 里那句 "include Ruffle and it should just work™" 就是这个意思。对存档站点来说这是决定性的：Flashpoint 之类的大型存档库不可能为每个游戏改一遍页面。

## 核心机制一：AVM2 的"先验证、再优化"

Ruffle 最有技术含量的部分在 `core/src/avm2/optimizer/`，配套文档是 `docs/avm2-verifying-optimizing.md`。

### 为什么要分两段

Adobe 官方的 AVMPlus 里，`Verifier` 类把验证、类型验证、优化三件事揉在一起做。而 Ruffle 把它拆开了：

- **验证（verification）**：只关心控制流，做最小程度检查。目的是保证"所有被访问的局部变量都在边界内"这类性质。
- **类型验证（type verification）**：需要持续跟踪代码的当前状态，本质上是抽象解释（abstract interpretation）。

文档明确写了这个区分，也点出了关键动机：**avmplus 的很多优化是"可观测的"（observable），某些 SWF 文件依赖这些可观测行为。** 换句话说，Adobe 的优化器会改变某些 SWF 的行为，Ruffle 如果做得"太干净"，反而会跑不出原样。

### 验证器的第一件事：改写指令表示

`core/src/avm2/verify.rs` 不直接对原始 AVM2 字节码做优化，而是先把它翻译成一套自定义的线性指令序列。这个中间表示相对原始字节码做了这些事：

| 原始 op | 拆分/合并后的表示 |
|---------|------------------|
| `IfLt` | 拆成 `LessThan` + `IfTrue`（比较与分支分离） |
| `GetLex` | 拆成 `FindPropStrict` + `GetProperty` |
| `CallSuperVoid` | 拆成 `CallSuper` + `Pop` |
| `PushByte` / `PushShort` | 统一替换为等价的 `PushInt` |
| `GetGlobalScope` | 替换为 `GetOuterScope` 或 `GetScopeObject` |
| `GetGlobalSlot` | 拆成 `GetOuterScope`/`GetScopeObject` + `GetSlot` |
| `GetProperty` | 按 `Multiname` 替换为 `GetPropertyStatic` / `GetPropertyFast` / `GetPropertySlow` 三选一 |
| `SetProperty` | 同理拆成三个特化实现 |

**为什么"静态/快速/慢速"三分是关键**：属性访问是 AVM2 里最热也最难优化的操作。`GetPropertyStatic` 对应编译期就能确定名称的访问，`GetPropertyFast` 对应已知槽位序号的访问，`GetPropertySlow` 是兜底的动态查找。拆开之后，后续的优化 pass 才有干净的抓手去消除慢路径。

另外，验证器**不翻译也不考虑不可达代码**。文档给的例子是一段不可达代码里的连续 `PushByte`。

### 优化 pass 流水线

优化器在 `core/src/avm2/optimizer.rs` 里按顺序串行执行，各 pass 目录职责分明：

| pass | 文件 | 做什么 |
|------|------|----------|
| Peephole 1 | `peephole.rs` | 第一轮窗口优化 |
| 类型感知优化 | `type_aware.rs` | 提前绑定（early binding）、强制类型转换消除（coercion removal）、作用域优化 |
| Peephole 2 | `peephole.rs` | 类型信息就位后的第二轮窗口优化 |
| 死存储消除 | `dse.rs` | 消除不会被读取的赋值 |
| Peephole 3 | `peephole.rs` | 收尾窗口优化 |
| 清理 | `nop_remover.rs` | 移除 nop 指令 |
| 块级优化 | `blocks.rs` | 块粒度的整理 |
| DCE | `dce.rs` | 死代码消除 |

类型感知优化的算法被单独写进了文档，说明这部分逻辑相当复杂——它要在抽象解释的状态机上判断某个强制类型转换是否真的必要。

## 核心机制二：渲染指令与多后端的解耦

`render/src/commands.rs` 定义了一组与后端无关的绘制指令，`render/src/backend.rs` 定义后端 trait。四个具体后端各自实现同一套 trait：

```rust
// render/src/backend.rs 的 trait 形态（示意）
trait Backend {
    fn draw_rect(&mut self, ...);
    fn draw_bitmap(&mut self, ...);
    fn draw_glyph(&mut self, ...);
    fn submit_frame(&mut self);
    // ...
}
```

这个解耦带来一个实际好处：**同一份 SWF 在桌面端和网页端可以有不同的渲染路径，但行为一致。** Flash 的坐标系、颜色矩阵、混合模式（blend modes）这些历史包袱被封在 `render/src/` 这一层，虚拟机完全不需要知道底层是 WebGL 还是 Canvas。

`render/src/` 下的文件清单本身就是 Flash 渲染特性的一张清单：`blend.rs`（混合模式）、`filters.rs`（滤镜）、`matrix.rs` / `matrix3d.rs`（2D/3D 变换）、`perspective_projection.rs`（透视投影）、`tessellator.rs`（三角化）、`bitmap/`（位图缓存）、`atf.rs`（Adobe 位图格式）、`shader_filter_common.wgsl`（着色器滤镜）。

## 一个具体的任务流：一个 SWF 是怎么跑起来的

假设你有一个从存档站下载的 Flash 小游戏 `game.swf`：

1. **打开**：`ruffle_desktop test.swf`，或把文件拖进 https://ruffle.rs/demo/。
2. **解析**：`swf` crate 读字节流，按 SWF 标签（tag）切分出各段——文件头、帧标签、定义标签（DefineShape、DefineSprite、DefineButton2 等）。解析结果变成 `core` 里的显示对象（`display_object/` 目录）。
3. **验证**：如果文件含 ActionScript 3，`core/src/avm2/verify.rs` 读入方法体，翻译成自定义线性指令表示。**不可达代码在这一步就被丢掉了**，根本不会进入后续阶段。
4. **优化**：优化器按 pass 顺序跑一遍。类型感知 pass 需要抽象解释，可能触发提前绑定和强制类型转换消除；死存储消除和 DCE 把剩余的冗余赋值与死代码清掉。
5. **执行**：AVM2 解释器逐条执行指令，遇到 `InitObject`、`CallProperty` 等需要构造显示对象的 op 时，在显示列表上创建对应对象。
6. **绘制**：显示对象触发绘制指令进入 `render`，最终由 `wgpu`（桌面）或 `WebGL`（网页）后端提交。滤镜、混合模式在这一层生效。

**这个流程里最值得学的一点**：Flash 的很多"怪行为"不是 bug，而是 AVM2 优化器可观测副作用的化石。Ruffle 选择复刻这些副作用（而不是做"更正确"的实现），这才是它能跑起来的原因。

## 快速上手

### 最省事：网页 demo

打开 https://ruffle.rs/demo/ ，选文件。适合验证"这个 SWF 能不能跑"。

### 桌面端

macOS 用户可以通过官方 tap：

```bash
brew install --HEAD ruffle-rs/ruffle/ruffle
```

注意这是 HEAD-only 的，意味着每次想更新都要跑 `brew upgrade --fetch-HEAD`。

从源码构建需要 Rust（stable channel）和 Java：

```bash
# macOS / Linux
cargo run --release --package=ruffle_desktop
cargo run --release --package=ruffle_desktop -- test.swf
```

Linux 上还需要系统依赖：

```bash
# Ubuntu / Debian
sudo apt install pkg-config libasound2-dev libudev-dev libfontconfig-dev \
                 libfreetype6-dev libssl-dev default-jre-headless g++
```

桌面端有几个可选 feature，排查性能问题时有用：

```bash
# 开 Tracy 性能剖析
cargo run --release --package=ruffle_desktop --features tracy -- test.swf
RUST_LOG="warn,ruffle=debug" cargo run --release --package=ruffle_desktop --features tracy -- test.swf
```

`tracy`（追踪）、`tracy_images`（抓帧，需要 `tracy`）、`tracy_avm`（AVM 执行剖析，需要 `tracy`）、`render_debug_labels`（渲染调试标签，配合 renderdoc 这类工具看图形问题）。

### 网页端

通过 npm 包分发，有两个：

```bash
npm install @ruffle-rs/ruffle
```

- `ruffle-selfhosted` —— 自己网站托管 Flash 播放器
- `ruffle-extension` —— 浏览器扩展形式

浏览器扩展已上架 Firefox（addons.mozilla.org）和 Chrome Web Store。

### 批量体检：scanner

有一批 SWF 想评估兼容性，用 scanner：

```bash
cargo run --release --package=ruffle_scanner -- scan folder/with/swfs/ results.csv
```

它会读目录里所有 Flash 文件，报告每个文件的解析结果。这不是模拟器性能测试，是**解析能力测试**——README 里明确说 "benchmarked ruffle's parsing capabilities"。

### 截图：exporter

```bash
cargo run --release --package=exporter -- path/to/file.swf
cargo run --release --package=exporter -- path/to/file.swf path/to/screenshots --frames 5
```

需要硬件加速，可以无窗口（headless）运行。

## 排查与维护

| 现象 | 大概率原因 | 怎么查 |
|------|-----------|--------|
| 某个 Flash 游戏跑不动 | 该 SWF 依赖了未实现的 ActionScript 特性或 AVMLite 特性 | 查 issue tracker，按游戏名搜 |
| 网页端白屏 | WebGL 被禁用或不可用，Canvas 降级路径也失败 | 检查浏览器 WebGL 支持；隐私类扩展会禁 WebGL |
| 画面错位/颜色不对 | AGAL 着色器转译（naga-agal）的差异 | 换 Canvas 后端对比，判断是否 GPU 路径特有 |
| 声音没出来 | 音频后端依赖系统库（Linux 上需 `libasound2-dev`） | 检查系统依赖是否装了 |
| 想定位卡顿在哪 | 性能问题可能出在 AVM2 也可能在渲染 | 分别开 `tracy_avm`（虚拟机）和 `tracy`（整体）对比 |
| 需要可复现的版本 | 只有 nightly，没有 stable | 记下具体日期的 tag，如 `nightly-2026-12-02` |

## 适用边界

**适合**：网页存档站需要把 Flash 内容恢复成可播放状态；需要理解 AVM2 虚拟机设计；研究 Flash 内容格式与渲染管线；做 Flash 内容迁移或批量归档。

**不适合**：期待"装上就覆盖所有 Flash 游戏"的普通用户——5829 个 open issue 意味着长尾兼容性问题依然存在；期待 stable 版本号的生产部署——只有 nightly；期待它替代专业动画工具——它只做播放。

**关于许可**：MIT OR Apache-2.0 双许可，对商业归档站点非常友好。仓库里的 `LICENSE.md` 说明了第三方依赖的许可情况。

## 采用建议

如果你在评估要不要用 Ruffle：

1. **先量化再决定**。拿你实际关心的那批 SWF 跑一遍 `scanner`，看解析成功率。这是唯一有意义的先验指标——README 的 "pretty well" 不是数据。
2. **锁定 nightly 版本**。既然没有 stable，就把 `nightly-YYYY-MM-DD` 记进你的构建配置，别用浮动的 latest。
3. **网页端优先用扩展方案**。polyfill 模式让存档站几乎零改造成本，这是 Ruffle 相对其他 Flash 方案最大的工程优势。
4. **别把它当"完工产品"排期**。它的开发模式是持续打补丁，每个新 bug 都是一次新提交。

## 结尾回到系统层

Ruffle 真正的贡献可能不是"Flash 还能玩"，而是那份 `docs/avm2-verifying-optimizing.md`。

Adobe 把 AVM2 的验证器和优化器藏在一个 `Verifier` 类里，几十年的行为差异没人能完整解释。Ruffle 把它拆成验证、类型验证、Peephole、DSE、清理五个阶段，每一阶段单独成文件、单独写文档，还明确写清"哪些优化是可观测的、哪些 SWF 依赖这些行为"。

这是逆向工程里最有价值的产出形态：**不只还原行为，还还原行为的组织方式。** 对任何要长期维护旧平台内容的人，这套拆解方式本身就是模板。

---

**来源**：https://github.com/ruffle-rs/ruffle

**延伸阅读**

- Ruffle 官网与在线 demo：https://ruffle.rs
- AVM2 验证与优化文档：仓库内 `docs/avm2-verifying-optimizing.md`
- Adobe AVMPlus 原始 Verifier：https://github.com/adobe/avmplus/blob/master/core/Verifier.cpp
