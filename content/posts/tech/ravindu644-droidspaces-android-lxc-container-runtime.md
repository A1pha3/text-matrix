---
title: "Droidspaces：把 Linux 容器搬进手机的关键，是承认它其实是 root"
date: "2026-12-05T03:32:34+08:00"
slug: "ravindu644-droidspaces-android-lxc-container-runtime"
github_repo: "ravindu644/Droidspaces-OSS"
source_key: "gh:ravindu644/Droidspaces-OSS"
description: "Droidspaces 用 LXC 式命名空间在已 root 的 Android 手机上跑完整 Linux 发行版，不模拟也不虚拟。本文拆解它的容器生命周期、五种网络模式、rootfs 挂载与 volatile 覆盖层、权限降级边界，以及它为何在安全文档里明确声明容器内 root 就是设备 root。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["容器运行时", "Android", "Linux", "开源"]
---

> **判断**：Droidspaces 的技术难点不在容器，在容器外面——它要在一台大多数用户没 root 的手机上造出 root，在一台厂商 ROM 锁死内核选项的设备上打开命名空间，在一块 f2fs 分区上做 OverlayFS 下层。仓库自己的 `SECURITY.md` 把话说得很直白：容器里的 root 就是设备上的 root，mask、seccomp、capability 丢弃是为了防手滑，不是为了关住一个想逃逸的 root。接受这个前提之后，它剩下的设计就都收敛成一句话：用一个 450 KB 的静态二进制，把 LXC 那套「每容器一个 init、一套网络命名空间、一份 rootfs」搬进手机。
>
> **读完后能做什么**：判断自己的手机能不能跑；看懂五种网络模式各自适用什么场景；理解 volatile 模式在 f2fs 上为什么必须换用镜像 rootfs；知道 `--privileged` 的五个标签分别拆掉了哪一道墙，以及为什么日常使用不需要它们。
>
> **依据**：[ravindu644/Droidspaces-OSS](https://github.com/ravindu644/Droidspaces-OSS) `main` 分支的 `README.md`、`SECURITY.md`、`DESIGN.md`，`Documentation/` 下的 `Linux-CLI.md`、`Features.md`、`Kernel-Configuration.md`、`Networking-From-Zero.md`，以及 `src/` 的 `container/start.c`、`rootfs/volatile.c`、`security/`、`net/` 目录。GitHub API 读到 3016 stars / 333 forks / GPL-3.0 / 主要语言 Kotlin / created 2026-02-18 / pushed 2026-12-04；最新 release 为 v7.2.0（2026-11-07 发布），产物含 universal APK、tar.gz 与 amd64/arm64/armhf/i386/riscv64 五种 deb。文中所有命令、flag 名、配置键均取自上述文件，与网上旧教程冲突处以仓库为准。

## 系统地图：一次容器启动发生了什么

Droidspaces 的代码按「容器生命周期 / 网络 / 存储 / 内核设施 / 安全」分层。理解它，先看一次 `start` 的路径：

```mermaid
flowchart TD
    A["droidspaces start --name=web --rootfs=DIR"] --> B["写入 container.config"]
    B --> C["内核能力探测<br/>namespace / cgroup / overlayfs"]
    C --> D["准备 rootfs<br/>目录直挂 或 ext4 镜像挂载"]
    D --> E["建 network namespace"]
    E --> F{"net_mode"}
    F -->|nat| G["veth + NAT + 独立地址"]
    F -->|gateway| H["接入另一容器的 LAN"]
    F -->|macvlan| I["宿主网卡上直接出现"]
    F -->|host / none| J["共享宿主栈 / 仅 loopback"]
    G & H & I & J --> K["fork 出 init 作为 PID 1"]
    K --> L["init exec 真实 /sbin/init"]
    L --> M["systemd / OpenRC / 任何 init 接管"]
```

关键在 K→L 这一步。Droidspaces 不实现自己的 init，也不做 PID 1 的进程语义。它只是 fork 出子进程、把命名空间套上去，然后让子进程 `exec` 容器 rootfs 里的 `/sbin/init`。之后 systemd 在容器里就是 systemd，跟在物理机上没区别。

`src/container/start.c` 里这段同步逻辑值得单看：

```c
/* True once the container's init has exec'd the real init, false if it died
 * first or hung.
 *
 * fd is the read end of the sync pipe. Init holds the only write end left, and
 * it is close-on-exec, so the kernel closes it at the exact moment init stops
 * running our code. */
static int wait_for_boot(int fd, pid_t pid) {
```

用 close-on-exec 的管道做握手，比「睡几秒再检查」干净得多。内核会在 init 真正 exec 掉我们的代码那一刻关闭管道写端，`poll` 立刻返回 EOF。作者在注释里补了一句关键的自我约束——「这里不猜测启动到了哪一步：`internal_boot()` 打的每一行日志都在这个函数返回之前就输出了，之后再怎么调整启动步骤顺序都不会破坏它。」

## 一、容器内的 root 就是设备的 root

这是读这个项目必须先接受的前提，仓库把它写在了 `SECURITY.md` 开头：

> Droidspaces is a privileged container runtime. Root inside a container is root on the device. The masks, seccomp filter, and dropped capabilities are there to stop accidents and to keep a container from breaking the host by mistake, not to contain a root user who wants out.

翻译成工程语言：Droidspaces 提供的是**事故防护**，不是**对手隔离**。它假设容器里的 root 是你自己（或你自己信任的镜像里的发行版），目标是让这个 root 误操作时不把手机搞挂，而不是抵抗一个主动想要提权的对手。

于是 `SECURITY.md` 里「什么算漏洞」的判定标准也变得很清楚：

| 场景 | 是否算漏洞 |
|---|---|
| 容器内非 root 用户借助 Droidspaces 自己放进去的东西（socket、挂载点、设备节点、helper 守护进程）拿到 root | 算 |
| 宿主上的非 root 用户或 Android 应用通过 Droidspaces 的 daemon、CLI、App 拿到 root | 算 |
| 容器内 root 用 `mknod` 建块设备、挂载宿主分区、`chroot` 进去 | 不算，这是设计 |
| 内核自身的提权漏洞 | 不算，找内核或厂商 |
| 主动关掉隔离的选项（privileged / hardware access / `--allow-sandboxing` / SELinux permissive / 关 seccomp）导致的后果 | 不算，文档里都写了会暴露什么 |
| 宿主上已经有 root 的人 | 不算 |

对照来看，`--privileged` 的五个标签就是在这张表里「不算漏洞」那一栏的具体清单：

| 标签 | 拆掉什么 |
|---|---|
| `nomask` | `/proc` 和 `/sys` 不再遮蔽 |
| `nocaps` | 不丢弃任何 capability，容器内 root 是完整 root |
| `noseccomp` | 不做系统调用过滤 |
| `shared` | 容器内挂载会传播到宿主 |
| `full` | 以上全部 |

文档里对 `full` 的态度很直接：「Each one is a hole in the container's isolation. Nothing in ordinary use needs them; Allow Sandboxing covers Flatpak, bwrap and rootless Docker on its own.」——普通用法下不需要任何一个；Flatpak、bwrap、rootless Docker 这些「容器套容器」的需求，`--allow-sandboxing` 一个开关就够，不需要顺带拆掉整套墙。

## 二、五种网络模式，五种不同的隔离语义

网络是 Droidspaces 花心思最多的部分（`src/net/` 下有 14 个条目，涵盖 NAT、网关、macvlan、DNS、DHCP 与路由）。五种模式不是「同一套实现的五个参数」，而是五套不同的隔离程度：

| 模式 | 容器拿到什么 | 什么时候用 |
|---|---|---|
| **NAT**（默认） | 自己的网络栈 + `172.28.0.0/16` 里的私有地址，经宿主出网 | 绝大多数情况，开箱即用 |
| **Gateway** | 自己的网络栈，但 LAN 由另一个容器（通常是 OpenWrt）持有，那个容器做 DHCP、DNS、防火墙、路由和 VPN | 要 VPN kill switch、DNS 过滤，或多个容器共享一段隔离 LAN |
| **Macvlan** | 自己的 MAC 地址，直接出现在手机插着的那个有线网段里，从路由器拿地址，不走 NAT | 想让容器作为家里 LAN 的一等公民，免端口转发 |
| **Host** | 共享宿主网络栈 | 程序需要只有宿主才有的网络接口 |
| **None** | 只有 loopback 的网络栈 | 容器必须离线 |

`Features.md` 里还有一句容易被忽略但很到位的提醒：Host 模式下，「容器内的网络管理器可能搞坏手机的连通性」。共享栈意味着容器里一个 DHCP 客户端或 NetworkManager 就能改掉宿主的路由表——这是 Host 模式的真实代价。

NAT 模式里还有几个容易踩的点：

- **静态地址**（`--nat-ip`）留空时，第一次启动会从容器名派生出空闲地址并保存到配置里，之后每次启动地址不变。想固定地址才需要手填。
- **上游接口**（`--upstream`）留空时，容器跟随宿主当前连接（Wi-Fi / 移动数据 / 有线之间切换）。想指定就用通配符，`rmnet*` 是移动数据的写法，因为它的接口号在重连后会变。
- **`tun0`** 这个特殊值值得单独记：容器只能通过手机上跑的 VPN 应用出网，VPN 断开则容器离线——这是用 Droidspaces 搭 kill switch 的标准做法。
- **端口转发**（`--port`）支持 `HOST:CONTAINER`、同端口映射、区间映射，不带协议默认只转 TCP，`/udp` 显式指定。

Gateway 模式则引入了一层新的概念结构，容器自己要指定三个字段。第一个是网关容器里的 LAN 接口名，默认 `eth1`。第二个是 LAN 名，默认 `lan`——同网关同 LAN 名的容器共享同一个虚拟交换机，不同名则分段隔离。第三个是宿主侧桥名，默认 `ds-` 加 LAN 名。这三个默认值「一套网关带一个 LAN」开箱可用，但一旦想组网就得想明白。

## 三、rootfs 的三种形态，和 f2fs 上的那个坑

存储层（`src/rootfs/`）支持四种 rootfs 形态：目录（`-r`）、ext4 镜像或块设备（`-i`）、volatile 覆盖层（`-V`），以及 bind mount 注入的宿主目录（`-B`）。

volatile 模式是这里最需要留神的一处。它的实现（`src/rootfs/volatile.c`）在真正动手之前先做两次检查：

```c
if (grep_file("/proc/filesystems", "overlay") != 1) {
  ds_error("OverlayFS is not supported by your kernel. Volatile mode cannot "
           "be used.");
  return -1;
}

/* Pre-flight: reject f2fs lowerdir - known Android kernel limitation */
struct statfs sfs;
if (statfs(cfg->rootfs_path, &sfs) == 0 && sfs.f_type == 0xF2F52010) {
  ds_error("Volatile mode cannot be used: Your rootfs is on f2fs, which is "
           "not supported as an OverlayFS lower layer on most Android "
           "kernels.");
  ds_error("Tip: Use a rootfs image (-i) instead of a directory (-r) "
           "for volatile mode on f2fs partitions.");
  return -1;
}
```

这两段代码是整篇文章里最「Android 味」的部分。OverlayFS 作为下层目录，在多数 Android 内核上不被支持——因为 Android 大量使用 f2fs 作为数据分区，而 f2fs 不能充当 OverlayFS 的 lowerdir。所以如果你把 rootfs 放在手机内部存储（几乎必然是 f2fs），volatile 模式会直接拒绝启动，并给出明确建议：改用镜像 rootfs（`-i`），把文件系统放进 ext4 镜像文件里。

volatile 模式的实现路径是：建临时工作区 → 挂 tmpfs 作为 upper/work 的承载 → 建 upper/work/merged 三个子目录 → 挂 OverlayFS。也就是每次启动都是一份干净的 rootfs，写入全部落在 tmpfs 上，容器一停就消失。

## 四、配置即真相：container.config 与 `--config`

Droidspaces 的一个工程偏好是「配置只有一个存放处」。第一次 `start` 时传入的 flag 会被写进 `container.config`，之后所有命令只需要 `--name`：

```ini
name=web
hostname=web
rootfs_path=/var/lib/Droidspaces/Containers/web/rootfs.img
net_mode=nat
port_forwards=80:80/tcp,443:443/tcp
bind_mounts=/srv/www:/var/www:ro
memory_limit=1073741824
cpu_quota=200000
cpu_period=100000
allow_sandboxing=1
```

这里有三个细节：

1. **布尔值写成 `0`/`1`**，但也读 `true`/`false`、`yes`/`no`、`on`/`off`。
2. **后端不认识的 key 会被保留**。文档里点名了 `run_at_boot`（App 专用）这类后端不认识的键——Droidspaces 不做「只认自己 schema」式的校验，而是把不认识的行原样留着。这对第三方工具往配置文件里塞东西是友好的。
3. **运行中的容器能从内部看到自己启动时的配置**，路径是 `/run/droidspaces/container.config`，只读。里面写的是「这次启动用的配置」，改它不生效——因为宿主从不读容器内那份。

改动什么时候生效也有明确规则：**配置变更在容器下次启动时生效**。`restart` 会重新读配置，所以「改了配置 → restart」是唯一生效路径；而 `stop` 会等最多 15 秒让 init 按它自己那套方式关机，超时才 kill。

## 五、App 与 CLI 的关系：同一个二进制

Android 上的二进制安装在 `/data/local/Droidspaces/bin/droidspaces`。App 勾选「Integrate Droidspaces to the system path」后，会在重启时把它链进 `/system/bin`，这样 root shell 里直接能敲命令名。

命令分成两类。**大多数命令需要 root**——在 daemon 模式下 daemon 接受 root 和 `droidspaces` 组成员，所以这些用户不需要 `sudo`。例外是 `check`、`docs`、`help`、`version`、`mode` 这几个。`check` 明确「不需要 root 也永远不走 daemon」，只是没有 root 时关于 root 和若干 namespace、网络探测项会报缺失。所以想看真答案，还是得用 root 跑。

工作区路径两端不同：Linux 上是 `/var/lib/Droidspaces`，Android 上是 `/data/local/Droidspaces`，里面放每个容器的配置、PID 文件和日志。

还有一个我觉得挺有意思的设计是 `scan`：当宿主侧的配置或 PID 文件丢了（比如手机重启、App 被系统清数据），`scan` 能从**每个容器的 monitor 进程自己持有的**信息里重新登记它们——「Nothing is read from inside a container」。它同时清掉过期 PID 文件、卸载没人再用的 `/mnt/Droidspaces` 下的镜像挂载，并警告那些有 init 但没有 monitor 的容器。

## 六、跑起来之前：内核选项这一关

Droidspaces 需要一批内核特性，多数出厂 Android 内核没开。仓库给出的选项清单里，最硬的几组是：

```makefile
CONFIG_NAMESPACES=y
CONFIG_PID_NS=y
CONFIG_UTS_NS=y
CONFIG_IPC_NS=y
CONFIG_SECCOMP=y
CONFIG_SECCOMP_FILTER=y
CONFIG_CGROUPS=y
CONFIG_CGROUP_DEVICE=y
CONFIG_CGROUP_SCHED=y
CONFIG_CGROUP_FREEZER=y
CONFIG_MEMCG=y
CONFIG_CGROUP_PIDS=y
CONFIG_CGROUP_CPUACCT=y
CONFIG_DEVTMPFS=y
CONFIG_OVERLAY_FS=y
```

内核版本要求 3.10 起。仓库还区分了非 GKI 内核（3.18–4.19，直接加选项）和 GKI 内核（5.4 以后，有 ABI 要保护，走补丁路线）两条路径。

对大多数用户来说，第一件事不是编译内核，而是查**社区支持的设备列表**——仓库里已经有人为特定机型做好了内核。这条路的现实成本比「自己编译内核」低一个数量级。

`droidspaces check` 就是为此存在的：它把探测结果分成 must-have / recommended / optional 三组，`--json` 版本给每个探测一个 0 或 1。需要注意的是它**永远 exit 0**，判断结果要读 `requirements_met` 字段，而不是看退出码。

## 采用建议

**如果你有一台可 root 的 Android 手机，并且想跑完整 Linux 环境**——先跑 `droidspaces check`，再看社区设备列表里有没有你的机型。有现成内核的话，Droidspaces 的门槛就是安装 APK、授权 root、装后端、重启，然后从 App 的 Repository 页拉一个发行版。

**如果你要在 Linux PC 上用它**——门槛低得多，`sudo droidspaces check` 通过就能玩，rootfs 就是一个目录或镜像文件。

**如果你指望它做安全隔离**——先读 `SECURITY.md`，然后重新考虑。它的模型是「事故防护」，不是「对手隔离」，拿它跑不可信代码等于把设备交出去。

**如果你只是想验证某个 Linux 工具在 ARM 上能不能跑**——Android 方案的成本明显高于直接用一台 ARM 机器或云端 arm64 实例，除非你本来就需要「真实 Android 硬件 + 真实 Android 内核」这个组合。

**关于容器套容器**：需要 Docker-in-container、Flatpak、rootless Podman 时开 `--allow-sandboxing` 就够，不需要 `--privileged`。文档明确说这是普通使用路径，而 `--privileged` 下的 bug 不被接受。

## 一句话收尾

Droidspaces 不是「Android 上的 Docker」，它是一个把 LXC 思路移植到手机的容器运行时，而移植中最难的部分——内核选项、f2fs 限制、厂商 ROM 的封闭性——都不是容器技术本身的问题。它值得看的点在于：当你把一个「默认安全」的容器模型搬到一台天然不设防的设备上，唯一诚实的做法就是像它的 `SECURITY.md` 那样把边界写在纸上，而不是假装隔离存在。

---

## 复核命令

```bash
# 仓库元数据
gh api repos/ravindu644/Droidspaces-OSS --jq '{stars: .stargazers_count, forks: .forks_count, license: .license.spdx_id, lang: .language, created: .created_at, pushed: .pushed_at}'

# release 产物
gh release list -R ravindu644/Droidspaces-OSS --limit 5
gh api repos/ravindu644/Droidspaces-OSS/releases/latest --jq '[.assets[].name]'

# 关键文档
gh api repos/ravindu644/Droidspaces-OSS/contents/SECURITY.md --jq .content | base64 -d
gh api repos/ravindu644/Droidspaces-OSS/contents/Documentation/Linux-CLI.md --jq .content | base64 -d
gh api repos/ravindu644/Droidspaces-OSS/contents/Documentation/Features.md --jq .content | base64 -d
gh api repos/ravindu644/Droidspaces-OSS/contents/src/rootfs/volatile.c --jq .content | base64 -d
gh api repos/ravindu644/Droidspaces-OSS/contents/src/container/start.c --jq .content | base64 -d
```
