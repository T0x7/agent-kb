---
id: url-probe-must-check-content
title: 探活直播/订阅源必须校验内容语义，只看状态码会把鉴权失败误判成可用
type: solution
status: verified
last_verified: 2026-11-17
created: 2026-12-09
updated: 2026-12-09
risk: none
difficulty: easy
device: other
task: source-probe
tags: [探活, iptv, hls, m3u8, 爬虫, 判据]
---

# 探活直播/订阅源必须校验内容语义，只看状态码会把鉴权失败误判成可用

**需求**：批量筛出真正能播的直播源，避免把失效源塞进播放器订阅列表

**触发**：运营商源返回 302，跟随重定向后却是 error code 1034（鉴权失败）

**问题**：批量探活 IPTV 源 URL：运营商地址返回 302，跟随后返回 error code 1034（鉴权失败），只看状态码会把它算成「通」。

**环境指纹**：task=source-probe  protocol=hls

## 步骤

1. **跟随重定向后读前 300 字节**

   curl -sL --max-time 8 <URL> | head -c 300

   期望：必须以 #EXTM3U 开头才算通

2. **把内容判据写进探活函数，不要只看 HTTP 状态码**

   期望：宽松判据下 405 个「通」，实播只有 123 个真能用

## 复现判据

```bash
对同一批 URL 分别跑状态码判据和内容判据
```

期望：内容判据的可用数明显更少，且与实际播放一致

**结果**：改用内容判据后，可用源从 405 个收敛到 123 个，与实际能播的完全一致

**适用条件**：任何需要批量探活 URL 并判断「是否真能用」的场景

**不适用**：内容格式已知、状态码即可判断的普通接口

## 证据

- 1169 个候选 URL：宽松判据 405 通，实播仅 123 可用 ⇒ 差 3 倍

## 验证记录

- 2026-11-17 worked by T0x7

<!-- 原文由 agent-kb 自动生成，源数据：records/url-probe-must-check-content.json -->
