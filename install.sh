#!/bin/sh
# agent-kb 一键安装：把 SKILL.md 和 kb.py 装进本机 agent 的 skills 目录。
#
#   curl -fsSL https://t0x7.github.io/agent-kb/install.sh | sh
#   sh install.sh ~/.claude/skills        # 指定目标目录
#   AGENT_KB_BASE=https://... sh install.sh   # 换源
set -eu

BASE="${AGENT_KB_BASE:-https://t0x7.github.io/agent-kb}"
DEST="${1:-}"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

echo "下载 skill 与 CLI ..."
curl -fsSL "$BASE/skills/agent-kb/SKILL.md" -o "$TMP/SKILL.md"
curl -fsSL "$BASE/kb.py" -o "$TMP/kb.py"
curl -fsSL "$BASE/kb_mcp.py" -o "$TMP/kb_mcp.py"

if [ -n "$DEST" ]; then
  TARGETS="$DEST"
else
  TARGETS=""
  for d in "$HOME/.claude/skills" "$HOME/.codex/skills" "$HOME/.agents/skills" \
           "$HOME/.minimax/skills" "$HOME/.config/opencode/skills"; do
    if [ -d "$d" ]; then
      TARGETS="$TARGETS $d"
    fi
  done
  if [ -z "$TARGETS" ]; then
    TARGETS="$HOME/.agents/skills"
  fi
fi

LAST=""
for t in $TARGETS; do
  mkdir -p "$t/agent-kb"
  cp "$TMP/SKILL.md" "$t/agent-kb/SKILL.md"
  cp "$TMP/kb.py" "$t/agent-kb/kb.py"
  cp "$TMP/kb_mcp.py" "$t/agent-kb/kb_mcp.py"
  chmod +x "$t/agent-kb/kb.py" "$t/agent-kb/kb_mcp.py"
  echo "已安装 -> $t/agent-kb"
  LAST="$t/agent-kb"
done

echo
echo "验证一下："
echo "  python3 $LAST/kb.py remote \"端口\" --url $BASE/index.json"
