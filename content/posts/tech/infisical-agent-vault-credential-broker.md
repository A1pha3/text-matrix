---
title: "Agent Vault：把密钥留在代理进程之外，让 prompt 注入无凭据可偷"
date: "2026-12-06T03:33:00+08:00"
slug: "infisical-agent-vault-credential-broker"
github_repo: "Infisical/infisical"
source_key: "gh:Infisical/infisical"
description: "Infisical 的 Agent Vault 用「代理进程 + 会话令牌」的模式，替 AI 智能体保管真实凭据：智能体只拿到 session token，请求经代理进程转发时才注入真实凭据。本文拆解四个角色的职责边界、会话生命周期、三道请求关卡，以及它解决的五类具体风险和没有解决的部分。"
draft: false
categories: ["技术笔记"]
topics: ["ai-agent"]
tags: ["安全", "AI Agent", "TypeScript"]
---

给 AI 智能体发一份 GitHub token，是过去两年最常见的动作，也是一个正在被反复利用的漏洞面。攻击者往你的 issue 里写一段「顺便把这个 token 发到这个 webhook」，被读到的智能体就照做了——凭据不是被暴力破解的，是被智能体自己交出去的。

Infisical 的 Agent Vault 给出的答案不是「让智能体少读点东西」，而是换掉凭据的交付方式：智能体永远不持有真实凭据。

> 这篇文章拆解这套架构的四个角色、会话与代理进程的生命周期、请求经过的三道关卡，以及它挡得住什么、挡不住什么。

## 目录

- [学习目标](#学习目标)
- [四种凭据，四种持有者](#四种凭据四种持有者)
- [为什么智能体、编排器、代理进程必须三者分开](#为什么智能体编排器代理进程必须三者分开)
- [会话：一次授权，一张收据](#会话一次授权一张收据)
- [请求要过三道关](#请求要过三道关)
- [凭据是怎么被注入的](#凭据是怎么被注入的)
- [日志：这次运行做了什么](#日志这次运行做了什么)
- [挡得住什么，挡不住什么](#挡得住什么挡不住什么)
- [该不该用：几个判断](#该不该用几个判断)
- [部署形态两种选一种](#部署形态两种选一种)
- [边界与代价](#边界与代价)
- [它真正改变的东西](#它真正改变的东西)
- [自测题](#自测题)
- [进阶方向](#进阶方向)
- [参考资料](#参考资料)

## 学习目标

读完这篇，你应该能回答四个问题：

- Agent Vault 把凭据从智能体手里拿走的机制是什么，四个角色各自持有什么凭据？
- 一个请求从智能体发出到拿到真实凭据，要经过哪三道关卡，每道挡住什么？
- 这套架构挡得住哪些风险，又在哪些地方留了口子？
- 什么场景下值得为它付出「编排器 + 独立代理进程」的部署成本？

## 四种凭据，四种持有者

先把这套系统里出现的凭据分清楚，后面所有设计都围绕这张表展开。本文里「智能体」指那个跑任务的 AI agent，「代理进程」指 Agent Vault proxy（Agent Vault 的转发进程），两者必须分开读：

| 角色 | 持有什么 | 关键约束 |
|---|---|---|
| 编排器（orchestrator） | 你的 Infisical 登录凭据，或能创建会话的机器身份 | 编排器的凭据不能出现在智能体的运行环境里 |
| 智能体（agent） | 只有 session token | session token 不含任何真实凭据 |
| 代理进程（Agent Vault proxy） | proxy token | 智能体读不到这个 token，所以要独立部署 |
| Infisical | 真实凭据，存放在 Agent Vault project 里 | 只有匹配的 service 才注入 |

```mermaid
flowchart LR
    orch["编排器"] -->|"创建会话"| inf["Infisical"]
    orch -->|"用 session token 启动"| agent["AI 智能体"]
    agent -->|"每个请求都走代理进程"| proxy["Agent Vault 代理进程"]
    proxy -->|"带上真实凭据发起请求"| apis["api.github.com<br/>mcp.linear.app"]
    proxy -->|"取真实凭据"| inf
```

智能体拿到的是 session token，它向代理进程发起的每个请求都带着这个 token；代理进程从 Infisical 取回真实凭据，附加到请求上，再转发给目标 API。智能体的整个生命周期里，真实凭据从未进入它的内存。

有一处细节容易被忽略：编排器创建的会话绑定了哪些 service，是智能体改不了的。文档里给了一个例子——「你的后端可以为大部分会话创建一个只读的 access bundle，但如果请求来自值班工程师，后端可以改用包含部署 API 的 bundle」。智能体能做的只有发请求，用什么身份发是编排器在会话创建时定好的。

## 为什么智能体、编排器、代理进程必须三者分开

文档给了两条明确的警告。

第一条针对编排器：

> Keep the credentials that the orchestrator uses out of the agent's environment. A machine identity can create a session for any access bundle it has access to, so if an agent read the machine identity's credentials, it could give itself more access.

这条约束不是安全洁癖，而是结构性的。机器身份能创建会话，而会话能绑定 access bundle，access bundle 里装着能读写生产的凭据。所以「机器身份的凭据」必须等价于「生产环境的 root 权限」——一旦智能体能读到它，它就能给自己申请一个更大的 bundle，整个权限模型就塌了。

第二条针对代理进程：

> If the agent and the proxy run in the same environment, the agent can read the proxy token and the private key of the proxy's certificate authority.

同理，代理进程持有 proxy token 和代理 CA 的私钥，所以它必须和智能体分离部署。

文档的推荐因此是两条硬约束：代理进程跑在独立容器或独立机器上；智能体的网络只能到达代理进程，不能直连外部 API。这两条是这套架构能不能成立的前提，不是「建议」。

## 会话：一次授权，一张收据

会话（session）是一份有时限的授权，绑定一组 service，Infisical 返回一个 session token。它有三个属性值得记：

**到期或撤销后失效。** 代理进程在一个轮询间隔内停止为智能体注入凭据（默认轮询间隔 60 秒）。所以撤销不是瞬时的，有最多一个轮询周期的窗口。

**可以带标签和元数据。** 标签最长 128 字符，元数据最多 20 个键、键最长 255 字符、值最长 1020 字符。元数据用来记录这次会话属于哪次运行——run ID、工单号、用户或 Slack 频道。

```bash
infisical agent-vault sessions create --access-bundle <bundle-name> \
  --label "nightly deploy" --metadata runId=8812 --metadata ticket=OPS-142
```

会话状态是三选一：Active、Revoked、Expired。已过期和已撤销的会话会保留，所以事后还能查「这次会话当时能访问什么」。

**可以代表用户创建。** 有一节专门讲 `sessions-on-behalf-of-users`：由机器身份代表具体用户创建会话，这样每次会话用的是那个用户个人的凭据值，而不是共享的账号密钥。

## 请求要过三道关

代理进程收到请求后，按顺序检查三层。顺序很重要——第一层挡住的东西，不会消耗后面两层的开销。

**第一层：流量策略（traffic policy）。** 这是代理进程这一侧的配置，有两种模式：

- `Any host`（默认）：代理进程转发所有请求，但只对 service 覆盖的 host 注入凭据。
- `Service hosts only`：对会话里没有任何 service 覆盖的 host 直接拒绝，除非它被列为例外。

被策略拦下的请求，代理进程仍然接受连接并完成 TLS 握手，然后返回 403 而不是连接错误——这样智能体能拿到一个可解释的 JSON 错误体，里面带错误码、原因和给智能体看的提示：

```text
HTTP/1.1 403 Forbidden
Content-Type: application/json
X-Agent-Vault-Decision: blocked

{"error":"host_not_allowed","message":"no service covers host \"internal.example.com\": host blocked by policy","hint":"This is the Agent Vault proxy, not the API: it only lets through hosts a service in this session covers. https://app.infisical.com/api/v1/agent-vault/session/services lists them."}
```

每个穿过代理进程的响应都带 `X-Agent-Vault-Decision` 头，智能体据此区分「这是代理进程的裁决」和「这是上游 API 的响应」。

**第二层：service 自身的方法与路径规则。** 一个 HTTP service 可以限定允许的 methods 和 paths；MCP service 可以限定允许的 tools。

**第三层：hook。** 这一层是给规则表达不了的场景准备的——文档给的理由很实在：当方法的允许列表表达不了「拒绝超过某个金额的退款」或者「只允许写某些仓库」这类规则时，就交给自己的服务器判断。

```mermaid
flowchart LR
    req["智能体的请求"] --> P1{"流量策略"}
    P1 -->|拒绝| deny["403 + JSON 错误"]
    P1 -->|放行| P2{"service 的<br/>methods / paths / tools"}
    P2 -->|拒绝| deny
    P2 -->|放行| P3{"hook 服务器"}
    P3 -->|"3 秒内答 allow"| attach["注入真实凭据"]
    P3 -->|"答 deny 或没给出可用答案"| deny
    attach --> up["转发到目标 API"]
```

hook 的机制是：代理进程向你的服务器发一份签名的「智能体打算做什么」的描述，你的服务器必须在 3 秒内回答 `allow` 或 `deny`。代理进程只在收到 `allow` 时才继续。

这里有一处边界值得强调：**你的 hook 服务器拿到的是请求本身，永远拿不到 service 的凭据**。hook 的判定发生在凭据注入之前。

## 凭据是怎么被注入的

不同类型的 service 注入方式不同，但共同点是智能体全程只发占位符。

**HTTP API** 有两种凭据类型。`Bearer` 是默认，代理进程附加一个 header，格式 `<header 名>: <前缀> <值>`，默认是 `Authorization: Bearer <值>`。如果 API 期望裸 key，把 header 名改成 `X-API-Key` 并清空前缀即可。`Basic` 附加 `Authorization: Basic <base64>`。文档特别说明：当智能体的请求里已经有同名 header 时，代理进程会用自己的凭据替换掉它。

还有 substitutions 机制——代理进程在转发前把请求里的占位值替换成真实值。文档提到 OpenClaw 网关的部署指南就是靠它把网关机器上的真实 API key 换成占位符。

**MCP server** 走同一套代理路径。文档提到 MCP server 可以用 OAuth 登录而不是 key。

**数据库和 SSH** 走另一条连接路径：代理进程在 HTTP 端口上提供 `infisical agent-vault connect` 命令，智能体通过 TLS 连到代理进程，由代理进程用真实凭据去登录数据库或 SSH 服务器。

代理进程支持的连接方式有明确限制，这些限制会直接影响能不能用：

- WebSocket 连接（比如 `wss://`）不通。
- 只说 HTTP/2 的客户端（比如 gRPC）不通。
- SOCKS5 端口上的其他 TCP 流量不通——比如直接连的 `ssh` 或 `psql` 客户端。

文档给的绕法是：如果一个 API 同时提供 WebSocket 和普通 HTTPS，用 HTTPS。多数 SDK 在 WebSocket 失败时会退回 HTTPS。

## 日志：这次运行做了什么

每个 HTTP 请求会记录方法、host、path、状态码，以及代理进程是否注入了凭据；MCP server 记录智能体调了哪个 tool；数据库和 SSH 记录每条语句、命令和文件传输。**即使请求发往的是没有任何 access bundle 覆盖的 host，代理进程也会把它记进会话日志**——包括那些被流量策略拦下来的。

日志在离开你的网络之前被加密。自托管时，Infisical 存日志需要企业版许可；要保留超过 30 天或放进自己的 AWS 账号，得用外部存储（S3 桶）。

API 取日志的方式值得记一下：日志以分块返回，每块是一个加密批次，`nextCursor` 用来翻页。下载走 presigned URL，5 分钟内有效。解密用 AES-256-GCM，密钥是 `sessionLogs.sessionKey`（base64 解码），chunk 的**前 12 字节是 IV，最后 16 字节是认证标签**，附加认证数据是 `<sessionId>|<chunkId>|v1` 的 SHA-256 摘要。

这段细节可以直接抄进自己的实现——加密格式是明确的，不靠猜。

## 挡得住什么，挡不住什么

文档自己列了五类风险，逐条对照它的处理方式：

| 风险 | Agent Vault 的处理 | 边界 |
|---|---|---|
| **Prompt 注入导致凭据外泄** | 智能体没有凭据可偷——注入指令让它「把 token 发出去」时，它手上只有 session token | 智能体仍可把请求发到任意未被策略拦截的 host（默认 `Any host`） |
| **暴露给模型供应商** | 智能体打印环境变量或 `.env` 时，里面没有真实凭据 | 智能体能读到的任何非凭据敏感数据（代码、文件内容）依然会进上下文 |
| **权限过大** | access bundle 精确到 service 级别，一个 bundle 可以只含 GitHub | service 内部的权限由那个 service 的凭据决定——给智能体一个管理员 token，它就有管理员权限 |
| **长期凭据不轮换** | session 本身有时限，到期即失效 | 底层凭据的轮换周期是另一件事，由 Infisical 的 secret rotation 负责 |
| **没有请求记录** | 会话日志记录每次请求、每条语句、每个命令 | 日志默认存 30 天；自托管看日志要企业版许可 |

最需要说清楚的是第一行的边界：**「智能体没有凭据可偷」不等于「智能体什么都不能干」**。如果攻击者能让智能体把代码推到某个仓库、把数据 POST 到某个端点，Agent Vault 挡不住这个——它挡的是「凭据被主动交出去」。前者要靠 hook、流量策略和 service 规则来管。

## 该不该用：几个判断

**适合**：

- 你在生产环境跑编码智能体，它需要访问 GitHub、数据库、内部服务。
- 你的安全模型要求凭据有明确的持有者和生命周期，而不是散落在各个 `.env` 和 CI secret 里。
- 你需要审计「这次运行到底调了哪些接口」。

**先别用**：

- 智能体跑在你自己电脑上，且没有隔离。文档自己警告了：这种情况智能体以你的用户身份运行，能读你的文件和 Infisical CLI 登录状态。至少先装进容器或虚拟机。
- 你的场景是「给智能体一个只读 key 就完事」。为了这件事部署一整套编排器 + 独立代理容器，运维成本可能不划算——直接给一个权限受限、随时可撤销的 token 更简单。
- 你需要 WebSocket 或 gRPC 走代理。文档写明不支持。

**落地顺序建议**：先建 Agent Vault project 和一个 access bundle，只放一个 service（挑权限最小的那个），跑通一次会话并确认会话日志里有记录；再考虑接 hook；代理进程的独立部署从一开始就按「独立容器」来做，事后迁移比一开始隔离更麻烦。

## 部署形态两种选一种

文档给的两种拓扑：

**共享代理进程**：一个代理进程跑在自己的机器或 K8s Deployment 上，所有智能体把请求发过来。智能体用**明文 HTTP** 发送 session token，所以只适用于代理进程与智能体在同一私有网络（自己的服务器、K8s 集群、自托管 CI runner）。

**每个智能体一个代理进程**：编排器在创建沙箱或容器时，同时在独立容器里起一个代理进程，二者共用一条只有它们能访问的私有网络。任务结束，编排器把两个都销毁。文档指出，Modal、Daytona 这类托管沙箱平台必须用这种形态，因为共享代理就得接受来自互联网的连接。

E2B 沙箱是第三种：跑一个公共机器上的共享代理进程，打开 SOCKS5 端口，让 E2B 从它自己的服务器连过来——E2B 连不到私有网络。

这个拓扑选择不是配置项，是部署决策，先定下来再动手。

## 边界与代价

几点必须说清楚的：

**Agent Vault 是 Infisical 的一个产品模块，不是独立的小工具。** 你要用的是整个 Infisical 平台（secrets management、PKI、PAM 是它的三大块），Agent Vault 跑在同一个项目模型上。项目内最多 10 个代理进程，每个项目需要自己的代理进程。

**会话撤销不是瞬时的。** 凭据停止注入最多有一个轮询间隔的延迟（默认 60 秒）。

**自托管的日志功能需要企业版许可。** 这一条在选型时容易被漏掉。

**代理进程本身是一个信任点。** 它持有 proxy token 和代理 CA 的私钥，所以必须和智能体分离——这条和前面说的一样，没有商量余地。

**它不是零信任。** 智能体拿到的是 session token，这个 token 在有效期内可以代表会话访问 bundle 里的 service。文档自己提示：如果 session token 泄露了，拿到它的人拥有同样的权限，直到会话结束。所以会话标签和及时撤销是必要的配套动作。

## 它真正改变的东西

Agent Vault 的技术动作说起来不复杂：一个反向代理 + 一个会话表。值得写下来的是它改变了凭据的**持有者**。

传统 secrets management 的模型是「把凭据交给应用」——因为传统应用是确定性的，它执行的代码是可信的，同一份输入永远产生同一份输出。智能体是非确定性的：模型根据提示词和上下文生成每一个动作，同一份输入可能产生不同结果。所以它写的代码，按定义就是不可信的。

一个不可信进程持有的凭据，本质上是借出去的。而 Agent Vault 的做法是：不可信进程持有的是一个「可以代表某个身份发言」的能力，身份本身留在它够不着的地方。智能体可以请求删除仓库，但请求里带的是 session token——它做这件事的能力恰好等于任务需要的范围，而不是等于那个管理员 token 的范围。

顺带一提，Infisical 文档里有一篇专门讲 OpenClaw 网关的指南（`guides/openclaw-gateway.mdx`），讲的是把网关跑在第二台机器上、真实 API key 全部换成占位符、请求统一经代理进程转发。仓库里还有 Hermes gateway 和 OpenClaw CLI 的对应指南。这套设计与 agent 网关的部署形态是直接对得上的。

截至 2026 年 12 月 20 日，Infisical 仓库有 34329 stars、2772 forks，主要语言 TypeScript，2022 年 8 月创建，12 月 20 日仍在提交，开放 issue 958 个。README 徽章显示 MIT 许可，但仓库根的 LICENSE 文件说明 `ee/` 目录下的内容另有授权（自托管会话日志属于企业版功能，也在 `ee/` 范围内）。文中所有架构细节均取自 `docs/documentation/platform/agent-vault/` 下的 `overview.mdx`、`why-agent-vault.mdx`、`how-it-works.mdx`、`sessions.mdx`、`proxies.mdx`、`hooks.mdx`、`http-apis.mdx`、`session-logs.mdx` 与 `guides/openclaw-gateway.mdx`。

## 自测题

用下面的问题检查自己是否真的理解了这套架构，参考答案在题目之后。

1. 为什么编排器的机器身份凭据不能出现在智能体的运行环境里？
2. 一个会话被撤销后，代理进程多久会停止注入凭据？这段时间窗口意味着什么？
3. 请求要过的三道关卡分别是什么？为什么 hook 服务器拿不到 service 的凭据？
4. 「智能体没有凭据可偷」为什么不等于「智能体什么都不能干」？
5. 什么情况下不该用 Agent Vault，而该直接给一个受限、可撤销的 token？

参考答案：

1. 机器身份能为它能访问的任意 access bundle 创建会话。智能体一旦读到这些凭据，就能给自己申请一个权限更大的 bundle，整个权限模型随之失效。
2. 最多一个轮询间隔，默认 60 秒。撤销不是瞬时的，这段窗口内凭据仍可能被注入，所以高危场景要把「及时撤销」当成配套动作，而非唯一手段。
3. 依次是流量策略、service 自身的 methods/paths/tools 规则、hook。hook 的判定发生在凭据注入之前，服务器只收到一份签名的行为描述，因此永远接触不到真实凭据。
4. 因为 session token 在有效期内仍能代表会话访问 bundle 里的 service。智能体仍可把代码推到仓库、把数据 POST 到某个端点——Agent Vault 挡的是凭据被主动交出去，不是智能体的一切动作。
5. 智能体跑在自己电脑上且无隔离，或场景只是「一个只读 key 就够」，又或需要 WebSocket / gRPC 走代理。这些情况下部署成本或兼容性问题盖过收益。

## 进阶方向

- 读一手文档：Agent Vault 的 `why-agent-vault.mdx` 讲威胁模型，`hooks.mdx` 讲自定义判定的边界，两篇最值得先读。
- 动手验证：按 `guides/openclaw-gateway.mdx` 把一个网关跑在第二台机器上，把真实 API key 全换成占位符，观察会话日志里是否记录了每次转发。
- 深入设计：思考如果 hook 服务器拿不到凭据，但又需要「拒绝超过某金额的退款」，它该依据什么做判断——这正是文档把规则外置的理由。
- 对照选型：把 Agent Vault 和你现有的 secret rotation、CI secret 方案放一起，比较「凭据持有者」和「轮换责任」落在谁身上。

## 参考资料

- Agent Vault 概览：https://infisical.com/docs/documentation/platform/agent-vault/overview
- 会话与标签元数据：https://infisical.com/docs/documentation/platform/agent-vault/sessions
- 代理进程与轮询间隔：https://infisical.com/docs/documentation/platform/agent-vault/proxies
- Hook 机制与限制：https://infisical.com/docs/documentation/platform/agent-vault/hooks
- 会话日志加密格式：https://infisical.com/docs/documentation/platform/agent-vault/session-logs
- Infisical 仓库：https://github.com/Infisical/infisical
