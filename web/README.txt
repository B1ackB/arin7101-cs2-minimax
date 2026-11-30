打开网页（任选一种）：
1. macOS：双击「启动网页.command」；Windows：双击「启动网页.bat」，浏览器会自动打开 http://localhost:8765
   （第一次运行如果提示“无法验证开发者”：右键 → 打开；端口被占用时会自动寻找可用端口；Windows 若未安装 Python 会自动直接打开离线 index.html）
2. 终端：cd 到本文件夹，运行 python -m http.server 8765（macOS/Linux 用 python3），然后在浏览器打开 http://localhost:8765，按 Ctrl+C 停止
3. 直接双击 index.html 也可以，数据都已内嵌，不需要联网（右上角支持一键 EN / 中文 切换，默认英文）

更新网页：在项目根目录运行 python analysis/run_all.py（或 python3 analysis/build_web.py）
录屏建议：浏览器宽度 ≥ 1280 像素
