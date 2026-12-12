#!/usr/bin/env python3
"""agent-kb —— 带环境指纹的 agent 排障知识库（零依赖，只用 Python 标准库）。

存储 = records/<id>.json；版本、评审、合并全部交给 git。

  kb.py new                        打印一条空白记录模板
  kb.py add [-f FILE|-]            校验并写入一条记录
  kb.py search "关键词" [--env k=v] [--kind solution|dead-end] [--loose] [-n N] [--json]
  kb.py show ID [--json]
  kb.py verify ID --result worked|failed [--env k=v] [--by NAME] [--note TEXT]
  kb.py list [--kind ...] [--json]
  kb.py check                      校验全部记录（CI 用）
  kb.py site [--out PATH]          生成单文件静态站点
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RECORDS = ROOT / "records"
KINDS = ("solution", "dead-end")
STATUSES = ("verified", "experimental", "deprecated")
STALE_DAYS = 180
RISKS = ("none", "low", "brick", "data-loss")
RESULTS = ("worked", "failed")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,80}$")
WORD_RE = re.compile(r"[a-z0-9_.\-]+")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")

FIELD_WEIGHTS = (
    ("title", 3.0), ("tags", 3.0), ("goal", 3.0), ("id", 2.0), ("problem", 2.0), ("env", 2.0),
    ("steps", 1.0), ("verify", 1.0), ("tried_failed", 1.0), ("evidence", 1.0),
    ("instead", 1.0), ("warn", 0.5),
)


# ---------- 文本与打分 ----------

def _join(parts):
    return " ".join(str(p) for p in parts if p)


def field_text(rec, field):
    v = rec.get(field)
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        out = []
        for item in v:
            if isinstance(item, dict):
                out.extend(str(x) for x in item.values() if x)
            else:
                out.append(str(item))
        return _join(out)
    if isinstance(v, dict):
        out = []
        for k, x in v.items():
            out.append(str(k))
            out.append(str(x))
        return _join(out)
    return str(v)


CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
MIN_COVERAGE = 0.4
TEMPLATE_ID = "todo-short-kebab-id"


def tokens(text):
    """ASCII 按词（并拆 . _ -），中文按二元组（孤字才单字）。

    不收连续中文里的单字：否则「开」「权」这类高频字会把无关记录全带出来。
    """
    t = unicodedata.normalize("NFKC", text or "").lower()
    out = set()
    for m in WORD_RE.finditer(t):
        w = m.group(0)
        out.add(w)
        for part in re.split(r"[._\-]+", w):
            if part:
                out.add(part)
    for run in CJK_RUN_RE.findall(t):
        if len(run) == 1:
            out.add(run)
        else:
            for i in range(len(run) - 1):
                out.add(run[i:i + 2])
    return out


def parse_env(items):
    out = []
    for it in items or []:
        if "=" in it:
            k, v = it.split("=", 1)
            out.append((k.strip(), v.strip()))
        else:
            out.append((it.strip(), None))
    return out


def env_match(rec, k, v):
    rv = (rec.get("env") or {}).get(k)
    if rv is None:
        return False
    if v is None:
        return True
    return v.lower() in str(rv).lower()


def score(rec, qtokens, envs, loose, any_mode=False):
    total = 0.0
    matched = set()
    if qtokens:
        for field, w in FIELD_WEIGHTS:
            s = tokens(field_text(rec, field))
            for qt in qtokens:
                if qt in s:
                    total += w
                    matched.add(qt)
        if not matched:
            return 0.0, matched
        cov = len(matched) / len(qtokens)
        if cov < MIN_COVERAGE and not any_mode:
            return 0.0, matched
        total *= 0.5 + 0.5 * cov
    if envs:
        hits = sum(1 for k, v in envs if env_match(rec, k, v))
        if loose:
            total += 2.0 * hits / len(envs)
            if total == 0.0 and hits:
                total = 0.001
        elif hits != len(envs):
            return 0.0, matched
        else:
            total += 1.0
    if not qtokens and not envs:
        total = 1.0
    return total, matched


def last_verified(rec):
    """最后一次实测通过的日期：优先显式字段，否则取验证记录里最新的 worked 日期。"""
    if rec.get("last_verified"):
        return str(rec["last_verified"])
    dates = [str(v.get("date")) for v in (rec.get("verifications") or []) if v.get("date")]
    return max(dates) if dates else ""


def is_stale(rec, days=STALE_DAYS):
    """距最后一次验证超过 days 天 => 可能过期，待复审。"""
    lv = last_verified(rec)
    if not lv:
        return True
    try:
        d = date.fromisoformat(lv)
    except ValueError:
        return True
    return (date.today() - d).days > days


def rec_status(rec):
    """状态：显式字段优先；否则按验证记录推断。"""
    if rec.get("status"):
        return rec["status"]
    vs = rec.get("verifications") or []
    if any(v.get("result") == "worked" for v in vs):
        return "verified"
    if vs:
        return "experimental"
    return "experimental"


def conf(rec):
    vs = rec.get("verifications") or []
    w = sum(1 for v in vs if v.get("result") == "worked")
    f = sum(1 for v in vs if v.get("result") == "failed")
    last = max((str(v.get("date", "")) for v in vs), default="")
    if w == 0 and f == 0:
        label = "未验证"
    elif f > w:
        label = "存疑"
    elif f:
        label = f"已验证×{w}（失败{f}）"
    else:
        label = f"已验证×{w}"
    return {"worked": w, "failed": f, "last": last, "label": label}


# ---------- 存取与校验 ----------

def load_records():
    recs = []
    if not RECORDS.exists():
        return recs
    for p in sorted(RECORDS.glob("*.json")):
        try:
            recs.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception as e:  # noqa: BLE001
            print(f"!! 跳过无法解析的记录 {p.name}: {e}", file=sys.stderr)
    return recs


def validate(rec, path=None):
    errs = []
    if not isinstance(rec, dict):
        return ["记录必须是 JSON 对象"]
    if rec.get("id") == TEMPLATE_ID:
        errs.append("id 还是模板占位符，先把 kb.py new 的模板填完")
    if "TODO" in json.dumps(rec, ensure_ascii=False):
        errs.append("还有 TODO 占位符没填（kb.py new 的模板不能直接提交）")
    for f in ("id", "title", "kind", "goal", "problem", "env", "steps", "created", "updated"):
        if f not in rec:
            errs.append(f"缺字段 {f}")
    if rec.get("difficulty") and rec["difficulty"] not in ("easy", "medium", "hard"):
        errs.append("difficulty 只能是 easy / medium / hard")
    if rec.get("status") and rec["status"] not in STATUSES:
        errs.append(f"status 必须是 {STATUSES} 之一")
    if rec.get("last_verified") and not DATE_RE.match(str(rec["last_verified"])):
        errs.append("last_verified 必须是 YYYY-MM-DD")
    if rec.get("status") == "deprecated" and not (rec.get("deprecated_note") or rec.get("outcome")):
        errs.append("标成 deprecated 要写清为什么（deprecated_note）")
    if rec.get("refs") is not None and not isinstance(rec["refs"], list):
        errs.append("refs 必须是字符串数组")
    rid = rec.get("id")
    if rid and not ID_RE.match(str(rid)):
        errs.append("id 只能是小写字母/数字/连字符，3-81 字符")
    if path is not None and rid and path.stem != str(rid):
        errs.append(f"id 与文件名不一致：{rid} != {path.stem}")
    if rec.get("kind") not in KINDS:
        errs.append(f"kind 必须是 {KINDS} 之一")
    if not isinstance(rec.get("env"), dict) or not rec.get("env"):
        errs.append("env 必须是非空对象（环境指纹是检索的关键）")
    steps = rec.get("steps")
    if not isinstance(steps, list) or not steps:
        errs.append("steps 必须是非空数组")
    else:
        for i, s in enumerate(steps):
            if not isinstance(s, dict) or not s.get("do"):
                errs.append(f"steps[{i}] 缺 do")
    if rec.get("kind") == "solution":
        v = rec.get("verify")
        if not isinstance(v, dict) or not v.get("cmd") or not v.get("expect"):
            errs.append("solution 必须有 verify.cmd 和 verify.expect（别人复现的判据）")
    if rec.get("kind") == "dead-end" and not rec.get("instead"):
        errs.append("dead-end 必须写 instead（替代做法），否则只是抱怨")
    if rec.get("risk") and rec["risk"] not in RISKS:
        errs.append(f"risk 必须是 {RISKS} 之一")
    for f in ("created", "updated"):
        if rec.get(f) and not DATE_RE.match(str(rec[f])):
            errs.append(f"{f} 必须是 YYYY-MM-DD")
    for i, v in enumerate(rec.get("verifications") or []):
        if v.get("result") not in RESULTS:
            errs.append(f"verifications[{i}].result 必须是 worked/failed")
        if not DATE_RE.match(str(v.get("date", ""))):
            errs.append(f"verifications[{i}].date 必须是 YYYY-MM-DD")
    return errs


# ---------- 敏感信息检查与自动脱敏（发布闸门） ----------

SENSITIVE_RULES = (
    ("private-key", "high", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("cred-url", "high", re.compile(r"[a-zA-Z][\w+.-]*://[^\s/:@]+:[^\s/@]+@")),
    ("password", "high", re.compile(r"(?i)\b(passwd|password|secret|token|api[_-]?key)\b\s*[:=]\s*[\"']?[A-Za-z0-9/+_-]{6,}")),
    ("mac", "medium", re.compile(r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f])")),
    ("ipv4", "medium", re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?![\d.])")),
    ("email", "medium", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]{2,}\b")),
    ("local-path", "medium", re.compile(r"/(?:Users|home|Volumes)/[^\s\"'<>]+")),
    ("phone-cn", "low", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
)

# 起草与入库前的补充规则：令牌类直接拒收，证件号自动脱敏
EXTRA_RULES = (
    ("gh-token", "high", re.compile(r"(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{20,}")),
    ("gh-pat", "high", re.compile(r"(?<![A-Za-z0-9])github_pat_[A-Za-z0-9_]{20,}")),
    ("aws-key", "high", re.compile(r"(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}(?![A-Za-z0-9])")),
    ("jwt", "high", re.compile(r"eyJ[A-Za-z0-9_-]{10,}[.]eyJ[A-Za-z0-9_-]{10,}[.][A-Za-z0-9_-]{10,}")),
    ("idcard-cn", "medium", re.compile(r"(?<![0-9])[0-9]{17}[0-9Xx](?![0-9])")),
)
SENSITIVE_RULES = SENSITIVE_RULES + EXTRA_RULES

REPLACEMENTS = {
    "mac": "<MAC>",
    "ipv4": "<IP>",
    "email": "<EMAIL>",
    "local-path": "<PATH>",
    "phone-cn": "<PHONE>",
}

REPLACEMENTS.update({"idcard-cn": "<ID>"})

RULE_LABEL = {
    "private-key": "私钥内容",
    "cred-url": "URL 里的账号密码",
    "password": "疑似密码/密钥赋值",
    "mac": "MAC 地址",
    "ipv4": "IPv4 地址",
    "email": "邮箱地址",
    "local-path": "本机绝对路径",
    "phone-cn": "手机号",
}


RULE_LABEL.update({
    "gh-token": "GitHub 访问令牌",
    "gh-pat": "GitHub 细粒度令牌",
    "aws-key": "AWS 访问密钥",
    "jwt": "JWT 令牌",
    "idcard-cn": "身份证号",
})


def _walk_strings(obj, fn, path="$"):
    if isinstance(obj, str):
        return fn(obj, path)
    if isinstance(obj, list):
        return [_walk_strings(x, fn, f"{path}[{i}]") for i, x in enumerate(obj)]
    if isinstance(obj, dict):
        return {k: _walk_strings(v, fn, f"{path}.{k}") for k, v in obj.items()}
    return obj


def find_sensitive(obj):
    """返回 (高危列表, 中低危列表)，每项是 (规则, 路径)。"""
    highs, mids = [], []

    def visit(s, path):
        for name, sev, rx in SENSITIVE_RULES:
            if rx.search(s):
                (highs if sev == "high" else mids).append((name, path))
        return s

    _walk_strings(obj, visit)
    return highs, mids


def redact_sensitive(obj):
    """自动脱敏中低危项；凭据类（高危）不动，必须人工处理。返回 (新对象, 脱敏清单)。"""
    done = []

    def visit(s, path):
        for name, sev, rx in SENSITIVE_RULES:
            if sev == "high":
                continue
            s, n = rx.subn(REPLACEMENTS[name], s)
            if n:
                done.append((name, path, n))
        return s

    return _walk_strings(obj, visit), done


def summarize_findings(findings):
    agg = {}
    for name, path, n in findings:
        agg.setdefault(name, {"count": 0, "paths": []})
        agg[name]["count"] += n
        agg[name]["paths"].append(path)
    lines = []
    for name, info in agg.items():
        uniq = sorted(set(info["paths"]))
        more = " …" if len(uniq) > 3 else ""
        lines.append(f"{RULE_LABEL.get(name, name)} ×{info['count']}（{', '.join(uniq[:3])}{more}）")
    return "\n".join(lines)


def sanitize_record(rec, no_redact=False):
    """返回 (记录, 脱敏清单, 高危列表)。"""
    if no_redact:
        highs, _ = find_sensitive(rec)
        return rec, [], highs
    rec2, done = redact_sensitive(rec)
    highs, _ = find_sensitive(rec2)
    return rec2, done, highs


def die(msg, code=1):
    print(f"错误：{msg}", file=sys.stderr)
    sys.exit(code)


def brief(rec):
    return {
        "id": rec.get("id"),
        "title": rec.get("title"),
        "kind": rec.get("kind"),
        "env": rec.get("env", {}),
        "risk": rec.get("risk", "none"),
        "confidence": conf(rec),
        "tags": rec.get("tags", []),
    }


def env_str(rec):
    return "  ".join(f"{k}={v}" for k, v in (rec.get("env") or {}).items())


# ---------- 子命令 ----------

def cmd_new(a):
    today = date.today().isoformat()
    tpl = {
        "id": TEMPLATE_ID,
        "title": "一句话说清：什么环境下什么问题怎么解决",
        "kind": "solution",
        "status": "verified",
        "last_verified": "<YYYY-MM-DD 最后一次实测通过的日期>",
        "goal": "原始需求：当初想达成什么（别人靠这条判断解法适不适合自己的场景）",
        "trigger": "触发场景：怎么走到这一步、前置条件是什么",
        "problem": "现象 / 报错原文 / 为什么会卡住（写清是模型不可能知道的长尾事实）",
        "env": {"device": "TODO", "os": "TODO", "version": "TODO"},
        "steps": [{"do": "第一步要做什么", "cmd": "可直接执行的命令（可选）", "expect": "期望输出或现象"}],
        "verify": {"cmd": "别人复现时用来判定成功的命令", "expect": "成功时的输出"},
        "tried_failed": [{"what": "试过但没用的做法", "result": "为什么没用"}],
        "outcome": "解决后的结果（最终达成什么、实测数据）",
        "applies_when": "适用条件：什么前提下这条解法成立",
        "not_when": "不适用条件：什么情况下别照做",
        "difficulty": "easy",
        "evidence": ["支撑这条记录的实测证据（日志片段、耗时、版本号）"],
        "refs": ["参考来源链接（论坛、官方文档、issue）"],
        "risk": "none",
        "tags": ["TODO"],
        "origin": "谁在什么会话里实测的",
        "created": today,
        "updated": today,
    }
    if a.kind == "dead-end":
        tpl["kind"] = "dead-end"
        tpl.pop("verify")
        tpl["instead"] = "此路不通时的替代做法"
    print(json.dumps(tpl, ensure_ascii=False, indent=2))


def cmd_add(a):
    try:
        raw = sys.stdin.read() if a.file in (None, "-") else Path(a.file).read_text(encoding="utf-8")
        rec = json.loads(raw)
    except Exception as e:  # noqa: BLE001
        die(f"读入 JSON 失败：{e}")
    today = date.today().isoformat()
    rec.setdefault("created", today)
    rec["updated"] = today
    rec, findings, highs = sanitize_record(rec, a.no_redact)
    if highs:
        die("发现凭据类敏感信息，必须先手动处理再入库：\n" + "\n".join(
            f"  - {RULE_LABEL.get(n, n)}  @{pth}" for n, pth in highs))
    if findings:
        print("已自动脱敏：\n  " + summarize_findings(findings))
    errs = validate(rec)
    if errs:
        die("记录未通过校验：\n  - " + "\n  - ".join(errs))
    RECORDS.mkdir(parents=True, exist_ok=True)
    p = RECORDS / f"{rec['id']}.json"
    if p.exists() and not a.force:
        die(f"{p.name} 已存在；要覆盖请加 --force")
    p.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已写入 {p.relative_to(ROOT.parent)}（{conf(rec)['label']}）")


def search_rows(recs, a):
    qtokens = tokens(" ".join(a.query))
    envs = parse_env(a.env)
    rows = []
    for rec in recs:
        if a.kind and rec.get("kind") != a.kind:
            continue
        s, matched = score(rec, qtokens, envs, a.loose, a.any)
        if s <= 0:
            continue
        rows.append((s, rec, matched))
    rows.sort(key=lambda r: (-r[0], str(r[1].get("id", ""))))
    return rows[: a.n]


def print_rows(rows, a):
    qtokens = tokens(" ".join(a.query))
    envs = parse_env(a.env)
    if a.json:
        out = []
        for s, rec, matched in rows:
            b = brief(rec)
            b["score"] = round(s, 2)
            b["matched"] = sorted(matched)
            out.append(b)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return
    if not rows:
        print("没有命中。")
        if envs and not a.loose:
            print("提示：环境指纹是硬过滤。放宽成加权请加 --loose，或只写 key（--env soc）。")
        if qtokens and not a.any:
            print("提示：关键词覆盖率低于 40% 的记录已隐藏。要全部显示请加 --any。")
        return
    for i, (s, rec, matched) in enumerate(rows, 1):
        c = conf(rec)
        risk = rec.get("risk", "none")
        risk_s = "" if risk in (None, "none") else f"  ⚠risk={risk}"
        print(f"[{i}] {rec.get('kind')}  {c['label']}{risk_s}  {rec.get('id')}")
        print(f"    {rec.get('title')}")
        print(f"    env: {env_str(rec)}")
        steps = rec.get("steps") or []
        if steps:
            head = steps[0].get("do", "")
            more = f" …共{len(steps)}步" if len(steps) > 1 else ""
            print(f"    做法: {head}{more}")
        if matched:
            print(f"    命中: {', '.join(sorted(matched))}")
    print("提示：动手前先看 kind=dead-end 的记录，能省掉已经证伪的尝试。")


def cmd_search(a):
    print_rows(search_rows(load_records(), a), a)


def cmd_show(a):
    p = RECORDS / f"{a.id}.json"
    if not p.exists():
        die(f"没有这条记录：{a.id}")
    rec = json.loads(p.read_text(encoding="utf-8"))
    if a.json:
        print(json.dumps(rec, ensure_ascii=False, indent=2))
        return
    c = conf(rec)
    print(f"# {rec.get('title')}")
    print(f"id={rec.get('id')}  kind={rec.get('kind')}  {c['label']}  risk={rec.get('risk', 'none')}")
    print(f"env: {env_str(rec)}")
    if rec.get("warn"):
        print(f"⚠ {rec['warn']}")
    if rec.get("goal"):
        print(f"\n需求：{rec.get('goal')}")
    if rec.get("trigger"):
        print(f"触发：{rec.get('trigger')}")
    print(f"\n问题：{rec.get('problem')}")
    print("\n步骤：")
    for i, s in enumerate(rec.get("steps") or [], 1):
        print(f"  {i}. {s.get('do')}")
        if s.get("cmd"):
            for line in str(s["cmd"]).splitlines():
                print(f"     $ {line}")
        if s.get("expect"):
            print(f"     期望: {s['expect']}")
        if s.get("note"):
            print(f"     注: {s['note']}")
    v = rec.get("verify")
    if v:
        print(f"\n复现判据：$ {v.get('cmd')}")
        print(f"          期望: {v.get('expect')}")
    if rec.get("instead"):
        print(f"\n替代做法：{rec['instead']}")
    tf = rec.get("tried_failed") or []
    if tf:
        print("\n试过但失败：")
        for t in tf:
            print(f"  ✗ {t.get('what')} → {t.get('result')}")
    ev = rec.get("evidence") or []
    if ev:
        print("\n证据：")
        for e in ev:
            print(f"  - {e}")
    if rec.get("outcome"):
        print(f"\n结果：{rec.get('outcome')}")
    if rec.get("applies_when"):
        print(f"\n适用：{rec.get('applies_when')}")
    if rec.get("not_when"):
        print(f"不适用：{rec.get('not_when')}")
    if rec.get("difficulty"):
        print(f"\n难度：{rec.get('difficulty')}")
    refs = rec.get("refs") or []
    if refs:
        print("\n参考：")
        for x in refs:
            print(f"  - {x}")
    vs = rec.get("verifications") or []
    if vs:
        print("\n验证记录：")
        for x in vs:
            env = " ".join(f"{k}={val}" for k, val in (x.get("env") or {}).items())
            tail = " ".join(x for x in [env, x.get("note", "")] if x)
            print(f"  {x.get('date')} {x.get('result')} by {x.get('by', '?')} {tail}".rstrip())
    print(f"\norigin={rec.get('origin', '-')}  created={rec.get('created')}  updated={rec.get('updated')}")


def cmd_verify(a):
    p = RECORDS / f"{a.id}.json"
    if not p.exists():
        die(f"没有这条记录：{a.id}")
    rec = json.loads(p.read_text(encoding="utf-8"))
    entry = {
        "result": a.result,
        "date": a.date or date.today().isoformat(),
        "by": a.by or os.environ.get("KB_USER") or "unknown",
    }
    env = {k: v for k, v in parse_env(a.env) if v}
    if env:
        entry["env"] = env
    if a.note:
        entry["note"] = a.note
    rec.setdefault("verifications", []).append(entry)
    rec["updated"] = date.today().isoformat()
    p.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    c = conf(rec)
    print(f"已记录 {a.id}: {a.result}（{c['label']}，最后验证 {c['last']}）")


def cmd_list(a):
    recs = [r for r in load_records() if not a.kind or r.get("kind") == a.kind]
    if a.json:
        print(json.dumps([brief(r) for r in recs], ensure_ascii=False, indent=2))
        return
    for r in recs:
        print(f"{r.get('kind'):9} {conf(r)['label']:12} {r.get('id')}")
    print(f"共 {len(recs)} 条")


def cmd_check(a):
    bad = 0
    files = sorted(RECORDS.glob("*.json")) if RECORDS.exists() else []
    for p in files:
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            print(f"✗ {p.name}: JSON 解析失败 {e}")
            bad += 1
            continue
        errs = validate(rec, p)
        if errs:
            bad += 1
            print(f"✗ {p.name}")
            for e in errs:
                print(f"    - {e}")
    print(f"检查 {len(files)} 个文件，问题 {bad} 个")
    sys.exit(1 if bad else 0)


# ---------- 静态站点 ----------

SITE_HTML = r'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>agent-kb · agent 排障知识库</title>
<style>
:root{--bg:#fbfbf9;--fg:#1d1f21;--mut:#6b7178;--line:#e2e4e7;--card:#fff;--ok:#0f7b4f;--okbg:#e6f4ed;--dead:#9a5b00;--deadbg:#fdf1dc;--risk:#b3261e;--riskbg:#fdeceb;--code:#f3f4f6;--acc:#2a5db0}
@media (prefers-color-scheme:dark){:root{--bg:#15171a;--fg:#e8eaed;--mut:#9aa1a9;--line:#2c3036;--card:#1c1f23;--ok:#5fd0a0;--okbg:#12301f;--dead:#e0a84a;--deadbg:#33260f;--risk:#f08a80;--riskbg:#3a1815;--code:#23272c;--acc:#7aa7e8}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif}
header{padding:20px 24px 12px;border-bottom:1px solid var(--line)}
h1{margin:0;font-size:19px}
.sub{color:var(--mut);font-size:13px;margin-top:4px}
.wrap{display:grid;grid-template-columns:minmax(320px,420px) 1fr;gap:0;min-height:calc(100vh - 96px)}
.left{border-right:1px solid var(--line);padding:16px;overflow:auto;max-height:calc(100vh - 96px)}
.right{padding:20px 24px;overflow:auto;max-height:calc(100vh - 96px)}
input,select{font:inherit;padding:7px 10px;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--fg);width:100%}
.row{display:flex;gap:8px;margin-bottom:10px}
.row>*{flex:1}
.card{border:1px solid var(--line);background:var(--card);border-radius:8px;padding:10px 12px;margin-bottom:8px;cursor:pointer}
.card:hover,.card.on{border-color:var(--acc)}
.card h3{margin:6px 0 4px;font-size:14px;line-height:1.45}
.badge{display:inline-block;font-size:11px;padding:1px 7px;border-radius:99px;margin-right:5px;vertical-align:middle}
.b-solution{background:var(--okbg);color:var(--ok)}
.b-dead-end{background:var(--deadbg);color:var(--dead)}
.b-risk{background:var(--riskbg);color:var(--risk)}
.b-conf{background:var(--code);color:var(--mut)}
.env{color:var(--mut);font-size:12px;word-break:break-all}
.goal{color:var(--mut);font-size:12.5px;margin:-2px 0 4px;line-height:1.45}
.mut{color:var(--mut)}
h2{font-size:18px;margin:0 0 8px}
h4{margin:18px 0 6px;font-size:13px;color:var(--mut);font-weight:600;letter-spacing:.02em}
pre{background:var(--code);padding:9px 11px;border-radius:6px;overflow:auto;margin:6px 0;font:12.5px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace}
ol,ul{margin:6px 0;padding-left:22px}
li{margin:4px 0}
table{border-collapse:collapse;font-size:13px}
td{border:1px solid var(--line);padding:3px 9px}
td:first-child{color:var(--mut)}
.warn{background:var(--riskbg);color:var(--risk);padding:8px 11px;border-radius:6px;margin:10px 0;font-size:13px}
.box{border:1px solid var(--line);border-radius:8px;padding:10px 12px;background:var(--card)}
.x{color:var(--dead)}
.empty{color:var(--mut);padding:24px 0}
@media (max-width:860px){.wrap{grid-template-columns:1fr}.left{border-right:0;border-bottom:1px solid var(--line);max-height:none}.right{max-height:none}}
</style>
</head>
<body>
<header>
  <h1>agent-kb · agent 排障知识库</h1>
  <div class="sub" id="stats"></div>
</header>
<div class="wrap">
  <div class="left">
    <div class="row"><input id="q" placeholder="关键词，例如 adb / 换页 / 端口"></div>
    <div class="row">
      <select id="kind"><option value="">全部类型</option><option value="solution">solution</option><option value="dead-end">dead-end</option></select>
      <select id="envk"><option value="">环境维度…</option></select>
    </div>
    <div class="row" id="envvrow" style="display:none"><input id="envv" placeholder="环境值（子串匹配，留空=只看有这个维度的）"></div>
    <div class="row" style="align-items:center"><label class="mut" style="font-size:12px"><input type="checkbox" id="any" style="width:auto;margin-right:6px">宽松匹配（关键词覆盖率低于 40% 也显示）</label></div>
    <div id="list"></div>
  </div>
  <div class="right" id="detail"><div class="empty">左边选一条记录。</div></div>
</div>
<script>
const D = /*__DATA__*/null;
const W = {title:3,tags:3,goal:3,id:2,problem:2,env:2,steps:1,verify:1,tried_failed:1,evidence:1,instead:1,warn:.5,trigger:1,outcome:1};
const esc = s => String(s==null?'':s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const cjk = s => (String(s||'').match(/[\u4e00-\u9fff]/g)||[]);
const MIN_COV = 0.4;
function tokens(s){
  const t = String(s||'').normalize('NFKC').toLowerCase(), out = new Set();
  (t.match(/[a-z0-9_.\-]+/g)||[]).forEach(w => { out.add(w); w.split(/[._\-]+/).forEach(p => p && out.add(p)); });
  (t.match(/[\u4e00-\u9fff]+/g)||[]).forEach(run => {
    if (run.length === 1) out.add(run);
    else for (let i=0;i<run.length-1;i++) out.add(run.slice(i,i+2));
  });
  return out;
}
function fieldText(r,f){
  const v = r[f];
  if (v == null) return '';
  if (typeof v === 'string') return v;
  if (Array.isArray(v)) return v.map(x => typeof x === 'object' ? Object.values(x||{}).filter(Boolean).join(' ') : String(x)).join(' ');
  if (typeof v === 'object') return Object.entries(v).map(([k,x]) => k+' '+x).join(' ');
  return String(v);
}
function conf(r){
  const vs = r.verifications||[];
  const w = vs.filter(v=>v.result==='worked').length, f = vs.filter(v=>v.result==='failed').length;
  const last = vs.map(v=>v.date||'').sort().pop()||'';
  let label = '未验证';
  if (w||f) label = f>w ? '存疑' : (f ? '已验证×'+w+'（失败'+f+'）' : '已验证×'+w);
  return {w,f,last,label};
}
function score(r,qt,ek,ev,any){
  let total = 0, matched = new Set();
  if (qt.size){
    for (const [f,w] of Object.entries(W)){
      const s = tokens(fieldText(r,f));
      qt.forEach(t => { if (s.has(t)) { total += w; matched.add(t); } });
    }
    if (!matched.size) return [0,matched];
    const cov = matched.size/qt.size;
    if (cov < MIN_COV && !any) return [0,matched];
    total *= 0.5 + 0.5*cov;
  }
  if (ek){
    const rv = (r.env||{})[ek];
    if (rv == null) return [0,matched];
    if (ev && !String(rv).toLowerCase().includes(ev.toLowerCase())) return [0,matched];
    total += 1;
  }
  if (!qt.size && !ek) total = 1;
  return [total,matched];
}
const $ = id => document.getElementById(id);
function render(){
  const qt = tokens($('q').value), kind = $('kind').value, ek = $('envk').value, ev = $('envv').value.trim(), any = $('any').checked;
  const rows = D.map(r => { const [s,m] = score(r,qt,ek,ev,any); return {r,s,m}; })
               .filter(x => x.s > 0 && (!kind || x.r.kind === kind))
               .sort((a,b) => b.s - a.s);
  $('list').innerHTML = rows.length ? rows.map(({r,s,m}) => {
    const c = conf(r), risk = r.risk && r.risk !== 'none' ? '<span class="badge b-risk">risk='+esc(r.risk)+'</span>' : '';
    return '<div class="card'+(state.sel===r.id?' on':'')+'" data-id="'+esc(r.id)+'">'
      + '<span class="badge b-'+esc(r.kind)+'">'+esc(r.kind)+'</span>'
      + '<span class="badge b-conf">'+esc(c.label)+'</span>'+risk
      + '<h3>'+esc(r.title)+'</h3>'
      + (r.goal ? '<div class="goal">'+esc(r.goal)+'</div>' : '')
      + '<div class="env">'+esc(Object.entries(r.env||{}).map(([k,v])=>k+'='+v).join('  '))+'</div>'
      + '</div>';
  }).join('') : '<div class="empty">没有命中。环境过滤是硬过滤，放宽请清空环境值。</div>';
  document.querySelectorAll('.card').forEach(el => el.onclick = () => { state.sel = el.dataset.id; render(); detail(el.dataset.id); });
}
const state = {sel:null};
function detail(id){
  const r = D.find(x => x.id === id); if (!r) return;
  const c = conf(r);
  let h = '<h2>'+esc(r.title)+'</h2>'
    + '<span class="badge b-'+esc(r.kind)+'">'+esc(r.kind)+'</span>'
    + '<span class="badge b-conf">'+esc(c.label)+(c.last?' · 最后 '+esc(c.last):'')+'</span>'
    + (r.risk && r.risk!=='none' ? '<span class="badge b-risk">risk='+esc(r.risk)+'</span>' : '')
    + '<div class="mut" style="font-size:12px;margin-top:4px">'+esc(r.id)+'</div>';
  if (r.warn) h += '<div class="warn">⚠ '+esc(r.warn)+'</div>';
  if (r.goal) h += '<h4>需求（当初想达成什么）</h4><div>'+esc(r.goal)+'</div>';
  if (r.trigger) h += '<h4>触发场景</h4><div>'+esc(r.trigger)+'</div>';
  h += '<h4>问题</h4><div>'+esc(r.problem)+'</div>';
  h += '<h4>环境指纹</h4><table>'+Object.entries(r.env||{}).map(([k,v])=>'<tr><td>'+esc(k)+'</td><td>'+esc(v)+'</td></tr>').join('')+'</table>';
  h += '<h4>步骤</h4><ol>'+(r.steps||[]).map(s =>
     '<li>'+esc(s.do)+(s.cmd?'<pre>'+esc(s.cmd)+'</pre>':'')+(s.expect?'<div class="mut">期望：'+esc(s.expect)+'</div>':'')+(s.note?'<div class="mut">注：'+esc(s.note)+'</div>':'')+'</li>').join('')+'</ol>';
  if (r.verify) h += '<h4>复现判据</h4><div class="box"><pre>'+esc(r.verify.cmd)+'</pre><div class="mut">期望：'+esc(r.verify.expect)+'</div></div>';
  if (r.instead) h += '<h4>替代做法</h4><div class="box">'+esc(r.instead)+'</div>';
  if ((r.tried_failed||[]).length) h += '<h4>试过但失败</h4><ul>'+r.tried_failed.map(t=>'<li><span class="x">✗</span> '+esc(t.what)+' → '+esc(t.result)+'</li>').join('')+'</ul>';
  if ((r.evidence||[]).length) h += '<h4>证据</h4><ul>'+r.evidence.map(e=>'<li>'+esc(e)+'</li>').join('')+'</ul>';
  if ((r.verifications||[]).length) h += '<h4>验证记录</h4><ul>'+r.verifications.map(v=>{
     const env = Object.entries(v.env||{}).map(([k,val])=>k+'='+val).join(' ');
     return '<li>'+esc(v.date)+' · <b>'+esc(v.result)+'</b> · '+esc(v.by||'?')+(env?' · '+esc(env):'')+(v.note?' · '+esc(v.note):'')+'</li>';
  }).join('')+'</ul>';
  if (r.outcome) h += '<h4>结果</h4><div>'+esc(r.outcome)+'</div>';
  if (r.applies_when) h += '<h4>适用条件</h4><div>'+esc(r.applies_when)+'</div>';
  if (r.not_when) h += '<h4>不适用</h4><div class="mut">'+esc(r.not_when)+'</div>';
  if (r.difficulty) h += '<h4>难度</h4><div>'+esc(r.difficulty)+'</div>';
  if ((r.refs||[]).length) h += '<h4>参考</h4><ul>'+r.refs.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul>';
  h += '<h4>来源</h4><div class="mut">'+esc(r.origin||'-')+' · created '+esc(r.created)+' · updated '+esc(r.updated)+'</div>';
  $('detail').innerHTML = h;
}
(function init(){
  const keys = [...new Set(D.flatMap(r => Object.keys(r.env||{})))].sort();
  $('envk').innerHTML = '<option value="">环境维度…</option>'+keys.map(k=>'<option>'+esc(k)+'</option>').join('');
  const sols = D.filter(r=>r.kind==='solution').length, dead = D.filter(r=>r.kind==='dead-end').length;
  const ver = D.filter(r=>conf(r).w>0).length;
  $('stats').textContent = D.length+' 条记录 · solution '+sols+' / dead-end '+dead+' · 至少一次实测验证 '+ver+' 条 · 检索按环境指纹精确匹配';
  ['q','envv'].forEach(id => $(id).oninput = render);
  $('any').onchange = render;
  $('kind').onchange = render;
  $('envk').onchange = () => { $('envvrow').style.display = $('envk').value ? 'flex' : 'none'; render(); };
  if (D.length) { state.sel = D[0].id; detail(D[0].id); }
  render();
})();
</script>
</body>
</html>
'''


def cmd_site(a):
    recs = load_records()
    data = json.dumps(recs, ensure_ascii=False).replace("</", "<\\/")
    out = Path(a.out) if a.out else ROOT / "site" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(SITE_HTML.replace("/*__DATA__*/null", data), encoding="utf-8")
    print(f"已生成 {out}（{len(recs)} 条记录，单文件、可离线打开）")


# ---------- 公网：索引 / 远端检索 / 投稿 / 导入 ----------

FENCE = chr(96) * 3


def cmd_index(a):
    recs = load_records()
    payload = {"generated": date.today().isoformat(), "count": len(recs), "records": recs}
    out = Path(a.out) if a.out else ROOT / "index.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    llms = out.parent / "llms.txt"
    lines = [
        "# agent-kb — agent 排障知识库",
        "",
        "每条记录 = 环境指纹 → 步骤 → 复现判据 → 验证记录。机器可读全量数据：index.json",
        "",
    ]
    for r in sorted(recs, key=lambda x: str(x.get("id", ""))):
        c = conf(r)
        env = " ".join(f"{k}={v}" for k, v in (r.get("env") or {}).items())
        lines.append(f"- {r.get('title')} | id={r.get('id')} | kind={r.get('kind')} | {c['label']} | {env}")
    llms.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"已生成 {out} 与 {llms}（{len(recs)} 条）")


def cmd_remote(a):
    cache = Path(a.cache) if a.cache else Path.home() / ".cache" / "agent-kb" / "index.json"
    raw = None
    if not a.refresh and cache.exists() and (time.time() - cache.stat().st_mtime) < a.max_age:
        raw = cache.read_text(encoding="utf-8")
    if raw is None:
        with urllib.request.urlopen(a.url, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(raw, encoding="utf-8")
    data = json.loads(raw)
    recs = data.get("records") if isinstance(data, dict) else data
    if not isinstance(recs, list):
        die("远端数据里没有 records 数组")
    print_rows(search_rows(recs, a), a)


def issue_body(rec):
    return (
        "<!-- kb-record v1 -->\n"
        "这是一条 agent 排障记录。审阅通过后给 issue 加 label kb:approved，机器人会收录进 records/。\n\n"
        "本条由 agent 在向用户展示下方内容（已脱敏）并获得明确同意后提交。\n\n"
        + FENCE + "json\n" + json.dumps(rec, ensure_ascii=False, indent=2) + "\n" + FENCE + "\n"
    )


def cmd_submit(a):
    rec = json.loads(Path(a.file).read_text(encoding="utf-8") if a.file != "-" else sys.stdin.read())
    rec, findings, highs = sanitize_record(rec, a.no_redact)
    if highs:
        die("发现凭据类敏感信息，不能投稿：\n" + "\n".join(
            f"  - {RULE_LABEL.get(n, n)}  @{pth}" for n, pth in highs))
    if findings:
        print("已自动脱敏：\n  " + summarize_findings(findings))
    errs = validate(rec)
    if errs:
        die("记录未通过校验：\n  - " + "\n  - ".join(errs))
    title = f"[kb:{rec.get('kind')}] {rec.get('title')}"
    body = issue_body(rec)
    if not a.consent:
        print("将要公开的内容（已脱敏）：")
        print(json.dumps(rec, ensure_ascii=False, indent=2))
        die("投稿前必须先获得用户明确同意。\n"
            "  kb.py submit 会开一个**公开**的 GitHub issue，任何人立刻可见。\n"
            "  请把上面这份内容展示给用户，得到明确同意后再加 --consent 重跑。\n"
            "  用户不同意 → 只保留在本地（kb.py add），不要上传。")
    if not a.repo:
        print(f"（未指定 --repo，只打印 issue 内容）\n\n标题：{title}\n\n{body}")
        return
    if not shutil.which("gh"):
        die("找不到 gh 命令，无法自动开 issue")
    cmd = ["gh", "issue", "create", "--repo", a.repo, "--title", title, "--body", body]
    if a.label:
        cmd += ["--label", a.label]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        die(f"gh issue create 失败：{r.stderr.strip()}")
    print(r.stdout.strip())


def cmd_import_issues(a):
    if not shutil.which("gh"):
        die("找不到 gh 命令")
    cmd = ["gh", "issue", "list", "--repo", a.repo, "--label", a.label,
           "--state", a.state, "--limit", str(a.limit), "--json", "number,title,body"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        die(f"gh issue list 失败：{r.stderr.strip()}")
    issues = json.loads(r.stdout or "[]")
    n = 0
    for it in issues:
        body = it.get("body") or ""
        if "<!-- kb-record v1 -->" not in body:
            continue
        start = body.find(FENCE + "json")
        if start < 0:
            print(f"  ! issue #{it.get('number')} 没有 JSON 块，跳过")
            continue
        seg = body[start + len(FENCE) + 4:]
        end = seg.find(FENCE)
        try:
            rec = json.loads(seg[:end])
        except Exception as e:  # noqa: BLE001
            print(f"  ! issue #{it.get('number')} JSON 解析失败：{e}")
            continue
        rec, findings, highs = sanitize_record(rec)
        if highs:
            print(f"  ! issue #{it.get('number')} 含凭据类敏感信息，已跳过")
            continue
        if findings:
            print(f"  · issue #{it.get('number')} 自动脱敏：{summarize_findings(findings)}")
        errs = validate(rec)
        if errs:
            print(f"  ! issue #{it.get('number')} 未通过校验：{errs[0]}")
            continue
        p = RECORDS / f"{rec['id']}.json"
        if p.exists() and not a.force:
            print(f"  · issue #{it.get('number')} → {rec['id']} 已存在，跳过")
            continue
        p.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"  ✓ issue #{it.get('number')} → {rec['id']}")
        n += 1
    print(f"导入 {n} 条（共扫到 {len(issues)} 个 issue）")


DRAFTS = ROOT / 'drafts'


def slugify(text):
    buf = []
    for ch in str(text).lower():
        if ch.isascii() and ch.isalnum():
            buf.append(ch)
        else:
            buf.append('-')
    s = ''.join(buf)
    while '--' in s:
        s = s.replace('--', '-')
    return s.strip('-')[:60].strip('-')


def cmd_draft(a):
    if a.list:
        files = sorted(DRAFTS.glob('*.json')) if DRAFTS.exists() else []
        for p in files:
            try:
                rec = json.loads(p.read_text(encoding='utf-8'))
                title = str(rec.get('title', ''))
            except Exception as e:
                title = '(读取失败 ' + str(e) + ')'
            print(p.stem + '  ' + title)
        print('共 ' + str(len(files)) + ' 条草稿')
        return
    try:
        raw = sys.stdin.read() if a.file in (None, '-') else Path(a.file).read_text(encoding='utf-8')
        rec = json.loads(raw)
    except Exception as e:
        die('读入 JSON 失败：' + str(e))
    if not isinstance(rec, dict):
        die('草稿必须是 JSON 对象')
    today = date.today().isoformat()
    rec.setdefault('created', today)
    rec['updated'] = today
    rec.setdefault('status', 'experimental')
    rec.pop('last_verified', None)
    rec.pop('verifications', None)
    rec, findings, highs = sanitize_record(rec)
    if highs:
        print('发现凭据类敏感信息，草稿不落盘，必须先人工处理：', file=sys.stderr)
        for name, path in highs:
            print('  - ' + RULE_LABEL.get(name, name) + '  @' + path, file=sys.stderr)
        sys.exit(1)
    if findings:
        print('已自动脱敏：')
        print('  ' + summarize_findings(findings))
    rid = a.id or rec.get('id') or slugify(rec.get('title', ''))
    if not rid or not ID_RE.match(str(rid)):
        import hashlib
        rid = 'draft-' + today.replace('-', '') + '-' + hashlib.sha1(raw.encode('utf-8')).hexdigest()[:6]
    rec['id'] = rid
    errs = validate(rec)
    DRAFTS.mkdir(parents=True, exist_ok=True)
    p = DRAFTS / (rid + '.json')
    p.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + chr(10), encoding='utf-8')
    print('草稿已写入 ' + str(p))
    if errs:
        print('入库前还要补齐（kb.py add 会拦住）：')
        for e in errs:
            print('  - ' + e)
    else:
        print('字段齐全，可入库：python3 kb.py add ' + str(p))
    print('草稿只在本地 drafts/ 目录，不会被 git 提交；投稿仍需用户明确同意（kb.py submit --consent）。')
    print('状态固定为 experimental：实测复现后用 kb.py verify 记录结果，再改 status。')


def cmd_hook_context(a):
    try:
        sys.stdin.read()
    except Exception:
        pass
    kbpy = str(ROOT / 'kb.py')
    print('agent-kb 起草规则：排障任务收尾时，如果这次踩的坑有复用价值，用 ' + kbpy + ' draft 起草一条记录（stdin 传 JSON）。')
    print('draft 会自动脱敏 MAC/IP/邮箱/本机路径/手机号/身份证号；遇到私钥、令牌、密码类内容直接拒收、不落盘。')
    print('草稿只写本地 drafts/，不入库、不上传。要投稿必须先把脱敏后的内容给用户看、拿到明确同意，再用 submit --consent。')
    print('没有踩坑、只是闲聊或普通写代码，就不要起草。')


def cmd_hook_stop(a):
    try:
        data = json.loads(sys.stdin.read() or '{}')
    except Exception:
        data = {}
    if data.get('stop_hook_active'):
        sys.exit(0)
    print('收尾检查：这次会话有没有值得留档的排障经验？有就调用 kb.py draft 起草（自动脱敏），没有就正常结束。', file=sys.stderr)
    sys.exit(2)


def cmd_scan(a):
    if a.all:
        targets = sorted(RECORDS.glob("*.json")) if RECORDS.exists() else []
        for extra in ("index.json", "llms.txt", "index.html", "README.md", "SKILL.md"):
            p = ROOT / extra
            if p.exists():
                targets.append(p)
    elif a.file:
        targets = [Path(a.file)]
    else:
        die("给一个文件路径，或用 --all 扫全部")
    bad = 0
    for p in targets:
        text = p.read_text(encoding="utf-8", errors="replace")
        if p.suffix == ".json":
            try:
                obj = json.loads(text)
            except Exception as e:  # noqa: BLE001
                print(f"✗ {p.name}: JSON 解析失败 {e}")
                bad += 1
                continue
            highs, mids = find_sensitive(obj)
        else:
            highs, mids = find_sensitive(text)
        if highs or mids:
            print(f"✗ {p.name}")
            for name, path in highs:
                print(f"    [高危·必须人工处理] {RULE_LABEL.get(name, name)}  @{path}")
            for name, path in mids:
                print(f"    [建议脱敏] {RULE_LABEL.get(name, name)}  @{path}")
            bad += 1
    print(f"扫描 {len(targets)} 个文件，发现 {bad} 个有问题")
    sys.exit(1 if bad else 0)


def cmd_publish(a):
    """一次生成全部公网产物：官网页面 + 机器可读索引 + 站点地图/RSS。"""
    recs = load_records()
    try:
        import sitegen
    except Exception as e:  # noqa: BLE001
        print(f"（没找到 sitegen.py：{e}，退回单页模式）", file=sys.stderr)
        import argparse as _ap
        sub = _ap.Namespace(out=None)
        cmd_index(sub)
        cmd_site(sub)
        return
    n = sitegen.build(recs, ROOT)
    print(f"已生成官网：{n} 条记录 → {ROOT}/index.html（条目页 entries/，教程 docs/，图例 legend.html，待复审 review.html）")


def cmd_review(a):
    """待复审清单：超过 STALE_DAYS 没验证过的条目。--issue 可同步到 GitHub issue。"""
    recs = load_records()
    stale = [r for r in recs if is_stale(r)]
    dep = [r for r in recs if rec_status(r) == "deprecated"]
    exp = [r for r in recs if rec_status(r) == "experimental"]
    if a.json:
        print(json.dumps({
            "stale_days": STALE_DAYS,
            "stale": [{"id": r["id"], "title": r["title"], "last_verified": last_verified(r)} for r in stale],
            "deprecated": [{"id": r["id"], "title": r["title"]} for r in dep],
            "experimental": [{"id": r["id"], "title": r["title"]} for r in exp],
        }, ensure_ascii=False, indent=2))
        return
    print(f"可能过期（>{STALE_DAYS} 天未验证）：{len(stale)} 条")
    for r in stale:
        print(f"  · {r['id']}  最后验证 {last_verified(r) or '未知'}  {r['title']}")
    print(f"已废弃：{len(dep)} 条 · 待复验：{len(exp)} 条")
    if not (a.issue and a.repo):
        return
    if not shutil.which("gh"):
        die("找不到 gh 命令，无法同步 issue")
    lines = [f"## 待复审清单（{date.today().isoformat()}）", "",
             f"距上次验证超过 {STALE_DAYS} 天的条目，重跑一遍 verify.cmd 就能续命：", ""]
    if stale:
        for r in stale:
            lines.append(f"- **{r['id']}** — {r['title']}（最后验证 {last_verified(r) or '未知'}）")
            lines.append(f"  - 续命：python3 kb.py verify {r['id']} --result worked")
    else:
        lines.append("没有过期条目 ✅")
    body = "\n".join(lines)
    found = subprocess.run(
        ["gh", "issue", "list", "--repo", a.repo, "--label", a.label, "--state", "open",
         "--limit", "1", "--json", "number,title"], capture_output=True, text=True)
    issues = json.loads(found.stdout or "[]") if found.returncode == 0 else []
    if issues:
        num = issues[0]["number"]
        subprocess.run(["gh", "issue", "edit", str(num), "--repo", a.repo, "--body", body], check=True)
        print(f"已更新 review issue #{num}")
    else:
        cmd = ["gh", "issue", "create", "--repo", a.repo, "--title", "kb: 待复审清单",
               "--body", body, "--label", a.label]
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode != 0:
            die(f"创建 review issue 失败：{p.stderr.strip()}")
        print(f"已创建 review issue：{p.stdout.strip()}")


def cmd_selftest(a):
    """官网自检：断链 / 内联脚本语法 / HTML 标签闭合。CI 发布前必跑。"""
    import re as _re
    import shutil as _shutil
    import subprocess as _subprocess
    import tempfile
    from html.parser import HTMLParser

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
            "source", "track", "wbr"}
    files = sorted(ROOT.glob("*.html")) + sorted((ROOT / "entries").glob("*.html")) + sorted((ROOT / "docs").glob("*.html"))
    problems = []

    for f in files:
        base = f.parent
        text = f.read_text(encoding="utf-8")
        text = _re.sub(r"<script[^>]*>.*?</script>", "", text, flags=_re.S)  # 跳过内联脚本里的字符串
        for href in _re.findall(r'href="([^"#][^"]*)"', text):
            if href.startswith("http") or href.startswith("mailto"):
                continue
            if not (base / href).exists():
                problems.append(f"断链 {f.relative_to(ROOT)} -> {href}")

    class P(HTMLParser):
        def __init__(self):
            super().__init__()
            self.stack = []
            self.err = []

        def handle_starttag(self, tag, attrs):
            if tag not in VOID:
                self.stack.append(tag)

        def handle_endtag(self, tag):
            if tag in VOID:
                return
            if not self.stack:
                self.err.append(f"多余的 </{tag}>")
            elif self.stack[-1] == tag:
                self.stack.pop()
            else:
                self.err.append(f"标签不匹配：期望 </{self.stack[-1]}> 收到 </{tag}>")

    for f in files:
        p = P()
        p.feed(f.read_text(encoding="utf-8"))
        if p.err or p.stack:
            problems.append(f"HTML 结构 {f.relative_to(ROOT)}: {p.err[:2]} 未闭合 {p.stack[:4]}")

    idx = ROOT / "index.html"
    if idx.exists():
        h = idx.read_text(encoding="utf-8")
        i = h.find("<script>")
        j = h.find("</script>", i)
        if i == -1 or j == -1:
            problems.append("首页内联脚本标签不完整")
        else:
            js = h[i + len("<script>"):j]
            if _shutil.which("node"):
                with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
                    tf.write(js)
                    tmp = tf.name
                p = _subprocess.run(["node", "--check", tmp], capture_output=True, text=True)
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                if p.returncode != 0:
                    problems.append("首页内联脚本语法错误：" + (p.stderr.strip().splitlines() or [""])[0])
            else:
                print("（没找到 node，跳过脚本语法检查）")

    for x in problems:
        print("  x " + x)
    print(f"自检 {len(files)} 个页面，发现 {len(problems)} 个问题")
    sys.exit(1 if problems else 0)


def main():
    ap = argparse.ArgumentParser(prog="kb.py", description="agent-kb：带环境指纹的排障知识库")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("new", help="打印空白记录模板")
    p.add_argument("--kind", choices=KINDS, default="solution")
    p.set_defaults(fn=cmd_new)

    p = sub.add_parser("add", help="校验并写入一条记录（默认读 stdin）")
    p.add_argument("-f", "--file", default="-")
    p.add_argument("--force", action="store_true")
    p.add_argument("--no-redact", action="store_true", help="跳过自动脱敏（高危凭据仍然拒收）")
    p.set_defaults(fn=cmd_add)

    p = sub.add_parser("draft", help="起草一条记录到本地 drafts/（自动脱敏，凭据拒收）")
    p.add_argument("-f", "--file", default="-")
    p.add_argument("--id")
    p.add_argument("--list", action="store_true", help="列出本地草稿")
    p.set_defaults(fn=cmd_draft)

    p = sub.add_parser("hook-context", help="SessionStart 钩子：注入起草规则")
    p.set_defaults(fn=cmd_hook_context)

    p = sub.add_parser("hook-stop", help="Stop 钩子：收尾提醒起草（默认不启用）")
    p.set_defaults(fn=cmd_hook_stop)

    p = sub.add_parser("scan", help="敏感信息检查（发布前闸门）")
    p.add_argument("file", nargs="?")
    p.add_argument("--all", action="store_true", help="扫描全部记录与已发布产物")
    p.set_defaults(fn=cmd_scan)

    p = sub.add_parser("search", help="检索")
    p.add_argument("query", nargs="*")
    p.add_argument("--env", action="append", metavar="K[=V]", help="环境指纹过滤，可重复；默认硬过滤")
    p.add_argument("--kind", choices=KINDS)
    p.add_argument("--loose", action="store_true", help="环境改为加权而不是过滤")
    p.add_argument("--any", action="store_true", help="关键词覆盖率低于 40%% 也显示")
    p.add_argument("-n", type=int, default=8)
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_search)

    p = sub.add_parser("show", help="看一条记录全文")
    p.add_argument("id")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_show)

    p = sub.add_parser("verify", help="回填复现结果")
    p.add_argument("id")
    p.add_argument("--result", choices=RESULTS, required=True)
    p.add_argument("--env", action="append", metavar="K=V")
    p.add_argument("--by")
    p.add_argument("--date")
    p.add_argument("--note")
    p.set_defaults(fn=cmd_verify)

    p = sub.add_parser("list", help="列出全部记录")
    p.add_argument("--kind", choices=KINDS)
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_list)

    p = sub.add_parser("check", help="校验全部记录")
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("site", help="生成单文件静态站点")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_site)

    p = sub.add_parser("publish", help="一次生成全部公网产物（官网页面 + 索引 + RSS）")
    p.set_defaults(fn=cmd_publish)

    p = sub.add_parser("selftest", help="官网自检（断链 / 脚本语法 / HTML 结构）")
    p.set_defaults(fn=cmd_selftest)

    p = sub.add_parser("review", help="待复审清单（超过 180 天未验证的条目）")
    p.add_argument("--json", action="store_true")
    p.add_argument("--issue", action="store_true", help="同步成 GitHub issue")
    p.add_argument("--repo")
    p.add_argument("--label", default="kb:review")
    p.set_defaults(fn=cmd_review)

    p = sub.add_parser("index", help="生成机器可读索引 index.json + llms.txt")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_index)

    p = sub.add_parser("remote", help="检索远端 index.json（别的 agent 零安装读公网库）")
    p.add_argument("query", nargs="*")
    p.add_argument("--url", required=True)
    p.add_argument("--env", action="append", metavar="K[=V]")
    p.add_argument("--kind", choices=KINDS)
    p.add_argument("--loose", action="store_true")
    p.add_argument("--any", action="store_true")
    p.add_argument("-n", type=int, default=8)
    p.add_argument("--json", action="store_true")
    p.add_argument("--cache")
    p.add_argument("--refresh", action="store_true")
    p.add_argument("--max-age", type=int, default=300)
    p.set_defaults(fn=cmd_remote)

    p = sub.add_parser("submit", help="把一条记录提交为 GitHub Issue（投稿通道）")
    p.add_argument("file")
    p.add_argument("--repo", help="owner/name；不给就只打印 issue 内容")
    p.add_argument("--label", default="kb:record")
    p.add_argument("--no-redact", action="store_true", help="跳过自动脱敏（高危凭据仍然拒收）")
    p.add_argument("--consent", action="store_true", help="确认已向用户展示内容并获得明确同意")
    p.set_defaults(fn=cmd_submit)

    p = sub.add_parser("import-issues", help="把带 kb:approved 标签的 issue 导入成记录")
    p.add_argument("--repo", required=True)
    p.add_argument("--label", default="kb:approved")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--state", choices=["open", "closed", "all"], default="open")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_import_issues)

    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
