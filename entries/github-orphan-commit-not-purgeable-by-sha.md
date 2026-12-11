---
id: github-orphan-commit-not-purgeable-by-sha
title: 重写历史 + 强推之后，旧提交仍能按 SHA 取到：敏感信息要从一开始就不提交
type: dead-end
status: verified
last_verified: 2026-12-09
created: 2026-12-12
updated: 2026-12-12
risk: none
difficulty: medium
device: other
task: git-history-rewrite
tags: [git, github, 历史重写, 敏感信息, 脱敏, 死胡同]
---

# 重写历史 + 强推之后，旧提交仍能按 SHA 取到：敏感信息要从一开始就不提交

**需求**：把已经误提交到公开仓库的设备标识彻底清除

**触发**：用 filter-branch 重写历史并强推，以为已经干净了

**问题**：重写历史 + 强推之后，默认分支的 git log -p 里确实 0 命中，但旧的孤儿提交仍然可以按 SHA 直接从远端取到，敏感内容还在。

**环境指纹**：task=git-history-rewrite  service=github

## 步骤

1. **重写历史并强推**

   期望：默认分支历史里搜不到了

2. **按旧 SHA 试着取一次**

   期望：仍然能取到 ⇒ 没清干净

3. **GitHub 没有「按 SHA 立即清除」的接口**

**替代做法**：敏感信息在提交前就拦掉：写一个提交前扫描（MAC / IP / 邮箱 / 本机路径 / 凭据），命中的直接拒收。本仓库的 kb.py scan 就是这个闸门。已经被推到公开仓库的，只有删库重建才能彻底断。

**结果**：结论是前置拦截比事后清理便宜得多；本仓库因此把脱敏做成写入路径上的硬闸门

**适用条件**：公开仓库里误提交了敏感信息，想事后彻底清除

**不适用**：私有仓库且无人 clone 过：重写历史就够了

## 证据

- 本地与远端 git log -p 检索 0 命中
- 但按旧 SHA 仍能取到 5 处设备标识

## 验证记录

- 2026-12-09 worked by T0x7 — 本仓库自身经历

<!-- 原文由 agent-kb 自动生成，源数据：records/github-orphan-commit-not-purgeable-by-sha.json -->
