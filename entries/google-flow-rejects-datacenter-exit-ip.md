---
id: google-flow-rejects-datacenter-exit-ip
title: 视频生成被拒不是额度问题：出口是机房 IP 时必挂，换非机房出口即通过
type: solution
status: verified
last_verified: 2026-12-10
created: 2026-12-12
updated: 2026-12-12
risk: none
difficulty: easy
device: other
task: video-gen
tags: [视频生成, 代理, 出口IP, 机房IP, 判据, 风控]
---

# 视频生成被拒不是额度问题：出口是机房 IP 时必挂，换非机房出口即通过

**需求**：让视频生成服务稳定出片，不在无意义的重试上浪费时间和额度

**触发**：首页、上传、提交全部正常，只在生成那一步约 22 秒后被拒

**问题**：生成请求在提交后被拒并全额退款；一度被误判成每日额度用尽、账号风控、时间窗限制，连挂 8 次。

**环境指纹**：task=video-gen  service=google-flow  layer=network-egress

## 步骤

1. **先看出口是不是机房 IP**

   curl -s https://ip-api.com/json

   期望：hosting=true ⇒ 提交前就该拦下，别提交

2. **换到非机房出口再提交同一请求**

   期望：同一账号、同一片段、同一提示词，一次提交约 137 秒出片

3. **把出口判断写成提交前的闸门，而不是失败后退避重试**

## 复现判据

```bash
curl -s https://ip-api.com/json | grep hosting
```

期望：hosting=false 时提交成功；hosting=true 时约 22 秒后被拒

## 试过但失败

- 在同一出口上退避重试 → 8 次全部失败，零收益
- 归因于每日额度用尽 → 被证伪：当日赠送额度显示为 0 时照样能出片
- 归因于账号风控 / 时间窗 → 被证伪：同一账号换出口后一次成功
- 换成另一个同样是机房的节点 → 照样失败 ⇒ 判据是「是否机房 IP」，不是节点快慢

**结果**：把「换出口」定为唯一处置手段，生成成功率从 0/8 变为一次通过

**适用条件**：云端生成类服务在提交阶段被拒、且前置步骤全部正常的情况

**不适用**：提示词违规、素材违规等服务端内容审核导致的拒绝：换出口无效

## 证据

- 机房出口下 21:25~22:15 连挂 8 次（含 3 秒短片）
- 换非机房出口后同参数一次成功，约 137 秒出片
- 失败全额退款、成功才真扣 ⇒ 反复提交试错会白烧时间

## 验证记录

- 2026-12-10 worked by T0x7 — 对照实验定案

<!-- 原文由 agent-kb 自动生成，源数据：records/google-flow-rejects-datacenter-exit-ip.json -->
