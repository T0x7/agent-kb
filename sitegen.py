#!/usr/bin/env python3
"""agent-kb 官网生成器：把 records/*.json 变成一套多页静态站。

产出：
  index.html          首页（搜索 + 按 device/task 聚合 + 待复审提示）
  entries/<id>.html   条目页（过期横幅、相关条目、反馈入口、JSON-LD）
  entries/<id>.md     条目原文（YAML frontmatter + 正文，给 agent 直接读）
  docs/index.html     使用教程
  legend.html         图例
  review.html         待复审清单
  index.json / llms.txt / sitemap.xml / feed.xml / style.css
"""
from __future__ import annotations

import html
import json
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import kb  # noqa: E402
from sitegen_js import INDEX_JS  # noqa: E402
from sitegen_digest import build_digest as _build_digest  # noqa: E402

SITE_NAME = "agent-kb"
SITE_URL = "https://t0x7.github.io/agent-kb"
REPO = "T0x7/agent-kb"
REPO_URL = f"https://github.com/{REPO}"
ISSUE_NEW = f"{REPO_URL}/issues/new?labels=kb%3Arecord&template=kb-record.md"
FENCE = chr(96) * 3
NL = chr(10)


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def env_pairs(rec):
    return list((rec.get("env") or {}).items())


def device_of(rec):
    return (rec.get("env") or {}).get("device") or "other"


def task_of(rec):
    return (rec.get("env") or {}).get("task") or (rec.get("tags") or ["other"])[0]


def related_of(rec, all_recs):
    dev, task = device_of(rec), task_of(rec)
    out = []
    for r in all_recs:
        if r.get("id") == rec.get("id"):
            continue
        same_dev = device_of(r) == dev
        same_task = task_of(r) == task
        if same_dev or same_task:
            out.append((r, same_dev and same_task))
    return out[:6]


def badge_class(status):
    return {"verified": "b-verified", "experimental": "b-exp", "deprecated": "b-dep"}.get(status, "b-exp")


def risk_class(risk):
    return {"brick": "b-risk", "data-loss": "b-risk", "low": "b-low", "medium": "b-low"}.get(risk, "")


CSS = """
:root{--bg:#fbfbf9;--fg:#1d1f21;--mut:#6b7178;--line:#e2e4e7;--card:#fff;--code:#f3f4f6;--acc:#2a5db0;
--ok:#0f7b4f;--okbg:#e6f4ed;--warn:#9a5b00;--warnbg:#fdf1dc;--bad:#b3261e;--badbg:#fdeceb;--exp:#6b4fbb;--expbg:#efeafb}
@media (prefers-color-scheme:dark){:root{--bg:#15171a;--fg:#e8eaed;--mut:#9aa1a9;--line:#2c3036;--card:#1c1f23;
--code:#23272c;--acc:#7aa7e8;--ok:#5fd0a0;--okbg:#12301f;--warn:#e0a84a;--warnbg:#33260f;--bad:#f08a80;--badbg:#3a1815;
--exp:#b3a2f0;--expbg:#241d3d}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.65 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif}
a{color:var(--acc);text-decoration:none}a:hover{text-decoration:underline}
header.site{border-bottom:1px solid var(--line);background:var(--card)}
.wrap{max-width:1080px;margin:0 auto;padding:0 22px}
nav.top{display:flex;align-items:center;gap:18px;padding:14px 0;flex-wrap:wrap}
nav.top .brand{font-weight:700;font-size:17px;color:var(--fg)}
nav.top a{font-size:14px;color:var(--mut)}
nav.top a.on{color:var(--fg);font-weight:600}
h1{font-size:26px;line-height:1.3;margin:26px 0 8px}
h2{font-size:19px;margin:30px 0 10px}
h3{font-size:16px;margin:22px 0 8px}
.lead{color:var(--mut);margin:0 0 18px;font-size:15.5px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:12px 0}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:18px 0}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.kpi b{display:block;font-size:24px;line-height:1.2}
.kpi span{color:var(--mut);font-size:12.5px}
.badge{display:inline-block;font-size:11.5px;padding:1px 8px;border-radius:99px;margin-right:6px;white-space:nowrap}
.b-verified{background:var(--okbg);color:var(--ok)}
.b-exp{background:var(--expbg);color:var(--exp)}
.b-dep{background:var(--badbg);color:var(--bad)}
.b-dead{background:var(--warnbg);color:var(--warn)}
.b-risk{background:var(--badbg);color:var(--bad)}
.b-low{background:var(--code);color:var(--mut)}
.b-stale{background:var(--warnbg);color:var(--warn)}
pre{background:var(--code);padding:10px 12px;border-radius:8px;overflow:auto;font:12.5px/1.55 ui-monospace,SFMono-Regular,Menlo,monospace;margin:8px 0}
code{background:var(--code);padding:1px 5px;border-radius:4px;font-size:13px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
pre code{background:none;padding:0}
table{border-collapse:collapse;width:100%;font-size:13.5px;margin:10px 0}
th,td{border:1px solid var(--line);padding:6px 10px;text-align:left;vertical-align:top}
th{background:var(--code);font-weight:600}
.mut{color:var(--mut)}
.banner{border-radius:8px;padding:10px 14px;margin:14px 0;font-size:14px}
.b-warn{background:var(--warnbg);color:var(--warn)}
.b-bad{background:var(--badbg);color:var(--bad)}
.b-info{background:var(--code);color:var(--mut)}
ul,ol{padding-left:22px}
li{margin:5px 0}
footer.site{border-top:1px solid var(--line);margin-top:44px;padding:18px 0;color:var(--mut);font-size:13px}
input[type=search]{font:inherit;padding:9px 12px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--fg);width:100%}
.srch{margin:14px 0 6px}
.tag{display:inline-block;background:var(--code);color:var(--mut);border-radius:6px;padding:1px 7px;font-size:12px;margin-right:5px}
.facets{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}
.facets a{font-size:13px;background:var(--card);border:1px solid var(--line);border-radius:99px;padding:2px 10px;color:var(--fg)}
.facets a:hover{border-color:var(--acc);text-decoration:none}
.eid{font-family:ui-monospace,Menlo,monospace;font-size:12.5px;color:var(--mut)}
.small{font-size:13px}
"""


def layout(title, desc, body, nav_on="", extra_head="", prefix=""):
    nav = [("index.html", "首页", "index"), ("docs/index.html", "使用教程", "docs"),
           ("digest.html", "月度总结", "digest"),
           ("legend.html", "图例", "legend"), ("review.html", "待复审", "review")]
    links = ""
    for href, label, on in nav:
        cls = ' class="on"' if on == nav_on else ""
        links += '<a href="' + prefix + href + '"' + cls + ">" + label + "</a>"
    head = [
        "<!doctype html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        "<title>" + esc(title) + " · " + SITE_NAME + "</title>",
        '<meta name="description" content="' + esc(desc) + '">',
        '<meta property="og:title" content="' + esc(title) + " · " + SITE_NAME + '">',
        '<meta property="og:description" content="' + esc(desc) + '">',
        '<meta property="og:type" content="website">',
        '<meta property="og:url" content="' + SITE_URL + '/">',
        '<link rel="alternate" type="application/rss+xml" title="' + SITE_NAME + '" href="' + SITE_URL + '/feed.xml">',
        '<link rel="stylesheet" href="' + SITE_URL + '/style.css">',
        extra_head,
        "</head>",
        "<body>",
        '<header class="site"><div class="wrap">',
        '<nav class="top">',
        '<span class="brand">' + SITE_NAME + "</span>" + links,
        '<span style="flex:1"></span>',
        '<a href="' + REPO_URL + '" rel="noopener">GitHub</a>',
        '<a href="' + SITE_URL + '/index.json">index.json</a>',
        '<a href="' + SITE_URL + '/llms.txt">llms.txt</a>',
        "</nav>",
        "</div></header>",
        '<main class="wrap">',
        body,
        "</main>",
        '<footer class="site"><div class="wrap">',
        SITE_NAME + " · 个人可验证的 Agent 排障知识库 · 随用随查，随错随记 · "
        + '<a href="' + REPO_URL + '" rel="noopener">源码</a> · '
        + '<a href="' + ISSUE_NEW + '" rel="noopener">投稿</a> · '
        + '<a href="' + REPO_URL + '/issues/new?labels=kb%3Areview" rel="noopener">报告失效</a>',
        "</div></footer>",
        "</body>",
        "</html>",
        "",
    ]
    return NL.join(head)


def entry_badge(rec):
    st = kb.rec_status(rec)
    conf = kb.conf(rec)
    out = ['<span class="badge ' + badge_class(st) + '">' + esc(st) + "</span>"]
    if rec.get("kind") == "dead-end":
        out.append('<span class="badge b-dead">dead-end</span>')
    else:
        out.append('<span class="badge b-verified">solution</span>')
    out.append('<span class="badge b-low">' + esc(conf["label"]) + "</span>")
    if rec.get("risk") and rec["risk"] != "none":
        out.append('<span class="badge ' + risk_class(rec["risk"]) + '">risk=' + esc(rec["risk"]) + "</span>")
    if kb.is_stale(rec):
        out.append('<span class="badge b-stale">可能过期</span>')
    return "".join(out)


def entry_card(rec):
    return (
        '<div class="card">' + entry_badge(rec)
        + '<h3 style="margin:8px 0 4px"><a href="entries/' + esc(rec["id"]) + '.html">' + esc(rec["title"]) + "</a></h3>"
        + '<div class="mut small">' + esc(rec.get("goal", "")) + "</div>"
        + '<table style="margin-top:8px"><tr><td>device</td><td>' + esc(device_of(rec))
        + "</td><td>task</td><td>" + esc(task_of(rec))
        + "</td><td>last_verified</td><td>" + esc(kb.last_verified(rec) or "-") + "</td></tr></table>"
        + '<div class="eid">' + esc(rec["id"]) + "</div></div>"
    )


def entry_body(rec, all_recs):
    st = kb.rec_status(rec)
    lv = kb.last_verified(rec)
    env_rows = "".join("<tr><td>" + esc(k) + "</td><td>" + esc(v) + "</td></tr>" for k, v in env_pairs(rec))
    steps = []
    for s in rec.get("steps") or []:
        bits = ["<li><b>" + esc(s.get("do", "")) + "</b>"]
        if s.get("cmd"):
            bits.append("<pre>" + esc(s["cmd"]) + "</pre>")
        if s.get("expect"):
            bits.append('<div class="mut small">期望：' + esc(s["expect"]) + "</div>")
        if s.get("note"):
            bits.append('<div class="mut small">注：' + esc(s["note"]) + "</div>")
        bits.append("</li>")
        steps.append("".join(bits))
    tf = rec.get("tried_failed") or []
    tf_html = "".join("<li><b>" + esc(t.get("what", "")) + "</b> → " + esc(t.get("result", "")) + "</li>" for t in tf)
    ev = rec.get("evidence") or []
    ev_html = "".join("<li>" + esc(e) + "</li>" for e in ev)
    vs = rec.get("verifications") or []
    vs_html = ""
    for v in vs:
        line = "<li>" + esc(v.get("date", "")) + " · <b>" + esc(v.get("result", "")) + "</b> · " + esc(v.get("by", "?"))
        if v.get("env"):
            line += " · " + esc(" ".join(k + "=" + str(val) for k, val in (v.get("env") or {}).items()))
        if v.get("note"):
            line += " · " + esc(v["note"])
        vs_html += line + "</li>"
    rel = related_of(rec, all_recs)
    rel_html = ""
    for r, both in rel:
        rel_html += ('<li><a href="' + esc(r["id"]) + '.html">' + esc(r["title"]) + "</a>"
                     + ("（同设备同任务）" if both else "") + "</li>")
    refs = rec.get("refs") or []
    refs_html = "".join('<li><a href="' + esc(u) + '" rel="noopener">' + esc(u) + "</a></li>" for u in refs)
    tags = "".join('<span class="tag">' + esc(t) + "</span>" for t in (rec.get("tags") or []))

    stale_banner = ""
    if kb.is_stale(rec):
        stale_banner = ('<div class="banner b-warn">⚠ 可能过期：最后验证于 ' + esc(lv or "未知") + "，超过 "
                        + str(kb.STALE_DAYS) + " 天未复审。如果你发现这条已经失效，请"
                        '<a href="' + REPO_URL + '/issues/new?labels=kb%3Areview&title='
                        + esc("过期：" + rec["id"]) + '" rel="noopener">报一条 issue</a>。</div>')
    dep_note = ""
    if st == "deprecated":
        dep_note = ('<div class="banner b-bad">已废弃：'
                    + esc(rec.get("deprecated_note") or rec.get("outcome") or "") + "</div>")

    p = []
    p.append("<h1>" + esc(rec["title"]) + "</h1>")
    p.append("<div>" + entry_badge(rec) + "</div>")
    p.append('<div class="eid">' + esc(rec["id"]) + "</div>")
    p.append(stale_banner)
    p.append(dep_note)
    if rec.get("warn"):
        p.append('<div class="banner b-bad">⚠ ' + esc(rec["warn"]) + "</div>")
    p.append('<p class="lead">' + esc(rec.get("goal", "")) + "</p>")
    if rec.get("trigger"):
        p.append('<div class="mut small">触发场景：' + esc(rec["trigger"]) + "</div>")
    p.append("<h2>环境指纹</h2><table>" + env_rows + "</table>")
    p.append("<h2>问题</h2><p>" + esc(rec.get("problem", "")) + "</p>")
    p.append("<h2>步骤</h2><ol>" + "".join(steps) + "</ol>")
    v = rec.get("verify")
    if v:
        p.append("<h2>复现判据</h2><div class='card'><pre>" + esc(v.get("cmd", ""))
                 + "</pre><div class=\"mut small\">期望：" + esc(v.get("expect", "")) + "</div></div>")
    if rec.get("instead"):
        p.append("<h2>替代做法</h2><div class='card'>" + esc(rec["instead"]) + "</div>")
    if tf_html:
        p.append("<h2>试过但失败</h2><ul>" + tf_html + "</ul>")
    if ev_html:
        p.append("<h2>证据</h2><ul>" + ev_html + "</ul>")
    if rec.get("outcome"):
        p.append("<h2>结果</h2><p>" + esc(rec["outcome"]) + "</p>")
    if rec.get("applies_when"):
        p.append("<h2>适用条件</h2><p>" + esc(rec["applies_when"]) + "</p>")
    if rec.get("not_when"):
        p.append("<h2>不适用</h2><p class='mut'>" + esc(rec["not_when"]) + "</p>")
    if rec.get("difficulty"):
        p.append('<div class="mut small">难度：' + esc(rec["difficulty"]) + "</div>")
    if vs_html:
        p.append("<h2>验证记录</h2><ul>" + vs_html + "</ul>")
    if refs_html:
        p.append("<h2>参考</h2><ul>" + refs_html + "</ul>")
    p.append('<div class="mut small">标签：' + tags + "</div>")
    if rel_html:
        p.append("<h2>相关条目</h2><ul>" + rel_html + "</ul>")
    p.append('<div class="card" style="margin-top:24px"><b>这条对你有用吗？</b>'
             '<div class="mut small">有用就回复一句；已经失效了'
             '<a href="' + REPO_URL + '/issues/new?labels=kb%3Areview&title='
             + esc("过期：" + rec["id"]) + '" rel="noopener">报一条 issue</a>。</div>'
             '<div class="mut small">原始 Markdown：<a href="' + SITE_URL + "/entries/" + esc(rec["id"])
             + '.md">entries/' + esc(rec["id"]) + ".md</a></div></div>")
    p.append('<p class="mut small"><a href="../index.json">index.json</a> · '
             '<a href="../llms.txt">llms.txt</a> · '
             '<a href="../entries/' + esc(rec["id"]) + '.md">给 agent 的原文</a></p>')
    return "".join(p)


def entry_markdown(rec):
    env = rec.get("env") or {}
    fm = [
        ("id", rec.get("id")),
        ("title", rec.get("title")),
        ("type", rec.get("kind")),
        ("status", kb.rec_status(rec)),
        ("last_verified", kb.last_verified(rec) or None),
        ("created", rec.get("created")),
        ("updated", rec.get("updated")),
        ("risk", rec.get("risk", "none")),
        ("difficulty", rec.get("difficulty")),
        ("device", device_of(rec)),
        ("task", task_of(rec)),
        ("tags", rec.get("tags") or []),
    ]
    lines = ["---"]
    for k, v in fm:
        if v in (None, [], ""):
            continue
        if isinstance(v, list):
            lines.append(k + ": [" + ", ".join(str(x) for x in v) + "]")
        else:
            lines.append(k + ": " + str(v))
    lines.append("---")
    lines.append("")
    lines.append("# " + rec.get("title", ""))
    lines.append("")
    lines.append("**需求**：" + rec.get("goal", ""))
    lines.append("")
    if rec.get("trigger"):
        lines.append("**触发**：" + rec["trigger"])
        lines.append("")
    lines.append("**问题**：" + rec.get("problem", ""))
    lines.append("")
    lines.append("**环境指纹**：" + "  ".join(k + "=" + str(v) for k, v in env.items()))
    lines.append("")
    lines.append("## 步骤")
    lines.append("")
    for i, s in enumerate(rec.get("steps") or [], 1):
        lines.append(str(i) + ". **" + s.get("do", "") + "**")
        lines.append("")
        if s.get("cmd"):
            lines.append("   " + str(s["cmd"]).replace(NL, NL + "   "))
            lines.append("")
        if s.get("expect"):
            lines.append("   期望：" + s["expect"])
            lines.append("")
    v = rec.get("verify")
    if v:
        lines.append("## 复现判据")
        lines.append("")
        lines.append(FENCE + "bash")
        lines.append(str(v.get("cmd", "")))
        lines.append(FENCE)
        lines.append("")
        lines.append("期望：" + v.get("expect", ""))
        lines.append("")
    if rec.get("instead"):
        lines.append("**替代做法**：" + rec["instead"])
        lines.append("")
    tf = rec.get("tried_failed") or []
    if tf:
        lines.append("## 试过但失败")
        lines.append("")
        for t in tf:
            lines.append("- " + t.get("what", "") + " → " + t.get("result", ""))
        lines.append("")
    if rec.get("outcome"):
        lines.append("**结果**：" + rec["outcome"])
        lines.append("")
    if rec.get("applies_when"):
        lines.append("**适用条件**：" + rec["applies_when"])
        lines.append("")
    if rec.get("not_when"):
        lines.append("**不适用**：" + rec["not_when"])
        lines.append("")
    if rec.get("evidence"):
        lines.append("## 证据")
        lines.append("")
        for e in rec["evidence"]:
            lines.append("- " + e)
        lines.append("")
    if rec.get("warn"):
        lines.append("> ⚠ " + rec["warn"])
        lines.append("")
    vs = rec.get("verifications") or []
    if vs:
        lines.append("## 验证记录")
        lines.append("")
        for v in vs:
            line = "- " + v.get("date", "") + " " + v.get("result", "") + " by " + v.get("by", "?")
            if v.get("note"):
                line += " — " + v["note"]
            lines.append(line)
        lines.append("")
    lines.append("<!-- 原文由 agent-kb 自动生成，源数据：records/" + str(rec.get("id")) + ".json -->")
    return NL.join(lines) + NL


def build_index(recs):
    total = len(recs)
    verified = sum(1 for r in recs if kb.rec_status(r) == "verified")
    experimental = sum(1 for r in recs if kb.rec_status(r) == "experimental")
    deprecated = sum(1 for r in recs if kb.rec_status(r) == "deprecated")
    solutions = sum(1 for r in recs if r.get("kind") == "solution")
    deadends = sum(1 for r in recs if r.get("kind") == "dead-end")
    stale = [r for r in recs if kb.is_stale(r)]
    devices = {}
    tasks = {}
    for r in recs:
        devices.setdefault(device_of(r), []).append(r)
        tasks.setdefault(task_of(r), []).append(r)
    recent = sorted(recs, key=lambda r: (kb.last_verified(r) or "", r.get("updated", "")), reverse=True)[:5]

    facets = "".join('<a href="#d-' + esc(k) + '">' + esc(k) + " (" + str(len(v)) + ")</a>" for k, v in sorted(devices.items()))
    task_facets = "".join('<a href="#t-' + esc(k) + '">' + esc(k) + " (" + str(len(v)) + ")</a>" for k, v in sorted(tasks.items()))
    dev_blocks = ""
    for k, v in sorted(devices.items()):
        dev_blocks += '<h3 id="d-' + esc(k) + '">' + esc(k) + ' <span class="mut small">(' + str(len(v)) + ')</span></h3>'
        dev_blocks += "".join(entry_card(r) for r in v)
    task_blocks = ""
    for k, v in sorted(tasks.items()):
        task_blocks += '<h3 id="t-' + esc(k) + '">' + esc(k) + ' <span class="mut small">(' + str(len(v)) + ')</span></h3>'
        task_blocks += "".join(entry_card(r) for r in v)
    stale_html = ""
    if stale:
        stale_html = ('<div class="banner b-warn">⚠ 有 ' + str(len(stale)) + " 条记录距上次验证超过 "
                      + str(kb.STALE_DAYS) + ' 天，<a href="review.html">看待复审清单</a>。</div>')
    recent_html = "".join('<li><a href="entries/' + esc(r["id"]) + '.html">' + esc(r["title"])
                          + '</a> <span class="mut small">最后验证 ' + esc(kb.last_verified(r) or "-") + "</span></li>"
                          for r in recent)
    risk_html = "".join('<li><a href="entries/' + esc(r["id"]) + '.html">' + esc(r["title"])
                         + '</a> <span class="badge b-risk">risk=' + esc(r.get("risk")) + "</span></li>"
                         for r in recs if r.get("risk") and r["risk"] != "none")
    data = json.dumps(recs, ensure_ascii=False).replace("</", "<\\/")
    js = INDEX_JS.replace("__DATA__", data)
    pre = (
        '<div class="card"><pre>bash' + NL
        + "# 方式一：给 agent 装 skill（推荐）" + NL
        + "npx skills add " + REPO + "@agent-kb -g -y" + NL + NL
        + "# 方式二：只要 curl，什么都不装" + NL
        + "curl -fsSL " + SITE_URL + "/install.sh | sh" + NL + NL
        + "# 方式三：配 MCP（agent 直接调工具）" + NL
        + "claude mcp add agent-kb -- python3 /绝对路径/kb_mcp.py</pre></div>"
    )
    p = []
    p.append("<h1>把 agent 排过的坑，变成别人（和别的 agent）能直接用的东西</h1>")
    p.append('<p class="lead">个人可验证的 Agent 排障知识库。每条记录都带<b>原始需求</b>、<b>环境指纹</b>、'
             "<b>可复现判据</b>和<b>验证记录</b>；走不通的路（dead-end）同样公开，因为那部分最省时间。</p>")
    p.append(stale_html)
    p.append('<div class="kpis">'
             + '<div class="kpi"><b>' + str(total) + "</b><span>条目总数</span></div>"
             + '<div class="kpi"><b>' + str(verified) + "</b><span>已验证（verified）</span></div>"
             + '<div class="kpi"><b>' + str(experimental) + "</b><span>待复验（experimental）</span></div>"
             + '<div class="kpi"><b>' + str(deprecated) + "</b><span>已废弃（deprecated）</span></div>"
             + '<div class="kpi"><b>' + str(solutions) + " / " + str(deadends) + "</b><span>solution / dead-end</span></div>"
             + '<div class="kpi"><b>' + str(len(stale)) + "</b><span>可能过期（&gt;" + str(kb.STALE_DAYS) + " 天）</span></div>"
             + "</div>")
    p.append("<h2>接入（5 分钟）</h2>" + pre)
    p.append('<p class="mut small">不想装任何东西也行：直接读 <a href="index.json">index.json</a>（机器可读）或 '
             '<a href="llms.txt">llms.txt</a>（给 LLM 的索引）。完整教程见 <a href="docs/index.html">使用教程</a>。</p>')
    p.append('<div class="srch"><input type="search" id="q" placeholder="搜索：关键词 / 需求 / 现象（中英文均可）" autocomplete="off"></div>')
    p.append('<div class="facets"><b class="small mut">按设备：</b>' + facets + "</div>")
    p.append('<div class="facets"><b class="small mut">按任务：</b>' + task_facets + "</div>")
    p.append('<div id="list"></div>')
    p.append("<h2>按设备</h2>" + dev_blocks)
    p.append("<h2>按任务</h2>" + task_blocks)
    p.append("<h2>最近验证</h2><ul>" + recent_html + "</ul>")
    p.append("<h2>高风险操作</h2><ul>" + (risk_html or "<li class='mut'>暂无</li>") + "</ul>")
    p.append("<script>" + js + "</script>")
    return "".join(p)


def build_docs():
    p = []
    p.append("<h1>使用教程</h1>")
    p.append('<p class="lead">五分钟接入 agent-kb，然后让 agent 在动手前先查库、做完回填。</p>')
    p.append("<h2>1. 这是什么</h2>")
    p.append("<p>一个<b>个人可验证</b>的 Agent 排障知识库。每条记录回答四个问题：<b>当初想达成什么</b>（goal）、"
             "<b>在什么环境</b>（env 指纹）、<b>怎么做的 / 为什么走不通</b>（steps / instead）、"
             "<b>怎么确认真的有效</b>（verify + 验证记录）。</p>")
    p.append("<p>走不通的路（dead-end）跟解法（solution）同等重要：论坛和文档几乎不写「此路不通」，而那部分最省时间。</p>")
    p.append("<h2>2. 接入方式</h2>")
    p.append("<h3>2.1 给 agent 装 skill（推荐）</h3>")
    p.append("<pre>bash" + NL
             + "npx skills add " + REPO + "@agent-kb -g -y" + NL
             + "# 或" + NL
             + "gh skill install " + REPO + " --agent claude-code" + NL
             + "# 或零依赖：" + NL
             + "curl -fsSL " + SITE_URL + "/install.sh | sh</pre>")
    p.append('<p class="mut small">装完 skill 会自动：动手前查库（含 dead-end）→ 做完回填验证 → 新问题起草记录 → <b>投稿前先问你</b>。</p>')
    p.append("<h3>2.2 配 MCP server（agent 直接调工具）</h3>")
    p.append('<pre>json' + NL
             + '{"mcpServers": {"agent-kb": {"command": "python3", "args": ["/绝对路径/kb_mcp.py"]}}}</pre>')
    p.append("<p>四个工具：<code>kb_search</code>（环境指纹硬过滤检索）、<code>kb_get</code>（取全文）、"
             "<code>kb_scan</code>（敏感检查 + 自动脱敏）、<code>kb_submit</code>（准备投稿）。</p>")
    p.append("<h3>2.3 什么都不装</h3>")
    p.append("<pre>bash" + NL
             + "curl -fsSL " + SITE_URL + "/index.json | head -c 400" + NL
             + "curl -fsSL " + SITE_URL + "/llms.txt | head</pre>")
    p.append("<p>也可以让 agent 直接读 <code>entries/&lt;id&gt;.md</code>（条目原文，带 YAML frontmatter）。</p>")
    p.append("<h2>3. 查询</h2>")
    p.append("<pre>bash" + NL
             + 'python3 kb.py search "电视盒子 开启 adb" --env soc=sun8iw11p1' + NL
             + 'python3 kb.py search "量化 提速" --kind dead-end' + NL
             + "python3 kb.py show &lt;id&gt;" + NL
             + 'python3 kb.py remote "关键词" --url ' + SITE_URL + "/index.json</pre>")
    p.append("<p><b>环境指纹是硬过滤</b>：记录里没有这个维度就不返回——这是它比全网搜索准的原因。"
             "没命中就加 <code>--loose</code>（改成加权）或只写 key（<code>--env soc</code>）。</p>")
    p.append("<h2>4. 写一条记录</h2>")
    p.append("<pre>bash" + NL
             + "python3 kb.py new &gt; rec.json" + NL
             + "python3 kb.py add -f rec.json" + NL
             + "python3 kb.py submit rec.json --repo " + REPO + " --consent</pre>")
    p.append("<table><tr><th>字段</th><th>必填</th><th>说明</th></tr>"
             "<tr><td>goal</td><td>是</td><td>原始需求：当初想达成什么。别人靠它判断解法适不适合自己的场景。</td></tr>"
             "<tr><td>trigger</td><td>否</td><td>触发场景 / 前置条件。</td></tr>"
             "<tr><td>problem</td><td>是</td><td>现象、报错原文、为什么会卡住。</td></tr>"
             "<tr><td>env</td><td>是</td><td>环境指纹：型号 / SoC / OS / 版本 / 后端 / 内存。检索靠它。</td></tr>"
             "<tr><td>steps</td><td>是</td><td>可执行步骤：do 说人话、cmd 给命令、expect 写期望输出。</td></tr>"
             "<tr><td>verify</td><td>solution 必填</td><td>一条别人能跑的判据命令 + 期望输出。</td></tr>"
             "<tr><td>instead</td><td>dead-end 必填</td><td>替代做法，否则只是抱怨。</td></tr>"
             "<tr><td>tried_failed</td><td>否</td><td>试过但没用的做法 + 原因。</td></tr>"
             "<tr><td>outcome</td><td>否</td><td>解决后的结果与实测数据。</td></tr>"
             "<tr><td>applies_when / not_when</td><td>否</td><td>什么前提下成立 / 什么情况下别照做。</td></tr>"
             "<tr><td>risk / warn</td><td>否</td><td>none / low / brick / data-loss；非 none 必须写后果。</td></tr>"
             "<tr><td>status / last_verified</td><td>否</td><td>verified / experimental / deprecated；最后实测通过日期，超过 "
             + str(kb.STALE_DAYS) + " 天自动标「可能过期」。</td></tr></table>")
    p.append("<h2>5. 投稿与评审</h2>")
    p.append("<ol><li>agent 起草 → 本地 <code>kb.py add</code>（私有）</li>"
             "<li>把脱敏后的内容展示给用户，<b>拿到明确同意</b></li>"
             "<li><code>kb.py submit --consent</code> 开一个公开 issue</li>"
             "<li>人工评审通过 → 打 <code>kb:approved</code> 标签</li>"
             "<li>机器人自动收录进 <code>records/</code>，重建站点与索引</li></ol>")
    p.append('<p class="mut small">没带 <code>--consent</code> 的 submit 会被直接拒绝：这是刻意的，把「征求同意」做成机器可执行的关卡。</p>')
    p.append("<h2>6. 隐私与脱敏</h2>")
    p.append("<p>所有写入路径（add / submit / 机器人收录）都会自动扫描：MAC、IPv4、邮箱、本机绝对路径、手机号会被替换成 "
             "<code>&lt;MAC&gt;</code> <code>&lt;IP&gt;</code> <code>&lt;EMAIL&gt;</code> <code>&lt;PATH&gt;</code>；"
             "私钥、URL 里的账号密码、<code>password=xxx</code> 直接拒收。</p>")
    p.append("<pre>bash" + NL + "python3 kb.py scan --all</pre>")
    p.append("<h2>7. 怎么判断一条记录值不值得留</h2>")
    p.append("<ul><li>模型不可能知道、且<b>能被机器复现验证</b>——通用编程问题、官方文档里写着的常规用法不要写。</li>"
             "<li>如果三个月后你自己还会搜它，就留；否则删。</li>"
             "<li>dead-end 也要写：<b>「这条路走不通」比「该怎么做」更稀缺。</b></li></ul>")
    p.append("<h2>8. 常见问题</h2>")
    p.append("<table><tr><th>问题</th><th>答</th></tr>"
             "<tr><td>搜不到想要的怎么办</td><td>先去掉 <code>--env</code> 硬过滤（用 <code>--loose</code>），再试 <code>--any</code>；还是没有就自己写一条。</td></tr>"
             "<tr><td>会不会泄露我的设备信息</td><td>写入时自动脱敏；但 GitHub 上任何提交都公开——别写序列号、内网 IP、token。</td></tr>"
             "<tr><td>会有人来投稿吗</td><td>目前只收 issue 里的投稿且必须人工评审，宁缺毋滥。</td></tr>"
             "<tr><td>怎么让条目不过期</td><td>重跑一遍 verify.cmd，成功了就 <code>kb.py verify &lt;id&gt; --result worked</code>，last_verified 自动更新。</td></tr></table>")
    p.append("<h2>9. 仓库结构</h2>")
    p.append("<pre>kb.py            CLI（零依赖）" + NL
             + "kb_mcp.py        MCP server（stdio）" + NL
             + "sitegen.py       官网生成器" + NL
             + "records/*.json   记录本体（唯一真源）" + NL
             + "schema.json      字段定义" + NL
             + "skills/agent-kb/SKILL.md   可安装的 skill" + NL
             + "install.sh       一键安装脚本" + NL
             + ".github/workflows/sync.yml  评审收录 + 重建站点 + 过期提醒</pre>")
    return "".join(p)


def build_legend():
    return (
        "<h1>图例</h1>"
        '<p class="lead">这些标签在站点、CLI、index.json 里含义一致。</p>'
        "<h2>type（条目类型）</h2>"
        "<table><tr><th>值</th><th>含义</th></tr>"
        '<tr><td><span class="badge b-verified">solution</span></td><td>有可复现的解法，附 verify 判据。</td></tr>'
        '<tr><td><span class="badge b-dead">dead-end</span></td><td>此路不通。必须写 instead（替代做法），否则只是抱怨。</td></tr></table>'
        "<h2>status（验证状态）</h2>"
        "<table><tr><th>值</th><th>含义</th></tr>"
        '<tr><td><span class="badge b-verified">verified</span></td><td>有人实测跑通并留下验证记录。</td></tr>'
        '<tr><td><span class="badge b-exp">experimental</span></td><td>只跑过一部分，或环境不完全对得上。</td></tr>'
        '<tr><td><span class="badge b-dep">deprecated</span></td><td>已失效（固件升级、方案改了）。写清为什么废弃。</td></tr></table>'
        "<h2>验证计数</h2>"
        '<p><span class="badge b-low">已验证×3</span> = 有 3 条 worked 记录；'
        '<span class="badge b-low">已验证×1（失败2）</span> = 别人在你的环境里试过并失败了，也很有价值。</p>'
        "<h2>risk（风险等级）</h2>"
        "<table><tr><th>值</th><th>含义</th></tr>"
        '<tr><td><span class="badge b-low">none</span></td><td>只读或可逆操作。</td></tr>'
        '<tr><td><span class="badge b-low">low</span></td><td>有副作用但容易恢复（如开一个监听端口）。</td></tr>'
        '<tr><td><span class="badge b-risk">brick</span></td><td>可能变砖 / 无法开机。执行前务必读 warn。</td></tr>'
        '<tr><td><span class="badge b-risk">data-loss</span></td><td>可能丢数据。</td></tr></table>'
        "<h2>其它</h2>"
        "<table><tr><th>标记</th><th>含义</th></tr>"
        '<tr><td><span class="badge b-stale">可能过期</span></td><td>距 last_verified 超过 '
        + str(kb.STALE_DAYS) + " 天未复审，建议重跑一次 verify。</td></tr>"
        "<tr><td>goal</td><td>原始需求——判断这条解法适不适合你的场景，先看它。</td></tr>"
        "<tr><td>applies_when / not_when</td><td>什么前提下成立 / 什么情况下别照做。</td></tr></table>"
    )


def build_review(recs):
    stale = [r for r in recs if kb.is_stale(r)]
    dep = [r for r in recs if kb.rec_status(r) == "deprecated"]
    exp = [r for r in recs if kb.rec_status(r) == "experimental"]
    rows = ""
    for r in stale:
        rows += ('<div class="card"><b><a href="entries/' + esc(r["id"]) + '.html">' + esc(r["title"]) + "</a></b>"
                 + '<div class="mut small">最后验证 ' + esc(kb.last_verified(r) or "未知") + " · "
                 + esc(device_of(r)) + " · " + esc(task_of(r)) + "</div>"
                 + '<div class="mut small">重跑一遍 verify.cmd 就能续命：<code>python3 kb.py verify '
                 + esc(r["id"]) + " --result worked</code></div></div>")
    if not rows:
        rows = '<div class="card mut">没有过期条目。</div>'
    dep_html = "".join('<li><a href="entries/' + esc(r["id"]) + '.html">' + esc(r["title"]) + "</a> — "
                        + esc(r.get("deprecated_note") or r.get("outcome") or "") + "</li>" for r in dep)
    exp_html = "".join('<li><a href="entries/' + esc(r["id"]) + '.html">' + esc(r["title"]) + "</a></li>" for r in exp)
    return (
        "<h1>待复审清单</h1>"
        '<p class="lead">知识库腐烂是唯一的敌人。这页列出需要重新验证的条目。</p>'
        "<h2>可能过期（超过 " + str(kb.STALE_DAYS) + " 天未验证）· " + str(len(stale)) + "</h2>" + rows
        + "<h2>已废弃 · " + str(len(dep)) + "</h2><ul>" + (dep_html or "<li class='mut'>无</li>") + "</ul>"
        + "<h2>待复验（experimental）· " + str(len(exp)) + "</h2><ul>" + (exp_html or "<li class='mut'>无</li>") + "</ul>"
        + '<div class="banner b-info">这页由 <code>kb.py publish</code> 自动生成；GitHub Actions 每小时也会重新生成一次。</div>'
    )


def build_llms(recs):
    lines = [
        "# " + SITE_NAME + " — agent 排障知识库（个人可验证）",
        "",
        "每条记录 = 原始需求 goal → 环境指纹 env → 步骤 steps → 复现判据 verify → 验证记录 verifications。",
        "走不通的路（dead-end）同样收录：它省的是别人的时间。",
        "",
        "机器可读全量数据：index.json（结构化，含每条记录全文）",
        "条目原文：entries/<id>.md（YAML frontmatter + 正文）",
        "使用教程：docs/index.html",
        "月度踩坑总结 + dead-end 复盘：digest.html",
        "",
        "## 条目",
        "",
    ]
    for r in sorted(recs, key=lambda x: str(x.get("id", ""))):
        env = " ".join(k + "=" + str(v) for k, v in env_pairs(r))
        lines.append("- " + str(r.get("title")) + " | id=" + str(r.get("id"))
                     + " | type=" + str(r.get("kind")) + " | status=" + kb.rec_status(r)
                     + " | last_verified=" + (kb.last_verified(r) or "-") + " | " + env)
    return NL.join(lines) + NL


def build_index_json(recs):
    payload = {"generated": date.today().isoformat(), "count": len(recs), "site": SITE_URL, "records": []}
    for r in recs:
        payload["records"].append({
            "id": r.get("id"), "title": r.get("title"), "kind": r.get("kind"),
            "status": kb.rec_status(r), "last_verified": kb.last_verified(r) or None,
            "stale": kb.is_stale(r),
            "goal": r.get("goal"), "trigger": r.get("trigger"), "problem": r.get("problem"),
            "env": r.get("env") or {}, "steps": r.get("steps") or [], "verify": r.get("verify"),
            "instead": r.get("instead"), "tried_failed": r.get("tried_failed") or [],
            "evidence": r.get("evidence") or [], "outcome": r.get("outcome"),
            "applies_when": r.get("applies_when"), "not_when": r.get("not_when"),
            "difficulty": r.get("difficulty"), "risk": r.get("risk", "none"), "warn": r.get("warn"),
            "tags": r.get("tags") or [], "verifications": r.get("verifications") or [],
            "origin": r.get("origin"), "created": r.get("created"), "updated": r.get("updated"),
            "url": SITE_URL + "/entries/" + str(r.get("id")) + ".html",
            "markdown": SITE_URL + "/entries/" + str(r.get("id")) + ".md",
        })
    return json.dumps(payload, ensure_ascii=False, indent=2) + NL


def build_sitemap(recs):
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path in ["", "docs/index.html", "digest.html", "legend.html", "review.html"]:
        out.append("<url><loc>" + SITE_URL + "/" + path + "</loc><changefreq>weekly</changefreq></url>")
    for r in recs:
        out.append("<url><loc>" + SITE_URL + "/entries/" + str(r.get("id")) + ".html</loc><changefreq>weekly</changefreq></url>")
    out.append("</urlset>")
    return NL.join(out) + NL


def build_feed(recs):
    items = sorted(recs, key=lambda r: str(r.get("updated", "")), reverse=True)
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<rss version="2.0"><channel>',
           "<title>" + SITE_NAME + " — agent 排障知识库</title>",
           "<link>" + SITE_URL + "/</link>",
           "<description>个人可验证的 Agent 排障知识库</description>"]
    for r in items:
        out.append("<item><title>" + esc(r.get("title")) + "</title>"
                   "<link>" + SITE_URL + "/entries/" + str(r.get("id")) + ".html</link>"
                   '<guid isPermaLink="false">' + esc(r.get("id")) + "</guid>"
                   "<pubDate>" + esc(r.get("updated", "")) + "</pubDate>"
                   "<description>" + esc(r.get("goal", "")) + "</description></item>")
    out.append("</channel></rss>")
    return NL.join(out) + NL


def build(recs, out_dir):
    out_dir = Path(out_dir)
    for d in (out_dir, out_dir / "entries", out_dir / "docs"):
        d.mkdir(parents=True, exist_ok=True)
    (out_dir / "style.css").write_text(CSS, encoding="utf-8")
    (out_dir / "index.html").write_text(
        layout(SITE_NAME + " — agent 排障知识库", "把 agent 排过的坑公开出来：需求、环境指纹、可复现判据、验证记录。",
               build_index(recs), "index"), encoding="utf-8")
    (out_dir / "docs" / "index.html").write_text(
        layout("使用教程", "五分钟接入 agent-kb：安装、查询、写作、投稿、脱敏。", build_docs(), "docs", "", "../"), encoding="utf-8")
    (out_dir / "legend.html").write_text(
        layout("图例", "solution / dead-end / verified / risk / 可能过期 各是什么意思。", build_legend(), "legend"), encoding="utf-8")
    (out_dir / "digest.html").write_text(
        layout("月度踩坑总结", "按验证月份串起来的踩坑总结与 dead-end 复盘清单。", _build_digest(recs, kb, esc, entry_card), "digest"), encoding="utf-8")
    (out_dir / "review.html").write_text(
        layout("待复审清单", "过期与待复验条目清单。", build_review(recs), "review"), encoding="utf-8")
    for r in recs:
        rid = r.get("id")
        ld = {"@context": "https://schema.org", "@type": "TechArticle", "headline": r.get("title"),
              "description": r.get("goal"), "dateModified": r.get("updated"),
              "url": SITE_URL + "/entries/" + str(rid) + ".html"}
        extra = '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False) + "</script>"
        (out_dir / "entries" / (str(rid) + ".html")).write_text(
            layout(r.get("title", rid), r.get("goal", ""), entry_body(r, recs), "", extra, "../"), encoding="utf-8")
        (out_dir / "entries" / (str(rid) + ".md")).write_text(entry_markdown(r), encoding="utf-8")
    (out_dir / "index.json").write_text(build_index_json(recs), encoding="utf-8")
    (out_dir / "llms.txt").write_text(build_llms(recs), encoding="utf-8")
    (out_dir / "sitemap.xml").write_text(build_sitemap(recs), encoding="utf-8")
    (out_dir / "feed.xml").write_text(build_feed(recs), encoding="utf-8")
    return len(recs)


if __name__ == "__main__":
    recs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((HERE / "records").glob("*.json"))]
    n = build(recs, HERE / "site")
    print("已生成官网页面：" + str(n) + " 条记录")
