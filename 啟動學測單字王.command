#!/bin/zsh
cd "$(dirname "$0")"
PORT=8765
echo "正在啟動 學測英文單字片語王 (http://localhost:$PORT) ..."
(sleep 1 && open "http://localhost:$PORT") &
python3 server.py
