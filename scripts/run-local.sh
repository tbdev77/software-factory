#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

API_PORT="${API_PORT:-8088}"
WEB_PORT="${WEB_PORT:-5188}"

VENV_PYTHON="$ROOT_DIR/.venv/bin/python"
if [ ! -x "$VENV_PYTHON" ]; then
  echo "Virtual environment not found. Creating .venv and installing factory-core..."
  uv venv --python 3.12 "$ROOT_DIR/.venv" || python3 -m venv "$ROOT_DIR/.venv"
  "$ROOT_DIR/.venv/bin/pip" install -e "$ROOT_DIR/factory-core[dev]"
fi

echo "Starting Software Factory Mission Control API on http://127.0.0.1:${API_PORT} ..."
PYTHONPATH="$ROOT_DIR" "$VENV_PYTHON" -m uvicorn dashboard.api.app:app --host 127.0.0.1 --port "$API_PORT" &
API_PID=$!

cleanup() {
  echo "Shutting down Mission Control..."
  kill "$API_PID" 2>/dev/null || true
}
trap cleanup EXIT

if [ -d "$ROOT_DIR/dashboard/web/node_modules" ]; then
  echo "Starting Mission Control Web UI on http://localhost:${WEB_PORT} ..."
  cd "$ROOT_DIR/dashboard/web"
  VITE_API_URL="http://127.0.0.1:${API_PORT}" WEB_PORT="$WEB_PORT" npm run dev -- --port "$WEB_PORT"
else
  echo "Mission Control UI is served directly by FastAPI at http://127.0.0.1:${API_PORT}"
  wait "$API_PID"
fi
