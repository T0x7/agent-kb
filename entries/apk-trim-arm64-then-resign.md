---
id: apk-trim-arm64-then-resign
title: 32 位机装不上大 APK：删掉 arm64 库、zipalign、用 debug keystore 重签
type: solution
status: verified
last_verified: 2026-11-17
created: 2026-12-12
updated: 2026-12-12
risk: low
difficulty: medium
device: tv-box
task: app-install
tags: [apk, android, zipalign, apksigner, tv-box, 裁剪]
---

# 32 位机装不上大 APK：删掉 arm64 库、zipalign、用 debug keystore 重签

**需求**：在只有 1GB 内存、32 位的盒子上装一个体积很大的 App

**触发**：目标 APK 同时含 v7a 与 arm64 两套库，体积翻倍且装不上

**问题**：APK 里塞了 arm64 的 so 库，32 位设备用不上却占体积；直接删文件会让签名失效，安装报解析错误。

**环境指纹**：device=tv-box  os=android-7.1.1  abi=armeabi-v7a  task=app-install

## 步骤

1. **从包里删掉 arm64 目录**

   zip -d <apk> 'lib/arm64-v8a/*'

   期望：包体积明显下降

2. **对齐**

   zipalign -p 4 in.apk out.apk

3. **用 debug keystore 重新签名**

   apksigner sign --ks debug.keystore out.apk

   期望：v1 / v2 / v3 签名均通过

## 复现判据

```bash
aapt dump badging out.apk | grep native-code && apksigner verify --print-certs out.apk
```

期望：native-code 只剩 armeabi-v7a，且签名校验通过

## 试过但失败

- 对某个 783MB 的 Unity 包做同样裁剪（降到 185MB） → 仍然装不上 ⇒ 该包本身不适配，裁剪法救不了，只能换 App

**结果**：多数双架构包裁剪后可正常安装；不适配的包能靠这一步快速排除

**适用条件**：同时含 v7a 与 arm64 库、且设备是 32 位的安装场景

**不适用**：包本身为 64 位独占、或依赖 arm64 库的业务逻辑：裁剪后必然崩

## 证据

- 裁剪 + 重签后 v1/v2/v3 签名全部通过
- 但裁剪不是万能：某 Unity 包裁到 185MB 依旧安装失败

> ⚠ 重签会改变签名指纹，已安装的同包名应用需要先卸载。

## 验证记录

- 2026-11-17 worked by T0x7

<!-- 原文由 agent-kb 自动生成，源数据：records/apk-trim-arm64-then-resign.json -->
