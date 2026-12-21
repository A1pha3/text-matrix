---
title: "Web3早报 2026-12-09"
date: 2026-12-09T07:12:00+08:00
slug: web3-morning-news-2026-12-09
description: "2026年12月9日 Web3 早报：劳工部为 401(k) 纳入数字资产开出最终规则，SEC 拟把经纪商资本规则延伸到加密资产，以太坊与比特币、Solana、NEAR 同步推进后量子迁移。"
draft: false
categories: ["行业快讯"]
series: "web3-morning-news"
tags: ["Web3", "后量子密码学", "BTC", "监管"]
hiddenFromHomePage: true
---

🦞 每日08:00自动更新

---

## 📊 市场速览

| 币种 | 价格 | 24h涨跌 | 7d涨跌 |
| ------ | ------ | ------ | ------ |
| BTC | $47,525 | -0.05% | -21.2% |
| ETH | $1,434 | -1.07% | -14.6% |
| SOL | $59.92 | +1.66% | -18.0% |

*行情来源：CoinMarketCap（价格，北京时间 12-09 07:00 前后）、CoinGecko（涨跌幅）*

过去一周市场仍围绕密码学风险定价：BTC 上周从约 6 万美元回落至周六约 4.1 万美元的低点，随后回升至 4.75 万美元附近，加密总市值一度跌破 1.8 万亿美元，为 2024 年初以来首次；美国现货比特币 ETF 上周净流出约 18 亿美元。本周的边际变化来自监管与协议层——劳工部与 SEC 同日推进两项规则，以太坊、Solana、NEAR 则把抗量子迁移的时间表往前拉。

## 🔥 今日热点

### 美国劳工部为 401(k) 纳入数字资产开出最终规则
来源: The Block
原文: [原文](https://www.theblock.co/news/regulation/2026-12-08-department-of-labor-clears-regulatory-path-for-crypto-in-401ks-despite-volatility-concerns-451607)
摘要: 劳工部 12 月 8 日发布最终规则，为计划受托人把数字资产及其他另类资产纳入 401(k) 建立法律上的安全港。部长 Keith Sonderling 称，这将让普通美国投资者接触到此前只对养老金计划与合格投资者开放的私募市场机会。规则源自今年 3 月的提案版本以及总统要求扩大另类资产配置的行政令；参议员 Elizabeth Warren 与 Bernie Sanders 曾以波动性风险为由要求撤回，Crypto Council for Innovation 则认为以流程为导向、资产中立的框架更清晰。

### SEC 拟把经纪商财务责任规则延伸到加密资产
来源: 区块客
原文: [原文](https://www.blocktempo.com/sec-proposes-broker-dealer-financial-responsibility-rules-crypto/)
摘要: SEC 12 月 8 日提出修法，把净资本、客户资产保护、帐册纪录、申报与证券盘点等要求明确适用于代币化证券与非证券加密资产，并为非证券加密资产单列一条客户保护规则。合格支付型稳定币拟适用 2% 净资本折扣，符合条件的现货商品沿用 20%，同时给出判定非证券加密资产是否合格的具体标准。主席 Paul Atkins 表示资本处理应反映经济风险而非技术新颖性；交易与市场部主任 Jamie Selway 称修法为券商托管加密资产提供了清晰路径。提案在联邦公报刊出后有 60 天评论期。

### 误转 100 万美元 USDC 无法追回，上诉法院判 Circle 胜诉
来源: The Block
原文: [原文](https://www.theblock.co/news/business/2026-12-08-circle-defeats-medtech-companys-bid-recover-1-million-usdc-lost-to-typo-451619)
摘要: 医疗科技公司 CelaCare 经 Coinbase 买入 100 万美元 USDC，一名高管在支付承包商时把收款地址中的 B 打成 8，资金至今停在无人控制、从未有过交易的钱包中。公司先是请求 Circle 冻结该钱包，被拒后依证券凭证遗失补发的法律起诉，法院认定该条款只适用于实体凭证，不覆盖数字资产本身被误转的情形。法院同时驳回不当得利主张，理由是其只与 Coinbase 交易，Circle 未因此直接获益。

## 🔬 后量子与协议升级

### 以太坊启动更大规模后量子测试网 pq-devnet-2
来源: Bankless
原文: [原文](https://www.bankless.com/read/news/ethereum-launches-larger-post-quantum-testnet-as-vitalik-pushes-for-a-june-upgrade)
摘要: 12 月 8 日启动的 pq-devnet-2 从第一个区块起就要求验证者使用基于哈希的 leanXMSS 签名，网络由 182 个节点、8 个共识客户端组成，规模约为首个 devnet 的 6.5 倍（65,536 个验证者），目前已能正常出块终结，主网不受影响。Vitalik Buterin 另表示希望 6 月前在主网推出一项精简升级，核心是 EIP-8288 与 leanPCS——把签名与证明打包成每块一个证明，并在链上以无信任设置的方式验证 STARK。他同时说明 6 月只是当前看法，草案尚未写入 leanPCS，隐私是他推动此事的主要动因。

### 比特币开发者公布基于 SHRINCS 的后量子输出设计
来源: Bankless
原文: [原文](https://www.bankless.com/read/news/bitcoin-developers-unveil-post-quantum-upgrade-design-built-on-shrincs)
摘要: 十名开发者 12 月 7 日由 Antoine Poinsot 发文，公布一种新的比特币输出设计：每枚币可携带多种解锁条件，其中必须包含只依赖 SHA256 的 SHRINCS 签名，希望降低手续费者可加挂 P-521 曲线，最保守者可要求两者同时满足。设计明确排除现有的 secp256k1，作者称对该曲线的信心正在削弱，而 P-521 仍允许钱包由单个主密钥派生新地址；若 P-521 后续出现风险，可通过软分叉关闭，让所有币回落到 SHRINCS 备份。代价是 SHRINCS 签名占用的区块空间约为现有签名的 9 至 90 倍，费用会上升，缺少 secp256k1 选项也让部分开发者担心持有者迁移意愿不足。

### Anza CEO：Solana 有望提前撞线抗量子时程
来源: The Block
原文: [原文](https://www.theblock.co/news/ecosystems/2026-12-08-solana-track-smash-post-quantum-security-deadlines-anza-ceo-says-451564)
摘要: Anza 首席执行官 Brennan Watt 在 The Block 播客中表示，Solana Foundation 12 月 3 日公布的两阶段抗量子路线——2027 年 3 月底先保障用户资产、年底完成底层密码学升级——属于刻意保守的估计，团队可以提前完成；开发者称自 10 月起已在测试集群上验证后量子签名，基金会并提议允许用户跨不同签名方案预注册恢复密钥。他把后量子安全列为当前最高优先级，认为 Solana 每月一次的协议版本节奏相对比特币是优势，但也承认部分密码学警告被夸大。

### NEAR 把抗量子时程提前到 2027 年第一季度
来源: 区块客
原文: [原文](https://www.blocktempo.com/near-accelerates-hybrid-consensus-q1-2027-ml-dsa/)
摘要: NEAR Protocol 于北京时间 12 月 9 日凌晨在官方账号宣布，因应 NSA 在前沿实验室新研究成果后提出的建议，将原本承诺 2027 年底全面抗量子的路线图提前。第一个硬节点是 2027 年第一季推出 hardened hybrid consensus（预计落在 nearcore 2.16），官方估主网 2 月初上线；到 3 月的 2.18 版本再强制启用混合签名。技术路径是双钥并行，约每 10 分钟生成一个后量子检查点，验证者先挂第二把钥匙，再等 2027 年底完成全量切换。

### Mizuho：Strategy 判断比特币量子迁移可能拖到 2027 年中
来源: The Block
原文: [原文](https://www.theblock.co/news/markets/2026-12-08-strategy-bitcoin-quantum-upgrade-migration-2027-mizuho-451618)
摘要: Mizuho 在 12 月 8 日的客户纪要中转述 Strategy 管理层判断：若紧迫性上升，开发者数周内可就对量子安全升级达成共识，但交易所、钱包与硬件厂商的整体迁移最快要到 2027 年第二季度末；公司倾向先升级协议、再处理休眠币，且在没有持续负面头条或比特币急跌的情况下不急于加速。分析师指出，若部分持有者不迁移，交易所在软分叉后可能停收未升级的币，使其事实上无法交易；Strategy CEO Phong Le 称地址层面的量子风险并不让管理层夜里难眠，叙事才是。MSTR 周二收于 64.40 美元，一个月内跌近 50%。

## 💼 机构与资金

### Tether 战略投资 Ethena，一年内可选取得最多 3% 代币
来源: 区块客
原文: [原文](https://www.blocktempo.com/tether-strategic-investment-ethena-usdte-xaut-defi/)
摘要: Ethena 于台北时间 12 月 8 日公告获 Tether 战略投资，双方并扩大 USDT 与 USAT 在 DeFi 的流动性分销合作；官方写明 Tether 一年内拥有选择权、可取得最多 3% 代币供给，未披露金额，属于可选择取得而非已交割持股。Ethena 将于 2027 年第一季度启动新业务线 Ethena Credit，以超额抵押的 BTC、ETH、XAUT 与精选固定收益 RWA 为担保向机构借出 USDT；XAUT 同时成为支撑 USDe 的黄金基差交易之独家抵押品。

### Robinhood 美国 App 上线加密永续合约
来源: The Defiant
原文: [原文](https://thedefiant.io/news/cefi/robinhood-says-crypto-perpetuals-are-live-in-its-us-app)
摘要: Robinhood 宣布加密永续合约已在其美国 App 正式上线，沿用 9 月公布的八份合约，并在最低仓位档位对八份合约统一提供最高 10 倍杠杆。

## ⚠️ 风险提示

### Anthropic 更新使用政策：禁止用 Claude 研发破解密码学的新方法
来源: 区块客
原文: [原文](https://www.blocktempo.com/anthropic-claude-usage-policy-cyber-safeguards-cryptanalysis/)
摘要: Anthropic 于美西时间 12 月 8 日更新使用政策并扩大网络安全防护，禁止用 Claude 开发新的或改进既有的、破解广泛使用密码学的方法，也禁止用它求解这些算法的安全所依赖的数学问题；防护已在 Opus 5.5、Fable 5.2、Mythos 5.2 上线，官方估计影响不到 Opus 0.006% 的会话，且适用于所有客户，包括已获准做安全研究的 Cyber Verification Program 成员。为应用加加密、修复密码学代码缺陷、开发与密码无关的量子算法不在限制内，但官方承认设计新密码技术与数论等相邻数学研究会遭误挡，可在 Claude Code 中以 /feedback 回报。

### ApeChain 停摆六天后重启，跨链桥仍未恢复
来源: The Defiant
原文: [原文](https://thedefiant.io/news/hacks/apechain-restarts-after-six-day-halt-bridge-work-remains)
摘要: ApeChain 在中断六天后恢复运行，Yuga Labs 称已从攻击者余额中销毁约 1.3 亿枚 APE，并计划在受影响的 APE 桥路由重开后，补回自以太坊桥被抽走的 1.38 亿枚 APE。

---

🦞 每日08:00自动更新

**数据来源**：行情：CoinMarketCap、CoinGecko；新闻：The Block、区块客、Bankless、The Defiant
