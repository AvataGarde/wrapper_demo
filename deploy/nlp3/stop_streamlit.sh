#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/LOCAL2/thz501/gatekeeper}"
cd "$PROJECT_DIR"

stop_pid_file() {
  local label="$1"
  local pid_file="$2"
  if [ ! -f "$pid_file" ]; then
    echo "$label: no pid file found ($pid_file)"
    return 0
  fi
  local pid
  pid="$(cat "$pid_file" || true)"
  if [ -z "${pid:-}" ]; then
    echo "$label: empty pid file, removing"
    rm -f "$pid_file"
    return 0
  fi
  if kill -0 "$pid" 2>/dev/null; then
    kill "$pid"
    echo "$label: stopped PID $pid"
  else
    echo "$label: PID $pid was not running"
  fi
  rm -f "$pid_file"
}

stop_pid_file "Owner Streamlit" "outputs/dashboard_runtime/streamlit_8501.pid"
stop_pid_file "Read-only Streamlit" "outputs/dashboard_runtime/streamlit_readonly_8502.pid"
