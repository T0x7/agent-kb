---
id: python-str-translate-needs-ordinal-map
title: Python str.translate 传字符串键的 dict 完全无效，而且不报错
type: solution
status: verified
last_verified: 2026-11-17
created: 2026-12-12
updated: 2026-12-12
risk: none
difficulty: easy
device: other
task: text-normalize
tags: [python, 字符串, translate, 坑, 静默失败]
---

# Python str.translate 传字符串键的 dict 完全无效，而且不报错

**需求**：写一个文本规范化函数，把一批字符批量替换成另一批

**触发**：函数原样返回、什么也没替换，但用 dict.get 查单个字符又能取到值

**问题**：给 str.translate 传了字符串键的 dict：它按 ord(c) 查表，字符串键永远查不到 ⇒ 静默不替换、不抛异常，极易误判成字符编码不一样。

**环境指纹**：runtime=python3  task=text-normalize

## 步骤

1. **把映射表构造成 ordinal → ordinal**

   TR = {ord(a): ord(b) for a, b in pairs}

   期望：translate 生效

2. **排查时别看 TR.get(字符)——它能取到值会误导你**

## 复现判据

```bash
python3 -c "print('ab'.translate({ord('a'): ord('b')}))"
```

期望：输出 bb；换成字符串键的 dict 则原样输出 ab

## 试过但失败

- 怀疑是 Unicode 码点不一致，去查字符编码 → 方向错了，白查一轮；真因是键类型

**结果**：改成 ordinal 映射后规范化生效

**适用条件**：任何用 str.translate 做批量字符替换的 Python 代码

**不适用**：用 str.replace / re.sub 的场景：不受影响

## 证据

- 字符串键版本原样返回，整数键版本正常替换

## 验证记录

- 2026-11-17 worked by T0x7

<!-- 原文由 agent-kb 自动生成，源数据：records/python-str-translate-needs-ordinal-map.json -->
