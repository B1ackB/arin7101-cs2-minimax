@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 网页地址：http://localhost:8765  （关闭此窗口停止）
start "" "http://localhost:8765"
where py >nul 2>nul && (py -3 -m http.server 8765) || (python -m http.server 8765)
