#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/LOCAL2/thz501/gatekeeper}"
cd "$PROJECT_DIR"

URL_FILE="logs/current_tunnel_url.txt"
LOG_FILE="logs/cloudflared.log"

mkdir -p logs

url=""
if [ -f "$LOG_FILE" ]; then
  url="$(grep -aEo 'https://[-a-z0-9]+\.trycloudflare\.com' "$LOG_FILE" | tail -1 || true)"
fi

if [ -n "$url" ]; then
  printf '%s\n' "$url" > "$URL_FILE"
  echo "$url"
  exit 0
fi

if [ -f "$URL_FILE" ]; then
  cat "$URL_FILE"
  exit 0
fi

echo "No Cloudflare quick-tunnel URL found yet. Run: bash deploy/nlp3/start_tunnel.sh" >&2
exit 1
