---
title: "Terraform 深度拆解:基础设施即代码的事实标准"
slug: hashicorp-terraform-infrastructure-as-code-guide
date: 2026-07-11T02:50:00+08:00
lastmod: 2026-10-09T00:00:00+08:00
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["DevOps"]
description: "Terraform 用声明式 HCL 配置 + provider 插件架构 + 状态文件(state file)把多云基础设施编排统一在一个工具里。本文拆解其核心机制、状态管理与锁、provider 生态、模块体系,以及与 Pulumi/CDK/OpenTofu 的工程取舍。"
---

# Terraform 深度拆解:基础设施即代码的事实标准

## 核心判断

Terraform 成为 IaC(基础设施即代码)的事实标准,不是因为"声明式配置"——CloudFormation、Pulumi、CDK 都能声明式。它赢在**三件事的组合**:

1. **HCL 配置语言**(HashiCorp Configuration Language):声明意图而非执行步骤,但又不强制纯 JSON/YAML
2. **Provider 插件架构**:把云厂商 API 适配下沉到独立可执行文件,核心引擎与云服务解耦
3. **State 文件**:把"我声明了什么"和"实际存在什么"统一记录到一个文件,删除资源、变更追踪、依赖分析因此变得可计算

组合的效果是:核心引擎不需要认识任何一家云,新云的接入只是写一个新插件。后来的多数 IaC 工具(Pulumi 的 provider 桥接、Crossplane 的设计讨论)都能看到这套架构的影子。

先看这三个组件各管什么、缺了会怎样:

| 组件 | 管什么 | 缺了会怎样 |
|------|--------|-----------|
| HCL 配置 | 声明期望状态(desired state) | 无从谈起"要什么" |
| Provider 插件 | 适配云厂商 API,上报与执行变更 | 引擎不知道怎么调任何云 |
| State 文件 | 记录"哪些资源归我管"及属性映射 | 分不清"没写"和"建了但没写",只能重建 |

## 项目坐标

| 维度 | 数据 |
|------|------|
| 仓库 | hashicorp/terraform |
| Stars | 约 50k(2026-10) |
| 主语言 | Go |
| License | BSL 1.1(v1.6.0 起;v1.5.7 是最后一个 MPL 2.0 版本) |
| 当前版本 | 1.16.x(2026-10 发布线,约每季度一个 minor) |
| 配置语言 | HCL(HashiCorp Configuration Language) |
| 状态后端 | 本地文件 / S3 / GCS / Azure Storage / Kubernetes / PostgreSQL / Terraform Cloud 等 |

两件影响采用决策的事:

- **许可证**:2023 年 HashiCorp 把 Terraform 从 MPL 切到 BSL 1.1——禁止提供与 HashiCorp 商业产品竞争的托管服务,普通内部使用不受影响;每个版本的 BSL 条款在发布 4 年后自动转为 MPL 2.0。社区随即分叉出 **OpenTofu**(Linux Foundation 治理,基于 Terraform 1.5.x),至今活跃,2026-10 发布了 1.13.1。许可证敏感的场景优先评估 OpenTofu。
- **归属**:IBM 于 2025 年 2 月完成对 HashiCorp 的收购(64 亿美元)。产品线和版本节奏目前未变,但评估长期路线时要把这次易主计入。

## 核心机制:State Graph

Terraform 跑 `apply` 的流程:

```
1. 读 .tf 配置文件 → 解析出 desired state(期望状态)
2. 读 terraform.tfstate → current state(上次记录的状态)
3. refresh:让 provider 调云 API 查真实基础设施,把真实值刷进对比
4. 计算 diff(创建/更新/删除操作列表)
5. 按依赖图(dependency graph)排序
6. 依次执行计划的操作,每步经 provider 翻译成云 API 调用
7. 把执行结果写回 terraform.tfstate,并生成上一版备份 terraform.tfstate.backup
```

第 3 步值得展开:对比的基准不是 state 文件本身,而是 provider 刚从云上拉回来的真实属性(refresh)。这解释了两个现象——为什么 `plan` 阶段就会产生 API 调用费用延迟,以及为什么配置没改也可能看到 plan 输出变化:云端的资源被别人(或自动化脚本)改过了。

State 是 Terraform 的核心抽象:

- **依赖追踪**:从 `resource "X" { y = resource.Z.id }` 这类属性引用自动推出依赖图,无需手动声明
- **变更 diff**:diff = desired - current,创建/更新/删除在 plan 输出里用 `+` `~` `-` 表示
- **回滚依据**:`apply` 每次自动留一份 `terraform.tfstate.backup`;state 被改坏时可以拿备份恢复,再对齐配置

> 关键事实:**Terraform 靠 state 判断"哪些资源归它管"**,不是靠 .tf 文件。State 丢失后,配置写得再全,Terraform 也只能认为"什么都没建过"——接下去的 apply 会尝试重建,重建冲突可能波及生产数据库。所以 State 必须放远程后端,并且要有锁。

## 一次变更的完整流转

抽象机制在一次真实操作里如何配合,拿"给 web 服务器升配"走一遍:

```hcl
resource "aws_instance" "web" {
  ami           = "ami-0c55b159cbfafe1f0"   # 示例 AMI,实际按 region 选
  instance_type = "t3.medium"               # 从 t3.small 改来
}
```

`terraform plan` 之后发生的事:

```
1. 核心 读配置,desired = t3.medium
2. 核心 读 state,记忆中实例还是 t3.small
3. refresh:aws provider 调 EC2 DescribeInstances,真实实例 = t3.small(没人动过)
4. diff:t3.small → t3.medium,EC2 支持原地改规格,计划为 ~(in-place update)
5. apply:核心按依赖图调用 aws provider 的 gRPC 接口,provider 翻译成 EC2 的停机、改规格、再启动(仍是同一实例)
6. 核心 把新属性写回 state,旧 state 存为 .backup
```

如果改的不是 `instance_type` 而是 `ami`,EC2 不支持原地换系统盘镜像,plan 会显示 `-/+ destroy and then create replacement`——先删后建,期间 IP 丢失、磁盘清空。同一行配置,更新还是重建完全由 provider 的 schema 决定,这就是下一节 lifecycle 块存在的理由。

## 一个最小例子

```hcl
# main.tf
terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
  backend "s3" {
    bucket       = "my-tf-state"
    key          = "prod/terraform.tfstate"
    region       = "us-east-1"
    use_lockfile = true   # S3 原生锁(1.11 GA),锁文件为 <key>.tflock
  }
}

provider "aws" {
  region = "us-east-1"
}

resource "aws_instance" "web" {
  ami           = "ami-0c55b159cbfafe1f0"   # 示例 AMI,实际按 region 选
  instance_type = "t3.small"

  tags = {
    Name = "web-server"
  }
}

resource "aws_eip" "web_ip" {
  instance = aws_instance.web.id
}

output "public_ip" {
  value = aws_eip.web_ip.public_ip
}
```

```bash
terraform init     # 下载 provider + 配置 backend
terraform plan     # 看变更计划(此时会调云 API 做 refresh)
terraform apply    # 执行 + 写 state
terraform destroy  # 清理所有受管资源
```

`terraform plan` 的输出形如:

```
Terraform will perform the following actions:

  # aws_instance.web will be created
  + resource "aws_instance" "web" {
      + ami           = "ami-0c55b159cbfafe1f0"
      + instance_type = "t3.small"
      + tags          = {
          + "Name" = "web-server"
        }
    }

Plan: 1 to add, 0 to change, 0 to destroy.
```

`aws_eip` 的输出里会出现 `instance = (known after apply)`——EIP 要绑定实例 ID,而实例还没建,这个值只能等 apply 到那一步才知道。Terraform 自动处理这种顺序,这正是依赖图在工作。

## HCL 语言速览

HCL 的价值在于"声明意图"而非"描述步骤",同时保留表达式能力。一个 `.tf` 文件的基本单元是块(block):

```hcl
resource "aws_instance" "web" {   # 块类型 + 两个标签
  ami           = "ami-0c55b159cbfafe1f0"
  instance_type = "t3.small"
}
```

同一份资源要建多份,用 `count` 或 `for_each`:

```hcl
# count:按整数派生,适合"正好 N 份"
resource "aws_instance" "web" {
  count         = 3
  instance_type = "t3.small"
}

# for_each:迭代一组键(map / set),适合键与取值有关联
resource "aws_instance" "app" {
  for_each      = toset(["api", "web", "worker"])
  instance_type = "t3.small"
  tags          = { Name = each.key }
}
```

分别用 `count.index` 与 `each.key` 区分每一份。嵌套块的数量取决于执行期才知道的列表时,用 `dynamic` 生成:

```hcl
resource "aws_security_group" "web" {
  dynamic "ingress" {
    for_each = var.allowed_ports
    content {
      from_port   = ingress.value
      to_port     = ingress.value
      protocol    = "tcp"
      cidr_blocks = ["0.0.0.0/0"]
    }
  }
}
```

两个高频取值来源:`local.<name>` 定义模块内复用的局部值(如拼好的命名前缀);`terraform.workspace` 取当前工作区名,常用于区分环境。

`terraform init` 还会生成 **`.terraform.lock.hcl` 锁文件**,逐条记录每个 provider 的版本与校验和。务必提交进 Git——它锁死的是 provider 版本,不锁你的资源属性;团队成员和 CI 拿到同一份锁文件,才不会各自解析出不同版本的 provider。

## 生命周期:何时更新、何时重建

每类资源都有自己的更新策略:能原地改的属性走"更新",必须替换的属性默认"先删后建"。用 `lifecycle` 块改写默认行为:

```hcl
resource "aws_instance" "web" {
  ami           = var.ami
  instance_type = "t3.small"

  lifecycle {
    prevent_destroy       = true   # 明确禁止本资源被删除
    ignore_changes        = [tags] # 标签交给别处管,Terraform 不去较真
    create_before_destroy = true   # 需要平滑切换时先建新的再删旧的
  }
}
```

内置的**前提/后置条件校验**(1.2+)把错误拦在 `plan` 阶段:

```hcl
resource "aws_instance" "web" {
  ami           = var.ami
  instance_type = "t3.small"

  lifecycle {
    precondition {
      condition     = can(regex("^ami-", var.ami))
      error_message = "ami 必须是合法的 AMI ID,以 ami- 开头"
    }
  }
}
```

配置层面的自动化测试从 1.6 起内置:`.tftest.hcl` 文件里写一系列 `run` 块,每块跑一次 plan 或 apply,并对结果状态断言。`terraform test` 一条命令执行,CI 里可以直接当门禁用。

## 敏感值:别再让它进 state

State 默认**明文**存储资源属性——数据库密码写进 `password` 参数,就躺在 state 文件里。这是 Terraform 的老痛点,1.10/1.11 给了正式解法:

- **ephemeral 值**(1.10+):标记为 `ephemeral = true` 的变量和输出,只存在于单次运行的内存里,不落 plan、不落 state
- **write-only 参数**(1.11+):provider 声明一类只写属性,值送进云 API 后即被丢弃,state 里没有痕迹

```hcl
variable "db_password" {
  type      = string
  ephemeral = true   # 来源可以是环境变量或密钥管理器,不进任何文件
}

resource "aws_db_instance" "main" {
  identifier          = "main"
  engine              = "postgres"
  password_wo         = var.db_password  # write-only:替代原来的 password
  password_wo_version = 1                # 改密码时递增此版本号触发更新
}
```

老项目迁移时注意:已经写进旧 state 的历史密码不会因此消失,需要轮换密钥并清理 state。

## Workspaces:切换环境

Workspace 让同一套配置在不同状态文件间切换,前提是"配置相同、参数不同":

```bash
terraform workspace new dev
terraform workspace new prod
terraform workspace select dev
```

它本质是**状态隔离**(每个 workspace 一份 tfstate),适合 dev/staging/prod 这类参数化环境。若环境差异大(网络拓扑、region、模块都不一样),更推荐按目录拆配置,而不是堆 workspace。

## Provider 生态

Terraform Registry 收录数千个 provider,按维护方分三级:

- **official**:HashiCorp 自己维护,几十个,含最常用的 `aws`、`google`、`azurerm`、`kubernetes`
- **partner**:云厂商官方维护,如阿里云、腾讯云、Cloudflare、Datadog、Tailscale
- **community**:社区维护,数量最多,质量参差,采用前看维护活跃度和 issue 响应

覆盖范围从公有云(AWS/GCP/Azure/Oracle)、PaaS(Heroku/Cloudflare)到 SaaS(GitHub/Stripe/Slack)和监控(Grafana/Prometheus)。任何能用 HTTP API 描述的服务都可以写一个 provider——生态因此铺得极广,质量也因此在 community 层参差不齐。

## 模块化(Modules)

Terraform 的模块系统让"复用基础设施模板"成为可能:

```hcl
# modules/vpc/main.tf
variable "cidr_block" { type = string }
variable "environment" { type = string }

resource "aws_vpc" "this" {
  cidr_block = var.cidr_block
  tags = { Environment = var.environment }
}

# ... subnets, route tables, IGW ...

output "vpc_id" { value = aws_vpc.this.id }
```

```hcl
# prod/main.tf
module "main_vpc" {
  source      = "../modules/vpc"
  cidr_block  = "10.0.0.0/16"
  environment = "prod"
}

module "staging_vpc" {
  source      = "../modules/vpc"
  cidr_block  = "10.1.0.0/16"
  environment = "staging"
}
```

模块的输入变量建议加 `validation` 校验,参数错了在 `plan` 阶段报出来,而不是等 `apply` 失败再排错:

```hcl
variable "cidr_block" {
  type = string
  validation {
    condition     = can(cidrhost(var.cidr_block, 0))
    error_message = "cidr_block 必须是合法 CIDR,例如 10.0.0.0/16"
  }
}
```

社区生态:

- **Terraform Registry**:[registry.terraform.io](https://registry.terraform.io) 收录海量社区模块,带 verified 徽章的是 HashiCorp 审核过的
- **Terragrunt**:包裹 Terraform,简化多环境/多 region 复用
- **Terratest**:Go 写的 Terraform 集成测试框架

## State 后端

生产环境的 State 必须放远程、加锁:

| Backend | 适用场景 |
|--------|----------|
| **Local** | 单人开发、本地试验(无锁,两人同时 apply 会互相覆盖) |
| **S3** | AWS 项目经典选择;1.11 起用 `use_lockfile` 原生锁(锁文件 `<key>.tflock`) |
| **GCS** | GCP 项目 |
| **Azure Storage** | Azure 项目 |
| **Kubernetes / PostgreSQL** | 已有 k8s 集群或 PG 的团队,不新增存储组件 |
| **Terraform Cloud** | HashiCorp(IBM)托管,含 VCS 集成、Policy as Code |
| **Consul / etcd** | 自托管,集成 HashiCorp 生态或已有 etcd |

并发场景下,State 锁(lock)是必须的——否则两个人同时 apply,后写的会把先写的变更覆盖掉。历史上 S3 后端靠 DynamoDB 表做锁,该方案自 1.11 起被 S3 原生锁取代(`dynamodb_table` 等参数已标记弃用,官方建议迁移后移除),新项目直接用 `use_lockfile = true`。

## Terraform Cloud / Enterprise

HashiCorp(现属 IBM)的商业平台 Terraform Cloud 提供:

- **VCS 集成**:GitHub/GitLab PR 自动跑 plan
- **State 管理**:加密存储 + 跨工作区共享
- **Policy as Code**:Sentinel / OPA 强制合规策略
- **私有模块注册**:组织内复用模块
- **审计日志**:合规审计

如果团队规模 5-10 人或以上,Terraform Cloud 的协作价值明显;规模更小就本地 S3 backend 足够。

## 与 Pulumi / CDK / OpenTofu 的取舍

| 维度 | Terraform | Pulumi | AWS CDK | OpenTofu |
|------|-----------|--------|--------|----------|
| 语言 | HCL | TypeScript / Python / Go / .NET | TypeScript / Python / Java / Go | HCL(同源) |
| 状态管理 | 显式 state file | 默认托管在 Pulumi Cloud,可自托管 | CloudFormation 内部管理 | 同 Terraform |
| Provider 模型 | 独立二进制 + gRPC | 多数从 Terraform provider 桥接,部分原生 | CloudFormation 资源 1:1 | 同 Terraform |
| 多云支持 | ✅ 数千 provider | ✅ 广(桥接贡献大) | ❌ 仅 AWS | ✅ 与 Terraform 同源 |
| 学习曲线 | 低(HCL 简单) | 中(要会编程语言) | 中 | 低 |
| 循环/条件 | HCL 原生支持 | 完整编程语言能力 | 完整编程语言能力 | 同 Terraform |
| 社区 | 巨大 | 中 | 中(AWS 用户) | 中且增长(Terraform 分支) |
| 许可证 | BSL 1.1 | Apache 2.0 | Apache 2.0 | MPL 2.0 |

两个容易过时的认知:其一,Pulumi 的 provider 大部分从 Terraform provider 桥接生成,所以"Terraform 生态更广"不等于"Pulumi 生态窄";其二,OpenTofu 与 Terraform 已各自演进数年,功能不再逐版本对齐(如 OpenTofu 有 Terraform 没有的 provider 侧特性,Terraform 也有自己的新方向),选型时按各自当前的 release notes 对比,不要沿用"OpenTofu = Terraform 1.5 换皮"的旧印象。

**决策建议**:

- **多云 + 运维团队 + 跨公司复用模块** → Terraform / OpenTofu
- **开发团队 + 已用 TypeScript/Python + 想用 IDE 智能提示** → Pulumi
- **AWS 单云 + 已有 CloudFormation 资产** → CDK
- **Terraform 老项目 + 许可证顾虑** → 平滑迁移到 OpenTofu(官方提供从 Terraform 1.5.x 的迁移路径,动手前先备份 state)

## 实战:State 管理的几个坑

### 1. State 丢失导致重建

如果 S3 bucket 被删,State 丢失,Terraform 不会"知道"资源还在——它会试图重建。要始终开启 **State 版本控制**(S3 bucket 打开 versioning 即可,每次 apply 的历史 state 都可找回),有条件再加跨区域复制。

### 2. 手动改资源导致漂移

绕过 Terraform 直接在 AWS 控制台改了资源,配置与实际就不一致了(术语叫 drift,漂移)。此时 `terraform plan` 会把真实值与 state 的差异当作待修正的变更展示出来。处理分两步想清楚:如果手动改动是错的,正常 `apply` 改回去;如果手动改动想保留,`terraform apply -refresh-only` 只把真实值刷进 state、不动任何资源,之后再把配置改成一致的写法。

### 3. 依赖声明的边界

Terraform 从属性引用自动推断依赖,官方把显式 `depends_on` 定位为"最后手段"——只在依赖无法用引用表达时使用(比如 A 的副作用是 B 的前置条件,但 A、B 之间没有属性传递):

```hcl
# ✅ 首选:属性引用隐含依赖
resource "aws_eip" "ip" {
  instance = aws_instance.web.id
}

# ❌ 冗余:已有引用还加 depends_on
resource "aws_eip" "ip" {
  instance = aws_instance.web.id
  depends_on = [aws_instance.web]
}

# ✅ depends_on 的正当用途:无属性传递的顺序要求
resource "aws_instance" "app" {
  # ... 无输出可供引用 ...
  depends_on = [aws_iam_role_policy_attachment.this]  # 权限必须先就位
}
```

### 4. 模块引用死循环

A 模块引用 B 模块,B 又引用 A → Terraform 会循环报错。设计模块时保持单向依赖。

## 何时不用 Terraform

- **单个云 + 简单资源** → 各云原生工具更直接:AWS CloudFormation、Azure Bicep;GCP 官方已把 Infrastructure Manager(其托管 Terraform 服务)作为推荐方案
- **极小项目(< 10 个资源)** → 配置文件 + 手动 apply 也未尝不可
- **Kubernetes 资源编排** → Helm / Kustomize / ArgoCD 更专业;Terraform 更适合管集群本身和云资源
- **完全不想学新工具** → Pulumi 用熟悉的语言

## 实战起步建议

1. **第一个项目**:本地单文件 + Local state,熟悉 plan/apply 流程
2. **第二阶段**:换 S3 backend + `use_lockfile` 原生锁,开 bucket 版本控制
3. **第三阶段**:拆模块(modules/network、modules/compute、modules/db)
4. **第四阶段**:用 Terragrunt 或 Terraform Cloud 跨环境管理(dev/staging/prod)
5. **第五阶段**:接 CI/CD(GitHub Actions 跑 plan,merge 后 apply)+ Policy as Code + `terraform test` 门禁

## 参考资源

- 官方文档:[https://developer.hashicorp.com/terraform](https://developer.hashicorp.com/terraform)
- Terraform Registry:[https://registry.terraform.io](https://registry.terraform.io)
- OpenTofu(社区分叉):[https://opentofu.org](https://opentofu.org)
- Terragrunt(生产增强):[https://terragrunt.gruntwork.io](https://terragrunt.gruntwork.io)
- 《Terraform: Up & Running》(Yevgeniy Brikman 著,O'Reilly)
