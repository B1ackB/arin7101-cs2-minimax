#!/bin/bash
cd "$(dirname "$0")"
PORT=8765
while lsof -i :$PORT >/dev/null 2>&1; do PORT=$((PORT+1)); done
(sleep 1; open "http://localhost:$PORT") &
echo "网页地址：http://localhost:$PORT  （关闭此窗口或按 Ctrl+C 停止）"
python3 -m http.server $PORT
