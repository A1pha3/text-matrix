---
title: "Puppeteer：95k stars 的浏览器自动化事实标准，从 DevTools Protocol 到 WebDriver BiDi"
date: "2026-06-14T21:06:00+08:00"
slug: "puppeteer-chrome-firefox-automation-devtools-api-guide"
github_repo: "puppeteer/puppeteer"
source_key: "gh:puppeteer/puppeteer"
description: "Puppeteer 是约 95k stars 的浏览器自动化 Node.js 库，提供 Chrome/Firefox 的高级 API，基于 DevTools Protocol 和 WebDriver BiDi。本文从协议抽象、安装模式、locator API、Chrome DevTools MCP 集成等维度深度拆解。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["Puppeteer", "浏览器自动化"]
---

> **目标读者**：在 Node.js / TypeScript 工程里需要驱动浏览器做爬虫、E2E 测试、截图、自动化操作的工程师，以及想把现有自动化栈接入 AI Agent 的架构师。
> **核心问题**：在 Playwright、Selenium、Cypress、WebDriver 都已经存在的 2026 年，为什么 Puppeteer 仍然是浏览器自动化的事实标准？它真正不可替代的设计是什么？
> **事实边界**：本文基于 `puppeteer/puppeteer` 仓库 README、官方文档站 `pptr.dev` 与 `chrome-devtools-mcp` 仓库整理；性能数字、兼容性结论、路线图推测均不做事实陈述。

## §0 三分钟速览

Puppeteer 是 Chrome DevTools 团队维护的 Node.js 浏览器自动化库，GitHub 约 95k stars。它的核心设计是：

- **双包机制**：`puppeteer` 自带浏览器二进制，适合本地开发；`puppeteer-core` 纯 API 客户端，适合库作者和生产环境。
- **协议抽象**：把 Chrome DevTools Protocol (CDP) 和 WebDriver BiDi 两套协议收敛到同一套用户模型，让 Chrome 和 Firefox 共用一份业务代码。
- **locator API**：把"找元素"和"等元素可操作"绑定到一起，比经典的 `page.$` 更稳定。
- **AI Agent 集成**：通过 `chrome-devtools-mcp` 让 AI 助手直接操作浏览器，是 Chrome DevTools 团队的官方路径。

如果你只需要记住一件事：**Puppeteer 不是测试框架，而是挂到任何测试、抓取、Agent 栈里的浏览器驱动原语。**

## §1 本文覆盖范围

本文会讲清楚以下 5 件事：

1. **安装时的真实坑点**：现代包管理器默认拦截 postinstall 脚本，浏览器二进制不会自动下载。
2. **双包机制的设计动机**：为什么要把"浏览器管理"和"API 客户端"拆成两个包。
3. **locator API 为什么稳**：它把选择器从字符串变成"按属性等待 + 重试"的对象。
4. **协议抽象的工程意义**：Puppeteer 如何把 CDP 和 BiDi 的差异吃进 `Connection` 层，让上层业务代码不用改。
5. **AI Agent 集成的两条路径**：`chrome-devtools-mcp`（Agent 操作浏览器）和 WebMCP（页面暴露能力给 Agent）。

本文**不会**展开：

- Puppeteer 的完整 API 列表（请查 [pptr.dev](https://pptr.dev/)）
- Playwright / Selenium 的详细对比（只给选型建议）
- CDP / BiDi 协议的完整规范（只讲 Puppeteer 如何抽象它们）

## 阅读导航

- 想快速跑起来：直接看 `§4 安装与最小示例`
- 想搞清 `puppeteer` 与 `puppeteer-core` 区别：看 `§5 双包机制`
- 想理解 locator API 与无障碍选择器：看 `§6 元素定位`
- 想理解协议层抽象：看 `§7 协议抽象与源码结构`
- 想做 AI Agent 集成：看 `§8 Chrome DevTools MCP 与 WebMCP`
- 想评估是否要选它：看 `§9 适用边界与选型`
- 想自测掌握程度：看 `§12 自测清单`

## §2 学习目标

完成本文后，你应该能够：

- 区分 `puppeteer` 与 `puppeteer-core` 的边界，知道什么时候该选哪个
- 解释 Puppeteer 在底层如何用 DevTools Protocol 与 WebDriver BiDi 抽象不同浏览器
- 用 locator API 写出可读性高、不易脆的选择器
- 在安装时处理现代包管理器对 postinstall 脚本的拦截
- 评估是否需要 Puppeteer，以及在什么场景下应该让位给 Playwright、Selenium 或云浏览器平台
- 知道 Chrome DevTools MCP、WebMCP 等 AI Agent 集成路径

## §3 核心判断

Puppeteer 是 Chrome DevTools 团队为 DevTools Protocol 量身打造的高级封装，也是 WebDriver BiDi 在 Node.js 侧的官方实现者。

它的产品形态不是"另一个测试框架"，而是"一组可以挂到任何测试、抓取、Agent 栈里的浏览器驱动原语"。理解 Puppeteer 的关键不是 API 列表，而是它如何把两套互不兼容的协议（CDP、BiDi）抽象成同一套用户模型，并在这个模型上让 Chrome 与 Firefox 共用一份 API。

下面这张图先给出系统地图：

```
┌──────────────────────────────────────────────────────────────┐
│  用户脚本（Node.js / TypeScript / Agent Runtime）             │
│  await page.locator('::-p-aria(Search)').fill('...');        │
└──────────────────────────┬───────────────────────────────────┘
                           │ Puppeteer API（locator / page / browser）
                           ▼
┌──────────────────────────────────────────────────────────────┐
│  连接器层（Connection / BrowserFetcher / Launcher）            │
│  - puppeteer-core:           纯 API + 协议客户端            │
│  - puppeteer:                下载并管理匹配的 Chromium       │
└──────────────────────────┬───────────────────────────────────┘
                           │ 二选一协议驱动
            ┌──────────────┴──────────────┐
            ▼                             ▼
   ┌─────────────────┐            ┌─────────────────┐
   │  CDP 客户端      │            │  WebDriver BiDi  │
   │  Chrome DevTools │            │  Firefox / 未来  │
   │  Protocol        │            │  标准 W3C 协议   │
   └────────┬────────┘            └────────┬────────┘
            ▼                             ▼
       ┌─────────┐                    ┌─────────┐
       │ Chrome  │                    │ Firefox │
       └─────────┘                    └─────────┘
```

读完这张图再去读后面的章节，几乎所有问题都能被定位到其中某一层：安装为什么下浏览器？因为 `puppeteer` 包要管理浏览器二进制。为什么能跑 Firefox？因为抽象层把浏览器差异收敛到协议层。locator 怎么稳？因为它把选择器从字符串变成"按属性等待 + 重试"的对象。

## §4 安装与最小示例

### 4.1 一条命令安装

```bash
npm i puppeteer
```

`puppeteer` 是一个"自带浏览器"的发行版：安装过程中会触发 postinstall 脚本，下载与当前 Node 版本兼容的 Chromium，并缓存到 `~/.cache/puppeteer/`。这个脚本是否执行，取决于包管理器是否默认放行依赖安装脚本，见下一节。

### 4.2 现代包管理器下的真实坑点

如果你的项目使用 pnpm、Yarn Berry（Yarn 2+）、Bun、Deno，或 npm 12 及更新版本，依赖安装脚本默认被拦截，浏览器不会被自动下载，运行时再尝试 `puppeteer.launch()` 会找不到 Chromium。npm 从 v12（2026 年 7 月发布）起也默认阻止依赖安装脚本，需要通过 `allowScripts` 字段显式放行；npm 11.16+ 会在安装时给出相关警告。

官方提供了两种修复路径。

```bash
# 方案 A：手工触发浏览器下载
npx puppeteer browsers install

# 方案 B：把 puppeteer 加进允许执行的脚本白名单
# package.json
{
  "pnpm": { "onlyBuiltDependencies": ["puppeteer"] },
  "allowScripts": { "puppeteer": true }
}
```

方案 A 对任何包管理器都有效；方案 B 中 `allowScripts` 由 npm 读取，`pnpm` 字段由 pnpm 读取。官方文档把这一节加粗提示，因为它是 CI 里最常见的安装失败原因——装完不等于能用。

### 4.3 最小可运行示例

下面这段代码来自 README，能跑通就能确认整个链路是健康的：

```ts
import puppeteer from 'puppeteer';
// 或 import puppeteer from 'puppeteer-core';

const browser = await puppeteer.launch();
const page = await browser.newPage();

await page.goto('https://developer.chrome.com/');
await page.setViewport({ width: 1080, height: 1024 });

await page.keyboard.press('/'); // 打开站内搜索
await page.locator('::-p-aria(Search)').fill('automate beyond recorder');
await page.locator('.devsite-result-item-link').click();

const textSelector = await page
  .locator('::-p-text(Customize and automate)')
  .waitHandle();
const fullTitle = await textSelector?.evaluate(el => el.textContent);

console.log('The title of this blog post is "%s".', fullTitle);
await browser.close();
```

这段示例包含 5 个关键动作，覆盖了 Puppeteer 的最小心智模型：

- 启动浏览器（`launch`）
- 打开新页签（`newPage`）
- 导航到 URL（`goto`）
- 设置视口（`setViewport`）
- 用无障碍属性定位并操作元素（`locator(...).fill / click`）

如果这 5 步都能跑，下游无论加多少复杂逻辑，都不会再回到"装环境"这一步。

## §5 双包机制：puppeteer 与 puppeteer-core

双包机制是 Puppeteer 里最容易被忽略、但最值得先弄明白的一个设计。

### 5.1 两个包的职责划分

| 维度 | `puppeteer-core` | `puppeteer` |
| --- | --- | --- |
| 是否下载浏览器 | 否 | 是（postinstall） |
| 是否管理浏览器版本 | 否 | 是（自动选择匹配版本） |
| 适用场景 | 库作者、Docker 镜像、生产环境 | 本地开发、CI 起步、原型 |
| 体积差异 | 不带浏览器二进制，体积明显更小 | 自带匹配的 Chromium 二进制，体积更大 |

设计动机是工程上反复出现的矛盾：

- 想把 Puppeteer 作为依赖打进自己的库？把浏览器二进制也带进去不合理。
- 想在 CI / Docker 里精准控制浏览器版本？让 npm 自动选版本会失控。

把"浏览器管理"与"API 客户端"两件事拆成两个包，是 Puppeteer 团队对这一矛盾的官方解。

### 5.2 选哪个，怎么选

| 你的角色 | 推荐选择 | 原因 |
| --- | --- | --- |
| 写一个会被别人引用的库 | `puppeteer-core` | 不要让别人被迫下载 Chromium |
| 在 Dockerfile / CI 里跑 E2E | `puppeteer-core` + 自行安装 Chromium | 浏览器版本显式可控 |
| 内部工具、个人项目、学习 | `puppeteer` | 一条命令装好 |
| 服务器端批量爬取（生产） | `puppeteer-core` + 系统 Chromium | 不要每次部署都重新下载浏览器二进制 |

> **实战经验**：`puppeteer` 包的 postinstall 会自动选择与当前 Node 版本兼容的 Chromium，这在生产环境经常与运维侧的版本管控冲突。生产侧统一用 `puppeteer-core`，把 Chromium 装到 `apt` / 容器基础镜像等系统级位置，由运维负责版本号，更稳。

## §6 元素定位：locator API 与无障碍选择器

### 6.1 经典 selector 的脆弱性

```js
// 写法 1：CSS 选择器
await page.click('#root > div > ul > li:nth-child(3) > a');

// 写法 2：XPath
await page.click('//a[contains(text(),"提交")]');
```

问题：

1. 页面结构稍有改动，选择器就会失效
2. `page.$` 是单次查询，元素还没渲染时返回 `null`，要手动配 `waitForSelector`
3. `page.click` 虽然会等元素出现，但不检查元素是否可操作——被遮挡、禁用、仍在动画中的元素，点击会落空或报错

Puppeteer 在较新版本中引入 `locator` 对象，把"找元素"和"等元素可操作"绑定到一起：

```ts
const searchBox = page.locator('::-p-aria(Search)');
await searchBox.fill('automate beyond recorder'); // 自动等待 + 自动重试
```

`locator` 不是单次查询，而是"按属性持续解析"的句柄。多次操作同一元素时无需重复查询，避免了 `querySelector` 的竞态。

### 6.2 Puppeteer 自定义伪类

README 给出了三种官方伪类：

| 伪类 | 用途 | 典型场景 |
| --- | --- | --- |
| `::-p-aria(name)` | 按 ARIA 无障碍属性定位 | 屏幕阅读器语义化的页面 |
| `::-p-text(text)` | 按文本内容（精确或正则）定位 | 业务语义清晰的页面 |
| `::-p-xpath(xpath)` | XPath 封装 | 复杂层级 |

这三种伪类的共同点是**与 CSS 类名解耦**。现代前端框架动辄 BEM、Atomic CSS、Hash 类名（`css-1a2b3c`），CSS 选择器的稳定性持续走低；按 ARIA / 文本定位则天然更稳。

### 6.3 等元素 / 等导航的"句柄"语义

```ts
// 旧写法：等待与操作拆成两条命令
await page.waitForSelector('.result');
const handle = await page.$('.result');
const text = await handle.evaluate(el => el.textContent);

// 新写法：等待绑定在 locator 上，可复用
const result = page.locator('.result');
await result.waitHandle();           // 等到能拿到句柄
const text = await result.evaluate(el => el.textContent);
```

旧写法每次操作都要单独写一条等待命令；新写法把"等元素出现"绑定在 locator 对象上，同一元素多次操作不用重复等待。这种写法让脚本与真实用户路径同步：用户也是先看到搜索结果，再去读第一条的标题。脚本的等待路径与认知路径一致，是定位 API 最深的设计价值。

## §7 协议抽象与源码结构

> 本节是"原理拆解"部分，建议带着 §3 的系统地图一起读。

### 7.1 两条协议，一套用户模型

Puppeteer 同时支持两套底层协议：

- **Chrome DevTools Protocol (CDP)**：Chrome 团队主推的基于 WebSocket 的 JSON-RPC 协议。覆盖页面、网络、运行时、DOM、Debugger、性能等十几类域（domain）。
- **WebDriver BiDi**：W3C 推进中的下一代浏览器驱动协议，目标是与 Selenium WebDriver 的语义兼容。Firefox 的现代实现走这条路。

Puppeteer 的抽象方式是：**用户侧 API 只暴露一个统一模型，底层通过协议适配层把两套协议映射到同一组对象**。这就是为什么你可以写：

```ts
await puppeteer.launch({ browser: 'firefox' });
```

而不用改任何业务代码。协议差异被吃在了 `Puppeteer.connect` 与 `Connection` 这一层。

### 7.2 关键模块划分

Puppeteer 把"用户 API"与"协议实现"分成几块稳定边界。下面这些路径是仓库中能反复看到、且与 README/官方文档相互印证的层级（具体文件名会随版本变化，但边界长期稳定）：

| 模块 | 职责 |
| --- | --- |
| `api/` | 暴露给用户的 `Page`、`Browser`、`Locator`、`ElementHandle` 等高级对象 |
| `cdp/` | Chrome DevTools Protocol 客户端，封装各 domain 的命令与事件 |
| `bidi/` | WebDriver BiDi 解析与映射 |
| `common/` | 跨协议的通用数据结构、断言工具、调试器基础设施 |
| `packages/puppeteer/` | `puppeteer` 包特有：浏览器下载、版本管理、`launcher` 默认参数 |
| `packages/browsers/` | 独立的浏览器管理子包，被 `puppeteer` 与 `puppeteer-core` 共用 |
| `tools/` | 协议 IDL、CDP 类型生成、CI 工具 |

值得关注的工程取舍（基于模块边界与 README 公开描述的推断，不构成对源码细节的事实陈述）：

- **协议生成自动化**：CDP 协议描述文件（JSON）变化后，TypeScript 客户端类型会被重新生成。这意味着用户在 IDE 里看到的类型与 Chromium 真实协议保持一致，避免"代码能过、运行时报 unknown domain"。
- **跨协议共享数据结构**：几何与值对象在 `common/` 下被两套协议共用，避免 CDP 字段与 BiDi 字段在用户侧分裂成两套类型。
- **浏览器作为子包**：浏览器下载与版本目录被抽到独立包（`@puppeteer/browsers`），使其可以被 `puppeteer` 与 `puppeteer-core` 两个发行版共用。

### 7.3 "协议层 = 浏览器兼容边界"的工程意义

把协议层作为浏览器兼容边界，等于告诉上层用户："协议兼容的部分由 Puppeteer 维护，协议没覆盖的部分请直接走底层"。这个边界在以下场景会被直接感受到：

- 想录制 HAR（HTTP Archive）？Puppeteer 本身没有 `page.har()`，需要借助第三方库（如 `puppeteer-har`）或在 `page.on('request' / 'response')` 事件上自行收集；CDP 的 `Network` 域提供底层数据。
- 想监听 Firefox 的控制台输出？BiDi 提供 `console` 事件，Puppeteer 用统一的 `ConsoleMessage` 对象暴露，和 CDP 路径共用同一套事件 API。
- 想用 Chrome 专属的 Tracing 域？Puppeteer 提供 `tracing.start / stop`，但调用前会自动判断协议，不支持的浏览器直接抛错而不是静默忽略。

## §8 Chrome DevTools MCP 与 WebMCP：Puppeteer 的 AI 边界

### 8.1 chrome-devtools-mcp

README 直接提到：

> Install [`chrome-devtools-mcp`](https://github.com/ChromeDevTools/chrome-devtools-mcp), a Puppeteer-based MCP server for browser automation and debugging.

这是 Chrome DevTools 团队发布的 MCP（Model Context Protocol）服务器，**底层直接使用 Puppeteer**。把 MCP 工具列表暴露给 Claude / Cursor / Copilot 之类的 AI 助手后，模型就能"看到"页面、点击元素、抓控制台、看网络请求。

为什么这层集成放在 Puppeteer 而不是 Playwright？两个原因：

1. Puppeteer 由 Chrome DevTools 团队维护，CDP 协议演进会首先反映在这里，MCP 服务器能拿到最新能力
2. Puppeteer 与 Chrome 的版本对齐比第三方工具更紧，MCP 服务器在 Chromium 边角能力（Tracing、Coverage、Animation 等）上能直接复用

### 8.2 WebMCP：浏览器侧暴露工具给模型

WebMCP 不是 Puppeteer 的功能，而是 W3C Web Machine Learning Community Group 起草的浏览器标准（目前为 [Draft Community Group Report](https://webmachinelearning.github.io/webmcp/)），由 Google 与 Microsoft 的工程师共同编辑，在 Chrome 上以 origin trial 形式逐步开放。它的思路与 MCP 相反：不是 Agent 驱动浏览器，而是网页通过 `document.modelContext.registerTool()` 主动声明一组结构化工具（名称、描述、JSON Schema、execute 回调），让浏览器侧的 Agent 直接调用。

Puppeteer 在 [v24.41.0](https://pptr.dev/guides/webmcp) 加入了对该 API 的原生支持，可以在 Node 侧枚举页面注册的工具并执行它们。它目前要求 Chrome 150 及以上版本，并用 `--enable-features=WebMCP` 启动浏览器才开放。这条路径还很新，值得当作长期信号记下来：

| 方向 | 谁主动 | 典型用例 |
| --- | --- | --- |
| chrome-devtools-mcp | Agent 调用 Puppeteer 操作浏览器 | 调试、抓信息、自动修复 UI |
| WebMCP | 页面注册工具给 Agent | 业务页面直接把能力暴露给 Agent |

两条路方向相反，覆盖的是同一件事的两端：前者解决"Agent 怎么操作别人的页面"，后者解决"自己的页面怎么被 Agent 调用"。

> WebMCP 目前仍是实验性 API（Chromium origin trial），规范处于草案阶段，接口可能在稳定前继续变动；本文不对其最终形态做任何承诺。

### 8.3 一个任务流案例：让 AI 助手自动生成登录态截图

把 MCP 集成放进一个完整任务里，可以看到 Puppeteer 的角色：

```
1. 用户: "帮我截一下登录态的个人中心页"
2. Agent → chrome-devtools-mcp → list_pages
3. MCP → puppeteer.connection → CDP: Target.getTargets
4. Agent 选择"已登录 Chrome Profile"那个 target
5. Agent → chrome-devtools-mcp → navigate("https://app.example.com/home")
6. MCP → page.goto(...) → CDP: Page.navigate
7. Agent → chrome-devtools-mcp → evaluate("document.title")
8. MCP → page.evaluate → CDP: Runtime.evaluate
9. Agent → chrome-devtools-mcp → screenshot
10. MCP → page.screenshot → CDP: Page.captureScreenshot
11. 返回 base64 编码图片给 Agent
12. Agent 把图片展示给用户
```

每一步都在 Puppeteer API 表面之上，没有任何一步绕过 Puppeteer 直连 CDP。这是 chrome-devtools-mcp 选 Puppeteer 作为底层的根本原因：让浏览器自动化能力的边界与 Puppeteer 的边界保持一致，模型不需要自己理解 CDP 的复杂事件模型。

## §9 适用边界与选型

### 9.1 仍然选 Puppeteer 的场景

| 场景 | 为什么适合 Puppeteer |
| --- | --- |
| Chrome DevTools 协议层特性（Tracing、Coverage、Animation） | 协议与库同源，能力最完整 |
| 把浏览器能力接入 AI Agent（Claude / Copilot / Cursor） | chrome-devtools-mcp 是官方路径 |
| Firefox 现代自动化（WebDriver BiDi） | BiDi 路径在 Puppeteer 里是 first-class |
| 内部爬虫、截图、PDF 生成 | 库成熟、生态丰富、坑多但解法也多 |
| Chrome 内部团队的协议级调试需求 | 协议 IDL 与客户端同源 |

### 9.2 让位给其他方案的场景

| 场景 | 更合适的方案 | 原因 |
| --- | --- | --- |
| 跨浏览器矩阵测试（Chrome / Firefox / Safari） | Playwright | Safari 支持更早、更稳 |
| 大规模企业级测试组织（fixture / report / parallel） | Playwright / Cypress | 测试框架级抽象更完整 |
| 严格 W3C WebDriver 兼容 | Selenium WebDriver | 协议与生态更匹配 |
| 不想自己管 Chromium / Firefox 二进制 | 云浏览器平台（Browserless / Browserbase） | 基础设施外包 |
| 高并发无头浏览（每秒数千页） | 面向爬虫的专用浏览器或云抓取平台 | 启动开销、指纹与反爬策略不同 |

### 9.3 一句话决策原则

> **如果你只跑 Chrome，且希望以最少的胶水代码接通 AI Agent / 协议层特性，选 Puppeteer；如果你需要跨浏览器 + 测试框架级抽象，选 Playwright；如果你只关心"AI Agent 用得最舒服的浏览器接口"，选云浏览器 MCP 平台。**

## §10 常见问题与边界

> 下面这些条目只在仓库 README 与官方文档能直接确认的范围内作答；不确定的兼容性结论不写成事实。

### 10.1 安装时 Chromium 没下载下来

按 §4.2 的方式二选一：手工 `npx puppeteer browsers install`，或在 `package.json` 配置 `onlyBuiltDependencies` / `allowScripts`。这是 CI 里最常见的"启动失败"原因。

### 10.2 `locator` 和 `page.$` 有什么区别

`page.$` 是 `querySelector` 风格，单次查询，返回 `ElementHandle | null`，不等元素出现；`page.locator` 返回的是"按表达式持续解析"的句柄，`fill / click` 时自动等可交互。建议新代码统一用 `locator`。

### 10.3 想在生产跑但不想每次部署都重新下载浏览器二进制

用 `puppeteer-core`，把 Chromium 装到系统级（`apt install chromium`），通过 `executablePath` 指向。这样镜像只多几十 MB，且版本受系统包管理控制。

### 10.4 想跑 Firefox

`puppeteer.launch({ browser: 'firefox' })` 通过 WebDriver BiDi 协议接入 Firefox：`puppeteer` 包会自动下载匹配的 Firefox 二进制，`puppeteer-core` 需要自行安装。Firefox 没有 CDP 通道，依赖 CDP 域的能力（如 Tracing、Coverage）不可用。

### 10.5 想接 AI 编程助手

直接装 `chrome-devtools-mcp`（见 §8.1），让 MCP 客户端列出它的工具集。不需要再写一层 Puppeteer 适配——MCP 服务器本身就是 Puppeteer 的封装。

## §11 学习练习

### 练习 1：跑通最小示例（Level 1）

**任务**：把 §4.3 的最小示例跑起来，成功打印博客标题。

**验证标准**：
- 能成功启动浏览器
- 能导航到 `https://developer.chrome.com/`
- 能打印出博客标题

**常见坑**：
- Chromium 没下载：按 §4.2 修复
- 网络超时：检查是否需要代理
- locator 找不到元素：网站结构可能变了，按 F12 检查选择器

### 练习 2：用 locator 重写旧代码（Level 2）

**任务**：找一个你现有的 Puppeteer 脚本，把所有的 `page.$` / `page.click` 改成 `page.locator`。

**验证标准**：
- 新脚本能跑通原有逻辑
- 稳定性有明显提升（不再需要手写 `waitForSelector`）
- 代码可读性更高

**提示**：优先改那些经常因为"元素还没出现"而失败的脚本。

### 练习 3：接入 chrome-devtools-mcp（Level 3）

**任务**：安装 `chrome-devtools-mcp`，让你的 AI 助手能操作浏览器。

**步骤**：
1. 在 MCP 客户端里注册服务器：`npx -y chrome-devtools-mcp@latest`（或按客户端文档用 `claude mcp add chrome-devtools npx -y chrome-devtools-mcp@latest` 这类命令）
2. 在 Claude / Cursor / Copilot 里配置 MCP 客户端
3. 让 AI 助手帮你截图、抓控制台、填表单

**验证标准**：
- AI 助手能列出当前打开的页面
- AI 助手能截图
- AI 助手能执行简单操作（点击、填表）

### 练习 4：生产环境部署（Level 4）

**任务**：在 Docker 里部署一个使用 Puppeteer 的服务。

**要求**：
- 使用 `puppeteer-core`
- 把 Chromium 装到系统级
- 处理好字体、时区、沙箱等边角问题

**验证标准**：
- 镜像体积小（< 500 MB）
- 启动快（< 3 秒）
- 稳定运行 7 天以上

## §12 自测清单

完成本文学习后，用这份清单自检：

### 基础概念
- [ ] 我能解释 `puppeteer` 与 `puppeteer-core` 的区别
- [ ] 我知道什么时候该用哪个包
- [ ] 我能解释为什么现代包管理器会拦截 postinstall 脚本

### 元素定位
- [ ] 我能解释 locator API 比经典 selector 稳在哪里
- [ ] 我会用 `::-p-aria`、`::-p-text`、`::-p-xpath` 三种伪类
- [ ] 我知道什么时候该用 locator，什么时候可以用 `page.$`

### 协议抽象
- [ ] 我能解释 CDP 和 BiDi 的区别
- [ ] 我知道 Puppeteer 如何抽象这两套协议
- [ ] 我知道为什么 `launch({ browser: 'firefox' })` 不需要改业务代码

### AI Agent 集成
- [ ] 我知道 chrome-devtools-mcp 是什么
- [ ] 我知道 WebMCP 是什么
- [ ] 我能解释这两条路径的区别

### 选型决策
- [ ] 我知道什么时候该选 Puppeteer
- [ ] 我知道什么时候该让位给 Playwright / Selenium
- [ ] 我能给新项目推荐合适的浏览器自动化方案

**评分标准**：
- 勾选 ≥ 90%：掌握良好，可以看进阶路径
- 勾选 70-89%：掌握基本，建议重读未勾选的部分
- 勾选 < 70%：建议从头再读一遍，并做完所有练习

## §13 进阶路径

### 初级 → 中级

**目标**：能够独立完成日常工作

**必备技能**：
- [ ] 掌握 Puppeteer 核心 API（Page、Browser、Locator）
- [ ] 能够写出稳定的自动化脚本
- [ ] 能够排查常见问题（元素找不到、超时、协议错误）
- [ ] 能够在 CI / Docker 里部署

**推荐资源**：
- 本文（多读几遍）
- [pptr.dev 官方文档](https://pptr.dev/)
- Puppeteer GitHub Issues（看别人踩过的坑）

**评估标准**：
- 能够独立完成一个自动化需求
- 能够读懂并修改他人代码
- 能够定位和修复常见 bug

### 中级 → 高级

**目标**：能够解决复杂问题

**必备技能**：
- [ ] 深入理解 CDP 和 BiDi 协议
- [ ] 能够设计自动化架构（并发、队列、容错）
- [ ] 能够优化性能（启动速度、内存占用）
- [ ] 能够指导初级开发者

**推荐资源**：
- CDP 协议文档（[chromedevtools.github.io](https://chromedevtools.github.io/devtools-protocol/)）
- WebDriver BiDi 规范
- Puppeteer 源码（重点看 `cdp/` 和 `bidi/` 模块）

**评估标准**：
- 能够独立设计中等复杂度的自动化系统
- 能够定位和解决生产环境问题
- 能够进行技术分享和代码评审

### 高级 → 专家

**目标**：能够制定技术方向

**必备技能**：
- [ ] 深刻理解浏览器自动化本质和演进趋势
- [ ] 能够制定团队的最佳实践
- [ ] 能够解决跨领域复杂问题（反爬、性能、稳定性）
- [ ] 能够贡献到 Puppeteer 社区

**推荐资源**：
- 浏览器内核源码（Chromium / Firefox）
- 行业会议和技术博客
- 参与 Puppeteer 社区（提 Issue、提 PR）

**评估标准**：
- 团队遇到浏览器自动化问题会向你求助
- 你写的代码/文档成为团队参考标准
- 你能预判技术趋势并提前布局

## §14 总结

Puppeteer 在 2026 年仍然是浏览器自动化的事实标准之一，原因不在 API 表面，而在三个层面的工程判断：

1. **包拆分**：`puppeteer` 与 `puppeteer-core` 把"自带浏览器"与"纯客户端"两种部署场景解耦，让上层库和 CI 都能找到自己的形态。
2. **协议抽象**：把 CDP 与 WebDriver BiDi 都收敛到同一套用户模型，让 Chrome 与 Firefox 共用一份业务代码。
3. **AI 边界**：通过 `chrome-devtools-mcp` 与 WebMCP，把自己放到 AI Agent 操作浏览器的官方路径上，而不是被某个第三方 Agent 框架旁路掉。

如果你今天要做一个 Node.js / TypeScript 工程，需要稳定的浏览器驱动，先把 `puppeteer-core` 装上、把 Chromium 装到系统层、再用 `locator` 写第一批脚本。这三步走完，再考虑要不要换框架。

---
**进一步阅读**：
- [chrome-devtools-mcp](https://github.com/ChromeDevTools/chrome-devtools-mcp)：Puppeteer 上层的 MCP 集成入口
- [pptr.dev 官方文档](https://pptr.dev/)：完整 API 与浏览器兼容矩阵
- [WebDriver BiDi 规范](https://pptr.dev/webdriver-bidi)：Firefox / W3C 路径的协议说明
