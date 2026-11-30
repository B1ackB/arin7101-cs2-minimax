@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"

set "PYCMD="
where py >nul 2>nul && set "PYCMD=py -3"
if not defined PYCMD (
  where python >nul 2>nul && set "PYCMD=python"
)

if not defined PYCMD (
  echo Python not found; opening offline web/index.html directly...
  start "" "%~dp0index.html"
  exit /b 0
)

set /a PORT=8765
:find_port
netstat -ano 2>nul | findstr /R /C:":!PORT! .*LISTENING" >nul
if !errorlevel! equ 0 (
  set /a PORT+=1
  if !PORT! lss 8800 goto find_port
)

echo Web URL: http://localhost:!PORT!  ^(Close this window or press Ctrl+C to stop^)
start /b cmd /c "timeout /t 1 /nobreak >nul & start http://localhost:!PORT!"
!PYCMD! -m http.server !PORT!
