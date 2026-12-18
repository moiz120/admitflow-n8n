@echo off
setlocal
cd /d "%~dp0"
echo Starting Fieldnote on http://127.0.0.1:8765
echo Keep this window open. Press Ctrl+C to stop.
py -3 -c "import sys;sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 (
  py -3 backend\desk.py
  goto done
)
python -c "import sys;sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 (
  python backend\desk.py
  goto done
)
echo Install Python 3.9 or newer from python.org and try again.
:done
pause
