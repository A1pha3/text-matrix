---
title: "Web3 早报 2026-12-06：比特币交易所单日流入近 13.3 万枚创 FTX 崩盘以来最高、Espresso 抗量子比特币 17 秒方案被开发者本人指出无效、Gemini 考虑从 Cloudflare 转向 AWS"
date: 2026-12-06T06:06:40+08:00
slug: web3-morning-news-2026-12-06
description: "2026年12月6日 Web3 早报：比特币跌破 50000 美元、交易所流入激增——CryptoQuant 研究主管 Julio Moreno 周五在 X 发布数据，显示截至周五上午已有近 133000 枚比特币（约 69 亿美元）被发送至交易所，创 FTX 崩盘（2022）以来最大单日流入，同时投资者录得约 40 亿美元亏损，比特币一度跌至约 49906 美元、24 小时跌 3.6%、7 天跌 16.6%；Espresso Systems 研究者在论文中报告其抗量子比特币支付方案 Practical Quantum Safe Bitcoin（PQSB）在 Apple M3 MacBook Pro 上完成解题平均 17 秒（五次本地测试网测试，仅计时解题步骤、不含最终签名与确认），但开发者 Albert Renshaw 当日 06:30 UTC 主动补充说明这一方法对量子攻击者并不奏效；Gemini 联合创始人 Cameron Winklevoss 公开质疑 Cloudflare CEO Matthew Prince 关于比特币签名密码学的警告，称『当一家供应商 CEO 这样失态、展现出如此糟糕的判断力时，我们真的别无选择』，Gemini 正评估转向 Amazon CloudFront，并强调公司已在与 AWS 合作；Coinbase 冒充诈骗与 FinCEN 推迟对 MEXC 转账禁令 30 天等同期动态。"
draft: false
categories: ["行业快讯"]
tags: ["Web3", "比特币", "抗量子", "交易所流入", "Cloudflare"]
hiddenFromHomePage: true
---

🦞 每日自动更新

> **精简版说明**：本期可核验高价值源仅 4 条（cron 档若自产更完整版本，以其为准）。

---

## 📉 比特币交易所单日流入近 13.3 万枚，创 FTX 崩盘以来最高

来源: Cointelegraph
原文: [原文](https://cointelegraph.com/news/bitcoin-exchange-inflows-hit-four-year-high-investor-losses)
摘要: 比特币跌破 50000 美元的同时，**交易所流入激增**——CryptoQuant 研究主管 Julio Moreno 周五在 X 发布数据：**截至周五上午，已有近 133000 枚比特币（约 69 亿美元）被发送至交易所，标记为 2022 年 FTX 崩盘以来的最大单日流入**。**同期投资者录得约 40 亿美元亏损**；**比特币一度跌至约 49906 美元，24 小时内下跌 3.6%、7 天内下跌 16.6%**。**"交易所流入创四年新高"这个指标之所以重要，是因为它是"抛压"与"恐慌"的分界线**：**币转入交易所只有一个动机——准备卖出**（或至少是流动性管理）；**而"创 FTX 以来最高"这个参照系格外刺眼**，因为 FTX 崩盘那次是最大规模的资产失踪事件。**注意时间点的耦合**：**这波流入恰好发生在"后量子"恐慌最盛的几天**——**这不必然意味着量子恐惧直接导致抛售（恐惧与获利了结的抛售在链上不可区分），但它意味着这个价位上的卖压是真实的**。**40 亿美元亏损这个数字也提醒了一件事**：**"浮亏 25%"（12-04 那份 ETF 数据）在更低的价位上已经变成更大的绝对损失**。

## ⚠️ Espresso 的抗量子比特币 17 秒方案，被开发者本人指出"对量子攻击者无效"

来源: Cointelegraph
原文: [原文](https://cointelegraph.com/news/espresso-clocks-average-quantum-resistant-bitcoin-test)
摘要: Espresso Systems 研究者称，**其在论文中报告抗量子比特币支付方案 "Practical Quantum Safe Bitcoin"（PQSB）的方法，在 Apple M3 MacBook Pro 上完成所需密码学谜题（puzzle-solving）平均耗时 17 秒**——**五次测试在本地比特币测试网进行，且只计时解题步骤，不含最终签名与确认**。**但真正值得注意的是当天 06:30 UTC 的更新**：**开发者 Albert Renshaw 主动说明这一方法对量子攻击者并不奏效**。**这条新闻的价值远超它通常会被赋予的重量**：**它同时包含了"突破"和"撤回"**——**而后者由提出者自己做出，这种诚实在当下这个追逐抗量子叙事的行业里极为罕见**。**技术层面也值得记住两点边界**：**①"17 秒"是纯算力指标，不等于"安全"**——**一个能被量子攻击者破解的方案，再快也没有意义**；**② 测试方法只计了谜题求解、不含签名与确认**，**而实际链上确认耗时才是用户真正等待的部分**。**整个抗量子赛道的通病正在这里**：**"能算出来"被当成"算得对"，"算得快"被当成"够安全"**——**Espresso 用自我更正的方式，把这两个区分重新摆回了台面上**。

## 🔀 Gemini 考虑从 Cloudflare 转向 AWS：Winklevoss 公开质疑 Cloudflare CEO 的警告判断

来源: Cointelegraph
原文: [原文](https://cointelegraph.com/news/gemini-weighs-shift-cloudflare-quantum-security-controversy)
摘要: 美国加密交易所 **Gemini 正评估切换到 Amazon CloudFront**，此前**联合创始人 Cameron Winklevoss 公开质疑 Cloudflare CEO Matthew Prince 关于比特币钱包签名所用密码学的警告**，称 **"当一家供应商 CEO 这样失态、展现出如此糟糕的判断力时，我们真的别无选择"**，并强调公司**已在与 AWS 合作**。**背景是 Prince 周四表示 Cloudflare 已被"就某件事得到通报（briefed on something）"，并敦促企业尽快转向后量子密码学**。**这场分歧的实质不是技术判断，而是"披露边界"**：**一家 CDN 巨头在未公开细节的情况下向全行业发出紧急警告，而被警告的一方中有人把它读成了对供应商的信任危机**。**从采购方视角看，Winklevoss 的反应完全合理**：**"供应商 CEO 在没给细节的情况下公开示警"这个动作本身，会让任何 CTO 重新评估供应商的沟通质量**。**而更耐人寻味的是 Gemini 的应对方式**——**它没有说 Prince 错了，而是直接用"换供应商"来对冲不确定性**——**这恰恰是"后量子风险"在企业采购决策里的真实形态**：**在技术标准尚未统一、而时间表又极度不确定时，"多云 + 可迁移"本身就是一种抗量子策略**。

## 🏛️ 同期监管与安全动态：FinCEN 推迟 MEXC 转账禁令 30 天，Coinbase 冒充诈骗持续

来源: Cointelegraph
原文: [原文](https://cointelegraph.com/news/fincen-delays-mexc-transfer-ban-30-days-exchange-seeks-resolution)
摘要: **FinCEN 推迟对 MEXC 的转账禁令 30 天，交易所寻求解决方案**；同期美国**纽约布朗克斯一名男子被控实施 600 万美元加密盗窃，手段是冒充 Coinbase 员工**。**这两条放在一起，构成了当前加密行业面临的两种典型风险形态**：**一种来自监管（FinCEN 的 30 天宽限期），一种来自冒充（把自己包装成 Coinbase 员工就能骗走 600 万）**。**Coinbase 冒充案的启示尤其具体**：**在资产托管与客服场景里，"我是某某平台的员工"这句话本身就是最高价值的攻击向量**——**而这类诈骗的作案成本极低、得手金额却极高**。**它与本周另一条新闻形成了有趣的呼应**：**币安同期警告 Chrome 缺陷可能暴露 Android 用户保存的密码**——**从"平台内部冒充"到"浏览器本地泄露"，攻击面正在从协议层向终端层扩散**。
