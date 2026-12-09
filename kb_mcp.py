#!/usr/bin/env python3
"""agent-kb 的 MCP server（stdio，JSON-RPC 2.0，零依赖）。

暴露 4 个工具：
  kb_search  检索（环境指纹硬过滤，优先远端公网库）
  kb_get     取一条记录全文
  kb_scan    对一条记录做敏感信息检查（自动脱敏 + 凭据拒收）
  kb_submit  准备投稿；只有在用户明确同意（consent=true）且给了 repo 才会真的开 issue

环境变量：
  AGENT_KB_INDEX  远端索引地址，默认 https://t0x7.github.io/agent-kb/index.json
  AGENT_KB_DIR    本地记录目录（存在则优先用本地），默认为脚本同级 records/
  AGENT_KB_CACHE  远端缓存目录，默认 ~/.cache/agent-kb
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

try:
    import kb  # 同目录的 CLI，共享分词/打分/校验/脱敏逻辑
except Exception as e:  # noqa: BLE001
    print(f"agent-kb MCP: 找不到同目录的 kb.py（{e}）", file=sys.stderr)
    sys.exit(1)

DEFAULT_INDEX = "https://t0x7.github.io/agent-kb/index.json"
INDEX_URL = os.environ.get("AGENT_KB_INDEX", DEFAULT_INDEX)
LOCAL_DIR = Path(os.environ.get("AGENT_KB_DIR", str(HERE / "records")))
CACHE_DIR = Path(os.environ.get("AGENT_KB_CACHE", str(Path.home() / ".cache" / "agent-kb")))
CACHE_MAX_AGE = 300

SERVER_INFO = {"name": "agent-kb", "version": "1.0.0"}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


# ---------- 数据源 ----------

def local_records():
    if LOCAL_DIR.is_dir():
        recs = []
        for p in sorted(LOCAL_DIR.glob("*.json")):
            try:
                recs.append(json.loads(p.read_text(encoding="utf-8")))
            except Exception as e:  # noqa: BLE001
                log(f"跳过 {p.name}: {e}")
        if recs:
            return recs
    return None


def remote_records(refresh=False):
    cache = CACHE_DIR / "index.json"
    raw = None
    if not refresh and cache.exists() and (time.time() - cache.stat().st_mtime) < CACHE_MAX_AGE:
        try:
            raw = cache.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            raw = None
    if raw is None:
        import urllib.request
        with urllib.request.urlopen(INDEX_URL, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cache.write_text(raw, encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    data = json.loads(raw)
    return data.get("records") if isinstance(data, dict) else data


def all_records(refresh=False):
    recs = local_records()
    if recs:
        return recs, "local"
    return remote_records(refresh), "remote"


# ---------- 工具实现 ----------

def ns(**kw):
    base = dict(query=[], env=[], kind=None, loose=False, any=False, n=8, json=False)
    base.update(kw)
    return types.SimpleNamespace(**base)


def normalize_env(env):
    out = []
    if isinstance(env, dict):
        for k, v in env.items():
            out.append(f"{k}={v}" if v is not None else str(k))
    elif isinstance(env, list):
        for x in env:
            if isinstance(x, str):
                out.append(x)
            elif isinstance(x, dict):
                for k, v in x.items():
                    out.append(f"{k}={v}" if v is not None else str(k))
    return out


def tool_search(args):
    query = args.get("query") or []
    if isinstance(query, str):
        query = [query]
    a = ns(query=query, env=normalize_env(args.get("env")), kind=args.get("kind"),
           loose=bool(args.get("loose")), any=bool(args.get("any")),
           n=int(args.get("limit", 8)), json=True)
    recs, source = all_records(bool(args.get("refresh")))
    rows = kb.search_rows(recs, a)
    out = []
    for score, rec, matched in rows:
        b = kb.brief(rec)
        b["score"] = round(score, 2)
        b["matched"] = sorted(matched)
        b["goal"] = rec.get("goal")
        out.append(b)
    return {"source": source, "index": INDEX_URL, "count": len(out), "results": out,
            "hint": "先看 kind=dead-end 的结果，能省掉已证伪的尝试；--env 是硬过滤"}


def tool_get(args):
    rid = args.get("id") or ""
    recs, source = all_records(bool(args.get("refresh")))
    for rec in recs:
        if rec.get("id") == rid:
            return {"source": source, "record": rec}
    return {"error": f"没有这条记录：{rid}"}


def tool_scan(args):
    rec = args.get("record")
    if rec is None:
        path = args.get("path")
        if not path:
            return {"error": "给 record 或 path"}
        rec = json.loads(Path(path).read_text(encoding="utf-8"))
    clean, findings, highs = kb.sanitize_record(rec)
    return {
        "findings": [{"rule": n, "severity": "medium", "path": p, "count": c} for n, p, c in findings],
        "high_risk": [{"rule": n, "path": p} for n, p in highs],
        "redacted": clean,
        "verdict": "拒收（凭据类必须人工处理）" if highs else ("已脱敏" if findings else "干净"),
    }


def tool_submit(args):
    rec = args.get("record")
    if not isinstance(rec, dict):
        return {"error": "record 必须是对象"}
    repo = args.get("repo")
    consent = bool(args.get("consent"))
    clean, findings, highs = kb.sanitize_record(rec)
    if highs:
        return {"verdict": "拒收",
                "high_risk": [{"rule": n, "path": p} for n, p in highs],
                "message": "含凭据类敏感信息，必须先人工处理，不能投稿。"}
    errs = kb.validate(clean)
    if errs:
        return {"verdict": "校验不通过", "errors": errs}
    title = f"[kb:{clean.get('kind')}] {clean.get('title')}"
    body = kb.issue_body(clean)
    if not consent:
        return {"verdict": "待用户确认",
                "title": title, "body": body,
                "redacted": findings,
                "message": "这是公开投稿。必须先把它展示给用户、拿到明确同意，再带 consent=true 调用。"}
    if not repo:
        return {"verdict": "缺少 repo", "title": title, "body": body,
                "message": "consent=true 但没给 repo，无法创建 issue。"}
    import shutil
    if not shutil.which("gh"):
        return {"verdict": "缺少 gh", "title": title, "body": body,
                "message": "没找到 gh 命令，无法自动创建 issue；可让用户手动粘贴 body。"}
    cmd = ["gh", "issue", "create", "--repo", repo, "--title", title, "--body", body,
           "--label", args.get("label", "kb:record")]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        return {"verdict": "失败", "error": p.stderr.strip(), "title": title}
    return {"verdict": "已投稿", "issue_url": p.stdout.strip(), "title": title,
            "redacted": findings}


TOOLS = [
    {
        "name": "kb_search",
        "description": "在 agent-kb 排障知识库里检索。env 是环境指纹硬过滤（如 device=tv-box、os=android-7.1.1）；kind=dead-end 查的是「此路不通」的记录，先查它能省掉已证伪的尝试。返回含 goal（原始需求）、title、env、验证计数的列表。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "array", "items": {"type": "string"}, "description": "关键词，中英文都行"},
                "env": {"type": "array", "items": {"type": "string"}, "description": "环境指纹，形如 k=v，可多个"},
                "kind": {"enum": ["solution", "dead-end"]},
                "limit": {"type": "integer", "default": 8},
                "loose": {"type": "boolean", "description": "把 env 过滤改成加权"},
                "any": {"type": "boolean", "description": "放宽关键词覆盖率门槛"},
                "refresh": {"type": "boolean", "description": "强制刷新远端索引缓存"}
            }
        }
    },
    {
        "name": "kb_get",
        "description": "按 id 取一条记录的全文：需求 goal、触发、步骤、复现判据、适用/不适用条件、失败尝试、验证记录。",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string"}, "refresh": {"type": "boolean"}},
            "required": ["id"]
        }
    },
    {
        "name": "kb_scan",
        "description": "对一条记录做敏感信息检查：MAC/IP/邮箱/本机路径自动脱敏，私钥与凭据直接拒收。公开发布前必跑。",
        "inputSchema": {
            "type": "object",
            "properties": {"record": {"type": "object"}, "path": {"type": "string"}}
        }
    },
    {
        "name": "kb_submit",
        "description": "准备把一条记录投稿到 agent-kb（公开 GitHub issue）。不传 consent=true 时只返回待发布内容，必须先展示给用户并拿到明确同意；consent=true 且给了 repo 才会真的创建 issue。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "record": {"type": "object"},
                "repo": {"type": "string", "description": "owner/name，例如 T0x7/agent-kb"},
                "consent": {"type": "boolean", "description": "确认已向用户展示内容并获得明确同意"},
                "label": {"type": "string", "default": "kb:record"}
            },
            "required": ["record"]
        }
    },
]


def call_tool(name, args):
    if name == "kb_search":
        return tool_search(args)
    if name == "kb_get":
        return tool_get(args)
    if name == "kb_scan":
        return tool_scan(args)
    if name == "kb_submit":
        return tool_submit(args)
    raise KeyError(name)


# ---------- JSON-RPC / MCP 循环 ----------

def send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def ok(req_id, result):
    send({"jsonrpc": "2.0", "id": req_id, "result": result})


def fail(req_id, code, message):
    send({"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}})


def handle(req):
    method = req.get("method")
    rid = req.get("id")
    params = req.get("params") or {}
    if method == "initialize":
        ok(rid, {
            "protocolVersion": params.get("protocolVersion", "2025-06-18"),
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
            "instructions": "排障前先用 kb_search 查环境指纹匹配的记录（含 dead-end），做完用 kb_get/kb_submit 回填；kb_submit 必须先拿用户同意。"
        })
        return
    if method in ("notifications/initialized", "notifications/cancelled"):
        return
    if method == "ping":
        ok(rid, {})
        return
    if method == "tools/list":
        ok(rid, {"tools": TOOLS})
        return
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            data = call_tool(name, args)
            text = json.dumps(data, ensure_ascii=False, indent=2)
            is_err = bool(data.get("error"))
            ok(rid, {"content": [{"type": "text", "text": text}], "isError": is_err})
        except KeyError:
            fail(rid, -32602, f"没有这个工具：{name}")
        except Exception as e:  # noqa: BLE001
            fail(rid, -32603, f"工具执行失败：{e}")
        return
    if rid is not None:
        fail(rid, -32601, f"不支持的方法：{method}")


def main():
    log(f"agent-kb MCP server 启动：index={INDEX_URL} local={LOCAL_DIR}")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception as e:  # noqa: BLE001
            log(f"解析失败：{e}")
            continue
        try:
            handle(req)
        except Exception as e:  # noqa: BLE001
            if req.get("id") is not None:
                fail(req.get("id"), -32603, str(e))


if __name__ == "__main__":
    main()
