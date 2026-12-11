---
id: nas-io-saturation-drops-new-tcp
title: NAS 的 IO 被打满时会丢掉新的 TCP 连接：老会话还活着，新连接连不上
type: solution
status: verified
last_verified: 2026-11-18
created: 2026-12-12
updated: 2026-12-12
risk: none
difficulty: easy
device: nas
task: ssh
tags: [nas, ssh, io, 网络, ControlMaster, 运维]
---

# NAS 的 IO 被打满时会丢掉新的 TCP 连接：老会话还活着，新连接连不上

**需求**：在 NAS 做大批量数据迁移时保持 ssh 可用

**触发**：迁移数据时 ssh 突然连不上，ping 却正常

**问题**：NAS 的 IO 饱和时，ICMP 通、已有会话仍然可用，但新的 TCP 连接会被丢弃——看起来像网络故障，实际是存储层压力。

**环境指纹**：device=nas  os=qts  task=ssh

## 步骤

1. **先分辨症状：ping 正常 + 老会话正常 + 新连接失败 ⇒ 是 IO 饱和不是网络断**

   期望：三个症状同时成立

2. **用 ssh ControlMaster 常驻复用一条已建立的连接**

3. **IO 压力大的操作（如数据库重启后的 fsync）本来就可能持续数分钟，别急着判定失败**

## 复现判据

```bash
在 IO 打满时新建 ssh 连接，同时用已复用的 ControlMaster 会话执行命令
```

期望：新连接超时，复用会话命令正常返回

## 试过但失败

- 把症状当网络故障去查交换机和路由 → 方向错了：ping 通说明网络没断

**结果**：靠 ControlMaster 复用会话完成整轮迁移，没有再被踢掉

**适用条件**：NAS / 存储设备在高 IO 负载下的远程运维

**不适用**：网络确实中断的情况：那时老会话也会断

## 证据

- 实测 ICMP 通、老会话活、新连接失败三者并存

## 验证记录

- 2026-11-18 worked by T0x7

<!-- 原文由 agent-kb 自动生成，源数据：records/nas-io-saturation-drops-new-tcp.json -->
