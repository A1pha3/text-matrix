---
title: "ryanmcdermott/clean-code-javascript 精读：把 Clean Code 原则落到 JavaScript 工程实践"
date: "2026-07-02T21:02:26+08:00"
lastmod: "2026-10-06T00:00:00+08:00"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["JavaScript", "工程实践", "代码质量"]
description: "Ryan McDermott 把《Clean Code》原则落到 JavaScript 的开源笔记，94.7k Star，12 章节 46 条规则，每条配一组反例/正例。仓库 2024 年 7 月后停更，内容仍然稳定可用。"
author: text-matrix
slug: ryanmcdermott-clean-code-javascript-javascript-engineering-guide
github_repo: "ryanmcdermott/clean-code-javascript"
source_key: "gh:ryanmcdermott/clean-code-javascript"

---

# ryanmcdermott/clean-code-javascript 精读：把 Clean Code 原则落到 JavaScript 工程实践

> 一句话定位：把 Robert C. Martin 的《Clean Code》核心原则按 JavaScript 工程语境重写的开源手册，仓库 12 个章节、46 条规则，每条配一组可直接对比的反例/正例，Translation 节收录 20 个翻译条目。

## 项目是什么

`ryanmcdermott/clean-code-javascript`（仓库地址：<https://github.com/ryanmcdermott/clean-code-javascript>）当前 ★94,757（2026-10-06 读数），License MIT，仓库根只有 `README.md`、`LICENSE` 和 `.gitattributes` 三个文件——这是一份被社区当成"参考书"反复引用的工程笔记。它的副标题说得很克制：

> Software engineering principles, from Robert C. Martin's book *Clean Code*, adapted for JavaScript. This is not a style guide. It's a guide to producing readable, reusable, and refactorable software in JavaScript.

作者明确了两点：这不是 lint 规则集，不会在 CI 里和你的代码吵架；它关心的是代码能不能被下一个读它的人（含三个月后的你自己）读懂、重用、修改。

Introduction 里还有两句容易被忽略的自我定位，恰好是使用这本手册的正确姿势：

> Not every principle herein has to be strictly followed, and even fewer will be universally agreed upon. These are guidelines and nothing more.

> Knowing these won't immediately make you a better software developer... Every piece of code starts as a first draft, like wet clay getting shaped into its final form... Don't beat yourself up for first drafts that need improvement. Beat up the code instead!

翻译过来：这些是指南，不是必须逐条遵守的规范；知道了它们也不会立刻让你变成更好的工程师。代码初稿都是湿粘土，别苛责初稿，去改代码。

一个需要知道的时间线：仓库最后一次提交停在 2024 年 7 月 29 日，此后两年多没有更新。对这本手册来说，停更几乎不影响可用性——它讲的是命名、函数拆分、SOLID 这类不随框架迭代的底层知识，且 JavaScript 的 `class`、`async/await` 语法早已稳定。但反过来说，ES2022 之后的语法演进（比如 `#` 私有字段、装饰器）不会反映进来，"私有成员"一章给的方案还是闭包。

## 目录结构：12 章

整本手册按下面 12 个主题组织，从局部命名一路写到注释规范。各章体量差异很大：Functions 一章就有 18 条规则，而 Testing、Concurrency、Error Handling、Formatting 各只有一到两条：

1. **Introduction** — 总论，软件工程作为手艺的边界。
2. **Variables** — 7 条：可发音命名、统一词表、可搜索性、解释性变量、避免心算映射、不添加多余上下文、默认参数。
3. **Functions** — 18 条，全书最大章节：参数上限、单一职责、命名表意、一层抽象、去重复、避免副作用（两节）、不写全局、函数式优先、避免条件分支与类型检查、别过度优化、删除死代码。
4. **Objects and Data Structures** — 2 条：用 getter/setter、让对象拥有私有成员。
5. **Classes** — 3 条：ES2015/ES6 类优于 ES5 函数式写法、方法链、组合优先于继承。
6. **SOLID** — SRP / OCP / LSP / ISP / DIP 五条原则各配一组 JS 反例/正例，篇幅上是不折不扣的主干章节。
7. **Testing** — 唯一的规则条目是"每个测试只测一个概念"，前后是覆盖率与 TDD 的总论。
8. **Concurrency** — 2 条：用 Promise 替代回调、async/await 比 Promise then 链更干净。
9. **Error Handling** — 2 条：不忽略 catch 到的错误、不忽略 rejected promises。
10. **Formatting** — 2 条：大小写风格保持一致、函数调用者与被调用者就近放置。
11. **Comments** — 4 条：只给有业务逻辑复杂度的代码写注释、不留注释掉的代码、不写日志式注释、不用位置标记。
12. **Translation** — 各语言翻译索引（含简/繁中文）。

每一节都是"反例 → 正例 → 回到顶部"的固定节奏，作者用 `**Bad:**` / `**Good:**` 给出可直接对比的代码片段。这种结构对工程师很友好——读一段、改一段，比读一段理论再回去摸索代码高效得多。

下面挑出 7 个在工程里最高频踩坑的章节，附上原文片段和落地判断。规则名先按原文译出，方便和 README 对照。

## 第一节：Variables（命名是免费的可读性）

命名是这本书最朴素、却最容易拉开代码质量的章节。三个高频原则：

### 1. 用"可发音、可搜索"的命名

反例：

```javascript
// What the heck is 86400000 for?
setTimeout(blastOff, 86400000);
```

正例：

```javascript
const MILLISECONDS_PER_DAY = 60 * 60 * 24 * 1000;
setTimeout(blastOff, MILLISECONDS_PER_DAY);
```

工程判断：常量命名不是为了让 IDE 自动补全，而是为了让 grep 一次就能定位到全工程所有用法。`buddy.js` 和 ESLint 的 `no-magic-numbers` 规则可以直接机械化发现"裸数字"。

### 2. 别让读者做心算映射

反例：

```javascript
const locations = ["Austin", "New York", "San Francisco"];
locations.forEach(l => {
  doStuff();
  doSomeOtherStuff();
  dispatch(l); // l 是什么？
});
```

正例：

```javascript
locations.forEach(location => {
  doStuff();
  doSomeOtherStuff();
  dispatch(location);
});
```

工程判断：单字母 `l`、`i`、`j` 在循环里是 JS 历史遗留习惯，在多层闭包里几乎一定会引起"心算"。`forEach` / `map` / `filter` 这种高阶调用，把参数名字写长一点，是 0 成本的改进。

### 3. 默认参数替代短路写法

README 的反例是 `const breweryName = name || "Hipster Brew Co.";` 这样的短路兜底，正例直接把默认值写进签名：

```javascript
function createMicrobrewery(name = "Hipster Brew Co.") { /* ... */ }
```

注意一个容易踩的边界：默认参数只对 `undefined` 生效，对 `''`、`null`、`0`、`NaN` 不会替换。如果业务语义是"任何 falsy 值都回落到默认值"，要换用 `name || "Hipster Brew Co."`——`??` 只兜 `null`/`undefined`，语义和默认参数相同，解决不了这个问题。

## 第二节：Functions（短小 + 单一职责）

Functions 是全书最大的章节，18 条规则。核心命题是"函数应该做一件事"（*Functions should do one thing*）——作者在规则原文里给了它全书唯一的最高评级：

> This is by far the most important rule in software engineering. When functions do more than one thing, they are harder to compose, test, and reason about. If you take nothing else away from this guide other than this, you'll be ahead of many developers.

（这是软件工程里最重要的规则，没有之一。如果只从这本手册带走一条，就是它。）

### 1. 参数一到两个最理想，更多就传对象

README 的口径是：一到两个参数是理想情况，三个应尽量避免，再多就该合并——通常意味着函数想做的事太多了。JS 可以随手构造对象，用 ES2015 解构语法接收：

```javascript
function createMenu({ title, body, buttonText, cancellable }) { /* ... */ }

createMenu({ title: "Foo", body: "Bar", buttonText: "Baz", cancellable: true });
```

传对象的好处不只是"避免 4 个位置参数记错顺序"，README 列了四条：

- 函数签名一眼看到用了哪些属性。
- 在 JS 里能模拟"命名参数"。
- 解构出的原始值是值拷贝，可以避免一部分副作用（注意：解构出的对象和数组**不会**被克隆）。
- Linter 可以警告"有未使用的属性"，不解构就做不到。

### 2. 函数名要描述"它做了什么"

README 的反例是 `addToDate(date, month)`——从名字看不出加的是月还是日；正例是 `addMonthToDate(month, date)`。动词 + 宾语 + 位置信息齐全的名字，比单独一个动词更利于 IDE 搜索和阅读心智模型。

### 3. 副作用三连：克隆入参、别碰全局、函数式优先

这三条规则常被读者记在"Objects"章节名下，实际都在 Functions 章里：*Avoid Side Effects*（两节）、*Don't write to global functions*、*Favor functional programming over imperative programming*。

**避免对入参做 in-place 修改**（Avoid Side Effects part 2）。README 给了一个很具体的事故场景：用户点击 Purchase 按钮发起网络请求，弱网下 `purchase` 函数不停重试；重试间隙用户误点了另一个商品的 Add to Cart——`cart` 数组被原地修改，下一个重试请求就把误加的商品发了出去。修复方式是克隆、修改、返回克隆：

```javascript
const addItemToCart = (cart, item) => {
  return [...cart, { item, date: Date.now() }];
};
```

README 还补了两个边界，原文常被摘抄时丢掉：一是确实想修改入参的场景存在，但实践下来很少见，多数都能重构成无副作用写法；二是大对象克隆有性能成本，可以用 immutable-js 这类库摊平。入参数组/对象如果是上层持有的引用，原地修改会悄悄影响所有持有者，这是这类 bug 在生产里最经典的形态。

**不要污染全局**（Don't write to global functions）。反例是往 `Array.prototype` 上挂 `diff` 方法。作者的理由值得细读：你没法知道将来引入的库是否也定义了同名 `diff`、语义是否相同——直到生产环境抛异常你才会发现。改写原生 prototype 一旦发生，全工程的 `for...in` 遍历和 JSON 序列化都会受影响。

**函数式优先**（Favor functional programming over imperative programming）。统计程序员产出代码行数，命令式累加和 `reduce` 一对比，后者意图直接可见：

```javascript
const totalOutput = programmerOutput.reduce(
  (totalLines, output) => totalLines + output.linesOfCode,
  0
);
```

`reduce` / `map` / `filter` / `find` 写出来的代码副作用更少、测试更简单，`for (let i = 0; ...)` 式的命令式累加在新代码里基本可以淘汰。

Functions 章其余的规则——一层抽象、消除重复代码、避免条件分支（*Avoid conditionals*）、避免类型检查、别过度优化、删除死代码——也都值得通读一遍，尤其 *Remove dead code* 与前文 Comments 章的"注释掉的代码"互为呼应：死代码不该靠注释或分支开关留着，该交给版本控制系统。

## 第三节：Objects and Data Structures（封装数据访问）

这是全书最短的主干章节，只有两条规则：*Use getters and setters* 和 *Make objects have private members*。两条规定的是同一件事——不要让对象的内部表示直接暴露给外部。

### 1. 用 getter/setter 访问对象属性

README 给的理由清单：将来要在取值之外做别的事情时，不用改遍全工程的调用点；`set` 时加校验很简单；内部表示被封装住；取值赋值处加日志和错误处理都容易；还可以做惰性加载（比如先占位、用时再从服务端取）。反例与正例对比：

```javascript
// Bad: balance 裸露在外，任何调用方都能绕过校验直接改写
function makeBankAccount() {
  return { balance: 0 };
}
const account = makeBankAccount();
account.balance = 100;

// Good: 闭包持有 balance，只暴露读写函数
function makeBankAccount() {
  let balance = 0;
  function getBalance() { return balance; }
  function setBalance(amount) {
    // ... update 前先校验
    balance = amount;
  }
  return { getBalance, setBalance };
}
```

工程判断：这条在业务代码里的实际价值是"改动收口"。直接暴露属性时，"余额不能为负"这类约束只能散落在每个调用点；有了 setter，约束只写一处。

### 2. 让对象拥有私有成员

README 的方案是闭包（针对 ES5 及以下）：

```javascript
// Bad: name 挂在实例上，delete employee.name 之后 getName() 返回 undefined
const Employee = function (name) {
  this.name = name;
};

// Good: name 被闭包捕获，外界删不掉
function makeEmployee(name) {
  return {
    getName() { return name; }
  };
}
```

工程判断：这个例子如今有了新写法——ES2022 的 `#` 私有字段（`this.#name`）在语言层面解决了同一个问题。手册停在闭包方案是它 2024 年停更的体现之一，思路（内部状态不暴露）没有过时，语法可以换新。

## 第四节：Classes（ES2015/ES6 优于 ES5）

作者对 ES5 时代的"函数 + prototype"继承写法直接给出了"反例"，理由写在规则开头：用 ES5 很难写出可读的类继承、构造和方法定义；如果你确实需要继承（原文提醒：你可能根本不需要），那就用 ES2015/ES6 的 class。这句规则还带了两个常被摘抄丢掉的限定——在发现自己需要更大更复杂的对象之前，优先用小函数而不是类；下意识想写继承时，先想想组合能不能更好地建模问题：

```javascript
const Animal = function (age) {
  if (!(this instanceof Animal)) throw new Error("Instantiate Animal with `new`");
  this.age = age;
};
Animal.prototype.move = function move() {};
const Mammal = function (age, furColor) { /* ... */ };
Mammal.prototype = Object.create(Animal.prototype);
Mammal.prototype.constructor = Mammal;
```

正例：

```javascript
class Animal {
  constructor(age) { this.age = age; }
  move() { /* ... */ }
}
class Mammal extends Animal {
  constructor(age, furColor) { super(age); this.furColor = furColor; }
  liveBirth() { /* ... */ }
}
```

工程判断：这条不只是"用 class 语法糖"，而是顺带引入 `extends` / `super` 这种语义清晰的继承表达。如果团队还没升级到 ES2015+，这条原则带来的可读性差距会非常大。

Classes 章的第三条规则把话说透了：*Prefer composition over inheritance*——这条格言出自 GoF 的《Design Patterns》。在没有强需求时不要轻易引入继承，能用一个小对象持有另一个对象解决的，就别让两者形成 `instanceof` 关系。

## 第五节：Error Handling（别吞错误）

错误处理章节只有两条规则，主题是同一个：出错时别装作没事。

### 1. 不要忽略 catch 到的错误（Don't ignore caught errors）

作者开宗明义：抛错是好事，意味着运行时发现了问题并打断当前执行栈、（在 Node 里）终止进程、把堆栈打给你看。对应地，`catch` 到一个错误却什么都不做，等于亲手关掉这条报警通道；`console.log(error)` 也好不到哪去——错误会淹死在控制台的输出海洋里。

反例与正例：

```javascript
// Bad
try {
  functionThatMightThrow();
} catch (error) {
  console.log(error);
}

// Good
try {
  functionThatMightThrow();
} catch (error) {
  console.error(error);          // 比 console.log 醒目
  notifyUserOfError(error);      // 通知用户
  reportErrorToService(error);   // 上报监控服务
  // 或三者都做
}
```

工程判断：吞错误是大型前端项目里最难定位的问题之一。一个 `catch` 块至少要留下一条出路——显式恢复、上报，或者（确认无害时）加一行注释说明为什么吞，比如 `// 已重试 3 次仍失败，忽略以免阻塞首屏渲染`，而不是空的 `catch (e) {}`。

### 2. 不要忽略 rejected promises（Don't ignore rejected promises）

`.then()` 链里的错误被 `.catch(console.log)` 吞掉，和 `try/catch` 吞错误是同一种问题，README 给的正例结构完全相同：`console.error` / `notifyUserOfError` / `reportErrorToService` 三选一或都做。

工程判断：这条在 `async/await` 时代依然成立——`await` 一个会 reject 的 promise 不接 `try/catch`，错误一样无声无息。手册没用 `async/await` 示范这条规则，但不影响结论的迁移。

## 第六节：Comments（注释是道歉，不是必需品）

注释章节共 4 条规则，基调写在第一条里：只给有业务逻辑复杂度的代码写注释——"Comments are an apology, not a requirement. Good code mostly documents itself."（注释是道歉，不是要求；好代码大体自文档化。）反例是一个 `hashIt` 函数几乎每行都挂一条"做什么"式注释，`// The hash`、`// Length of string`、`// Loop through every character`——代码本身已经说清了这些。

### 1. 不要写 journal comments

反例：

```javascript
/**
 * 2016-12-20: Removed monads, didn't understand them (RM)
 * 2016-10-01: Improved using special monads (JP)
 * ...
 */
function combine(a, b) { return a + b; }
```

正例：什么都不写。版本控制系统自带日志。

### 2. 不要留注释掉的代码

`git log` 是历史，`// doOtherStuff();` 不是。注释掉的代码既不执行也不删除，会让读者怀疑它是否在某些边界场景里仍然生效。

### 3. 位置标记不是结构

```javascript
////////////////////////////////////////////////////////////////////////////////
// Scope Model Instantiation
////////////////////////////////////////////////////////////////////////////////
```

这种装饰条只是噪音。函数和缩进已经在视觉上给出了结构。

工程判断：注释只解释**why**，不解释**what**——`what` 由代码自身表达。`TODO` / `FIXME` / 关键业务约束的注释是允许的，但代码内部状态变更的"日志注释"、注释掉的代码、用 `=====` 切的伪章节，全部应该删除。

## 第七节：Concurrency（从回调到 async/await）

并发章节只有两条规则，讲的是同一条演进线：*Use Promises, not callbacks* 和 *Async/Await are even cleaner than Promises*。README 用"抓取 Wikipedia 上 Bob 大叔词条并写文件"这同一个任务做了三级对比——回调嵌套版本里，`get` 的回调里包着 `writeFile` 的回调，每个层级都要单独处理一遍错误；Promise 版本用 `.then` 链拉平，错误集中到末尾一个 `.catch`；async/await 版本最短：

```javascript
async function getCleanCodeArticle() {
  try {
    const body = await get("https://en.wikipedia.org/wiki/Robert_Cecil_Martin");
    await writeFile("article.html", body);
    console.log("File written");
  } catch (err) {
    console.error(err);
  }
}
```

工程判断（手册之外，标注为作者延伸）：JS 里"async 函数让异步代码看起来像同步代码"是个陷阱，连续写 5 个 `await` 会把 5 个独立的网络请求串成顺序执行。相互独立的异步任务应该用 `Promise.all` / `Promise.allSettled` 并行。这条手册没写——Concurrency 章的规则停在"用什么语法写异步"，没涉及"怎么组织多个异步"——但它是把这一章用好的必要补充。`async` 函数永远返回 `Promise`、部分团队用 `xxxAsync` 后缀区分同步异步命名，也属于同一类"手册之外"的社区惯例。

## 阅读路径建议

12 章不必一次读完。推荐两层读法：

**第一遍（1-2 小时，速读）**：Introduction → Variables → Functions → Objects → Classes → Comments。这一层是"命名 + 短小 + 注释"。改这一层的代码风险最低、收益最高，几乎所有团队都能在不引入新依赖的前提下落地。

**第二遍（2-3 小时，深读）**：SOLID → Testing → Concurrency → Error Handling → Formatting。这一层涉及设计取舍和工程节奏，需要和团队一起讨论"做到什么程度"。SOLID 五条不必五条都做，先看 Single Responsibility 和 Dependency Inversion 通常就够了。

读完之后把它当成**参考书**而不是**学习手册**——遇到 lint 规则触发时翻一节，遇到 PR review 卡住时翻一节，比一次性通读更可持续。

## 与中文翻译版的差异

README 的 Translation 节收录了 20 个翻译条目（西班牙语、俄语各有两个版本），覆盖约 19 种语言。简体中文有两个并行版本，新旧差别明显：

- [alivebao/clean-code-js](https://github.com/alivebao/clean-code-js) — 最早的中文版，目录只有 10 章，**没有 SOLID 章**，对应的是原仓库早期版本。
- [beginor/clean-code-javascript](https://github.com/beginor/clean-code-javascript) — 章节更全（含 SOLID），对应原文也更完整，2022 年后未再更新。

繁体中文版原为 AllJointTW 的仓库，2026-10-06 访问时已 301 重定向到 [trylovetom/clean-code-javascript](https://github.com/trylovetom/clean-code-javascript)。

翻译版能降低英文阅读门槛，反例/正例的代码块保留英文原样。考虑到原仓库 2024 年停更、翻译仓库停更更早，读到与本文描述对不上的地方时，以英文原版为准——尤其是想知道某条规则在原版里是否还存在的时候。

## 适用边界

适合：

- 团队希望统一一份"轻量级代码风格共识"，但又不想上 ESLint 全套规则集。
- 工程师从其他语言转 JS，希望一份"过来人"的工程笔记作为入门参考。
- Code review 卡在某条具体规则上，需要引用权威段落时。

不适合：

- 把它当 lint 规则集——仓库明确说 "this is not a style guide"。
- 直接把所有反例当"硬错误"——比如 `for (let i = 0; i < ...)` 在某些性能敏感的 hot path 里仍然是首选写法。
- 期待它覆盖新语法——仓库自 2024 年 7 月起没有提交，`#` 私有字段、装饰器、ES2022 之后的演进都不会出现在这里，相关实践要另找资料。
- 把它当完整设计手册——SOLID 章篇幅不小（约 450 行，五条原则各配一组反例/正例），但落点是"识别坏设计"，如何设计好的抽象仍需回到《Clean Code》原书或 Martin Fowler 的《Refactoring》。

## 结语

`clean-code-javascript` 的价值不在"教你新东西"，而在**给团队一份共同的代码语汇**：当两个人对"这个函数该不该拆"有分歧时，引一句 "Functions should do one thing" 比争论 5 分钟更快收敛。94,757 个 Star 和覆盖约 19 种语言的 20 个翻译版本，是它作为 JavaScript 社区事实标准的影响力证明；2024 年停更之后，它的角色已经从"活跃的开源项目"变成一份稳定存档的参考书——对一本讲命名与函数的书来说，这不是缺陷。

如果团队里还没有一份"代码审美基线"，它是一个起点；如果已经有了，可以把它当成新人 onboarding 的第一份参考资料。