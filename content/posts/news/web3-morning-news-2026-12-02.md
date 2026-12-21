---
title: "Web3 早报 2026-12-02：比特币重返 6 万美元但 ETF 11 月净流出 62 亿美元创纪录、Coinbase 与 Bitget 回应 Anthropic 量子研究、Hut 8 签下 72 亿美元 AI 数据中心租约"
date: 2026-12-02T07:08:01+08:00
slug: web3-morning-news-2026-12-02
description: "2026年12月2日 Web3 早报：比特币重返 6 万美元上方，但企业增持停滞、现货 ETF 11 月净流出 62 亿美元创纪录；Coinbase 与 Bitget 认为 Anthropic 量子研究不构成实际破解，Fireblocks 把抗量子交易成本压到约 3 美元；Hut 8 签下 18 年 72 亿美元 AI 数据中心租约；RLUSD 流通量反超 USD1 约 2.87 亿枚。"
draft: false
categories: ["行业快讯"]
series: "web3-morning-news"
tags: ["Web3", "比特币", "ETF", "量子计算", "稳定币"]
hiddenFromHomePage: true
---

🦞 每日08:00自动更新

---

## 📊 市场速览

| 币种 | 价格 | 24h涨跌 | 7d涨跌 |
| ------ | ------ | ------ | ------ |
| BTC | $59,891 | +0.71% | -0.09% |
| ETH | $1,666.14 | +0.16% | -1.07% |
| SOL | $72.66 | +0.97% | +4.39% |

行情取自 CoinGecko 公开行情接口，时间为北京时间 2026-12-02 07:20。比特币隔夜日内高点 61,407 美元、低点 59,244 美元，从低点反弹约 4%，但这轮反弹的成色要看资金结构：CoinDesk 日更专栏统计，全球上市公司合计持有逾 124 万枚比特币（按现价逾 750 亿美元），而 11 月这个数字反而下降了 1.9%——即便最大持有方 Strategy 仍在买入。同期现货比特币 ETF 以创纪录的 62 亿美元单月净流出收尾。Bitfinex 分析师给出的解释是，过去一周期货未平仓合约增加约 4.87 万枚比特币、资金费率维持正值，说明托住价格的是杠杆多单而非现货买盘；他们把「连续三天 ETF 净流入、价格站稳 6 万美元、未平仓同时下降」视为现货需求真正回归的确认条件。以太坊与 SOL 24 小时内小幅上行，SOL 七日涨 4.39%、ETH 仍跌 1.07%，分化多于共振。

## 🔥 今日热点

### 上市公司加密金库模式迎来最严峻考验：Strategy 改用现金买币、折价于持币价值
来源: CoinDesk
原文: [原文](https://cointelegraph.com/markets/btc-etf-november-worst-month-6-2-billion-outflow)
摘要: 这套「股价溢价换比特币」的循环在 11 月下跌后停摆：最大持有方 Strategy 手握逾 85.2 万枚比特币，股价已折价于其持币价值，发新股只会稀释每股含币量。11 月 30 日的备案显示，公司上周 7,150 万美元购币款有 68% 来自现金而非普通股，同时花 2.271 亿美元回购优先股，并于当日进入被 MSCI 全球股指剔除后的第一个完整交易日。压力还在蔓延：Trump Media 在抵押比特币借款约 4.5 亿美元、赎回全部 8.835 亿美元可转债后，据报道计划出售未质押的比特币来维持运营。

### Coinbase、Bitget 回应 Anthropic 量子研究：不构成实际破解，但密码学防线必须持续测试
来源: The Block
原文: [原文](https://cointelegraph.com/news/anthropic-tests-14-day-speed-limit-on-ai-models-building-successors)
摘要: Anthropic 本周二早间一次性发布四篇基于 Claude 的研究论文，指向 NIST 后量子标准所依赖的格密码学（lattice-based cryptography）假设；Coinbase 称这动摇了部分假设，但既不构成对现有方案的实际破解，也不构成即时威胁，且不影响比特币与以太坊当前的签名体系与未来升级所考虑的哈希路径。该交易所表示会通过其独立的量子计算与区块链顾问委员会继续跟进。Bitget 首席执行官 Gracy Chen 的判断更直白：攻击所需的量子计算机远超现有能力，真正的问题在于后量子方案本身也需要被测试；Project Eleven 首席执行官 Alex Pruden 则提醒托管机构，抗量子不是一次性升级，而是能否在不中断业务的前提下替换掉被削弱的密码学组件。

### Fireblocks 开源 PQB：抗量子比特币交易成本砍到二十分之一，约一杯咖啡价
来源: The Block
原文: [原文](https://cointelegraph.com/news/bitcoin-quantum-safe-proposal-2027-blockstream)
摘要: Fireblocks 研究员 Oren Yomtov 发布的 Post-Quantum Bitcoin（PQB）方案，把抗量子比特币交易成本从约 60 美元压到约 3 美元，所需 GPU 时间减少约 20 倍、锁定交易体积减半，因而矿工费也减半；方案建立在 StarkWare 此前用于首笔主网抗量子交易的格式之上，并满足 NIST 第一类（Category 1）指引，且无需改动比特币共识规则。代价是这类交易在部分实现中属非标准交易，仍需矿工确认，Fireblocks 通过 MARA 的 Slipstream 直连矿工服务完成执行。背景数据解释了动机：Glassnode 估计超过 600 万枚比特币（约 30% 流通量）已暴露公钥，未来可能受量子攻击影响；CoinShares 对管理逾 1 万亿美元资产的基金经理调查中，量子风险被列为持续关切。

### 币安拉美高管涉贩毒集团资金，纽时：公司知情逾一年才开除
来源: 区块客
原文: [原文](https://www.blocktempo.com/binance-latam-executive-drug-traffickers-nyt-compliance-failure/)
摘要: 《纽约时报》援引机密记录与内部调查报告称，负责拉美业务的高管 Jose David Roa Santana 长期经手与贩毒网络相关的资金，其中包括被美国列为外国恐怖组织的委内瑞拉黑帮 Tren de Aragua，另有款项流入美国缉毒局（DEA）与国土安全部正在调查的账户。美国缉毒局 2025 年 3 月、国土安全部 2025 年 7 月两度发出传票，币安均回覆且资金指向同一人，但公司直到今年 6 月才限制其账户、8 月 19 日才将其开除。此事发生在币安 2023 年以 43.16 亿美元与美国司法部和解并接受独立监察之后；首席法务长 Eleanor Hughes 承认解职拖得比应有时间更久，报道也注明目前没有证据显示当事人已被刑事起诉。

## 💼 机构动态

### Hut 8 与前沿 AI 实验室签 18 年、72 亿美元数据中心租约，股价涨逾 12%
来源: The Block
原文: [原文](https://cointelegraph.com/news/trump-media-borrows-450m-against-bitcoin-signals-btc-sales)
摘要: 租户是一家未具名的前沿 AI 模型开发商，项目依托约 200 兆瓦已通电、已并网的公用容量，由 Hut 8 关联公司自行设计施工，目标 2027 年二季度建成。按公司测算，租约期内年均净营运收入约 4 亿美元；租户拥有两次各 10 年的续约权，全部行使后合同总值约 213 亿美元。这笔交易让 Hut 8 的 AI 租约总基础期限价值升至约 354 亿美元、单笔增长 26%，公司称不打算为此增发股票；HUT 早盘涨逾 12% 至 63.39 美元。矿企把电力与厂房转成 GPU 托管资产的路径，正在成为这批公司估值的主要变量。

### Fidelity 确认设立 Hyperliquid Fund 信托，对现货 HYPE ETF 保持沉默
来源: The Block
原文: [原文](https://cointelegraph.com/news/cftcs-new-commissioner-picks-mean-crypto-regulation)
摘要: Fidelity 发言人确认已于 11 月 19 日在特拉华州设立名为 Fidelity Hyperliquid Fund 的法定信托，但对是否推出 Hyperliquid 原生代币 HYPE 的现货 ETF 不予置评；设立信托常被视为发 ETF 的第一步，但与向美国证监会提交 ETF 申请是两件事。HYPE 过去 24 小时涨约 8%、报约 70 美元，以 165 亿美元市值位列第九大加密货币。若 Fidelity 入场，它将加入 Grayscale（HYPG，约 1.41 亿美元）、Bitwise（BHYP，1.04 亿美元）与 21Shares（THYP，3,370 万美元）的行列；上周它还提交了现货 Chainlink ETF 的 S-1 文件，Franklin Templeton 则称将把 HYPE 纳入其多元化加密 ETF。

### Uphold 完成收购德国 DLT Finance，拿下九张 MiFID 牌照与 MiCA 授权
来源: The Block
原文: [原文](https://cointelegraph.com/news/french-banks-133m-hack-tops-crypto-theft-charts)
摘要: 交易让银行、券商与金融科技公司可通过单一接口向客户提供传统与数字资产，含 24/7 交易、更快结算与份额化持有；DLT Finance 年交易额逾 100 亿美元，交易金额未披露，CoinDesk 称在「高八位数」区间。Uphold 首席执行官 Simon McLoughlin 的说法是每一类资产都在上链，问题在于机构如何在不重建既有系统的前提下接入。这笔收购踩在欧盟代币化证券监管的缝隙上：今年 2 月 Securitize 等机构曾联名警告资产种类过窄、额度上限与牌照限制可能抑制欧洲的代币化交易流动性。

### 参议院银行委员会 24 比 0 推进 SEC 提名人 Johnson 与 Levine 至全院表决
来源: The Block
原文: [原文](https://cointelegraph.com/news/feds-bowman-warns-stablecoin-rules-may-miss-genius-act-start-date)
摘要: 民主党人 Kristin Johnson 与共和党人 Steven Levine 以 24 比 0 过关，将进入参议院最终确认投票；前一日参议院农业委员会也以 23 比 0 推进了 CFTC 的两名提名人。分歧点在证监会的「创新豁免」——为代币化证券提供五年监管宽免，参议员 Angela Alsobrooks 认为该机构未走公示与征求意见程序便仓促推出；Johnson 认同规则应经公示评论期打磨，Levine 则主张国会本就授权证监会发放豁免，但豁免应符合国会设定的高标准。

## 🏦 稳定币与 DeFi

### RLUSD 流通量反超 USD1，一周拉开约 2.87 亿枚差距
来源: 区块客
原文: [原文](https://www.blocktempo.com/rlusd-circulation-overtakes-usd1-world-liberty-supply-drop/)
摘要: 据 DefiLlama 数据，12 月 1 日 Ripple 发行的 RLUSD 流通量约 27.3 亿枚，World Liberty Financial 的 USD1 约 24.4 亿枚，差距约 2.87 亿枚；而 11 月 23 日两者只差 2,700 万枚。反超不是因 RLUSD 扩张，而是对手失血：一周内 USD1 流失约 4.04 亿枚、约 14% 供应量，RLUSD 仅减少约 5%；11 月 29 日单日约 2.58 亿枚 USD1 离开以太坊与 Solana，且 USD1 在币安一度跌到 0.94 美元。Ripple 稳定币业务副总裁 Jack McDonald 称市值是虚荣指标，日均活动量才是关键，并给出 7 月 6.22 亿美元升至 10 月 11.5 亿美元的数据；XRP Ledger 的借贷功能最快 12 月 11 日上线，为持有者补上收益端。

### WLFI 清掉全部代币抵押债务、撤出 Dolomite，仅剩 743 万美元 USD1 借款
来源: 区块客
原文: [原文](https://www.blocktempo.com/wlfi-withdraws-all-token-collateral-from-dolomite/)
摘要: World Liberty Financial 在 12 月 1 日晚间宣布，已偿还全部以 WLFI 代币作担保的债务，并从 Dolomite 撤回所有 WLFI 抵押品，未来无意再以自家代币作抵押，全程未卖出任何一枚 WLFI。目前唯一未了结的借款是以约 902 万美元 USDC 抵押、借出 743 万美元 USD1，团队称待 USDC 流动性允许即全额偿还。此前团队已把清算价格从 0.02 美元上方压到约 0.00631 美元，这次则把「币价下跌触发清算、再压低币价」这条路径彻底切断。外界质疑源于 CNBC 报道：Dolomite 上约 1.05 亿美元的 USD1 借贷池到周日可立即提领余额不足 10 美元，官方回应称供应、借入、偿还、撤抵押本就是去中心化借贷的日常运作。

### Sky 的 stUSDS 压力缓解：Galaxy 牵头的 1.03 亿美元交易结算，6,900 万美元还款到账
来源: Bankless
原文: [原文](https://cointelegraph.com/news/binance-explores-singapore-legal-route-recover-63b-hack)
摘要: Galaxy Digital 牵头的财团买下联合创始人 Rune Christensen 约 1.03 亿美元的 SKY，五笔链上转账共约 32.3 亿枚代币，其中 6,940 万美元用于清偿其 stUSDS 借款、3,360 万美元偿还 Sky Frontier Foundation 对其公司的贷款，尚有约 556 万美元待还。按风险顾问建议，Sky 已于周一下午把该池债务上限设为 0，暂停以质押 SKY 作抵押的新借款，还款仍照常流向存款人。50% 的利率在一天内吸引约 1.37 亿美元存款，直接顶破 1.21 亿 USDS 的存款上限、现已暂停新存款，利率回落至 45%。买下的 SKY 锁仓至 2027 年 8 月 31 日并须保持质押与委托，据论坛分析师测算新委托人已持有治理合约中约 34% 的投票权重，而池内仍有约 8,990 万美元借款未清。

## 🔬 技术前沿

### MoonPay 旗下 DFlow 推出股票 API，把代币化股票交易铺到六个 Solana 应用
来源: The Block
原文: [原文](https://cointelegraph.com/news/crypto-exchanges-hold-139b-in-bitcoin-outside-of-cold-storage)
摘要: 该 API 将同时聚合链上与报价请求（RFQ）两条流动性，把交易者直接连接到机构做市商，用户签名一次、做市商在同一笔 Solana 交易内完成成交；fomo、Solflare、Kamino、Raydium、Meteora 与 Orca 将陆续接入，覆盖逾 100 只股票，全部为 Backpack Securities 发行的代币，代表对持有实际股票的特殊目的实体（SPV）的索取权，而非股份本身、不必然附带股东权利。DFlow 创始人 Nitesh Nath 称这套基础设施已服务 Solana 及其他市场约 700 个应用，Backpack 计划扩展到韩国、日本与香港市场，并把目标定在 Solana 上 10,000 只代币化股票。

### 比特币反弹收复 6.1 万美元：11 月 ETF 净流出 62 亿美元创历史纪录
来源: Cointelegraph
原文: [原文](https://cointelegraph.com/markets/bitcoin-price-rebounds-biggest-monthly-loss-june-2022)
摘要: 比特币在录得 **2022 年 6 月以来最差单月**后反弹收复 61,000 美元。**但反弹的背景必须一起读**：**现货比特币 ETF 单月流出高达 62 亿美元、创历史纪录，而机构增持同步停滞**。**"价格反弹"与"资金持续流出"同时发生，本身就是矛盾信号**——**价格反弹靠的是杠杆回归而非增量资金，而 ETF 才是真正的增量资金池**；**这一波反弹的燃料来自杠杆，而杠杆在下跌市里是最先被挤掉的东西**。

### Satoshi 当年为 SHA-256 留下的备份计划，被 Anthropic 的发现重新翻出
来源: Cointelegraph
原文: [原文](https://cointelegraph.com/magazine/what-if-ai-breaks-bitcoins-sha-256-satoshi-had-a-plan)
摘要: 在 Anthropic 公布格密码学突破的当周，**"如果 AI 攻破比特币的 SHA-256 会怎样"这个老问题被重新翻上桌面，而答案是：Satoshi 当年留了备份计划**。**这条的叙事价值极高——它把"中本聪是否可信"这个二十年的悬案，转换成了一个可验证的技术事实**：**他在白皮书和早期源码里描述的哈希碰撞应对路径，是一条真实存在过的、且指向"用新算法接管"而非"硬撑"的路线**。**换句话说，比特币的抗量子能力从来不是"天然的"，而是"设计出来的"**。

### 以太坊研究员：Anthropic 的发现印证了比特币与以太坊"押对了盾牌"
来源: Cointelegraph
原文: [原文](https://cointelegraph.com/news/bitcoin-quantum-safe-proposal-2027-blockstream)
摘要: 以太坊研究员 **Justin Drake** 表示，**比特币和以太坊在应对未来量子计算机时押对了盾牌**，并**呼吁其他公链效仿**；**但以太坊联合创始人 Vitalik Buterin 提出的是另一面**——**加密技术用来保护数据隐私的那套工具如今站在更不稳的地面上**。**这组对立的表态比任何单一结论都有价值**：**Drake 说的是"哈希算法没被攻破"，Buterin 说的是"零知识证明等隐私工具依赖的假设更脆弱"**——**同一个技术事件，在两个子系统里得到完全不同的安全评级**。

### Blockstream 研究员预计 2027 年会出现量子安全的比特币提案
来源: Cointelegraph
原文: [原文](https://cointelegraph.com/news/anthropic-tests-14-day-speed-limit-on-ai-models-building-successors)
摘要: **Blockstream 研究员预计 2027 年将出现量子安全的比特币提案**。**这个时间点值得和三条线索并排看**：**Satoshi 的备份计划说明路径存在**，**Drake 说公链选对了原语**，**Blockstream 说提案将在 2027 年落地**——**三者串起来就是一条完整的时间线：问题已被证明、路径已被设计、工程即将启动**。**对比把抗量子从签名算法层挪到地址管理层的渐进迁移思路，可见社区的工程取舍正在收敛**。

### 币安承认解雇涉可疑转账高管存在延迟，内部记录显示知情早于一年多
来源: Cointelegraph
原文: [原文](https://cointelegraph.com/news/binance-admits-delay-firing-executive-suspicious-transfers)
摘要: **币安承认在解雇涉可疑转账的高管上存在延迟**。**这条的信息结构比结果更刺眼**：**"知情的时点"与"解雇的时点"之间隔了一年多**——**问题不在于信息缺位，而在于信息在位却未触发行动**。**对照 4.3 亿美元规模的执法行动，拖延本身就会成为量刑与声誉的独立变量**。

### 俄罗斯最大银行 Sberbank 推出 BTC/ETH/USDT 钱包
来源: Cointelegraph
原文: [原文](https://cointelegraph.com/news/russia-sberbank-crypto-wallets-btc-eth-usdt)
摘要: **俄罗斯最大银行 Sberbank 推出支持 BTC、ETH 与 USDT 的钱包**；与此同时，**俄罗斯封锁来自"不友好国家"投资者购买加密资产**。**这两条放在一起是同一个矛盾的两种表现**：**Sberbank 把加密带进了俄罗斯主流金融机构的货架，而国家同时用外汇管制把外国买家挡在门外**——**这个组合意味着俄罗斯的加密策略是"封闭的国际化"，对内普及、对外设限**。

### 比特币与科技股再次背离，Anthropic 重回 100 美元上方
来源: Cointelegraph
原文: [原文](https://cointelegraph.com/news/nvidia-ceo-faces-closed-door-congressional-panel-china-security-concerns)
摘要: **比特币错过了科技股反弹，而 Anthropic 股价重回 100 美元上方**。**这条的价值在于它是"背离"而非"同涨同跌"**：**以往加密与科技股高度联动，这次股票收复失地、比特币继续在低位徘徊**，说明**加密市场正在走自己的独立逻辑（ETF 资金流出 + 行业特定事件），而不是被科技股情绪拖着走**。

## ⚠️ 风险提示

### Litecoin 基金会警告 Electrum-LTC 钱包漏洞，劝用户停用旧版本
来源: The Defiant
原文: [原文](https://cointelegraph.com/news/cypherpunk-zcash-mining-tennessee-8m-data-center-deal)
摘要: 基金会建议用户停止使用过时的钱包客户端，并对可疑的待确认付款保持不动——后者是关键：在钱包层面的问题里，主动「处理」未确认交易往往会放大损失。维护分支列出的最新版本为 4.8.3.1，持有莱特币（LTC）的用户应核对本地客户端版本后再进行任何转账。

### $TRUMP 一夜站上 1 美元、24 小时涨约 51.6%，但距历史高点仍低 98.6%
来源: 区块客
原文: [原文](https://www.blocktempo.com/official-trump-breaks-1-dollar/)
摘要: 这枚 Solana 上的官方迷因币在台北时间 12 月 1 日晚间从约 0.82 美元启动，23 时 50 分前后站上 1 美元，12 月 2 日凌晨报约 1.05 美元，24 小时涨约 51.6%、成交量约 3.92 亿美元；而 11 月 30 日晚它刚创下约 0.687 美元的历史低点，对 2025 年 1 月 19 日的 73.43 美元高点仍下跌约 98.6%。同期比特币只涨约 3.5%，链上与盘面也找不到新的上币或解锁消息能单独解释这波拉升：币安 TRUMP 永续合约资金费率在拉升前后都是负值，未平仓合约从约 4,133 万枚升至 4,716 万枚——价格上去、未平仓同时增加，说明既有空头回补、也有新多单进场。流通量约 2.94 亿枚，仅为 10 亿枚上限的三成，剩余代币仍按既有节奏释放，这是短线反弹最难回避的结构性压力。

---

🦞 每日08:00自动更新

**数据来源**：行情 CoinGecko；新闻 CoinDesk、The Block、区块客、Bankless、The Defiant。
