#!/bin/bash
# Claude Code GUI server starter
# - 既に動いていれば cwd を /repos に登録するだけ (idempotent)
# - 起動済みなら exit 0

set -e

PORT=${CLAUDE_CODE_GUI_PORT:-8766}
PLUGIN_ROOT="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
SERVER_PY="$PLUGIN_ROOT/server/server.py"
LAUNCH_CWD="$PWD"

# 既存プロセスチェック → 起動中なら cwd を repo 登録だけして終わる
# (active 切替は Claude が canvas を実際に使う時に自分で行う / SKILL.md 参照)
if curl -sf "http://127.0.0.1:$PORT/pages" > /dev/null 2>&1; then
  echo "[claude-code-gui] server already running on port $PORT" >&2
  if [ -n "$LAUNCH_CWD" ] && [ "$LAUNCH_CWD" != "/" ]; then
    curl -sf -X POST "http://127.0.0.1:$PORT/repos" \
      -H "Content-Type: application/json" \
      -d "{\"path\": \"$LAUNCH_CWD\", \"set_active_if_unset\": true}" \
      > /dev/null 2>&1 \
      && echo "[claude-code-gui] registered repo: $LAUNCH_CWD" >&2 \
      || echo "[claude-code-gui] repo register skipped (server too old?)" >&2
  fi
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

# バックグラウンド起動 (cwd を env 経由で server に伝える)
nohup env CLAUDE_CODE_GUI_DATA="$DATA_DIR" CLAUDE_CODE_GUI_PORT="$PORT" \
  CLAUDE_CODE_GUI_LAUNCH_CWD="$LAUNCH_CWD" \
  python3 "$SERVER_PY" \
  > "$DATA_DIR/server.log" 2>&1 &
disown

echo "[claude-code-gui] server started on http://127.0.0.1:$PORT (data: $DATA_DIR)" >&2
echo "[claude-code-gui] active repo: $LAUNCH_CWD" >&2
echo "[claude-code-gui] open http://127.0.0.1:$PORT/canvas.html in browser" >&2
exit 0
