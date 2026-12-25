#!/bin/bash
set -euo pipefail
APP_DIR="$1"
APP_ID="$2"
SOCK="/tmp/${APP_ID}-test.sock"
DATA="/tmp/${APP_ID}-test-data"
rm -rf "$DATA"
rm -f "$SOCK"

SOCKET_PATH="$SOCK" DATA_DIR="$DATA" AUTH_DISABLED=1 /usr/bin/python3 "$APP_DIR/bin/gateway_server.py" --app "$APP_ID" --adapter wekan &
PID=$!
sleep 1

echo "== health"
curl -s --unix-socket "$SOCK" "http://localhost/api/health"
echo
echo "== config"
curl -s --unix-socket "$SOCK" -X POST "http://localhost/api/config" -H 'Content-Type: application/json' -d '{"upstream":"https://example.com"}'
echo
echo "== status"
curl -s --unix-socket "$SOCK" "http://localhost/api/status"
echo
echo "== webhook"
curl -s --unix-socket "$SOCK" -X POST "http://localhost/api/webhook" -H 'Content-Type: application/json' -d '{"event":"cardMoved","board":"demo","card":"c1","user":"awa"}'
echo
echo "== audit"
curl -s --unix-socket "$SOCK" "http://localhost/api/audit?limit=5"
echo
kill $PID 2>/dev/null || true
wait $PID 2>/dev/null || true
