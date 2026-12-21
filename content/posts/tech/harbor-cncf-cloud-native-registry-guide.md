---
title: "Harbor 复核：Notary 和 ChartMuseum 已成历史，签名、图表、缓存三条链路全换了方案"
date: "2026-04-09T12:40:00+08:00"
lastmod: "2026-10-06T12:00:00+08:00"
slug: harbor-cncf-cloud-native-registry-guide
github_repo: "goharbor/harbor"
source_key: "gh:goharbor/harbor"
description: "Harbor 复核：v2.9 起移除 Notary、v2.8 起移除 ChartMuseum，签名走 Cosign/Notation，Chart 以 OCI 产物存储，v2.15 起内置缓存换成 Valkey。本文按 v2.15.2 源码与官方文档拆解组件结构、复制策略、漏洞扫描、内容信任与部署运维。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["Kubernetes", "供应链安全"]
---

# Harbor 复核：Notary 和 ChartMuseum 已成历史，签名、图表、缓存三条链路全换了方案

Harbor 真正解决的不是「存镜像」——Docker Hub 和云厂商的 ECR / ACR 都能存镜像。Harbor 解决的是：当组织需要自建一套镜像仓库，同时要合规、要权限隔离、要跨数据中心同步、要漏洞扫描和镜像签名这条完整链路时，怎么把这些需求组装成一个可运维的系统。

但如果你读过 2023 年之前的 Harbor 教程，直接照着现在的版本操作会处处碰壁：安装参数 `--with-notary` 和 `--with-chartmuseum` 从 v2.9.0 / v2.8.0 起就已移除，传入直接报错；镜像签名从 Notary 换成了 Cosign 和 Notation；Helm Chart 不再走 ChartMuseum 协议，而是以 OCI 产物形式存储；v2.15 起内置缓存后端从 Redis 换成了 Valkey。官方 README 的功能列表甚至把 Notary 宣传到了 v2.15.2——发布时打包的那份 README 里这一行还在，后来才从 main 分支删掉。文档滞后于代码，是查旧教程时最容易踩的坑。

本文以 2026-10-06 核实的 v2.15.2（当前最新稳定版，2026-07-02 发布）源码与官方文档为准，从三个角度展开：

1. 结构层面：Harbor 由哪 11 个容器组成、每个组件干什么，出问题时该看哪份日志。
2. 流转层面：一次镜像推送经过认证、存储、扫描、签名、复制各链路时发生什么，每条链路失败波及什么。
3. 决策层面：什么场景该自建 Harbor 而不是买云厂商托管注册表，部署时副本、存储、灾备怎么定。

默认读者已经用过 `docker push` / `docker pull`，对自建注册表还在选型。

## 一张地图：组件与职责

Harbor 是一组独立的 Go 服务，控制面和数据面分离。以 v2.15.2 安装时生成的 `docker-compose.yml` 实测，全部 11 个容器如下：

| 容器名 | 镜像 | 职责 |
|--------|------|------|
| nginx | goharbor/nginx-photon | 入口反向代理，对外暴露 80/443，向内分发到 core、portal、registry |
| harbor-portal | goharbor/harbor-portal | Web 管理界面（Angular 编写，当前版本 Angular 21） |
| harbor-core | goharbor/harbor-core | 核心 API 服务：认证、项目与策略管理、token 签发、扫描与复制策略调度 |
| registry | goharbor/registry-photon | 镜像存储分发，基于 Docker Distribution（CNCF distribution 项目） |
| registryctl | goharbor/harbor-registryctl | Registry 的管理控制 API，供 core 对 registry 做管理操作 |
| harbor-jobservice | goharbor/harbor-jobservice | 异步任务执行：复制、扫描、GC、保留策略等 |
| trivy-adapter | goharbor/trivy-adapter-photon | 漏洞扫描适配器，封装 Trivy 扫描器（`--with-trivy` 时部署） |
| harbor-db | goharbor/harbor-db | PostgreSQL 元数据：用户、项目、策略、扫描报告、任务状态、审计日志 |
| redis | goharbor/valkey-photon | 会话与缓存。容器名仍叫 redis，v2.15 起镜像实际是 Valkey |
| harbor-exporter | goharbor/harbor-exporter | 暴露 Prometheus 指标 |
| harbor-log | goharbor/harbor-log | rsyslog 日志汇聚，把各容器日志写到宿主机 `/var/log/harbor/` |

架构关系可以这样看：

```
        docker/ctr 客户端、浏览器
                 │
           ┌─────▼─────┐
           │   nginx    │  入口（80/443）
           └──┬───┬───┬─┘
      ┌───────┘   │   └────────┐
┌─────▼─────┐ ┌───▼────┐ ┌────▼──────┐
│  portal   │ │  core  │ │ registry  │─── registryctl（管理 API）
└───────────┘ └───┬────┘ └────┬──────┘
                  │           │
      ┌───────────┼───────────┤
┌─────▼──────┐ ┌──▼───────┐ ┌─▼──────────┐
│ jobservice │ │trivy-    │ │ harbor-db  │  元数据（PostgreSQL）
│ 异步任务    │ │adapter   │ │            │
└─────┬──────┘ └──┬───────┘ └────────────┘
      │           │
      └─────┬─────┘
      ┌─────▼──────┐
      │ redis      │  会话/缓存（Valkey 镜像，容器名 redis）
      └────────────┘
  镜像 blob 存储层：本地 /data 或 S3/GCS/OSS/Swift/Azure
  日志：全部容器 → harbor-log → 宿主机 /var/log/harbor/
```

镜像 blob 存在存储后端（默认本地 `data_volume` 指向的目录，可切换 S3、GCS、OSS、Swift、Azure），元数据全在 PostgreSQL，缓存和会话在 Valkey。这个分层决定了后面所有的运维动作：清磁盘要看 blob 存储，查任务状态看数据库，排查先看 `/var/log/harbor/` 里对应组件的日志文件（如 `core.log`、`jobservice.log`）。

## 三年换血：查旧教程前先对这张表

Harbor 这三年的组件级变化，比很多项目的整个生命周期都大。下列每一项都对应官方仓库可验证的证据：

| 变化 | 版本 | 依据 |
|------|------|------|
| Clair 移出默认扫描器，Trivy 成为默认 | v1.10 起引入 Trivy，v2.2 移除 Clair 默认地位 | 官方兼容性列表 |
| ChartMuseum 支持移除，Chart 走 OCI | v2.8.0 | v2.8.0 `install.sh`：`Please do NOT set --with-chartmuseum, as chartmusuem has been deprecated and removed` |
| Notary 安装选项移除 | v2.9.0 | v2.9.0 `install.sh`：`Please do NOT set --with-notary, as notary has been deprecated and removed` |
| Cosign 签名集成 | v2.5.0 | 官方签名文档：Harbor v2.5 integrates support for Cosign |
| 新审计日志表 `audit_log_ext` 与新 UI | v2.13.0 | 数据库迁移文件 `0160_2.13.0_schema.up.sql` |
| 自动生成 SBOM | v2.11.0 | 官方 SBOM 文档 |
| 内置缓存后端 Redis → Valkey | v2.15.0 | v2.15.2 release notes 与 compose 模板镜像 `goharbor/valkey-photon` |
| release 产物用 Cosign 签名 | v2.15.0 | 当前 README「Verifying Release Signatures」一节 |
| 内置数据库升到 PostgreSQL 18 | v2.15.2 | v2.15.2 release notes：升级时通过 pg_upgrade 自动迁移 |

给读过旧教程的读者划三个重点：第一，`--with-notary`、`--with-chartmuseum` 这两个参数在现在任何受支持版本上都会安装失败，能用的开关只剩 `--with-trivy`；第二，Docker Content Trust（`DOCKER_CONTENT_TRUST=1`）那套拉取校验流程对应的是已移除的 Notary，现行方案是项目级勾选 content trust 强制策略，用 `cosign verify` 校验；第三，如果教程提到 ChartMuseum 仓库地址或 `helm push` 到 chartmuseum 协议端点，现行做法是把 Chart 以 OCI 产物推到普通项目里（`helm push` 到 OCI registry）。

滞后窗口有多大？v2.15.2 发布时，README 功能列表里还留着 Notary 宣传行和「a Harbor Operator was added recently」一句——而 harbor-operator 仓库早已标注 DEPRECATED 并归档。如今 main 分支的 README 删掉了 Notary 行，Operator 那句却还在。官方 README 都没跟上代码，第三方教程滞后三四年并不意外。

## 项目与权限：五个角色，一条最小权限路径

Harbor 的权限模型围绕项目（project）组织。系统级有 `sysAdmin`（全部权限）和匿名访问（公共项目所有人可见可拉取）。项目内有五个角色，官方权限矩阵（按 v2.15 文档）关键差异如下：

| 操作 | Limited Guest | Guest | Developer | Maintainer | Project Admin |
|------|:---:|:---:|:---:|:---:|:---:|
| 拉取镜像 | ✓ | ✓ | ✓ | ✓ | ✓ |
| 推送镜像、创建仓库 | | | ✓ | ✓ | ✓ |
| 扫描/删除镜像、删除仓库 | | | | ✓ | ✓ |
| 创建/编辑标签、保留规则 | | | ✓ | ✓ | ✓ |
| 管理项目成员、编辑项目配置、删除项目 | | | | | ✓ |
| 查看项目日志与成员列表 | | ✓ | ✓ | ✓ | ✓ |

两个容易搞错的点：Developer 能推能拉、能打标签、能建 tag retention 规则，但不能删除镜像和仓库——删除是 Maintainer 及以上；Limited Guest 和 Guest 都只能拉取，区别在 Guest 能看项目日志和成员列表、能 retag，Limited Guest 不行。

认证来源三选一：本地数据库、LDAP/AD（支持把 LDAP 组映射为项目角色）、OIDC（兼容 Keycloak、Dex、Google Identity、Auth0 等，官方兼容列表有验证矩阵）。CI/CD 场景建议用 Robot 账号而不是个人账号——Robot 分项目级和系统级，权限可精确到具体操作，且不随人员变动失效。

还有一个常用但容易被忽略的机制：tag retention（保留策略）和 tag immutability（不可变规则）都是项目级配置。保留策略可以写成「保留最近 N 个 artifact」「保留匹配 `release-*` 的 tag」这类规则，由 jobservice 周期执行——这是治理镜像膨胀的第一道闸，GC 只是第二道（见运维一节）。

## 复制：策略驱动的多站点同步

复制是 Harbor 区别于「单机 registry」的核心能力。官方术语是 Push-based（推到远端）和 Pull-based（从远端拉）两种方向，配一条规则（rule）生效。

### 过滤器与通配符

每条规则用四类过滤器圈定同步对象：Name（仓库名）、Tag、Label、Resource（镜像/非镜像产物/全部）。前三类支持通配符：

- `*` 匹配一段不含 `/` 的任意字符：`library/*` 匹配 `library/hello-world`，不匹配 `library/my/hello-world`。
- `**` 匹配含 `/` 的任意字符，但必须独立成段：`library/**` 两者都匹配。
- `?` 匹配单个字符，`{alt1,alt2}` 匹配备选组。

推送到 Docker Hub 官方仓库时注意要带上 `library/` 前缀才能匹配官方镜像。

### 触发模式与删除语义

| 模式 | 行为 | 删除是否同步 |
|------|------|--------------|
| Manual | 手动点击执行 | 不同步删除 |
| Scheduled | Cron 定时执行 | 不同步删除 |
| Event Based | 推送或 retag 时立即同步 | 可勾选「Delete remote resources when locally deleted」 |

定时和手动模式不同步删除操作，这是有意设计——避免源端误删扩散到灾备端。Event Based 模式删除同步是可选项。Cosign 签名随镜像复制时只支持 Manual 和 Scheduled 两种模式（签名依附于镜像，事件触发的先后顺序有「先有鸡还是先有蛋」问题，官方文档明确说明了这一点）。

### 目标端压平与限速

Destination Flattening 决定复制时镜像路径压缩几层（默认压一层，`a/b/c/d/img` 到目标变成 `namespace/b/c/d/img`）。每条规则可设带宽上限（KB/s，-1 不限），复制任务的默认并发是每个 jobservice pod 10 个。复制遇到错误会自动重试（README 原话）。

### 复制适配器覆盖面

按官方兼容性列表，复制适配器目前覆盖：Harbor、distribution、Docker Hub、Google GCR、AWS ECR、Azure ACR、阿里云 ACR（AliCR）、华为 SWR、JFrog Artifactory、Quay、GitLab Registry、Artifact Hub（只读）。其中大部分同时支持代理缓存。v2.15.0 还给每个端点加了自定义 CA 证书支持，自签名证书的私有注册表之间互相同步不再需要全局信任。

## 漏洞扫描与 SBOM：Trivy 一条线

Harbor 的扫描由 Trivy 承担（Clair 在 v2.2 移出默认，仍可作外接扫描器接入）。通过 `--with-trivy` 安装后，`trivy-adapter` 容器负责实际扫描，扫描报告存 PostgreSQL。

数据库更新机制：Trivy DB 上游每 12 小时发布一个新版本（harbor.yml 模板注释原话），Trivy 检测本地缓存的时间戳决定是否从 `ghcr.io/aquasecurity/trivy-db`（OCI 制品库）下载。所以「今天公开的 CVE，Harbor 什么时候能扫出来」的答案是：最长要等下一个 DB 版本发布并被拉取。离线环境可在 harbor.yml 里配 `skip_update: true` 手动导入数据库文件；GitHub 限流场景可配 `github_token`。

扫描的触发有三种：项目勾选「Automatically scan images on push」后推送即扫；管理员手动触发单个产物或 Scan All 全库扫描（可配定时）；API 触发。扫描超时默认 5 分钟（harbor.yml `trivy.timeout`），任务侧上限 30 分钟。

### 阈值拦截的真实语义

很多教程（包括本文旧版）把阈值拦截写成一张「Critical 阻止、High 警告、中低放行」的分级动作表——这不是 Harbor 的机制。真实机制在项目 Configuration 页：

- 勾选 **Prevent vulnerable images from running**，然后在六个级别（None/Negligible/Low/Medium/High/Critical）里选**一个**阈值；
- 漏洞严重度**达到或超过**所选级别的镜像不可被拉取（官方部署安全文档的措辞就是 prevent artifacts from being pulled）——Harbor 管的是拉取入口，集群侧再配准入策略挡部署；
- Negligible 级别永远不会被拦。

配合系统级和项目级的 CVE allowlist（把已确认可接受的 CVE ID 列入白名单，可设过期时间），构成完整的策略面。误以为有分级动作表的代价是：选了 High 阈值后 Medium 漏洞照样放行，而很多人以为会有「警告」——Harbor 没有「警告但放行」这档，没达到阈值就是放行。

### SBOM

v2.11 起，项目勾选 SBOM generation 后，新推送的镜像会自动用 Trivy 生成 SBOM，产物页可查看包名、版本、许可证清单并下载 SPDX 格式文件，也可手动触发。对需要交付软件物料清单的合规场景，这个功能省掉了一条独立的 CI 工序。

## 内容信任：Cosign 与 Notation 取代 Notary

Notary 移除后，签名的现行方案是两个 OCI 生态工具，项目级可单独或同时强制：

- **Cosign**（Sigstore 项目，v2.5.0 起集成）：`cosign sign --key cosign.key <harbor>/<项目>/<仓库>:<tag>` 签名后，签名作为**附属产物（accessory）**与镜像存在同一个仓库里。Harbor 维护二者关联，tag retention、不可变规则、复制都会把签名带上。
- **Notation**（Notary Project）：走 distribution spec v1.1 模式签名。

强制内容信任在项目 Configuration 页勾选 Cosign 或 Notation 策略：勾选后，该项目只有通过对应验签的镜像才能被拉取；两个都勾则需要双重签名。

三个运维细节值得知道：其一，Cosign 签名不参与漏洞扫描；其二，GC 不单独清理无 tag 的签名 accessory——删镜像会连带删签名，但 GC 的「清理无 tag 产物」规则不会碰它；其三，Harbor 不支持 `cosign clean`，因为它没有实现 OCI 分发规范里的 tag 删除接口（cosign clean 依赖该接口）。

验证签名用 `cosign verify`（对应 Notary 时代的 `docker trust inspect`）。从 v2.15.0 起，Harbor 自己的 release 安装包也带 Cosign 签名，README 给了 `cosign verify-blob` 的完整验证命令——下载安装包后先验签再安装，是供应链合规的第一步。

## 代理缓存与复制的分工

代理缓存（proxy cache）解决另一个问题：让拉取 Docker Hub 等公共镜像的流量走自己机房。它是一种特殊项目——绑定一个上游注册表端点，第一次有人拉某镜像时从上游拉回并缓存，之后命中缓存。上游不可达时返回缓存副本，镜像在上游被删除后不再提供服务。

| | 代理缓存 | 复制 |
|---|---|---|
| 方向 | 按需拉取，无预同步 | 按策略主动同步 |
| 推送 | 不允许 push | 正常项目行为 |
| 上游范围 | 账号可见的全部镜像 | 过滤器圈定的部分 |
| 典型场景 | 加速/绕开 Docker Hub 限流、隔离外网依赖 | 多数据中心灾备、跨云分发 |

上游支持：Harbor、Docker Hub、Docker registry、ECR、ACR、GCR、Quay、GHCR、JFrog Artifactory。v2.1.1 起用 HEAD 请求探测上游镜像更新以避开 Docker Hub 限流计数；v2.15.0 新增 `max_upstream_conn` 限制对上游的并发连接数，外加带宽限速参数。

快速决策：只是让 `docker pull` 公共镜像走内网 → 代理缓存项目；要把指定镜像可靠地同步到另一个站点（灾备、合规） → 复制规则。两者也可以并存——中心 Harbor 对上游 Docker Hub 建代理缓存，各分站对中心 Harbor 建复制。

## 一次推送的完整流转

以「开发者推送一个镜像到开启自动扫描和 content trust 的项目」为例，把组件串起来。

**Step 1 认证**：`docker login registry.example.com`。nginx 把请求转给 core，core 校验凭据（本地库/LDAP/OIDC），token service 签发访问令牌。后续每次 push/pull 前，registry 都会向 core 验这个令牌。

**Step 2 推送**：`docker push registry.example.com/myproject/myapp:1.0.0`。层 blob 经 nginx 写入 registry 容器，落到存储后端；manifest 最后写入。元数据记录在 PostgreSQL，权限与配额由 core 把关。

**Step 3 扫描（可选，项目开了自动扫描才发生）**：core 创建扫描任务交给 jobservice，jobservice 调 trivy-adapter 完成扫描，报告写回数据库。项目若配了阈值策略，扫描结果达到阈值的镜像会被拒绝拉取（返回拒绝，拉取方看到的是权限拒绝而非扫描失败）。

**Step 4 签名（可选）**：开发者本机执行 `cosign sign --key cosign.key registry.example.com/myproject/myapp:1.0.0`，签名作为 accessory 推入同一仓库。之后任何人 `cosign verify` 或走项目强制策略时都会用到它。

**Step 5 复制（可选）**：若项目配了 Event Based 复制规则，推送完成后 jobservice 立即向目标注册表同步。任务状态在 Administration → Replications 的执行历史里查。

失败排查的对号入座：认证失败看 `core.log`；推送存储失败看 `registry.log`（容器 `registry`）和磁盘水位；扫描没跑先确认项目是否勾了自动扫描，再看 `jobservice.log` 和 `trivy-adapter.log`；复制积压看 jobservice 的执行历史与 `jobservice.log`。所有容器日志同时落一份在宿主机 `/var/log/harbor/`，容器重启也不丢。

## 安装与配置

### 资源与软件要求

按官方文档（当前口径）：

| 项 | 最低 | 推荐 |
|----|------|------|
| CPU | 2 核 | 4 核 |
| 内存 | 4 GB | 8 GB |
| 磁盘 | 40 GB | **160 GB** |
| Docker Engine | > 20.10 | — |
| Docker Compose | > 2.3 | — |

磁盘推荐值是 160 GB，不少旧教程还写着 100 GB。另外注意一个文档不同步：README 写「docker 20.10.10-ce+ and docker-compose 1.18.0+」，文档站写 Docker > 20.10、Compose > 2.3——按两者较严的口径装不会错。

### Compose 部署

从 [GitHub Releases](https://github.com/goharbor/harbor/releases) 下载离线或在线安装包（当前最新稳定版 v2.15.2），v2.15.0 起安装包带 Cosign 签名，可用 README 提供的 `cosign verify-blob` 命令验签；此前版本用 `.asc` 文件做 PGP 验证。

```bash
tar xzvf harbor-offline-installer-v2.15.2.tgz
cd harbor
cp harbor.yml.tmpl harbor.yml
```

编辑 `harbor.yml` 的必要项：

```yaml
hostname: registry.example.com

https:
  port: 443
  certificate: /your/certificate/path
  private_key: /your/private/key/path

harbor_admin_password: Harbor12345   # 默认密码，首次登录后必须改

database:
  password: root123                  # 生产环境必须改

data_volume: /data
```

启动：

```bash
sudo ./install.sh --with-trivy
```

只有这一个组件开关。`--with-notary`、`--with-chartmuseum` 已移除（v2.9.0 / v2.8.0 起），传入会直接报错。装完访问 `https://registry.example.com`，用 `admin` 和 harbor.yml 里的密码登录。HTTPS 证书配置不对是新手第一大坑：客户端要么信任证书，要么把 registry 加进 Docker daemon 的 `insecure-registries`。

改配置走官方流程：`docker compose down -v` → 改 harbor.yml → `sudo ./prepare [--with-trivy]` 重新生成各容器配置 → `docker compose up -d`。直接改容器内配置重启是不作数的。

### Helm 部署

```bash
helm repo add harbor https://helm.goharbor.io
helm repo update
helm install my-harbor harbor/harbor -n harbor --create-namespace -f values.yaml
```

values.yaml 关键键（以 harbor-helm 当前 chart 为准，注意 `registry` 的拼写和嵌套结构）：

```yaml
externalURL: https://registry.example.com
harborAdminPassword: YourStrongAdminPassword
expose:
  type: ingress
  tls:
    enabled: true
persistence:
  enabled: true
  persistentVolumeClaim:
    registry:
      storageClass: standard
    database:
      storageClass: standard
core:
  replicas: 3
registry:
  registry:
    replicas: 3
jobservice:
  replicas: 2
```

高可用的原则：core、registry、jobservice、portal、trivy-adapter 都是无状态的，可以多副本；状态在 PostgreSQL、Valkey（外部 Redis 兼容）和对象存储里，这三样必须先做到高可用，多副本才有意义。外部数据库和外部 Redis/Valkey 在 values 里对应 `database.type: external` 和 `redis.type: external`。内嵌数据库从 v2.15.2 起是 PostgreSQL 18，升级时 pg_upgrade 自动跑，官方升级通知要求先备份数据、预留维护窗口，非 ASCII 数据环境还要考虑升级后 `reindexdb`。

### 官方资源

- 官网与文档：https://goharbor.io（文档按版本切换，注意左下角版本选择器）
- GitHub：https://github.com/goharbor/harbor（29,493 stars / Apache-2.0，2026-10-06 读数）
- Helm Chart：https://github.com/goharbor/harbor-helm
- 在线 Demo：https://demo.goharbor.io
- 社区：双周社区会议，时间表在 goharbor/community 仓库

## 运维管理

### 垃圾回收：磁盘只增不减的第二道闸

删除镜像不会立即释放空间——被删的是 manifest 和 tag 引用，blob 要等 GC。GC 的入口在 **Administration → Clean Up → Garbage Collection** 标签页（菜单叫 Clean Up，不是 Garbage Collection）。

官方机制里几个值得记住的点：

- 可配置并行 worker 数；可选「清理无 tag 产物」（untagged artifacts）。
- 有 **dry run** 模式，只打印可删除的 blob 和预计释放空间，不动数据。
- GC 保留最近 **2 小时**内上传的层不动，避免误删正在上传的内容；GC 运行期间不中断正常的 push/pull/delete。
- 手动触发每分钟最多一次；调度可选 Hourly/Daily/Weekly/自定义 cron。
- 执行历史表里可以停掉进行中的任务；每次运行的日志有链接可查。
- v2.15.0 新增 GC 时可选删除 tag。
- 前面说过：Cosign 签名这类 accessory 不在 GC 的清理范围内。

排查「GC 跑完磁盘没释放」：先看历史表里任务状态和详情（是否 dry run、是否勾了 untagged），再看运行日志；用对象存储后端还要考虑存储侧的最终一致性延迟。经验值是 GC 频率按「每天凌晨 + 保留策略先行」配，保留策略删掉的 tag 引用要等 GC 才真正释放块。

### 审计日志

审计日志记录拉取、推送、删除产物、用户增删、登录登出、配置变更、项目增删、Robot 增删等事件。v2.13.0 起分两张表两个 UI 标签：新数据在 PostgreSQL 的 `audit_log_ext` 表（Audit Logs 标签），旧数据在 Audit Logs (Legacy) 标签。可按操作类型、用户名、资源、资源类型过滤。

两个对容量规划有用的配置：勾选 Skip Audit Log Database 后审计日志只转发到外部端点、不落库（需要先配转发端点）；或按事件类型禁用落库（Administration → Configuration → System Settings → Disable Audit Log Event Type），不需要转发也能省空间。

### 日志与生命周期

所有容器日志由 harbor-log 容器的 rsyslog 汇聚到宿主机 `/var/log/harbor/`，按组件分文件（`core.log`、`jobservice.log`、`registry.log` 等）。harbor.yml 里可配轮转策略（默认保留 50 份、单文件 200M）。查容器状态用 `docker compose ps`，看实时输出用 `docker logs <容器名>`，但排障首选还是 `/var/log/harbor/` 里的文件——容器重建后依然完整。

常用生命周期命令（在安装目录执行）：

```bash
sudo docker compose stop      # 停
sudo docker compose start     # 起
sudo docker compose down -v   # 删容器（数据仍在 data_volume）
```

## 怎么选、怎么上线

### 什么时候自建 Harbor

四种场景收益明确：镜像必须留在自有基础设施（合规、数据主权）；多集群/多数据中心需要策略驱动的镜像同步；需要不按拉取次数计费的漏洞扫描和签名能力，且不想把供应链元数据交给第三方；需要项目级 RBAC 而云厂商的 IAM 粒度不够。

两类场景不必自建：一两个集群、镜像量小的团队——ECR/ACR/GCR 这类托管服务的运维成本远低于维护一套 Harbor 的三层状态依赖；没有专人管基础设施的组织——Harbor 高可用要维护 PostgreSQL、Valkey、对象存储和证书续期，装完不是就能忘的。另外 Harbor 的官方 Kubernetes Operator 已弃用（仓库标注 DEPRECATED），Kubernetes 上请用 Helm chart。

### 上线顺序

1. 单节点装（`./install.sh --with-trivy`），跑通 push/pull，建项目、配角色。
2. 接 LDAP/OIDC，统一账号来源，Robot 账号给 CI。
3. 开 TLS、项目级自动扫描、阈值策略；引入 Cosign 签名流水线并勾选 content trust 强制。
4. 配 tag retention（先于 GC，控制增量）和 GC 调度（处理存量）。
5. 需要多站点时配复制；需要外网镜像加速时建代理缓存项目。
6. 外部化数据库与缓存，切对象存储，各组件多副本。

每一步先在 staging 验证再切生产。上线后盯四样：磁盘水位（GC 不是默认开启的）、复制执行历史的积压、扫描报告的漏洞趋势、证书有效期——证书过期会导致所有拉取失败且报错不直观。

## 常见问题

**Q1：Trivy 扫不出刚公开的 CVE，是 Harbor 坏了吗？**

不是。Trivy DB 上游每 12 小时发布新版本，Harbor 检测到新版本才会下载。今天公开的漏洞最长要等一轮发布加下载。离线环境配 `skip_update: true` 手动导库；GitHub 下载被限流时在 harbor.yml 配 `github_token`。

**Q2：`docker push` 成功但 `docker pull` 被拒，从哪查？**

按顺序查三层：第一层项目成员资格——用户是否在项目里且角色至少 Limited Guest（只能拉取）；第二层阈值策略——项目是否勾了 Prevent vulnerable images from running 且该镜像漏洞级别达到阈值，去产物的扫描报告页确认；第三层 content trust——项目若勾了 Cosign/Notation 强制，未签名镜像会被拒，用 `cosign verify` 确认签名状态。三层都不中再看 `core.log`。

**Q3：GC 跑完磁盘没释放？**

先确认跑的不是 dry run，是否勾了清理 untagged artifacts；看历史表的任务状态与日志；有 2 小时上传保护窗，刚推完的层不会被清；对象存储后端还有存储侧延迟。策略上应该让 tag retention 先删引用、GC 后删数据，两者只配一个时间点等价于没配。

**Q4：复制任务一直 pending？**

先测目标端连通性与证书（`curl -kv https://<目标>`），证书过期或不被信任占大头；再看 jobservice 并发——默认每 pod 10 个任务，大批量首次同步会排队；规则开了带宽限速的话，限速值过小也会让任务显得长时间不结束（官方 issue 区有相关已知问题）。

**Q5：内嵌数据库升级到 v2.15.2 要注意什么？**

升级过程会用 pg_upgrade 把内置 PostgreSQL 从 15 升到 18，随容器启动自动执行。官方升级通知的三条要求：升级前备份数据库；预留启动时间（库越大越久）；非 ASCII 数据环境预防排序规则变更导致的索引失效，必要时维护窗口内跑 `reindexdb --all-databases -U postgres`。如果升级后出现 Robot 权限异常、UI 列表转圈、索引查询空结果，先跑这条命令。

## 结语

Harbor 这三年的变化方向很清楚：把签名、扫描、审计全面迁到 OCI 生态（Cosign、Notation、SBOM、distribution spec），同时砍掉自己维护不动的旧栈（ChartMuseum、Notary、Clair 默认位、Redis 换 Valkey）。对选型者的含义有两层：短期看，凡是基于 Notary/ChartMuseum 的老教程都不能照抄，部署前以官方文档当前版本页为准；长期看，Harbor 把宝押在 OCI 标准上，意味着它和 Kubernetes 生态的工具链（cosign、flux、argo）的兼容性只会越来越顺——这是判断它值不值得进技术栈时，比功能清单更重要的一个信号。
