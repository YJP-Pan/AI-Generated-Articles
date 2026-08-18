#!/usr/bin/env bash
# 同時啟動前後端，並綁到所有介面讓內網其他機器連得進來。
# Ctrl-C 會一起關掉。
set -euo pipefail
cd "$(dirname "$0")"

IP=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || echo "")

backend/.venv/bin/python -m uvicorn app.main:app \
  --app-dir backend --host 0.0.0.0 --port 8000 &
BACK=$!

(cd frontend && npx vite --host 0.0.0.0 --port 5173) &
FRONT=$!

trap 'kill $BACK $FRONT 2>/dev/null || true' EXIT INT TERM

HOSTNAME_LOCAL=$(scutil --get LocalHostName 2>/dev/null || echo "")

sleep 4
echo
echo "  本機          http://localhost:5173"
[ -n "$IP" ] && echo "  內網（IP）     http://$IP:5173"
[ -n "$HOSTNAME_LOCAL" ] && echo "  內網（名稱）   http://$HOSTNAME_LOCAL.local:5173"
echo
echo "  其他機器連不到時，先在那台機器上執行："
[ -n "$IP" ] && echo "    curl -v http://$IP:5173"
echo
wait
