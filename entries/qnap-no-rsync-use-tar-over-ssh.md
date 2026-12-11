---
id: qnap-no-rsync-use-tar-over-ssh
title: QNAP 没有 rsync：迁移数据用 tar over ssh
type: solution
status: verified
last_verified: 2026-11-18
created: 2026-12-12
updated: 2026-12-12
risk: low
difficulty: easy
device: nas
task: data-migration
tags: [nas, qnap, tar, ssh, 迁移, rsync]
---

# QNAP 没有 rsync：迁移数据用 tar over ssh

**需求**：把 NAS 上的数据目录整体迁到另一台机器

**触发**：按惯例写 rsync 命令，发现目标机上没有这个命令

**问题**：QNAP 系统不带 rsync，常规同步脚本直接跑不起来。

**环境指纹**：device=nas  os=qts  task=data-migration

## 步骤

1. **用 tar 通过 ssh 管道传输**

   tar -cf - <dir> | ssh <host> 'tar -xf - -C <dest>'

   期望：目标目录出现完整文件树

2. **注意目录属主：容器数据目录常是 root:0，需要 sudo；属主按容器内 uid 对齐**

3. **NAS 的 /tmp 只有 64MB，暂存文件放到数据卷下的隐藏目录**

## 复现判据

```bash
在两端分别统计文件数与总大小
```

期望：两端一致

## 试过但失败

- 直接跑 rsync → 命令不存在

**结果**：迁移完成，属主按容器 uid 修正后服务正常启动

**适用条件**：没有 rsync 的设备之间做目录级迁移

**不适用**：需要增量同步、且两端都有 rsync 的场景：直接用 rsync 更省

## 证据

- tar over ssh 完成整目录迁移，两端文件数与大小一致

> ⚠ 覆盖目标目录前先确认目标路径，别把现有数据盖掉。

## 验证记录

- 2026-11-18 worked by T0x7

<!-- 原文由 agent-kb 自动生成，源数据：records/qnap-no-rsync-use-tar-over-ssh.json -->
