---
title: "pre-commit-ci：把 pre-commit hooks 搬上云端 CI"
date: "2026-05-15T10:25:00+08:00"
lastmod: "2026-10-06T00:00:00+08:00"
slug: "github-apps-pre-commit-ci"
github_repo: "apps/pre-commit-ci"
source_key: "gh:apps/pre-commit-ci"
description: "pre-commit.ci 是为 pre-commit 框架提供的云端 CI 服务：安装 GitHub App 后自动在 PR 上运行 hooks，格式问题自动修复，hook 版本每周自动更新。本文覆盖 ci: 段全部配置项、与 GitHub Actions 的两种配合方式和分支保护门禁的搭建。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["GitHub", "DevOps", "CI", "代码质量"]
---

# pre-commit-ci：把 pre-commit hooks 搬上云端 CI

lint、格式、私钥检查这类琐事，靠成员自觉在本地跑 pre-commit，总有漏网的时候：有人没装 pre-commit，有人本地配置落后于仓库，还有人习惯 `git commit --no-verify`。[pre-commit.ci](https://pre-commit.ci/) 把这套检查搬到云端——装一个 GitHub App，之后每个 pull request 都会自动跑一遍 hooks，格式问题它直接改好推回 PR，hook 版本过期了它还会主动开更新 PR。开源仓库永久免费。

## 学习目标

读完本文，你应该能：

- 说出 pre-commit.ci 在工作流的哪一步介入、检查结果以什么形式出现在 PR 上
- 在 `.pre-commit-config.yaml` 的 `ci:` 段完成常用配置：调整自动更新频率、关闭自动修复、跳过指定 hook
- 区分两条使用路径：托管 App，或在 GitHub Actions 里自跑 `pre-commit/action` 配合 `lite-action`
- 把 `pre-commit.ci - pr` 设为分支保护的必需检查，让不合规的 PR 无法合并
- 判断哪些仓库可以免费用：开源免费，私有仓库按 Marketplace 计划收费

---

## 目录

- [一、pre-commit.ci 是什么](#一pre-commitci-是什么)
- [二、本地 pre-commit 缺了什么](#二本地-pre-commit-缺了什么)
- [三、安装与配置](#三安装与配置)
- [四、自动更新与自动修复](#四自动更新与自动修复)
- [五、手动控制：重跑与跳过](#五手动控制重跑与跳过)
- [六、与 GitHub Actions 配合](#六与-github-actions-配合)
- [七、团队仓库的实践建议](#七团队仓库的实践建议)
- [八、常见问题](#八常见问题)
- [自测题](#自测题)
- [练习](#练习)
- [进阶阅读路径](#进阶阅读路径)

---

## 一、pre-commit.ci 是什么

[pre-commit.ci](https://pre-commit.ci/) 是为 [pre-commit](https://pre-commit.com/) 框架提供的持续集成服务，载体是一个 GitHub App。它由 pre-commit-ci 组织开发运营，pre-commit 官方文档专门为它写了集成示例——不是 GitHub 公司的产品，但属于 pre-commit 生态的一线工具。GitHub Marketplace 上，它是经过 GitHub 身份验证的发布者（Verified publisher）。

几个官网明确说明的特征：

- **零配置起步**：不需要新增配置文件，仓库里已有的 `.pre-commit-config.yaml` 直接生效，`ci:` 段整体可选。
- **只支持 GitHub**：官网写明 "currently only GitHub is supported"，GitLab、Bitbucket 等平台不能用。
- **自带缓存**：工具缓存在所有用户之间共享，仓库的依赖装过一次就有缓存可用；官网称速度比同类免费 CI 更快。

一个 pull request 提交后，工作流是这样走的：

1. 仓库已安装 pre-commit ci 这个 App；
2. pre-commit.ci 拉取仓库当前的 `.pre-commit-config.yaml`，在自己的运行环境里跑全部 hooks；
3. 检查结果以 status check 的形式挂在 PR 上，名字是 `pre-commit.ci - pr`；
4. 若 hooks 改动了文件（比如格式化），它会自动把修复推回 PR。

check 不过就挡住合并，这不是自动发生的——需要你在分支保护规则里把 `pre-commit.ci - pr` 设为必需检查，见[第六节](#六与-github-actions-配合)。

## 二、本地 pre-commit 缺了什么

pre-commit 本身设计得很好，问题出在"本地"两个字上：

| 维度 | 本地 pre-commit | pre-commit.ci |
|---|---|---|
| 执行位置 | 开发者本机 | 服务的运行环境 |
| 配置一致性 | 取决于每个人有没有拉取最新代码 | 每次 PR 都用仓库当前配置 |
| hook 版本 | 各自记得跑 `pre-commit autoupdate` | 每周自动开更新 PR |
| 绕过方式 | `git commit --no-verify` 一条命令跳过 | 检查在云端跑，本地跳过不影响 |
| 费用 | 免费 | 开源仓库免费，私有仓库按计划收费 |

`--no-verify` 能跳过本地 hook，是因为本地检查本来就是提交动作的一部分。云端检查独立于本地提交存在，配合分支保护后，无论开发者本机什么状态，合并前都必须过这一关。本地的价值并没有消失——本地跑能提交前就发现问题，省去等 CI 的往返；两者是互补关系。

## 三、安装与配置

### 1. 安装 App

1. 打开 [GitHub Marketplace 的 pre-commit ci 页面](https://github.com/marketplace/pre-commit-ci)；
2. 点击 "Install"，选择对所有仓库生效或只挑指定仓库；
3. 开源仓库到此为止——零配置，下一个 PR 就会看到 `pre-commit.ci - pr` 这个 check。

### 2. 准备 `.pre-commit-config.yaml`

App 跑的就是这份文件。还没有的话，从一份最小配置开始：

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.5.0
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-yaml
      - id: check-added-large-files
      - id: check-merge-conflict
      - id: detect-private-key

  # Python 项目常见组合：lint + 格式化 + 类型检查
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.1.0
    hooks:
      - id: ruff
        args: [--fix]
      - id: ruff-format

  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.8.0
    hooks:
      - id: mypy
```

一个容易混淆的点：**不存在 `.pre-commit-ci.yaml` 这个文件**。pre-commit.ci 的全部配置都写在上面这份 `.pre-commit-config.yaml` 里，只是多一个 `ci:` 段。

### 3. `ci:` 段：全部配置项

`ci:` 段完全可选，不写就用默认值。全部合法配置项如下（与官方文档一致）：

| 配置键 | 默认值 | 作用 |
|---|---|---|
| `autofix_commit_msg` | `[pre-commit.ci] auto fixes [...]` | 自动修复提交的 commit message |
| `autofix_prs` | `true` | 是否自动修复 PR；关掉后可用评论或 label 手动触发 |
| `autoupdate_branch` | `''` | autoupdate PR 的目标分支，默认是仓库默认分支 |
| `autoupdate_commit_msg` | `[pre-commit.ci] pre-commit autoupdate` | 更新 PR 的 commit message |
| `autoupdate_schedule` | `weekly` | 更新频率，可选 `weekly` / `monthly` / `quarterly` |
| `skip` | `[]` | 只在 pre-commit.ci 里跳过的 hook id 列表 |
| `submodules` | `false` | 是否递归检出子模块 |

一份带完整默认值的 `ci:` 段长这样：

```yaml
ci:
  autofix_commit_msg: |
    [pre-commit.ci] auto fixes from pre-commit.com hooks
    for more information, see https://pre-commit.ci
  autofix_prs: true
  autoupdate_branch: ''
  autoupdate_commit_msg: '[pre-commit.ci] pre-commit autoupdate'
  autoupdate_schedule: weekly
  skip: []
  submodules: false
```

想调自动更新频率，只改一个键：

```yaml
ci:
  autoupdate_schedule: monthly   # weekly / monthly / quarterly 三档，没有 daily
```

### 4. 本地同时使用（可选）

云端跑了不代表本地不装。本地留一套，提交前就能发现问题，不用等 CI 返回：

```bash
pip install pre-commit
cd your-repo
pre-commit install        # 装进 git hooks
pre-commit run --all-files  # 手动全量跑一次
```

## 四、自动更新与自动修复

### 自动更新（autoupdate）

hooks 会过期：black、ruff、mypy 都在持续发新版。pre-commit.ci 按你设定的周期（默认每周一约 16:00 UTC）检查 `.pre-commit-config.yaml` 里各 hook 的版本，有新版就自动开一个更新 PR，标题默认是 `[pre-commit.ci] pre-commit autoupdate`。你要做的只是审查并合并。

两个细节：配置里的 `--freeze` 格式会被保留；`autoupdate_branch` 指定了目标分支时，更新 PR 发到那个分支而不是默认分支。注意 `autoupdate_branch` 等更新设置一律从**默认分支**上的 `.pre-commit-config.yaml` 读取，在特性分支上改了不生效。

### 自动修复（autofix）

任何 hook 在云端运行时改动了文件——无论它是格式化工具还是别的什么——pre-commit.ci 都会把改动自动推回 PR，commit message 默认为 `[pre-commit.ci] auto fixes from pre-commit.com hooks`。最常见的效果是：你提交的 PR 带着格式问题，check 先报红，随后修复被自动推回来，你审查合并即可。

两个例外行为值得记住：

- **机器人提交不会被修复**：官方说明 pre-commit.ci 会跑所有 PR 提交，但对 bots 创建的提交不推送修复，避免无限循环。
- **`autofix_prs: false` 时可手动触发**：在 PR 里评论或打上 label `pre-commit.ci autofix`，效果等同。

## 五、手动控制：重跑与跳过

**重跑一次检查**：在 PR 里评论 `pre-commit.ci run`（必须独立成行），或者给 PR 打上 `pre-commit.ci run` label。网络抖动导致的偶发失败靠它处理。

**跳过 push 触发的运行**：commit message 里带上 `[skip ci]`、`[ci skip]`、`[skip pre-commit.ci]` 或 `[pre-commit.ci skip]` 任一关键词。

**让某个 hook 只在本地跑**：用 `ci:` 段的 `skip`，效果等价于在环境里设 `SKIP=pylint pre-commit ...`：

```yaml
ci:
  skip: [pylint]

repos:
  - repo: local
    hooks:
      - id: pylint
        # ... 这个 hook 不会在 pre-commit.ci 上执行
```

## 六、与 GitHub Actions 配合

pre-commit.ci 不替代 CI/CD。它只管 pre-commit hooks 的执行与修复，测试、构建、部署仍归 GitHub Actions 管。按"hooks 在哪里跑"分两条路径。

### 方案 A：托管服务 + 分支保护门禁

hooks 交给 pre-commit.ci，Actions 只跑测试和构建。要让检查真正"挡住"合并，配置分支保护：

1. 仓库 **Settings → Branches → Add branch protection rule**；
2. 勾选 **Require status checks to pass before merging**；
3. 在搜索框里选中 `pre-commit.ci - pr`（也可以一并选中你的测试 check）。

之后 `pre-commit.ci - pr` 不通过，Merge 按钮就是灰的。

有一个成本问题要提前知道：pre-commit.ci 自动修复后会往 PR 推新提交，而新提交会再触发一轮你的 Actions workflow。私有仓库按分钟计费，这个"双跑"直接写进账单。服务本身没有提供"等它跑完再触发 Actions"的开关，常见缓解做法是给 workflow 配 concurrency 组：

```yaml
# .github/workflows/ci.yml
concurrency:
  group: ${{ github.workflow }}-${{ github.event.pull_request.number }}
  cancel-in-progress: true
```

同一 PR 上，新的提交会取消还在跑的旧 workflow，浪费的上限被压到一轮。

### 方案 B：Actions 里自跑 hooks

不想用主 App 的话，可以在 Actions 里用 pre-commit 官方的 `pre-commit/action` 跑 hooks，再接上 **pre-commit.ci lite**（同一团队的轻量产品，只做一件事：给 Actions 补上自动修复 PR 的能力）：

```yaml
on:
  pull_request:
  push:
    branches: [main]

jobs:
  main:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-python@v4
        with:
          python-version: 3.x
      - uses: pre-commit/action@v3.0.1
      - uses: pre-commit-ci/lite-action@v1.2.0
        if: always()
```

（workflow 骨架与 `lite-action` 官方 README 示例一致，`branches` 换成了常见的 `main`）

要点有三个：`lite-action` 必须是 job 的最后一步且带 `if: always()`，否则前面的步骤失败时它不会执行；它要求安装另一个 App（[pre-commit-ci-lite](https://github.com/apps/pre-commit-ci-lite)），step 名保持默认或包含 `pre-commit-ci-lite` 字样，App 靠这个找到对应的 workflow；付费计划附赠 lite pro，lite 本身的能力见官方 README。

两条路径怎么选：团队想要"零维护的云端检查 + 自动更新"，走方案 A；已经在 Actions 上有成熟的检查流水线、只缺自动修复，走方案 B。

## 七、团队仓库的实践建议

**更新频率按仓库性质选**。`autoupdate_schedule` 只有 `weekly`、`monthly`、`quarterly` 三档。活跃的业务仓库用默认的 `weekly`；稳定性优先的库可以放到 `monthly` 或 `quarterly`，减少更新 PR 的噪音。

**把配置文件本身纳入保护**。`.pre-commit-config.yaml` 是整个门禁的根——它被改了，所有检查的语义都变了。用 CODEOWNERS 指定它必须经特定的人审查：

```
# CODEOWNERS
.pre-commit-config.yaml @your-org/devops-team
```

**门禁的验收方式**。分支保护配好后，开一个故意带 trailing whitespace 的 PR 验证：`pre-commit.ci - pr` 先报红，随后自动修复推回，红转绿；若把 `pre-commit.ci - pr` 加进了必需检查，修复落地前合并按钮始终不可用。全流程走通，门禁才算生效。

## 八、常见问题

**Q: pre-commit.ci 和 GitHub Actions 里的 pre-commit action 有什么区别？**

前者是托管服务：App 装好就生效，带自动更新和自动修复，不占用你的 Actions 分钟数。后者（`pre-commit/action@v3.0.1`）是在你自己的 runner 上跑 hooks，免费额度内不花钱，但自动更新、缓存共享这些都要自己解决。两者的选择见第六节的方案 A/B。

**Q: 私有仓库收费吗？**

开源仓库永久免费。私有仓库和组织仓库支持走 [GitHub Marketplace](https://github.com/marketplace/pre-commit-ci) 的付费计划，分 Free、individual、startup、business 四档，具体价格以 Marketplace 页面为准。单租户或更大规模部署需联系官方邮箱。

**Q: 支持 GitLab 或 GitHub Enterprise 吗？**

不支持。官网明确目前只支持 GitHub。

**Q: 为什么我的 Actions 每个 PR 跑两遍？**

pre-commit.ci 自动修复推送了新提交，新提交触发新一轮 workflow。处理方式见第六节方案 A 的 concurrency 配置。

**Q: 某个 hook 在本地很有用但不想让 CI 跑，怎么办？**

写进 `ci:` 段的 `skip` 列表，见第五节。

---

## 自测题

回答下面 5 个问题，检验你对 pre-commit.ci 的理解：

1. 本地 pre-commit 有哪些绕过和失守的方式？pre-commit.ci 分别用什么机制堵住？
2. pre-commit.ci 的配置写在哪份文件里？`autoupdate_schedule` 有哪几档？
3. 自动修复（autofix）的触发条件是什么？哪类提交不会被自动修复？
4. 如何让 `pre-commit.ci - pr` 不过就不允许合并？去哪里配置？
5. pre-commit.ci 与 `pre-commit/action` + `lite-action` 的组合，各自的适用场景是什么？

3 题以上答不准的话，建议重看第二节和第六节。

<details>
<summary>参考答案</summary>

**题 1**：本地可被 `git commit --no-verify` 跳过，也可能因未装 pre-commit 或配置过期而失守。pre-commit.ci 把检查搬到云端独立执行，本地动作影响不到它；配置过期问题由"每次 PR 用仓库当前配置"和自动更新解决。

**题 2**：写在 `.pre-commit-config.yaml` 的 `ci:` 段（不存在独立的 `.pre-commit-ci.yaml`）。`autoupdate_schedule` 有 `weekly`、`monthly`、`quarterly` 三档，默认 `weekly`。

**题 3**：任何 hook 在运行中改动了文件就会触发 autofix，与具体是哪个工具无关。bots 创建的提交不会被自动修复。

**题 4**：仓库 Settings → Branches 的分支保护规则里，勾选 "Require status checks to pass before merging" 并选中 `pre-commit.ci - pr`。这是仓库设置，不写在任何 YAML 文件里。

**题 5**：托管 App 适合想要零维护、自动更新、缓存共享的团队；`pre-commit/action` + `lite-action` 适合已经以 Actions 为中心、只想补自动修复能力的仓库。

</details>

---

## 练习

### 练习一：跑通第一个云端检查

**目标**：在一个测试仓库装上 pre-commit ci，看到 `pre-commit.ci - pr` check 出现并变绿。

**步骤**：

1. 创建一个测试仓库，添加含 `pre-commit-hooks` 的最小 `.pre-commit-config.yaml`；
2. 从 [Marketplace](https://github.com/marketplace/pre-commit-ci) 安装 App，只选这个仓库；
3. 提交一个 PR；
4. 在 PR 的 Checks 标签下找到 `pre-commit.ci - pr`。

**通过标准**：check 存在且通过；若故意提交了带行尾空格的文件，几分钟后看到 pre-commit.ci 把修复推了回来。

### 练习二：观察自动更新 PR

**目标**：配置自动更新频率，观察更新 PR 的形态。

**提示**：

- 在 `.pre-commit-config.yaml` 里加 `ci: { autoupdate_schedule: weekly }`；
- 更新在每周一约 16:00 UTC 触发，开个日历提醒再回来看；
- 检查更新 PR 里改了什么（应该只有各 repo 的 `rev` 行）。

**通过标准**：收到标题为 `[pre-commit.ci] pre-commit autoupdate` 的 PR，改动只涉及版本号。

### 练习三：搭一个真的门禁

**目标**：把 `pre-commit.ci - pr` 设为必需检查，验证不合规代码无法合并。

**提示**：

- Settings → Branches → Add branch protection rule；
- 勾选 "Require status checks to pass before merging"，选中 `pre-commit.ci - pr`；
- 开一个 PR，趁修复还没推回时观察合并按钮的状态。

**通过标准**：`pre-commit.ci - pr` 未通过时，GitHub 阻止合并并提示必需检查失败；修复落地后按钮恢复可用。

---

## 进阶阅读路径

按这个顺序深入，每步解决一个具体问题：

1. **[pre-commit 官方文档](https://pre-commit.com/)**（先读）。hooks 怎么写、有哪些内置 hooks、本地工作流怎么排错，都在这里。不理解 pre-commit 本身，pre-commit.ci 的配置项也读不出含义。

2. **[pre-commit.ci 官网](https://pre-commit.ci/)**（第二读）。`ci:` 段全部配置项、默认值和自动更新调度的权威来源，本文第三节的内容以它为准。

3. **[pre-commit/action](https://github.com/pre-commit/action) 与 [pre-commit-ci/lite-action](https://github.com/pre-commit-ci/lite-action)**（第三读，走方案 B 时必读）。自跑方案的两个组件，README 里有完整的 workflow 示例和版本号。

4. **[GitHub 分支保护文档](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)**（配门禁时读）。必需状态检查、CODEOWNERS 与分支保护的组合用法。

5. **[pre-commit hooks 清单](https://pre-commit.com/hooks.html)**（可选）。想给仓库加更多检查时，先来这里找现成的 hook 仓库。

6. **[Ruff 文档](https://docs.astral.sh/ruff/)**（可选，Python 项目）。本文示例里 ruff 的 `--fix` 与 `ruff-format` 两个 hook 的分工，在它的文档里有完整说明。

---

## 小结

pre-commit.ci 把 pre-commit hooks 的执行从开发者本机搬到云端：配置就是 `.pre-commit-config.yaml` 里一个可选的 `ci:` 段，开源仓库免费，装上 App 即生效。它的三个自动化——PR 检查、格式修复、版本更新——各自对应本地流程的一个失守点；配合分支保护把 `pre-commit.ci - pr` 设为必需检查后，不合规的代码才真正进不了主干。

**相关资源：**

- [pre-commit ci（GitHub App）](https://github.com/apps/pre-commit-ci)
- [pre-commit 官方文档](https://pre-commit.com/)
- [pre-commit hooks 清单](https://pre-commit.com/hooks.html)
