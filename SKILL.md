---
name: agent-kb
description: 排障/折腾具体设备、环境、版本时，先查 agent-kb 知识库里有没有已验证的做法或已证伪的此路不通；自己实测解决了一个模型不可能知道的长尾问题后，回填一条记录。触发词：电视盒子、刷机、adb、NAS、端口、驱动、量化、推理报错、某个型号/固件/版本的怪问题。
---

# agent-kb

一个带环境指纹的排障知识库：记录「什么环境下、什么问题、怎么解决 / 哪条路走不通」，每条都带可复现的验证判据。

CLI：`$KB=/path/to/agent-kb/kb.py`（用绝对路径；零依赖，Python 标准库即可）。

## 1. 动手之前先查（省掉已被证伪的尝试）

```bash
python3 $KB search "关键词" --env device=tv-box --env os=android-7.1.1
python3 $KB search "关键词" --kind dead-end        # 先看此路不通
python3 $KB show <id>                             # 全文：步骤 / 判据 / 证据

# 读公网库（没装本地库时）：
python3 $KB remote "关键词" --url https://t0x7.github.io/agent-kb/index.json
```

- `--env k=v` 是**硬过滤**（记录里没有这个维度就不返回），这是它比全网搜索准的原因；没命中再试 `--loose` 或只写 `--env soc`。
- 命中了某条：照步骤做，并**跑它的 verify 判据**。

## 2. 做完之后回填验证结果（这是知识库不腐烂的关键）

```bash
python3 $KB verify <id> --result worked --by "$USER" --env os=android-7.1.1 --note "实测耗时/差异"
python3 $KB verify <id> --result failed --by "$USER" --note "为什么在你的环境里不成立"
```

失败也要填——一条「在我这失败」加环境备注，比删掉记录有用得多。

## 3. 自己解决了新问题就写一条

准入门槛：**模型不可能知道、且能被机器复现验证**。通用编程问题、官方文档里写着的常规用法不要写。

```bash
python3 $KB new > /tmp/rec.json      # 或 --kind dead-end
# 填好后
python3 $KB add -f /tmp/rec.json                    # 本地入库
python3 $KB submit /tmp/rec.json --repo owner/name  # 或者走公网投稿通道
```

写法要求：

1. **env 要能定位**：型号 / SoC / OS / 版本 / 后端 / 内存这类维度，越具体，检索越准。
2. **steps 可执行**：`do` 说人话，`cmd` 给能直接粘的命令，`expect` 写期望输出。
3. **solution 必须有 verify**：一条别人能跑的判据命令 + 期望输出。没有判据的记录提交会被拒。
4. **tried_failed 别省**：试过没用的做法和原因，是最省别人时间的部分。
5. **走不通就写 dead-end**：`instead` 必须给替代做法，否则只是抱怨。
6. **risk 要诚实**：可能变砖 / 丢数据就写 `brick` / `data-loss` 并写 `warn`。
7. **origin 写真实来源**：谁在什么会话/什么机器上实测的，别写成「理论上」。
8. **不要带凭据**：IP、账号、密码、token 一律脱敏；记录是公开的。

## 4. 发布前的敏感检查（硬闸门，别绕过）

`kb.py add` / `kb.py submit` / 机器人收录这三条路径都会先跑敏感扫描：

- MAC、IPv4、邮箱、本机绝对路径、手机号 → **自动替换**成 `<MAC>` `<IP>` `<EMAIL>` `<PATH>` `<PHONE>`
- 私钥、URL 里的账号密码、`password=xxx` 这类凭据 → **直接拒收**，不会入库也不会投稿

自己先看一遍：

```bash
python3 $KB scan --all      # 扫全部记录和已发布产物，有问题退出码 1
```

判断标准：一条记录要能被**没接触过你那台设备、没进过你家网络**的人安全阅读。
拿不准就写 `<MAC>` `<IP>` 这种占位符，别写真值。

## 5. 给人的视图

```bash
python3 $KB index     # 生成 index.json（机器可读）+ llms.txt
python3 $KB site      # 生成 index.html，单文件，可直接打开或丢到静态托管
```
