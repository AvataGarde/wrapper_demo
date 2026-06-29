#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/LOCAL2/thz501/gatekeeper}"
TUNNEL_URL="${TUNNEL_URL:-http://127.0.0.1:8502}"
cd "$PROJECT_DIR"

mkdir -p bin logs

if [ ! -x bin/cloudflared ]; then
  curl -L --fail --connect-timeout 30 --max-time 180 \
    -o bin/cloudflared \
    https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64
  chmod +x bin/cloudflared
fi

PID_FILE="logs/cloudflared.pid"
URL_FILE="logs/current_tunnel_url.txt"
if [ -f "$PID_FILE" ]; then
  old_pid="$(cat "$PID_FILE" || true)"
  if [ -n "${old_pid:-}" ] && kill -0 "$old_pid" 2>/dev/null; then
    echo "cloudflared already running with PID $old_pid"
    echo "Current public quick-tunnel URL:"
    bash deploy/nlp3/current_tunnel_url.sh || true
    exit 0
  fi
fi

nohup bin/cloudflared tunnel \
  --url "$TUNNEL_URL" \
  --protocol http2 \
  --no-autoupdate \
  > logs/cloudflared.log \
  2>&1 &

echo "$!" > "$PID_FILE"
echo "Started cloudflared with PID $(cat "$PID_FILE") -> $TUNNEL_URL"
sleep 8
url="$(bash deploy/nlp3/current_tunnel_url.sh || true)"
if [ -n "$url" ]; then
  printf '%s\n' "$url" > "$URL_FILE"
  echo
  echo "Current public quick-tunnel URL:"
  echo "$url"
  echo
  echo "Saved to: $URL_FILE"
  if [ "${TUNNEL_NOTIFY:-1}" != "0" ]; then
    bash deploy/nlp3/notify_tunnel_url.sh --force || echo "Warning: tunnel URL email notification failed; see logs/tunnel_notifications.log"
  fi
fi
