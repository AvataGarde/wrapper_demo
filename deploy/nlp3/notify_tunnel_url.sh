#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/LOCAL2/thz501/gatekeeper}"
DEFAULT_RECIPIENTS="Georgia.Jenkins@liverpool.ac.uk thz501@liverpool.ac.uk"
RECIPIENTS_RAW="${TUNNEL_NOTIFY_EMAILS:-${TUNNEL_NOTIFY_EMAIL:-$DEFAULT_RECIPIENTS}}"
FORCE="0"

if [ "${1:-}" = "--force" ]; then
  FORCE="1"
fi

cd "$PROJECT_DIR"
mkdir -p logs

URL="$(bash deploy/nlp3/current_tunnel_url.sh)"
LAST_FILE="logs/last_notified_tunnel_url.txt"
LOG_FILE="logs/tunnel_notifications.log"
STAMP="$(date -Iseconds)"
read -r -a RECIPIENTS <<< "$RECIPIENTS_RAW"
RECIPIENT_LIST="$(IFS=', '; echo "${RECIPIENTS[*]}")"

if [ "$FORCE" != "1" ] && [ -f "$LAST_FILE" ] && [ "$(cat "$LAST_FILE" || true)" = "$URL" ]; then
  echo "Tunnel URL already notified: $URL"
  exit 0
fi

SUBJECT="Gatekeeper dashboard link"
BODY="$(cat <<EOF
Dear Georgia,

The Gatekeeper dashboard is currently available here:

$URL

This is the public review link for the dashboard. The link is provided through a temporary tunnel, so it may change if the tunnel restarts. When that happens, this system should send a fresh email with the newest link.

If the link above stops working, please use the latest email with the subject "Gatekeeper dashboard link", or contact Tianhui and he can restart/check the tunnel.

Best wishes,

Tianhui

--
Sent automatically from the Gatekeeper dashboard server.
EOF
)"

send_with_mail() {
  printf '%s\n' "$BODY" | mail -s "$SUBJECT" "${RECIPIENTS[@]}"
}

send_with_sendmail() {
  {
    printf 'To: %s\n' "$RECIPIENT_LIST"
    printf 'Subject: %s\n' "$SUBJECT"
    printf 'Content-Type: text/plain; charset=UTF-8\n'
    printf '\n'
    printf '%s\n' "$BODY"
  } | sendmail -t
}

if command -v mail >/dev/null 2>&1; then
  send_with_mail
elif command -v sendmail >/dev/null 2>&1; then
  send_with_sendmail
else
  echo "No mail or sendmail command found; cannot send tunnel URL email." >&2
  exit 1
fi

printf '%s\n' "$URL" > "$LAST_FILE"
printf '%s recipients="%s" url=%s\n' "$STAMP" "$RECIPIENT_LIST" "$URL" >> "$LOG_FILE"
echo "Sent tunnel URL notification to $RECIPIENT_LIST: $URL"
