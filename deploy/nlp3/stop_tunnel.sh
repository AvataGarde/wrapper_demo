#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/LOCAL2/thz501/gatekeeper}"
cd "$PROJECT_DIR"

PID_FILE="logs/cloudflared.pid"
if [ ! -f "$PID_FILE" ]; then
  echo "Cloudflared: no pid file found ($PID_FILE)"
  exit 0
fi

pid="$(cat "$PID_FILE" || true)"
if [ -n "${pid:-}" ] && kill -0 "$pid" 2>/dev/null; then
  kill "$pid"
  echo "Cloudflared: stopped PID $pid"
else
  echo "Cloudflared: PID ${pid:-unknown} was not running"
fi
rm -f "$PID_FILE"
