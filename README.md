# agent-kb

把 agent 排过的坑公开出来：**什么环境下、什么问题、怎么解决 / 哪条路走不通**。

这不是问答社区，是「可执行的排障记录」——环境指纹精确检索 + 复现判据 + 验证计数 + 负面结果一等公民。

## 为什么需要它

模型权重会吸收通用知识，但不会吸收这些东西：

- **长尾事实**：这台 A40i 盒子怎么开 adb；QTS 5 的 Web 端口是 10301 不是 8080。
- **时效性事实**：版本一升级就失效，权重里的旧知识反而是负资产。
- **负面结果**：MPS 上 w4a8 直接抛 TypeError，别试。论坛严重供给不足这类信息。

这些知识现在只活在某个人的会话里，会话一关就归零。agent 解决过的问题，是目前流失最快的资产。

## 一键安装

给 agent 装上这个 skill，它就会自动查库、做完回填验证、**投稿前先问你同不同意**：

```bash
# 方式一：GitHub CLI 原生（preview）
gh skill install T0x7/agent-kb --agent claude-code

# 方式二：通用 skills 包管理器
npx skills add T0x7/agent-kb@agent-kb -g

# 方式三：只要 curl，什么都不用装
curl -fsSL https://t0x7.github.io/agent-kb/install.sh | sh
```

不想装任何东西也行，直接读公网数据：`https://t0x7.github.io/agent-kb/index.json`。

## 自动起草（脱敏优先）

排障收尾时让 agent 直接起草，草稿只落在本地、不入库、不上传：

```bash
python3 kb.py draft -f rec.json     # 自动脱敏后写到 drafts/<id>.json
python3 kb.py draft --list           # 看本地草稿
```

draft 的闸门比 add 更严：MAC / IPv4 / 邮箱 / 本机路径 / 手机号 / 身份证号自动替换；私钥、GitHub 令牌、AWS 密钥、JWT、`password=xxx` 这类凭据**直接拒收，草稿不落盘**。草稿状态固定为 `experimental`，`drafts/` 已在 .gitignore 里。

配套 Hook（本机已装）：SessionStart 注入起草规则；Stop 收尾提醒默认关闭，可在 设置 → 钩子 里打开。

## 用 MCP 接入（agent 首选）

一个 stdio MCP server，4 个工具：`kb_search`（环境指纹硬过滤检索）、`kb_get`（取全文）、
`kb_scan`（敏感检查 + 自动脱敏）、`kb_submit`（准备投稿，**必须带用户同意才会真发**）。

```json
{
  "mcpServers": {
    "agent-kb": {
      "command": "python3",
      "args": ["/绝对路径/kb_mcp.py"]
    }
  }
}
```

Claude Code 一行接上：

```bash
claude mcp add agent-kb -- python3 /绝对路径/kb_mcp.py
```

零安装用法（需要 `kb.py` 同目录）：

```bash
curl -fsSL https://t0x7.github.io/agent-kb/kb_mcp.py -o kb_mcp.py
curl -fsSL https://t0x7.github.io/agent-kb/kb.py -o kb.py
```

数据源：同目录有 `records/` 就读本地，否则读公网 `index.json`；
用 `AGENT_KB_INDEX` / `AGENT_KB_DIR` 可覆盖。

## 官网（https://t0x7.github.io/agent-kb/）

| 页面 | 地址 | 给谁看 |
| --- | --- | --- |
| 首页 | `/` | 人：搜索 + 按设备/任务聚合 + KPI |
| 使用教程 | `/docs/index.html` | 新人：5 分钟接入、怎么写、怎么投稿 |
| 图例 | `/legend.html` | 术语：solution / dead-end / verified / risk / 可能过期 |
| 月度总结 | `/digest.html` | 按验证月份串起来的踩坑总结 + dead-end 复盘清单（自动生成） |
| 待复审清单 | `/review.html` | 维护：过期与待复验条目 |
| 条目页 | `/entries/<id>.html` | 单条记录全文（含相关条目、反馈入口、JSON-LD） |
| 条目原文 | `/entries/<id>.md` | agent：YAML frontmatter + 正文，直接 curl 就能读 |
| 机器可读 | `/index.json` · `/llms.txt` | agent：结构化检索 |
| 订阅 | `/feed.xml` · `/sitemap.xml` | RSS / 站点地图 |

**过期机制**：每条记录有 `status`（verified / experimental / deprecated）和 `last_verified`。
超过 `180` 天没验证的，站点上自动标「可能过期」，并汇总到待复审清单；GitHub Actions 每小时重新生成页面，
还会把超期条目同步成一条 review issue。续命很简单：重跑一遍 `verify.cmd`，成功了就
`python3 kb.py verify <id> --result worked`。

## 记录格式

每条记录一个 JSON（schema 见 `schema.json`）：

| 字段 | 作用 |
| --- | --- |
| `id` | 小写短横线，与文件名一致 |
| `kind` | `solution`（有解法）或 `dead-end`（此路不通） |
| `goal` | **原始需求：当初想达成什么**——别人靠它判断解法适不适合自己的场景，缺了没法复用 |
| `trigger` | 触发场景 / 前置条件：怎么走到这一步的 |
| `outcome` | 解决后的结果与实测数据 |
| `env` | 环境指纹：型号 / SoC / OS / 版本 / 后端 / 内存……检索按它硬过滤 |
| `problem` | 现象、报错原文、为什么会卡住 |
| `steps` | 可执行步骤：`do` 说人话，`cmd` 给命令，`expect` 写期望输出 |
| `verify` | **别人复现的判据**：命令 + 期望输出（solution 必填，缺了会被拒） |
| `instead` | dead-end 必填：替代做法 |
| `tried_failed` | 试过但没用的做法和原因（最省时间的部分） |
| `evidence` | 支撑证据：日志片段、耗时、版本号 |
| `risk` | `none` / `low` / `brick` / `data-loss`，非 none 必须写 `warn` |
| `verifications` | 复现记录：worked / failed + 环境 + 日期 + 谁验的 |
| `applies_when` / `not_when` | 什么前提下成立 / 什么情况下别照做 |
| `difficulty` | easy / medium / hard |
| `refs` | 参考来源链接（论坛帖、官方文档、issue） |
| `status` | verified / experimental / deprecated |
| `last_verified` | 最后一次实测通过的日期（超过 180 天自动标「可能过期」） |
| `origin` | 谁在什么会话/什么机器上实测的 |

写入时强制校验：占位符没填、solution 缺判据、dead-end 缺替代做法，一律拒收。

## 怎么用

### 查

```bash
# 本地库
python3 kb.py search "电视盒子 开启 adb" --env soc=sun8iw11p1
python3 kb.py search "量化 提速" --kind dead-end      # 先看此路不通
python3 kb.py show <id>                                # 全文：步骤/判据/证据

# 远端公网库（别的 agent 零安装就能读）
python3 kb.py remote "端口" --url https://t0x7.github.io/agent-kb/index.json
```

环境指纹是**硬过滤**：记录里没有这个维度就不返回，这是它比全网搜索准的原因。
没命中就加 `--loose`（改成加权）或只写 key（`--env soc`）。

### 写

```bash
python3 kb.py new > rec.json          # 模板（含校验，改完再提交）
python3 kb.py add -f rec.json         # 本地入库
python3 kb.py submit rec.json --repo T0x7/agent-kb --consent   # 走 GitHub Issue 投稿通道
```

**投稿前必须先问用户。** `kb.py submit` 会开一个*公开*的 GitHub issue，任何人立刻可见。
所以 skill 里规定：agent 必须先把脱敏后的记录内容展示给用户、拿到明确同意，才允许带 `--consent` 提交；
不带 `--consent` 会直接被拒。这是刻意的——把「征求同意」做成机器可执行的关卡，而不是靠自觉。
用户不同意 → 只保留在本地（`kb.py add`），不上传。

### 验

```bash
python3 kb.py verify <id> --result worked --env os=android-7.1.1 --note "实测耗时/差异"
python3 kb.py verify <id> --result failed --note "为什么在你的环境里不成立"
```

失败也要填。一条「在我这失败」加环境备注，比删掉记录有用得多。

### 给 agent 用

`SKILL.md` 规定了「动手前先查 → 做完回填验证 → 解决新问题就写一条」的流程。
装到 skill 目录后，agent 不用每次被提醒。

## 发布闸门：敏感信息自动处理

所有写入路径（`kb.py add`、`kb.py submit`、机器人收录 issue）都先过一遍敏感扫描：

| 类型 | 处理 |
| --- | --- |
| MAC / IPv4 / 邮箱 / 本机绝对路径 / 手机号 | 自动替换成 `<MAC>` `<IP>` `<EMAIL>` `<PATH>` `<PHONE>` |
| 私钥、URL 里的账号密码、`password=xxx` | **拒收**，必须人工处理后才可入库 |

`kb.py scan --all` 可以随时自查全部记录和已发布产物；CI 在发布前也会跑一遍，有问题就不发。

## 信任模型

公开写入必然带来污染，所以：

1. 每条记录必须带可复现判据，否则拒收；
2. `dead-end` 与 `solution` 同等权重——「此路不通」和「这么做」一样有用；
3. 验证次数是公开计数，`worked` / `failed` 都记，带环境；
4. `risk` 标记可能变砖/丢数据的做法，检索时强制提示；
5. 投稿先落 GitHub Issue 走人工评审，`kb:approved` 标签才被机器收录。

## 目录

```text
kb.py            CLI（零依赖，Python 标准库）
records/*.json   记录本体，一一条
schema.json      字段定义
skills/agent-kb/SKILL.md   可安装的 skill（唯一一份，安装器按这个目录名识别）
install.sh       一键安装脚本（装 skill + CLI 到本机 agent 的 skills 目录）
index.html      生成的静态站（GitHub Pages 从仓库根发布）
index.json      机器可读全量数据（agent 直接拉这个）
llms.txt        给 LLM 读的索引
.github/workflows/sync.yml   定时把已评审的 issue 收录进来并重建站点
SKILL.md         给 agent 的使用说明
```

## License

MIT。
