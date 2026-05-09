#!/bin/bash
# Claude Code GUI server starter
# - 既に動いていれば何もしない (idempotent)
# - 起動済みなら exit 0

set -e

PORT=${CLAUDE_CODE_GUI_PORT:-8766}
PLUGIN_ROOT="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
SERVER_PY="$PLUGIN_ROOT/server/server.py"

# 既存プロセスチェック
if curl -sf "http://127.0.0.1:$PORT/pages" > /dev/null 2>&1; then
  echo "[claude-code-gui] server already running on port $PORT" >&2
  exit 0
fi

# Python 確認
if ! command -v python3 > /dev/null 2>&1; then
  echo "[claude-code-gui] ERROR: python3 not found. Install Python 3.7+" >&2
  exit 1
fi

# データディレクトリ
DATA_DIR="${CLAUDE_CODE_GUI_DATA:-$HOME/.claude-code-gui}"
mkdir -p "$DATA_DIR"

# バックグラウンド起動
nohup env CLAUDE_CODE_GUI_DATA="$DATA_DIR" CLAUDE_CODE_GUI_PORT="$PORT" \
  python3 "$SERVER_PY" \
  > "$DATA_DIR/server.log" 2>&1 &
disown

echo "[claude-code-gui] server started on http://127.0.0.1:$PORT (data: $DATA_DIR)" >&2
echo "[claude-code-gui] open http://127.0.0.1:$PORT/canvas.html in browser" >&2
exit 0
