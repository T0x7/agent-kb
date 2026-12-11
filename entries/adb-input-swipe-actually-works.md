---
id: adb-input-swipe-actually-works
title: adb shell input swipe 在电视盒子上是有效的——「滑动无效」是误判
type: solution
status: verified
last_verified: 2026-11-17
created: 2026-12-12
updated: 2026-12-12
risk: none
difficulty: easy
device: tv-box
task: adb
tags: [adb, android, 自动化, input, 误判]
---

# adb shell input swipe 在电视盒子上是有效的——「滑动无效」是误判

**需求**：在盒子上自动化操作 App 的引导页，滑到最后一页再点「开始使用」

**触发**：旧笔记写着「input swipe 无效」，于是绕远路改用 uiautomator 点坐标

**问题**：旧结论说 adb 的 input swipe 在这台盒子上不起作用，实际重测是有效的；被这条错误结论白白多花了一轮。

**环境指纹**：device=tv-box  os=android-7.1.1  task=adb

## 步骤

1. **直接发滑动事件**

   adb shell input swipe 300 800 900 800 300

   期望：界面发生横向滑动

2. **引导页更稳的做法是用 uiautomator 找末页的按钮再点坐标**

## 复现判据

```bash
adb shell input swipe 300 800 900 800 300 之后截图对比
```

期望：截图内容发生变化 ⇒ 滑动生效

## 试过但失败

- 相信旧笔记里的「input swipe 无效」，直接放弃这条路径 → 多花一轮改用别的方案；实测该结论是错的

**结果**：滑动命令确认可用，自动化脚本少绕一段

**适用条件**：Android 设备上的界面自动化

**不适用**：滑动被顶层 ViewPager 吃掉、且没有可点按钮的场景：这时滑动确实无效，要改找可点元素

## 证据

- 重测滑动生效，旧结论被推翻

## 验证记录

- 2026-11-17 worked by T0x7

<!-- 原文由 agent-kb 自动生成，源数据：records/adb-input-swipe-actually-works.json -->
