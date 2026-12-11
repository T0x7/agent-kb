---
id: docker-hub-dns-pollution-use-mirror
title: NAS 上拉不到镜像：Docker Hub 被 DNS 污染，配 registry-mirrors 并重启 docker
type: solution
status: verified
last_verified: 2026-11-18
created: 2026-12-12
updated: 2026-12-12
risk: none
difficulty: easy
device: nas
task: docker
tags: [docker, nas, dns, 镜像源, 网络]
---

# NAS 上拉不到镜像：Docker Hub 被 DNS 污染，配 registry-mirrors 并重启 docker

**需求**：在 NAS 上用 Docker 跑服务，需要从镜像仓库拉镜像

**触发**：docker pull 一直超时或解析失败，网络本身是通的

**问题**：Docker Hub 域名被 DNS 污染，解析到错误地址，pull 一直失败。

**环境指纹**：device=nas  os=qts  task=docker

## 步骤

1. **在 docker 配置里加 registry-mirrors**

2. **重启 docker 服务让配置生效**

   supervisorctl restart docker

   期望：重启后 pull 从镜像源成功

## 复现判据

```bash
docker pull hello-world
```

期望：从镜像源拉取成功，不再超时

## 试过但失败

- 反复重试 pull、换 DNS → 无效，根因是域名被污染

**结果**：镜像拉取恢复正常

**适用条件**：国内网络环境下 Docker 拉取官方镜像失败

**不适用**：私有仓库且域名未被污染的情况

## 证据

- 配置镜像源并重启后拉取成功

## 验证记录

- 2026-11-18 worked by T0x7

<!-- 原文由 agent-kb 自动生成，源数据：records/docker-hub-dns-pollution-use-mirror.json -->
