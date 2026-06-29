#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/LOCAL2/thz501/gatekeeper}"
cd "$PROJECT_DIR"

PGDATA="$PROJECT_DIR/db/postgres"
mkdir -p outputs/dashboard_runtime outputs/dashboard_jobs logs runtime

if [ -f "$PGDATA/PG_VERSION" ] && ! .venv/bin/pg_ctl -D "$PGDATA" status >/dev/null 2>&1; then
  .venv/bin/pg_ctl -D "$PGDATA" -l "$PROJECT_DIR/logs/postgres.log" start
fi

PID_FILE="outputs/dashboard_runtime/streamlit_8501.pid"
if [ -f "$PID_FILE" ]; then
  old_pid="$(cat "$PID_FILE" || true)"
  if [ -n "${old_pid:-}" ] && kill -0 "$old_pid" 2>/dev/null; then
    echo "Streamlit already running with PID $old_pid"
    exit 0
  fi
fi

set -a
if [ -f .env ]; then
  . ./.env
fi
set +a

nohup .venv/bin/python -m streamlit run app/Home.py \
  --server.address 0.0.0.0 \
  --server.port 8501 \
  --server.headless true \
  --browser.gatherUsageStats false \
  > outputs/dashboard_runtime/streamlit_8501.out.log \
  2> outputs/dashboard_runtime/streamlit_8501.err.log &

echo "$!" > "$PID_FILE"
echo "Started Streamlit with PID $(cat "$PID_FILE")"
