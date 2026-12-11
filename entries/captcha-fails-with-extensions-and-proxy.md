---
id: captcha-fails-with-extensions-and-proxy
title: 人机验证一直过不了：广告拦截扩展 + 全局代理 + 嵌入浏览器三者任一都会挂
type: solution
status: verified
last_verified: 2026-11-20
created: 2026-12-12
updated: 2026-12-12
risk: none
difficulty: easy
device: mac
task: browser-automation
tags: [浏览器, 验证码, 自动化, 代理, 扩展]
---

# 人机验证一直过不了：广告拦截扩展 + 全局代理 + 嵌入浏览器三者任一都会挂

**需求**：在自动化流程里通过人机验证，拿到服务账号

**触发**：验证组件反复失败，换网络、换账号都没用

**问题**：人机验证连续失败：本机同时存在三类干扰——广告拦截与脚本管理器扩展拦掉了验证商的采集脚本、全局代理让对方看到机房出口、嵌入式的面板浏览器缺少焦点与事件特征。

**环境指纹**：device=mac  task=browser-automation  layer=captcha

## 步骤

1. **起一个全新的浏览器 profile，不装任何扩展，并且直连不走代理**

   open -na 'Google Chrome' --args --user-data-dir=<PATH> --no-first-run --no-proxy-server

   期望：验证组件能正常加载并通过

2. **还失败就换网络出口（手机热点），排除出口 IP 被标记**

## 复现判据

```bash
在无扩展、直连的浏览器里走一遍验证流程
```

期望：验证通过；带扩展或走代理时同一流程必失败

## 试过但失败

- 用日常浏览器 profile（装了广告拦截 + 脚本管理器） → 验证商采集脚本被拦，验证必失败
- 走全局代理提交 → 对方看到的是代理节点 IP，被判风险
- 用 IDE 内嵌的面板浏览器操作 → 焦点与事件特征不满足校验，必挂

**结果**：干净 profile + 直连成为自动化过验证的标准前置

**适用条件**：需要通过人机验证的浏览器自动化

**不适用**：纯接口调用、不需要渲染验证组件的场景

## 证据

- 三类干扰各自独立，去掉后验证通过

## 验证记录

- 2026-11-20 worked by T0x7

<!-- 原文由 agent-kb 自动生成，源数据：records/captcha-fails-with-extensions-and-proxy.json -->
