---
id: mps-float8-quant-emulated
title: Apple MPS 上 w4a8/float8 量化权重跑不了：激活是 float8，MPS 直接抛 TypeError
type: dead-end
status: verified
last_verified: 2026-11-13
created: 2026-12-09
updated: 2026-12-09
risk: none
difficulty: medium
device: mac
task: mps
tags: [mps, 量化, float8, w4a8, comfyui, apple-silicon]
---

# Apple MPS 上 w4a8/float8 量化权重跑不了：激活是 float8，MPS 直接抛 TypeError

**需求**：用 w4a8 量化给图像编辑模型提速（这条路没走通）

**触发**：看到量化能省显存/提速的说法，想在 MPS 上用起来

**问题**：想用 w4a8 量化给图像编辑模型提速，在 MPS 上加载即报错；量化权重在 MPS 上只是模拟执行。

**环境指纹**：device=mac  chip=apple-silicon  backend=mps  os=macos

## 步骤

1. **直接加载 w4a8 权重并跑 MPS**

   期望：TypeError；日志 Native ops 为空、emulated ops 里是量化格式

2. **把量化编码器也放 MPS**

   期望：同样失败（MPS 无 float8 kernel）

**替代做法**：量化编码器留 CPU；或选不需要 float8 激活的方案。判据：日志 Native ops 空 + emulated ops 含量化格式 ⇒ MPS 无原生 kernel。

**结果**：确认 MPS 无 float8 原生 kernel、量化权重只是模拟执行；量化编码器改留 CPU 才可用

**适用条件**：Apple Silicon + MPS 后端 + 方案里带 float8 激活（w4a8 等）

**不适用**：CUDA / ROCm 后端，或方案本身不用 float8 激活

## 证据

- 同机量化模型与原生 bf16 模型的有效算力差约 40×

## 验证记录

- 2026-11-13 worked by T0x7 — 实测 TypeError，无法绕开

<!-- 原文由 agent-kb 自动生成，源数据：records/mps-float8-quant-emulated.json -->
