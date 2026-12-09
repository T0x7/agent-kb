---
id: qnap-qts-web-port-10301
title: QNAP QTS 5 的 Web 管理界面真实端口是 https://10301，不是 8080 也不是 443
type: solution
status: verified
last_verified: 2026-11-17
created: 2026-12-09
updated: 2026-12-09
risk: none
difficulty: easy
device: nas
task: qnap
tags: [qnap, nas, 端口, qts]
---

# QNAP QTS 5 的 Web 管理界面真实端口是 https://10301，不是 8080 也不是 443

**需求**：打开 NAS 的 Web 管理界面，进一步排查登录卡顿 / SMB 慢

**触发**：按经验访问 8080 和 443 都打不开，以为设备挂了

**问题**：NAS 管理页打不开：8080 只有 302 跳转，443 默认没开，文档和搜索结果都没写实际端口。

**环境指纹**：device=nas  vendor=qnap  os=qts-5  arch=x86_64

## 步骤

1. **直接访问 10301 端口**

   curl -kI https://<NAS_IP>:10301

   期望：HTTP/1.1 200

2. **认 MAC 不认 IP（DHCP 会漂）**

   arp -a | grep <MAC>

   期望：QNAP 官方 OUI 24:5e:be

## 复现判据

```bash
curl -kI https://<NAS_IP>:10301
```

期望：200，且 8080 只返回 302

**结果**：10301 端口正常打开；并测出网络与前端健康（ping 2.7ms / TTFB 17ms），卡顿在服务端 IO 层

**适用条件**：QTS 5 固件的 QNAP NAS

**不适用**：QTS 4 或其他厂商设备：端口不同，先确认固件版本

## 证据

- 实测局域网 ping ≈2.7ms、HTTPS TTFB ≈17ms ⇒ 网络与前端健康；登录卡顿是服务端 IO 层问题

## 验证记录

- 2026-11-17 worked by T0x7

<!-- 原文由 agent-kb 自动生成，源数据：records/qnap-qts-web-port-10301.json -->
