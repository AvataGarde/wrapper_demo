#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/LOCAL2/thz501/gatekeeper}"
PORT="${PORT:-8502}"
ADDRESS="${ADDRESS:-127.0.0.1}"
cd "$PROJECT_DIR"

mkdir -p outputs/dashboard_runtime logs runtime

PID_FILE="outputs/dashboard_runtime/streamlit_readonly_${PORT}.pid"
if [ -f "$PID_FILE" ]; then
  old_pid="$(cat "$PID_FILE" || true)"
  if [ -n "${old_pid:-}" ] && kill -0 "$old_pid" 2>/dev/null; then
    echo "Read-only Streamlit already running with PID $old_pid on port $PORT"
    exit 0
  fi
fi

set -a
if [ -f .env ]; then
  . ./.env
fi
LLM_AUDIT_DASHBOARD_READ_ONLY=1
set +a

nohup .venv/bin/python -m streamlit run app/Home.py \
  --server.address "$ADDRESS" \
  --server.port "$PORT" \
  --server.headless true \
  --browser.gatherUsageStats false \
  > "outputs/dashboard_runtime/streamlit_readonly_${PORT}.out.log" \
  2> "outputs/dashboard_runtime/streamlit_readonly_${PORT}.err.log" &

echo "$!" > "$PID_FILE"
echo "Started read-only Streamlit with PID $(cat "$PID_FILE") on $ADDRESS:$PORT"
