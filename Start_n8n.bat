@echo off
setlocal
cd /d "%~dp0"
where npx.cmd >nul 2>&1
if errorlevel 1 (
  echo Install Node.js 24 from nodejs.org, then reopen this file.
  pause
  exit /b 1
)
echo Use this launcher on a new local setup. If n8n is running already, use that instance instead.
echo The first run downloads n8n through npm and may ask for confirmation.
echo Open http://localhost:5678 when ready. Keep this window open.
set "N8N_LISTEN_ADDRESS=127.0.0.1"
set "GENERIC_TIMEZONE=Asia/Karachi"
set "N8N_DIAGNOSTICS_ENABLED=false"
call npx.cmd n8n@2.50.16
pause
