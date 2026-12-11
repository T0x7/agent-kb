---
id: android-adbd-runs-root-no-su
title: Android eng 构建下 adbd 本身就以 root 跑，不需要 su 提权
type: solution
status: verified
last_verified: 2026-11-17
created: 2026-12-12
updated: 2026-12-12
risk: low
difficulty: easy
device: tv-box
task: adb
tags: [adb, android, root, tv-box, 提权]
---

# Android eng 构建下 adbd 本身就以 root 跑，不需要 su 提权

**需求**：在一台陌生的 Android 盒子上拿到 root shell，用来装应用、看系统内部状态、做安全审计

**触发**：想当然地认为必须先装 su / SuperSU 才能提权，于是先去折腾提权工具

**问题**：以为 root 必须靠 su：实际这台设备的 su 没有 setuid 位、daemonsu 是 2018 年就停更的私有守护进程，通用提权路径根本走不通。

**环境指纹**：device=tv-box  os=android-7.1.1  build=eng/test-keys  task=adb

## 步骤

1. **先读三个属性判断构建类型，别急着找 su**

   adb shell 'getprop ro.debuggable; getprop ro.secure; getprop ro.build.type'

   期望：1 / 0 / eng

2. **直接看 adb shell 的身份**

   adb shell id

   期望：uid=0(root) gid=0(root)

3. **自编固件时反而应该把 SuperSU 删掉（su / daemonsu / rootservice），系统更干净**

## 复现判据

```bash
adb shell 'getprop ro.secure; id'
```

期望：ro.secure=0 且 id 输出 uid=0(root)

## 试过但失败

- 装 SuperSU 用 su 提权 → su 无 setuid 位，daemonsu 早已停更；eng 构建根本不需要它

**结果**：零成本拿到 root shell，且不需要往系统里塞任何提权组件

**适用条件**：ro.debuggable=1 且 ro.secure=0 的 eng / userdebug 构建

**不适用**：ro.secure=1 的量产固件：adbd 以 shell 身份跑，这条路不通，只能刷机

## 证据

- 实测 adb shell id 为 uid=0(root)
- 系统里唯一 setuid 的可执行文件是 procmem，su 不在其列

> ⚠ root shell 拿到后，任何能连上 adb 的人都是 root，只在可信网络里开调试。

## 验证记录

- 2026-11-17 worked by T0x7

<!-- 原文由 agent-kb 自动生成，源数据：records/android-adbd-runs-root-no-su.json -->
