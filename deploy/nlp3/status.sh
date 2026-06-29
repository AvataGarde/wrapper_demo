#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/LOCAL2/thz501/gatekeeper}"
cd "$PROJECT_DIR"

echo "Project: $PROJECT_DIR"
echo "Host: $(hostname)"

if [ -f outputs/dashboard_runtime/streamlit_8501.pid ]; then
  pid="$(cat outputs/dashboard_runtime/streamlit_8501.pid || true)"
  echo
  echo "Streamlit owner dashboard:"
  ps -p "$pid" -o pid,etime,cmd || true
fi

if [ -f outputs/dashboard_runtime/streamlit_readonly_8502.pid ]; then
  pid="$(cat outputs/dashboard_runtime/streamlit_readonly_8502.pid || true)"
  echo
  echo "Streamlit read-only dashboard:"
  ps -p "$pid" -o pid,etime,cmd || true
fi

if [ -f logs/cloudflared.pid ]; then
  pid="$(cat logs/cloudflared.pid || true)"
  echo
  echo "Cloudflared:"
  ps -p "$pid" -o pid,etime,cmd || true
  echo "Current public quick-tunnel URL:"
  bash deploy/nlp3/current_tunnel_url.sh || true
fi

echo
echo "PostgreSQL:"
.venv/bin/pg_ctl -D db/postgres status || true

echo
echo "Owner Streamlit health:"
curl -sS --max-time 10 http://127.0.0.1:8501/_stcore/health || true

echo
echo "Read-only Streamlit health:"
curl -sS --max-time 10 http://127.0.0.1:8502/_stcore/health || true

echo
echo "Database table count:"
.venv/bin/psql -h 127.0.0.1 -p 55432 -d gatekeeper \
  -tAc "select count(table_name) from information_schema.tables where table_schema='public';" || true
