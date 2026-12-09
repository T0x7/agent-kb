---
id: comfyui-restart-after-docker-exit
title: 退出 Docker 后必须重启 ComfyUI：否则 MPS 分配碎片导致换页，小分辨率反而更慢
type: solution
status: verified
last_verified: 2026-11-13
created: 2026-12-09
updated: 2026-12-09
risk: none
difficulty: easy
device: mac
task: comfyui
tags: [comfyui, mps, 性能, 换页, apple-silicon]
---

# 退出 Docker 后必须重启 ComfyUI：否则 MPS 分配碎片导致换页，小分辨率反而更慢

**需求**：把 ComfyUI 单步 176 秒压下来，恢复可用的出图速度

**触发**：退出 Docker 再进推理，速度异常慢，怀疑是算力不够

**问题**：推理慢到 176 秒/步，怀疑是算力不够或该降分辨率；真因是旧 ComfyUI 实例的 MPS 分配碎片导致换页。

**环境指纹**：device=mac  chip=apple-silicon  backend=mps  app=comfyui  mem=64G

## 步骤

1. **完整重启 ComfyUI 进程（不是只重跑工作流，也不是只重启容器）**

   期望：MPS 分配表清空

2. **重启后直接用 1024² 跑，不要为「快」降分辨率**

   期望：单步耗时从 176s 降到约 49s

## 复现判据

```bash
同一工作流 1024² 跑一次，计时单步
```

期望：单步 < 60s（换页态会 > 150s）

## 试过但失败

- 降到 512² 求快 → 换页态下 512² 反而 176s/步；重启后 1024² 只要 49s/步

**结果**：完整重启 ComfyUI 后 1024² 单步 49 秒（比 512² 还快 3.6 倍）

**适用条件**：内存吃紧的 Apple Silicon（如 64G），且反复启停 ComfyUI / Docker

**不适用**：内存充裕、不会反复重启实例的场景，一般不会触发

## 证据

- 真正的瓶颈是内存挤爆后的换页，不是算力

## 验证记录

- 2026-11-13 worked by T0x7 — 1024² 比 512² 快 3.6 倍

<!-- 原文由 agent-kb 自动生成，源数据：records/comfyui-restart-after-docker-exit.json -->
