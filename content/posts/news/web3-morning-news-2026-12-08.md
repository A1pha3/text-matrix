---
title: "Web3早报 2026-12-08"
date: 2026-12-08T07:03:44+08:00
slug: web3-morning-news-2026-12-08
description: "2026年12月8日 Web3 早报：ZK 生态就 BN254 预警集体迁移、Tornado Cash 单周净流出 4400 万美元、九家机构联署支持比特币后量子签名，另汇总上市公司持仓与稳定币抵押新规。"
draft: false
categories: ["行业快讯"]
series: "web3-morning-news"
tags: ["Web3", "比特币", "以太坊", "量子安全", "稳定币"]
hiddenFromHomePage: true
---

🦞 每日08:00自动更新

---

## 📊 市场速览

| 币种 | 价格 | 24h涨跌 | 7d涨跌 |
| ------ | ------ | ------ | ------ |
| BTC | $47,658 | +4.11% | -19.56% |
| ETH | $1,452 | +1.90% | -12.42% |
| SOL | $59.21 | -2.18% | -17.66% |

24 小时口径的回升没有改变周线结构：BTC 七日仍跌近两成，SOL 是三者中唯一在 24 小时内继续走弱的资产。反弹由空头回补与周末低点买盘驱动，成交重心仍在事件驱动一侧。

## 🔥 今日热点

### 预警之后：ZK 生态集体给出应对，ZKsync 追加全哈希第二证明
来源: Bankless
原文: [原文](https://www.bankless.com/read/news/zk-teams-scramble-after-ethereum-foundation-declares-bn254-insecure)
以太坊基金会对 BN254 曲线发出预警后，使用该曲线验证证明的主流 Rollup 在周一上午陆续给出回应。Linea、Base、Mantle、Taiko 均表示单凭一份伪造证明无法转移用户资金，援引的防护包括仅允许白名单证明者、并行的第二证明系统，以及回退到乐观模式；Aztec 开源了 Oxide，把密码学与可信硬件配对使用。
迁移节奏在加快：ZKsync 周一宣布新增全哈希 zkVM Airbender Prime 作为现有证明之外的第二证明，采用该方案的链必须两份证明都通过才会在以太坊上结算批次，团队希望年内就绪；World 把 World ID 证明切换到 ProveKit，Privacy Pools 升级至 v2 的更强密码学，RAILGUN 称若出现可实施攻击已有升级路径。截至周一上午，Scroll、Polygon 的 AggLayer、RISC Zero 以及若干 ZK 跨链桥尚未公开表态。Vitalik Buterin 同时指出，被视为后备的 BLS12-381 也已不再从容安全，这意味着构建者要直接转向链上验证成本更高的哈希证明，也让把证明支持内建到以太坊的 leanPCS 升级更显紧迫。

### 比特币安全联盟九家机构联署支持后量子签名，草案目标一月底
来源: 区块客
原文: [原文](https://www.blocktempo.com/bitcoin-security-consortium-backs-post-quantum-signatures/)
比特币安全联盟于台北时间 12 月 7 日晚间发表声明，贝莱德、Coinbase、富达数字资产、Strategy、Anchorage Digital、ARK Invest、Block、Blockstream 与 Galaxy 九家成员表态支持开发者把后量子签名的可用性列为优先，并承诺出资、审查与测试相关提案。
该计划源自 12 月 3 日多位开发者在 Delving Bitcoin 的联名声明，目标是在 2027 年 1 月底前起草一组提案，涵盖后量子签名方案、与比特币脚本的整合，以及至少一种新的输出类型。声明同时划清边界：机构背书指向作业就绪，草案不是启用日期，也不构成软分叉时间表；签署者强调以个人身分表态，不代表 Bitcoin Core，最终是否采纳仍由用户与节点运营者决定。文中提到美国政府 12 月 2 日所称的相关发现提高了优先级，但目前没有掌握具体攻击。

## 💼 机构与监管

### Kraken 母公司 Payward 获 OCC 有条件批准设立国家信托银行
来源: Bankless
原文: [原文](https://www.bankless.com/read/news/kraken-parent-payward-wins-conditional-occ-nod-for-national-trust-bank)
美国货币监理署（OCC）已就该牌照给出有条件批准，拟设立的 Payward National Trust Company 专注数字资产托管，不吸收存款、不放贷，将作为 Kraken Prime 客户的第二种托管选项，与现有的 Wyoming 特殊目的存托机构并行。真正的商业理由在合规一侧：在美国本土注册的银行在《投资顾问法》下构成合格托管人，可服务有托管义务的注册基金。
这是 Payward 2026 年的第三个银行相关里程碑：3 月 Kraken Financial 获得有限用途美联储账户，10 月签署收购立陶宛 Saldo Bank 的交易，预计 2027 年完成。OCC 尚未公布批准函与附加条件，开张日期、管理层与资本规模均未披露；参照 Circle 与 Coinbase 的经验，从有条件批准到最终批准约需七个月。阻力同样明确：美国银行政策研究所（BPI）6 月正式反对该申请，认为其超出 OCC 的信托牌照权限，ICBA 亦就这批加密信托牌照所依赖的规则起诉 OCC。

### ICE 期货 12 月 21 日起接受 USDC 作保证金，2% 折扣加隔离托管
来源: 区块客
原文: [原文](https://www.blocktempo.com/ice-usdc-crypto-futures-margin-collateral-rule-change/)
纽约证券交易所母公司洲际交易所（ICE）旗下的 ICE Futures U.S. 于 12 月 6 日向美国商品期货交易委员会（CFTC）递交自我认证文件，修改 Rule 5.03(j)，允许代客下单的结算会员接受客户以 USDC 作为期货部位保证金。新规 12 月 21 日生效，首阶段仅适用于在 ICE Clear U.S. 结算的加密货币期货合约，具体产品尚未公布。
风控由三道锁构成：计价采取孰低原则，存入时的美元等值先打 2% 折扣，交易所保留随时调高的权利；托管必须放在受联邦或州监管的机构，客户资产与托管方自有资产隔离并在破产时受保护，更换托管商须事先书面通知交易所；会员公司还须按 CFTC Regulation 1.11 建立配套制度。交易所给出的理由是结算时差：USDC 全年无休，而传统银行在周末与假日关门，开放后可做到隔夜甚至周末的准实时追缴。这条规则落在 CFTC 2025 年 12 月启动的数字资产抵押试点之上，该试点把 BTC、ETH 与 USDC 纳入衍生品抵押范围。

### Strive 增持 758 BTC，持仓 44,210 BTC 位列上市公司第二
来源: The Block
原文: [原文](https://www.theblock.co/news/business/2026-12-07-strive-scoops-up-758-btc-35-million-largest-public-company-bitcoin-holder-after-strategy-451115)
根据提交给美国证券交易委员会的 8-K 文件，Strive 在 11 月 28 日至 12 月 6 日期间以约 3,460 万美元买入 758 枚 BTC，平均成本约每枚 45,650 美元，结算后总持仓达 44,210 枚 BTC，按当时价格约合 21 亿美元，成为仅次于 Strategy 的上市公司比特币第二大持有者。
买入动作发生在币价因 AI 担忧快速下挫的窗口，与同期部分金库公司减持形成对照。文件给出的平均成本 45,650 美元略低于当前价格，意味着这笔加仓目前处于小幅浮盈状态。

### Empery Digital 清仓剩余 BTC 并偿清债务，转向 AI 数据中心
来源: The Block
原文: [原文](https://www.theblock.co/news/business/2026-12-07-bitcoin-treasury-firm-empery-digital-sells-remaining-btc-451139)
比特币金库公司 Empery Digital 在截至 12 月 7 日的一周内卖出剩余全部比特币，用于投入当前及潜在的 AI 数据中心项目。公司在公告中称，清仓后已偿还全部未偿债务，手上约持有 7,200 万美元现金。
该公司上一次披露持仓是 10 月 23 日的 1,018 枚 BTC，最终一笔出售的规模与所得款项均未公布。这是本轮调整中明确的策略转向案例：同一条资产负债表上，AI 基础设施与比特币金库的竞争关系被摆到了明面上。

### DTCC 与 Broadridge 合作，2027 年把代理投票搬上链
来源: The Block
原文: [原文](https://www.theblock.co/news/business/2026-12-07-dtcc-broadridge-onchain-proxy-voting-tokenized-equities-451118)
美国存管信托与结算公司（DTCC）与 Broadridge 正合作把链上资产服务与治理能力引入代币化证券，第一阶段聚焦经 DTCC 代币化服务发行的股票的代理投票，计划 2027 年上线。DTCC 已于 10 月 28 日启动该代币化服务，允许证券的数字表示托管在 DTC。
合作的关键承诺是权利对等：代币化股票保留与传统股份相同的股东权利，包括就公司事项投票的能力。对代币化叙事而言，这一步补的是此前最薄弱的一环——资产上链容易，治理与资产服务上链才是机构采用的门槛。

## 📊 链上与生态

### Hyperliquid 单周收入 3,280 万美元创历史新高
来源: Bankless
原文: [原文](https://www.bankless.com/read/news/hyperliquid-logs-its-biggest-revenue-week-ever)
DefiLlama 数据显示，Hyperliquid 在 11 月 30 日至 12 月 6 日录得 3,280 万美元收入，超过 2025 年 8 月 18 日当周 3,020 万美元的旧纪录，环比增长约 84%（前一周为 1,780 万美元）；支付给 HLP、构建者与部署者之前的毛手续费达 4,290 万美元，同样创高。
收入高度集中在崩盘时段：约三分之二来自 12 月 3 日至 5 日，其中 12 月 3 日单日 920 万美元，是 DefiLlama 记录到的最高单日，超过 2025 年 10 月 10 日清算连环爆仓时的 880 万美元。本周期新增两条此前不存在的收入线——被销毁的 HYPE 优先费，以及经 AQA v2 用于回购的 USDC 储备收益。按 HYPE 约 58 美元计算，本周收入对应约 57 万枚代币，约占流通量的 0.2%。

### DeFi Development 连续 13 周增持 SOL，股价同步走弱
来源: The Block
原文: [原文](https://www.theblock.co/news/business/2026-12-07-defi-development-extends-solana-buying-streak-13-weeks-dfdv-shares-fall-451134)
纳斯达克上市的 DeFi Development Corp. 自上次更新以来增持约 4,918 枚 SOL 及等值资产，总持仓达 2,633,717 枚 SOL 及等值资产，为连续第 13 周增持，规模在上市公司 Solana 金库中位列第二，仅次于 Forward Industries 的 873 万枚 SOL。
股价与持仓走出背离：DFDV 过去一个月下跌约 40%，年初至今跌幅超过 60%，市值已跌破 8,000 万美元。金库策略的溢价空间被压缩后，继续增持的资金来源与摊薄成本成为这类公司的核心约束。

## ⚠️ 风险提示

### Tornado Cash 单周净流出 4,400 万美元，池子无法更换算法
来源: The Defiant
原文: [原文](https://thedefiant.io/news/security/tornado-cash-sees-44-million-net-outflow-after-warning)
以太坊基金会就 BN254 发出预警后，Tornado Cash 出现约 4,400 万美元的净提款，规模接近预警前以太坊各池存量的一成。该协议的核心限制在于合约不可升级，验证器无法更换曲线，这让「撤离」成为唯一可执行的应对。
对于仍在池中的资金，这种结构性脆弱并不因价格反弹而消失；有意撤出的用户被建议放慢节奏、按每笔存款对应一次提款，以维持池子的匿名集不被进一步稀释。

### TD Cowen：本轮下跌不会重演 2008 式压力，Clarity Act 或推迟至 2029
来源: The Block
原文: [原文](https://www.theblock.co/news/regulation/2026-12-07-td-cowen-crypto-slump-2008-financial-crisis-clarity-act-451159)
TD Cowen 华盛顿研究组负责人 Jaret Seiberg 在周一的报告中写道，加密资产在过去 15 个月中已蒸发约三分之二市值，但这与 2008 年金融危机不同——当时的股市暴跌让国会不得不行动，如今加密下跌没有传导到整体经济，美联储本周甚至可能加息，因此立法压力有限。
报告判断，选民关注度不足可能使 Clarity Act 的推进拖到下一届总统任期，即 2029 年。文中给出的市场侧证据是：比特币跌至 2024 年初以来的最低水平，美国现货比特币 ETF 上周净流出 18 亿美元，为历史第二大单周流出。

---

🦞 每日08:00自动更新

**数据来源**：行情 CoinMarketCap；新闻 Bankless、The Block、The Defiant、区块客（动区）
