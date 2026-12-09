---
id: nas-tmp-64mb-tmpfs
title: 别把大文件暂存到 QNAP 的 /tmp：只有 64MB tmpfs
type: dead-end
status: verified
last_verified: 2026-11-18
created: 2026-12-09
updated: 2026-12-09
risk: none
difficulty: easy
device: nas
task: nas
tags: [nas, qnap, tmp, tmpfs, 暂存]
---

# 别把大文件暂存到 QNAP 的 /tmp：只有 64MB tmpfs

**需求**：在 NAS 上中转几百 MB 的固件 / 镜像包

**触发**：把大包放 /tmp 后写入失败，报错看起来像磁盘满了

**问题**：在 NAS 上做固件/镜像中转时把暂存放 /tmp，大文件直接写失败，报错却像磁盘满。

**环境指纹**：device=nas  vendor=qnap  os=qts-5

## 步骤

1. **把几百 MB 的包放 /tmp**

   cp fw.img /tmp/

   期望：No space left on device（tmpfs 仅 64MB）

**替代做法**：暂存用数据盘目录，例如 /share/CACHEDEV2_DATA/.tmp

**结果**：改用数据盘目录（如 /share/CACHEDEV2_DATA/.tmp）后传输正常

**适用条件**：QNAP 上 /tmp 是 64MB tmpfs 的机型

**不适用**：/tmp 是真实磁盘分区的系统：先跑 df -h /tmp 确认再决定

## 验证记录

- 2026-11-18 worked by T0x7 — 复现了写入失败，改数据盘后正常

<!-- 原文由 agent-kb 自动生成，源数据：records/nas-tmp-64mb-tmpfs.json -->
