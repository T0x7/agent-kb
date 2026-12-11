---
id: tv-app-select-by-leanback-and-abi
title: 选电视版 App 只看两个 aapt 字段：leanback 启动项 + armeabi-v7a
type: solution
status: verified
last_verified: 2026-11-18
created: 2026-12-12
updated: 2026-12-12
risk: none
difficulty: easy
device: tv-box
task: app-install
tags: [android, tv-box, apk, aapt, leanback, abi]
---

# 选电视版 App 只看两个 aapt 字段：leanback 启动项 + armeabi-v7a

**需求**：给 32 位 Android 电视盒子找一个能用遥控器操作的直播/点播 App

**触发**：下载页写着「TV版」，装上却是手机界面，遥控器根本没法用

**问题**：下载页标「TV版」完全不可信：同一名字的手机版没有 leanback 启动项，遥控器无法操作；纯 arm64 的包在 32 位机上直接装不上。

**环境指纹**：device=tv-box  os=android-7.1.1  abi=armeabi-v7a  task=app-install

## 步骤

1. **解包后看有没有 leanback 启动项：有才是真 TV 版（10 尺 UI / 遥控器）**

   aapt dump badging <apk> | grep -E 'leanback-launchable-activity|launchable-activity'

   期望：出现 leanback-launchable-activity 才是 TV 版；只有 launchable-activity 就是手机版硬塞

2. **看 native-code：必须含 armeabi-v7a 或 armeabi**

   aapt dump badging <apk> | grep native-code

   期望：包含 armeabi-v7a；纯 arm64 装不上

## 复现判据

```bash
aapt dump badging <apk> | grep -E 'leanback-launchable-activity|native-code'
```

期望：两个条件同时满足：既有 leanback 启动项，native-code 又含 armeabi-v7a

## 试过但失败

- 按下载页标题里的「TV版」挑包 → 装上发现是手机版界面，遥控器不可用

**结果**：按两个字段筛选后，一次装对，遥控器可正常操作

**适用条件**：给 Android 电视/盒子挑 App，尤其是 32 位老设备

**不适用**：已确认包名的官方渠道包：直接装即可，不必再验

## 证据

- 某视频 App 手机版无 leanback，官方 TV 版（另一个包名）才有
- 同一 App 的 v7a 与 arm64 分包可分别安装

## 验证记录

- 2026-11-18 worked by T0x7

<!-- 原文由 agent-kb 自动生成，源数据：records/tv-app-select-by-leanback-and-abi.json -->
