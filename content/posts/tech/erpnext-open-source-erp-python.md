---
title: "ERPNext：Python 生态最值得评估的开源 ERP，但人事薪资不在里面"
date: "2026-05-19T20:25:00+08:00"
lastmod: "2026-10-06"
slug: "erpnext-open-source-erp-python"
github_repo: "frappe/erpnext"
source_key: "gh:frappe/erpnext"
description: "ERPNext 是建在 Frappe 框架上的开源 ERP，会计、库存、制造、资产、项目共享同一套数据。本文核对它的真实模块边界——人事与薪资已拆到独立的 Frappe HR 应用——并给出部署方式选择、销售单据流拆解与选型建议。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["ERP", "开源", "Python", "企业管理"]
relatedPosts: ["/posts/tech/erpnext-open-source-erp-system-guide/"]
---

ERPNext 不是一个小项目。截至 2026 年 10 月，它在 GitHub 上有约 4 万 Stars、1.3 万 Forks，由 Frappe 公司维护，GPL-3.0 协议。它做的事是把一家公司的财务、库存、采购、销售、制造、资产、项目放进同一套数据库：一张销售单确认后，库存、应收、报表同时变动，不需要人在几套软件之间搬运数据。

如果你需要一个开源 ERP，团队又愿意留在 Python 生态，它目前是最值得认真评估的候选；只有几个人、偶尔开几张发票的小团队，装它则大概率是过度工程。另有一个多数教程不会告诉你的事实：装完 ERPNext 找不到薪资和请假功能，不是安装出了问题——人事与薪资早在 v14 时代就从本体拆出，现在是独立应用 Frappe HR，要单独安装。

<!--more-->

## 系统地图

看 ERPNext 先看两张图的区别：它本体管什么，Frappe 生态的独立应用管什么。

```
┌────────────────────────────────────────────────────────────────┐
│                        ERPNext 本体模块                          │
├──────────────┬───────────────┬───────────────┬─────────────────┤
│  财务会计     │  买卖与库存     │  制造          │  资产与项目      │
│  总账        │  销售订单       │  BOM          │  资产折旧/维护    │
│  应收/应付    │  采购订单       │  工单         │  任务/工时       │
│  多币种/多公司 │  仓库/批次/序列  │  生产计划/委外  │  项目预算        │
├──────────────┼───────────────┼───────────────┼─────────────────┤
│  线索与商机    │  售后支持工单    │  质量管理       │  门户/电商       │
├──────────────┴───────────────┴───────────────┴─────────────────┤
│          底层：Frappe Framework（Python）+ Frappe UI（Vue）       │
├────────────────────────────────────────────────────────────────┤
│  另装独立应用：Frappe HR（人事/薪资/考勤）· Frappe CRM ·          │
│  Frappe Helpdesk · Frappe LMS（均挂在同一框架上，按需安装）        │
└────────────────────────────────────────────────────────────────┘
```

本体的模块清单核对自 `frappe/erpnext` develop 分支的源码目录：`accounts`、`selling`、`buying`、`stock`、`manufacturing`、`subcontracting`、`assets`、`projects`、`crm`、`support`、`quality_management` 等——里面没有 `hr`。Frappe HR（仓库 `frappe/hrms`）是独立仓库、独立安装的完整 HRMS，覆盖员工档案、入职、请假考勤、排班、报销、招聘、绩效、薪资和个税。把"ERPNext + Frappe HR"当成一套东西来评估，才不会在部署后才发现功能缺口。

## 核心能力

### 财务会计

总账、应收应付、多币种、多公司核算是 ERPNext 的地基。科目表、成本中心、预算控制、税务模板都在这里配置，所有其他模块的单据最终都落到这套账上——这也是为什么实施 ERPNext 的第一步永远是配置科目表，而不是装软件。

### 买卖与库存

销售订单、采购订单、供应商与客户管理；库存按仓库组织，支持批次与序列号追溯、安全库存预警、补货规则。交货、验收单据直接增减库存台账。

### 制造

BOM（物料清单）、工单、生产计划、委外分包。生产计划可以按销售订单或销售预测拉动物料需求，工单领料扣库存、完工入库。

### 资产与项目

资产从采购、折旧到处置的全生命周期记录，可挂维护计划。项目模块把任务、工时、费用归到项目下，配合采购和销售单据能算出单个项目的成本与毛利。

## 技术架构

ERPNext 建在 Frappe 生态上，这是它区别于多数开源 ERP 的关键：

1. **Frappe Framework**：Python 全栈框架，所有数据模型叫 DocType——字段、链接、权限、校验都以元数据形式存储，不写死在代码里。新建一个 DocType，列表视图、表单、REST API、权限规则会自动生成。管理员在界面上就能加字段、定义全新的业务单据类型，定制以"叠加在核心之上的自定义层"存在，升级时不会被自己的改动拖累。这是 ERPNext 不需要 fork 源码就能深度改造的原因。
2. **Frappe UI**：Vue 构建的前端，界面风格在开源 ERP 里算现代的一档。

数据库默认 MariaDB（v16 要求 MariaDB 11.8），也可以换 PostgreSQL。理解 DocType 这一层还有一个好处：Frappe HR、Frappe CRM、Frappe Helpdesk 这些独立应用和 ERPNext 共享同一个框架和账号体系，装上即互通，而不是再对接一套系统。

## 一张销售单如何走完链路

ERPNext 的单据流是"订单 → 交货 → 开票 → 收款"四步，每一步都是一张真实存在的单据。假设你卖出一批商品：

1. 创建**销售订单**（Sales Order），写明商品、数量、价格、付款条件。
2. 按订单生成**交货单**（Delivery Note）——注意 ERPNext 里交货和送货是同一张单据，不是两张。交货单提交时库存台账自动扣减。
3. 基于交货单生成**销售发票**（Sales Invoice），应收账款入账。
4. 收到货款后录入**付款记录**（Payment Entry），冲销应收。

这四张单据全部入总账：利润表、资产负债表、现金流随之更新。如果这张订单挂在某个项目下，收入和对应的成本会汇到项目盈利里。全程没有一步需要导出再导入——所谓"所有模块共享同一套数据"，指的就是这条链路。

## 安装与部署

四种方式对应四种场景，选错方式是最常见的浪费时间：

### Frappe Cloud（托管）

官方托管，安装、升级、备份由 Frappe 处理。计费按资源用量（CPU、内存、磁盘、备份）计算，而不是按用户数，具体价格以其定价页为准。没有运维能力的团队从这里开始成本最低。

### Docker 快速体验（pwd.yml，演示用）

```bash
git clone https://github.com/frappe/frappe_docker
cd frappe_docker
docker compose -f pwd.yml up -d
```

`pwd.yml` 会拉起全套服务（MariaDB、Redis、队列、前端），自动建好站点并安装 ERPNext，几分钟后浏览器访问 `http://localhost:8080`，用 `Administrator` 账号登录。但注意官方仓库对它的定位是 **"Disposable demo environment (non-production)"**——一次性演示环境。用它评估产品很合适，拿它跑生产不行：生产环境用同一个仓库的 `compose.yaml` 配置（配合 overrides 定制域名、TLS 和备份）。

### Bench 手动安装（开发环境）

Bench 是官方命令行工具（PyPI 包名 `frappe-bench`），适合开发调试：

```bash
pip3 install frappe-bench
bench init erpnext-bench
cd erpnext-bench
bench new-site mysite.localhost --admin-password admin
bench get-app erpnext
bench --site mysite.localhost install-app erpnext
bench start
```

手动安装的前置依赖比看上去多，缺一样 `bench init` 就会失败：MariaDB、Redis、Node.js、Yarn 之外，还有 `wkhtmltopdf`（必须是 0.12.6 且带 patched qt 的版本，否则打印 PDF 会出问题）和 `cron`。官方只支持 macOS 和 Debian/Ubuntu，Windows 用户走 WSL。版本要求以官方安装文档为准——v16 这一代要求 Node 24 与 Python 3.14。

### 要人事和薪资？加一步

```bash
bench get-app hrms
bench --site mysite.localhost install-app hrms
```

Frappe HR 按同样的方式装进站点。用 Docker 的话，需要构建包含 hrms 的自定义镜像。这是 ERPNext 实施计划里最容易漏的一项预算——功能要用的，别等上线才发现要另装。

## 部署前的几个坑

- **版本选择**：v16 是当前大版本（2026 年 1 月发布），v15 仍在同步维护，v14 已于 2026 年 4 月后停止更新。新部署选 v15 或 v16，不要从 v14 起步。
- **PDF 打印异常**：九成是 `wkhtmltopdf` 版本不对，必须用 0.12.6 且带 patched qt 的编译版，发行版软件源里的版本往往不带。
- **找不到 HR 功能**：如上所述，Frappe HR 不会随 ERPNext 自动安装，需要单独装进站点。
- **直接把演示环境当生产**：`pwd.yml` 没有按生产要求配置域名、TLS 和备份策略，公司业务跑上去等于裸奔。

## 适用边界

**适合：**

- 中小企业要一套完整 ERP，财务、库存、制造或项目至少两项是刚需
- 团队有 Python 技术栈，预期做深度定制——DocType 元数据机制正是为这类团队准备的
- 需要开源、避免供应商锁定，且接受 GPL-3.0 的约束
- 有基本运维能力，或愿意为 Frappe Cloud 的托管费用买单

**不适合：**

- 团队不到 10 人、主要需求是开票记账——轻量会计工具更划算
- 期望开箱即用、零配置——科目表、仓库、税务模板都要按自己的业务配置
- 既无运维人手又不想付托管费——自托管会变成持续负担
- 强监管行业（银行、保险、医疗核心系统）——先逐项确认合规要求再评估

## 与竞品比较

| 维度 | ERPNext | Odoo | Tryton |
|------|---------|------|--------|
| License | GPL-3.0 | 社区版 LGPL-3.0，企业版专有 | GPL-3.0 |
| 语言 | Python | Python | Python |
| 模块覆盖 | 财务/买卖/制造/资产/项目 | 最广，营销、电商、网站都有 | 财务为核心，模块化按需装 |
| 人事薪资 | 另装 Frappe HR | 企业版内置，社区版部分需第三方 | 第三方模块 |
| 定制方式 | DocType 元数据，免 fork | 需懂 Odoo 模块机制 | 模块化定制 |
| UI | Vue，现代 | 成熟但风格偏旧 | 基础 |
| 社区规模 | 约 4 万 Stars | 约 5.5 万 Stars | 小众 |
| 官方托管 | Frappe Cloud | Odoo Online / Odoo.sh | 无官方托管 |

结论：**ERPNext 的位置是"全开源 + 全模块 + 现代前端的交集"**。Odoo 功能面更宽，但企业版模块的专有许可意味着真正用起来往往要付授权费；Tryton 更轻，但社区体量小一个数量级，遇到问题能搜到的资料少。选型时先列你确定要用的模块，再核对它在哪个许可下提供——别被功能清单的长度带着走。

## 采用路径

1. **先跑起来再评估**：`pwd.yml` 或 Frappe Cloud 起一套，配置公司信息、科目表、仓库，录一张真实的销售单走完"订单 → 交货 → 开票 → 收款"。多数团队在这一步就能判断合不合身。
2. **补齐功能缺口**：需要人事薪资，把 Frappe HR 装上一起评估；需要客服工单，看 Frappe Helpdesk。列一份"必须有的功能"清单逐项核对，而不是装完再发现。
3. **定制放在流程理顺之后**：先用配置项（科目表、工作流、权限角色）解决八成需求，剩下的用 DocType Builder 建自定义单据；要写代码时再学 Frappe 框架的 Controller 与 API。
4. **生产部署收尾**：用 `frappe_docker` 的生产 compose 配置域名、TLS 和自动备份，配置好监控再迁真实数据。顺序不要反——先定流程，再上生产，最后才是扩容。

## 结论

ERPNext 是 Python 生态里做得最认真的开源 ERP：模块覆盖完整，Vue 前端不过时，DocType 元数据机制让定制不必碰源码。它的真实成本不在许可费，而在实施——配置科目表、理顺单据流、装齐 Frappe HR 这些外围应用，都需要人投入。

值不值得上，看两个问题的答案：你的业务是否真的需要一套完整 ERP；有没有人力或预算把它跑顺。两个都是"是"，就从 Frappe Cloud 的按量托管或 Docker 演示环境开始，录一张真实的销售单再决定。任何一个犹豫，先用轻量工具顶住，别让 ERP 变成团队的生产力包袱。

---

**仓库信息**：https://github.com/frappe/erpnext | 39,818 Stars / 13,024 Forks（2026-10-06 核对） | License: GPL-3.0（ERPNext）/ MIT（Frappe Framework） | 语言：Python | 当前大版本：v16（2026-01-12 发布，v15 同步维护中）
