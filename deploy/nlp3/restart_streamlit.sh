#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/LOCAL2/thz501/gatekeeper}"
cd "$PROJECT_DIR"

bash deploy/nlp3/stop_streamlit.sh
sleep 2
bash deploy/nlp3/start_dashboard.sh
bash deploy/nlp3/start_readonly_dashboard.sh
sleep 8
bash deploy/nlp3/status.sh
