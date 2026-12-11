---
id: armbian-not-available-for-a40i
title: 全志 A40i（sun8iw11p1）装不了 Armbian：设备库零命中 + 主线内核没有 DTS
type: dead-end
status: verified
last_verified: 2026-11-17
created: 2026-12-12
updated: 2026-12-12
risk: brick
difficulty: hard
device: tv-box
task: os-install
tags: [armbian, 全志, a40i, 刷机, 内核, 死胡同]
---

# 全志 A40i（sun8iw11p1）装不了 Armbian：设备库零命中 + 主线内核没有 DTS

**需求**：把这台 32 位 A40i 盒子换成干净的 Linux 系统，并且保留能 adb 调试的能力

**触发**：设备跑着 2017 年补丁级别的厂商 Android，想换成开源系统

**问题**：想装 Armbian：ophub 的 Armbian 设备库里 a40 零命中（全志线只有 h6/h618 这类 64 位 SoC），主线内核也没有 sun8iw11p1 的设备树 ⇒ 根本没有可用的 Armbian 镜像。

**环境指纹**：device=tv-box  soc=sun8iw11p1  os=armbian  task=os-install

## 步骤

1. **在 Armbian 设备库里按 SoC 搜 a40 / sun8iw11p1**

   期望：0 命中

2. **查主线内核有没有该 SoC 的 DTS**

   期望：没有 ⇒ 无主线支持

3. **确认三条硬约束：32 位 A7 + Mali400 + 1GB 内存 + eMMC，bootloader 是 U-Boot 2014.07 且只能走 PhoenixSuit / PhoenixCard**

**替代做法**：用同平台厂商开源的 AOSP 7.1.1 源码自编（device/softwinner/a40-p1 板级现成），删掉预装源码路径即可得到干净系统；风险最低的做法是只换 system 分区。想保留 adb 能力就必须留在 Android 系——Linux 没有 adbd。

**结果**：放弃 Armbian 方向，改走同平台 AOSP 源码自编，省掉一整轮无效刷机尝试

**适用条件**：非主线内核支持的老旧全志 32 位 SoC 盒子

**不适用**：h6 / h618 这类主线已支持的 64 位全志 SoC：那条路 Armbian 是能走的

## 证据

- ophub Armbian 设备库全文检索 a40 零命中
- 主线内核无 sun8iw11p1 设备树

> ⚠ 整包刷写有变砖风险；先试 SD 卡启动这种零风险方式。

## 验证记录

- 2026-11-17 worked by T0x7 — 结论经检索与内核源码核对

<!-- 原文由 agent-kb 自动生成，源数据：records/armbian-not-available-for-a40i.json -->
