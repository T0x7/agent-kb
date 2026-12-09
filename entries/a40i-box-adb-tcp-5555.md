---
id: a40i-box-adb-tcp-5555
title: 全志 A40i 电视盒子（AOSP 7.1.1 eng）开启 adb over TCP 5555 并开机自启
type: solution
status: verified
last_verified: 2026-11-17
created: 2026-12-09
updated: 2026-12-09
risk: low
difficulty: medium
device: tv-box
task: adb
tags: [adb, android, tv-box, 全志, root]
---

# 全志 A40i 电视盒子（AOSP 7.1.1 eng）开启 adb over TCP 5555 并开机自启

**需求**：拿到一台完全陌生的 A40i 电视盒子，需要开启 adb 调试，才能装应用、看内部状态、排查问题

**触发**：设备到手，没有厂商文档、没有社区指引，不知道从哪下手

**问题**：拿到一台 A40i/sun8iw11p1 盒子，不知道怎么开 adb 调试；没有文档、没有厂商支持页面。

**环境指纹**：device=tv-box  soc=sun8iw11p1  board=a40-p1  os=android-7.1.1  build=eng/test-keys

## 步骤

1. **先确认构建类型：eng/userdebug + ro.secure=0 时 adbd 本身就以 root 跑，不需要 su**

   adb shell 'getprop ro.debuggable; getprop ro.secure; getprop ro.build.type'

   期望：1 / 0 / eng

2. **开 5555 监听（setprop 关机即失效，只是第一步）**

   adb shell 'setprop service.adb.tcp.port 5555; stop adbd; start adbd'

3. **把开机自启写成 init service 放进 /system/etc/init/adb-tcp.rc（Android 7.x 会解析该目录），文件权限 644**

   期望：重启后 getprop init.svc.adb-tcp 返回 running

## 复现判据

```bash
adb connect <IP>:5555 && adb shell id
```

期望：uid=0(root) gid=0(root)

## 试过但失败

- 用 SuperSU 的 su 提权来开 adb → su 无 setuid 位，daemonsu 2018 年已停更；eng 构建根本不需要 su

**结果**：adb connect 拿到 root shell（uid=0），后续还能靠 init service 持久化设备节点权限

**适用条件**：AOSP 7.1.1 eng/test-keys 且 ro.secure=0 的盒子（adbd 本身以 root 跑）

**不适用**：ro.secure=1 的量产固件：走不通这条路，需要刷机或厂商漏洞

## 证据

- 监听面只有 5037(本地) + 5555(自己开的)，无厂商远程后门
- 实测 adb shell id 为 uid=0

> ⚠ 开 5555 后同网段任何人都能 root 操作这台设备，只在可信网络里开。

## 验证记录

- 2026-11-17 worked by T0x7 — 本机实测（MAC 已脱敏）

<!-- 原文由 agent-kb 自动生成，源数据：records/a40i-box-adb-tcp-5555.json -->
