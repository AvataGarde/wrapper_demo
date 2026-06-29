#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/LOCAL2/thz501/gatekeeper}"
cd "$PROJECT_DIR"

bash deploy/nlp3/stop_tunnel.sh
sleep 2
bash deploy/nlp3/start_tunnel.sh
sleep 3
bash deploy/nlp3/status.sh
