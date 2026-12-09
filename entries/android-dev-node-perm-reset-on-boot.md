---
id: android-dev-node-perm-reset-on-boot
title: Android 设备节点权限重启后被重置：改权限要靠 init service，不能只 chmod
type: solution
status: verified
last_verified: 2026-11-18
created: 2026-12-09
updated: 2026-12-09
risk: low
difficulty: medium
device: tv-box
task: android
tags: [android, init, 权限, 串口, ttyS4]
---

# Android 设备节点权限重启后被重置：改权限要靠 init service，不能只 chmod

**需求**：让串口设备节点 /dev/ttyS4 只对指定用户可读写，并且重启后仍然保持

**触发**：直接 chmod 660 当场生效，但重启后被内核重建的节点打回 666/777

**问题**：chmod 660 /dev/ttyS4 当场生效，重启后被打回 666/777，厂商内核 ueventd.rc 里没有对应规则。

**环境指纹**：device=tv-box  soc=sun8iw11p1  os=android-7.1.1

## 步骤

1. **写一个 init service 放在 /system/etc/init/xxx.rc（Android 7.x init 会解析该目录）**

   service fixperm /system/bin/sh -c 'chmod 660 /dev/ttyS4'
       class late_start
       user root
       oneshot
   on property:sys.boot_completed=1
       start fixperm

2. **重启后确认 service 跑过且权限正确**

   getprop init.svc.fixperm; ls -l /dev/ttyS4

   期望：stopped（oneshot 正常结束）且权限为 crw-rw----

## 复现判据

```bash
ls -l /dev/ttyS4
```

期望：权限为 660，重启后仍保持

## 试过但失败

- 只 chmod 不写 init service → 设备节点由内核开机重建，权限被重置

**结果**：init service 在 sys.boot_completed=1 时改权限，重启后 init.svc.*=stopped 且权限稳定为 660

**适用条件**：Android 7.x：init 会解析 /system/etc/init/*.rc

**不适用**：Android 8+ 的新 init 语法，或 system 分区只读、vendor 分区另作处理时

## 证据

- /system/etc/init/*.rc 是改启动期行为的通用落点（同一套路已用于开机常开 5555）

## 验证记录

- 2026-11-18 worked by T0x7 — 重启后权限保持

<!-- 原文由 agent-kb 自动生成，源数据：records/android-dev-node-perm-reset-on-boot.json -->
