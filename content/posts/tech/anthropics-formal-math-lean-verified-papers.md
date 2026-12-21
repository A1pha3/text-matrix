---
title: "formal-math：把论文的证明交给机器检查之后，剩下的是一份偏差清单"
date: "2026-12-05T03:42:00+08:00"
slug: "anthropics-formal-math-lean-verified-papers"
github_repo: "anthropics/formal-math"
source_key: "gh:anthropics/formal-math"
description: "anthropics/formal-math 用 Lean 4 形式化了六篇数学论文的定理。本文拆解它的双文件信任模型（Challenge 与 Solution 分离）、Comparator 加 nanoda 双内核复检机制、Palomar 验收流程，以及 DEVIATIONS.md 里逐条列出的证明路线偏差，说明机器检查到底保证了什么、没保证什么。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["Lean", "形式化验证", "数学证明", "开源"]
---

> **判断**：这个仓库的价值不在于「AI 证明了六篇论文」这个新闻点，而在于它把「AI 写的证明是否可信」这个问题变成了一份可以逐条核对的工程清单。形式化最容易被误解的地方是：机器检查的是**代码**，不是**论文与代码是否说的是同一件事**。anthropics/formal-math 的整套设计恰好围绕这个缺口展开——它把可信陈述单独放在一个文件里，用第二个独立内核复检，再用一份 `DEVIATIONS.md` 把 Lean 与论文不一致的地方逐条摊开。最后这份文件，比任何定理本身都更能说明形式化验证的真实边界。
>
> **读完后能做什么**：看懂 Challenge/Solution 双文件为什么要分开；理解 Comparator 与 nanoda 各自在检查什么；知道 `lake build` 通过和「论文被证明」之间还差几道关；自己判断一个形式化项目该看哪几个文件。
>
> **依据**：[anthropics/formal-math](https://github.com/anthropics/formal-math) `main` 分支的 `README.md`、`.github/workflows/lean-projects.yml`、`.github/scripts/comparator-check.sh`，以及 `zeta23/`、`isp-hilbert-spaces/`、`eth/`、`lattices/`、`3sum-apsp/`、`vp-vnp/` 六个子目录各自的 `README.md`、`formalization.yaml`、`AUDIT.md`、`DEVIATIONS.md`。GitHub API 读到 1894 stars / 245 forks / Apache-2.0 / 主要语言 Lean / created 2026-08-06 / pushed 2026-12-02；仓库提交历史共 41 页（按每页 1 条计），Lean 代码约 71 MB。文中所有定理陈述、文件路径、脚本行为均取自上述文件。

## 六个项目，两种状态

仓库结构是「一个顶层仓库 + 六个自包含的 Lake 项目」。每个子目录自带 `lakefile.toml`、`lean-toolchain`、`lake-manifest.json`，工具链版本互不相同：

| 子目录 | 定理内容 | Lean / Mathlib |
|---|---|---|
| `zeta23/` | 黎曼 ζ 函数零点中超过三分之二是单零点且在临界线上（Alpöge–Furman, arXiv:2608.13637） | `v4.33.0-rc2` / `v4.33.0-rc2` |
| `3sum-apsp/` | 字 RAM 上 3SUM 需 O(n^1.9992) 步、(min,+)-积与 APSP 需 O(n^2.99942) 步（Alman–Vassilevska Williams, arXiv:2610.06783） | `v4.33.1` / `v4.33.1` |
| `eth/` | 确定性图灵机在 2^O(...) 步内计数 k-CNF 的满足赋值，从而否证 ETH | `v4.33.1` / `v4.33.1` |
| `vp-vnp/` | VP ≠ VNP，且 VNP 不包含于 VP 的闭包 | `v4.33.1` / `0df444a` |
| `lattices/` | 四篇格密码学论文的主定理 | `v4.34.1` / `d13f23b7` |
| `isp-hilbert-spaces/` | ℓ² 上存在有界算子，其闭不变子空间只有 {0} 与 ℓ²，即不变子空间问题有否定答案 | `v4.34.1` / `v4.34.1` |

注意最后一行：不变子空间问题是数学里悬了近百年的问题。仓库的 README 说得很直接——「The result was discovered by an internal Claude research model. This folder holds the paper and its Lean 4 formalization, also written by an internal Claude research model. Anthropic researchers read and confirmed the paper's argument and worked with Claude to improve the presentation.」

但同样重要的是仓库顶部的免责声明，它出现在每个子项目的 README 里：

> Research artifact. Not maintained and not accepting contributions.

这不是客套话。形式化的可信度依赖固定的工具链版本、固定的 Mathlib commit 和固定的可信文件。任何一次「顺手重构一下」都会让已验证的结论失效。仓库选择冻结，而不是维护。

`lattices/` 目录还额外标了一句「is not submitted to Palomar for now」。它的 CI 只在手动触发（`workflow_dispatch`）时验证，用自己的 pin 文件 `.github/pins/lattices.env`。

## 系统地图：信任链长什么样

理解这个仓库的关键是分清「谁被信任」和「谁被检查」：

```mermaid
flowchart TD
    P["论文 PDF<br/>作者写的"] -->|人工阅读| C["Challenge.lean<br/>可信陈述面<br/>只有定理 + sorry"]
    C --> S["Solution.lean<br/>不可信实现"]
    S --> L["Zeta23/ 等证明库<br/>lake build 检查"]
    S --> CM["Comparator<br/>比对陈述 + 交叉复检"]
    L --> CM
    CM --> N["nanoda<br/>独立编写的第二内核"]
    CM --> LR["landrun 沙箱"]
    N --> OK["Your solution is okay!"]
    LR --> OK
```

四个环节各自回答不同的问题：

- **`lake build`**：证明能编译，且在可信陈述文件之外没有 `sorry`。
- **Comparator**：Solution 里的每条定理，其陈述必须与 Challenge 里的同名定理**逐字相同**，且只用允许的公理。
- **nanoda**：一个独立编写的内核重新检查一遍证明，不是复用 Lean 的信任链。
- **landrun**：沙箱执行，保证工具链目录外的东西跑不了。

## 一、Challenge / Solution 分离：为什么要拆成两个文件

这是整个设计的地基。`isp-hilbert-spaces/README.md` 里的说明最清楚：

> `Statement.lean` states the theorem on ℓ²(ℕ, ℂ), the invariant subspace problem as usually posed (`ISP`), and the existential form over an arbitrary separable infinite-dimensional complex Hilbert space (`HilbertSpaceForm`), and imports only Mathlib; `Solution.lean` proves `onL2`, `not_ISP` and `hilbert_space_form` from the development in `Minimal/`. **Lean checks the proofs, but no machine checks that Statement.lean says what the paper says**; the file is short so that a reader can check this.

最后半句是关键：机器保证「证明正确」，不保证「陈述等于论文」。所以可信陈述必须放在一个**短到人可以通读**的文件里。

`eth/` 项目的 README 用词更直接：

> The file contains no proofs and imports nothing but Mathlib. Lean checks the proofs, but no machine checks that this file says what the paper says; the file is kept short so that a reader can check this.

「kept short so that a reader can check this」——这句话是整个形式化工程的验收标准之一：可信面的规模必须小到人工审计可行。

而 Solution 侧是不可信的。`zeta23/README.md` 的措辞是：「`Solution.lean` — the same seventeen statements, proved by delegating to the `Zeta23` library. **Untrusted**; Comparator checks it against `Challenge.lean`。」

## 二、三道关卡：build、Comparator、nanoda

仓库的 CI（`.github/workflows/lean-projects.yml`）对每个项目跑四步：

1. 安装 elan，工具链来自项目自己的 `lean-toolchain`
2. 拉 Mathlib 缓存；PR 上还会恢复该项目的 `.lake/build`，只重编改动过的模块
3. 跑 `lake build`，任何在可信陈述文件（`Challenge.lean`、`Challenge/<Topic>.lean`）之外的 `sorry` 都判失败
4. 跑 Palomar registry 的验收关卡

第 4 步的实现就是 `.github/scripts/comparator-check.sh`。它的开头写清了要拉四个工具：

```bash
# leanprover/comparator -- with a lean4export matching the project's toolchain, the independent nanoda
# kernel, and the landrun sandbox -- must accept every comparator configuration the project declares,
# i.e. print "Your solution is okay!": each Solution theorem has exactly the statement of its trusted
# Challenge namesake, uses only the standard axioms, and replays in both kernels.
```

三件工具的分工：

| 工具 | 作用 | 语言 |
|---|---|---|
| `comparator` | 比对 Solution 与 Challenge 的陈述是否逐字一致 | Lean |
| `lean4export` | 把 Lean 定理导出成可被外部内核读取的形式 | Lean |
| `nanoda` | 独立编写的第二内核，重新检查导出的证明 | Rust |
| `landrun` | 沙箱执行环境 | Go |

`nanoda` 是整套机制里最关键的一环。它不是「再跑一次 Lean」，而是一个**独立实现的证明检查器**——如果 Lean 的某个 bug 或某个特制的公理被误用了，nanoda 的独立检查不会跟着错。仓库的 `isp-hilbert-spaces/README.md` 把它列为「the fuller check」：CI 跑的是 `bash ../.github/scripts/comparator-check.sh`，其中 Comparator 会用第二个独立编写的内核 nanoda 重新检查证明。

脚本里还有一处细节值得看——它强制打开 nanoda，并限制允许的公理：

```bash
# As in the registry: only the three standard axioms may be permitted, and the nanoda re-check is always
# on (comparator is handed a copy of the configuration with enable_nanoda forced to true).
jq -e '.permitted_axioms - ["propext", "Quot.sound", "Classical.choice"] == []' "$cfg" >/dev/null \
  || die "$cfg: permitted_axioms must be a subset of propext, Quot.sound, Classical.choice"
checked_cfg="$LOG_DIR/$name.json"
jq '.enable_nanoda = true' "$cfg" > "$checked_cfg"
```

注意 `enable_nanoda = true` 是被**强制写入**的，项目配置无法关掉它。而 `permitted_axioms` 必须是那三个标准公理的子集，多一个都直接 die。

另外脚本还处理了一个现实问题：Lean 的稳定补丁版本有时没有对应的 lean4export release tag，所以脚本会回退到 `.0` tag 用项目的工具链编译：

```bash
# This repository's addition: when a stable patch release (vX.Y.Z, Z > 0) has no tag of its own, the vX.Y.0
# tag is taken and built with the project's toolchain; release candidates do not fall back.
```

## 三、公理审计：`#print axioms` 与 `sorry` 计数

形式化最常见的作弊方式是引入一个「显然成立」的公理，把难的部分塞进去。这个仓库用两道防线堵它。

第一道是 `#print axioms`。`zeta23/AUDIT.md` 里逐字抄录了 27 条 comparator 陈述的输出，每一条都是：

```
'two_thirds_on_critical_line' depends on axioms: [propext, Classical.choice, Quot.sound]
'two_thirds_on_critical_line_cumulative' depends on axioms: [propext, Classical.choice, Quot.sound]
...
```

同一份审计文件还记录了更严格的统计口径：

- 剥掉注释和 docstring 后，全仓库**新公理声明（`axiom ...`）数量为 0**
- 注释外 `sorry` token 出现 **27 次**，全部在可信 challenge 陈述文件里（`Challenge.lean` 15 次、`Challenge/Multiplicity.lean` 12 次），`Zeta23/` 下没有，`Solution` 文件里没有
- 特别注明「no `sorryAx` and no project-specific axiom」

第二道是 Comparator 侧的公理白名单（上面那段 jq）。

`eth/` 的 README 给了读者可以直接复现的输出格式：

```
'MainResults.ethIsFalse' depends on axioms: [propext, Classical.choice, Quot.sound]
'MainResults.mainTheorem' depends on axioms: [propext, Classical.choice, Quot.sound]
```

「Those are Lean's three standard axioms.」——这行注释就是判定标准本身。

## 四、DEVIATIONS.md：整个仓库最有价值的文件

如果只能读一个文件，我会选 `isp-hilbert-spaces/DEVIATIONS.md`。

它的开头说明了这份文件的用途：

> This file lists every place found where the *proof route* or *the form of a statement* differs from the paper, so that the difference between what Lean checks and what the text says can be weighed item by item.

然后它按论文的章节、条目编号逐条列，每一条标注「proof route」还是「statement form」有差异。看几个具体条目：

**R3（Lemma 3.2(b)）——同样的结论，不同的产生方式。** 论文里 µ 定义为连续函数 φ(v, w) = max_{A ∈ I₁(S)} Re⟨Av, w⟩ 在一个紧集上的最小值。Lean 里的 `reach_of_qual` 不引入任何最大函数，改用递增开集 U_n = {(v, w) : ∃ A ∈ I₁(S), Re⟨Av, w⟩ > 1/(n+1)} 覆盖同一个紧集，取 µ = 1/(n+1)。文件对此的结论是：「No maximum function is introduced; conclusion (b) is the paper's verbatim.」

**R1（Lemma 3.1）——常数变了。** Lean 用偶次幂得到更紧的界，阈值从论文的 dτ^{-d} 变成 N'τ^{-2N'}（N' = ⌊(d-1)/2⌋）。文件诚实地标注了这点，并说明这个改变不影响最终陈述。

**Limit 步骤——常数差一个 2。** 论文用 ‖Â‖ ≤ 1，而 Lean 那边没有构造 Â（记为 F1），于是改用 ‖q(T)‖ ≤ 1 + γ_{N+1} ≤ 2 来界住该项，最后一个不等式出来是 2δ_N 而论文是 δ_N。文件的判断是：「Harmless (δ_N → 0 gives the contradiction either way), but not the paper's constant.」

请注意这三处的措辞差异。第一处说「结论与论文逐字相同」，第二处说「常数变了但不影响陈述」，第三处说「无害，但不是论文的常数」。**三种程度的偏差被分开标注，没有混为一谈。** 这正是 `lake build` 通过之后仍然需要人工产出的东西。

## 五、CI 的选择逻辑：只验证变了的项目

多项目仓库的 CI 最容易写成「全部项目全跑一遍」，那会让每次改一行 README 都要等一小时。这个仓库的做法是按 diff 选择：

```yaml
# Selection rule: a project is verified iff one of its files, or its pins file, is in the diff (pull request:
# base...head; push: before...after). CI configuration changes (.github/) and other files outside
# the project directories do not trigger project verification; use workflow_dispatch with
# projects = "all" to re-verify everything.
```

这个选择规则的一个直接后果是：**改 `.github/workflows/` 里的配置不会触发任何项目验证**。仓库对此的处理是把「全量验证」做成手动触发（`workflow_dispatch`，`projects = "all"`）。

这也带来一个必须明说的边界：CI 绿灯只意味着「本次 diff 涉及的项目被验证过」，不意味着「仓库当前所有项目都是绿的」。想知道全貌，得手动跑一次 `projects = all`。

`SPLIT_JOBS=1` 是个例外：设了它的项目会被拆成多个并行 job，一个负责构建，其余每个 comparator 配置一个 job，各自从头构建。

## 六、任务流案例：验证一次提交

假设有人改了 `zeta23/` 里的某个引理，CI 会这样走：

1. **detect job**：检出代码，比较 `base...head`，发现 `zeta23/` 下有文件改动，且 `zeta23/lakefile.toml` 存在 → 选中 `zeta23` 项目。`lattices` 不受影响，跳过。
2. **verify job**：装 elan → 工具链取 `zeta23/lean-toolchain`（`v4.33.0-rc2`）→ `lake exe cache get` 拉 Mathlib 缓存 → PR 上恢复上次的 `.lake/build`，只重编改动模块 → `lake build` 必须成功，且 `Challenge.lean` / `Challenge/Multiplicity.lean` 之外不得出现 `sorry`。
3. **comparator**：拉 comparator、lean4export、nanoda、landrun 四个固定 commit 的版本 → 对 `comparator.json` 和 `comparator-xiprime.json` 各跑一次，每次都要打印 `Your solution is okay!`。
4. 任何一步失败 → 提交被拦下。

关键点在于第 3 步跑的是**固定 commit** 的工具链（`COMPARATOR_COMMIT=5756749...`、`NANODA_COMMIT=68d5ca9...`、`LANDRUN_COMMIT=811cfff...`），工具本身不会被「顺手升级」。工具版本和证明版本一样，都是信任链的一部分。

## 七个项目的元数据与元数学

`zeta23/formalization.yaml` 里有一处细节值得单独提：仓库的元数据文件不是随手写的 README 摘要，而是走 [formalization.yaml v0.4](https://github.com/mathlib-initiative/formalization.yaml) schema，有 `ruby scripts/validate-formalization.rb` 可以校验。文件里对作者责任的安排是：

```yaml
  authors:
    - Claude
  responsible_maintainers:
    - Ralph Furman
```

论文作者是 Alpöge 和 Furman，而元数据里的可信陈述文件是「read against the paper by a paper author」——由论文作者本人核对过。这条链路在 `formalization.yaml` 的 description 里也重复了一遍：

> All Lean code was written by Claude; the trusted statement file was read against the paper by a paper author.

而 description 里还把结论的精确数字写了出来：至少 2/3 的零点单且在临界线上，至少 5/6 互不相同。用最优的 Montgomery–Taylor 窗口，常数改进到 2 − 1/c₁* = 0.67250… 和 (3 − 1/c₁*)/2 = 0.83625…，其中 c₁* = √2·tan ϑ/(1 + ϑ·tan ϑ)，ϑ = 1/√2。同一份文件还提到 ξ′ 的对应结果（至少 85.838% 单且在临界线上，至少 92.919% 互不相同）。

值得记一句的是 `eth/` 项目的自我限制：

> The result is purely asymptotic and says nothing about solving formulas in practice.

以及 `lattices/` 的同类提醒：

> The results are asymptotic, and the algorithms are not practical for the parameter sets of ML-KEM and ML-DSA.

形式化最容易带来的错觉就是「定理被机器证明了，所以这个问题解决了」。这两个项目主动把这句话写在最前面，值得尊重。

## 采用建议

**如果你在评估一个形式化项目可信不可信**——看四个东西，顺序就是信任链的顺序：可信陈述文件（Challenge）有多大、能不能人读；有没有第二个独立内核复检；`#print axioms` 的输出是不是只有那三条；有沒有类似 DEVIATIONS.md 的偏差清单。四样齐了，可信度基本站得住。

**如果你想自己复现**——每个子目录都是自包含的 Lake 项目：

```bash
cd zeta23
lake exe cache get
lake build
lake build Solution && lake env lean scripts/PrintAxioms.lean
bash ../.github/scripts/comparator-check.sh   # 需要 Linux（landrun 依赖）
```

`eth/` 项目给的资源数字供参考：构建在 24 个虚拟 CPU 上约 8 分钟，最大进程占用约 7 GB 内存。

**如果你想给 AI 生成的证明做质量控制**——这个仓库提供了三种可迁移的模式：把可信陈述与不可信实现物理分离并让二者逐字比对；用第二个独立内核复检而不只依赖一个证明检查器；把「机器验证了什么、没验证什么」写成一份可逐条核对的清单。第三条最便宜，也最容易被忽略。

**如果你想引用这些结果**——注意两个限定：一是仓库标注为「Research artifact. Not maintained and not accepting contributions.」，工具链和 Mathlib commit 是固定的；二是结论都是渐近意义上的，没有实用性含义。

## 一句话收尾

形式化验证常被当作「让机器证明定理」，但这个仓库展示了它的真实形状：机器证明的是一份**陈述**，而「这份陈述就是论文说的」这件事，靠的是把可信面压到人可通读的规模，再用一个独立内核复检，最后用一份诚实的偏差清单补上机器永远补不了的那一环。最后这一环是纯人工的，但它没有被省略——这才是这个仓库值得学的地方。

---

## 复核命令

```bash
# 仓库元数据
gh api repos/anthropics/formal-math --jq '{stars: .stargazers_count, forks: .forks_count, license: .license.spdx_id, lang: .language, created: .created_at, pushed: .pushed_at}'

# 六个子项目各自的 README
for p in zeta23 3sum-apsp eth vp-vnp lattices isp-hilbert-spaces; do
  echo "=== $p ==="
  gh api "repos/anthropics/formal-math/contents/$p/README.md" --jq .content | base64 -d | head -40
done

# 关键文件
gh api repos/anthropics/formal-math/contents/isp-hilbert-spaces/DEVIATIONS.md --jq .content | base64 -d
gh api repos/anthropics/formal-math/contents/zeta23/AUDIT.md --jq .content | base64 -d | head -60
gh api repos/anthropics/formal-math/contents/.github/scripts/comparator-check.sh --jq .content | base64 -d
gh api repos/anthropics/formal-math/contents/.github/workflows/lean-projects.yml --jq .content | base64 -d | head -60
```
