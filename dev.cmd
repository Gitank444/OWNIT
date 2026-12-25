@echo off
rem Development: API with reload on 8321 (or OWNIT_PORT), web app with hot reload on 5173.
setlocal
cd /d "%~dp0"
set "PYTHONPATH=%~dp0backend"
if not defined OWNIT_PORT set "OWNIT_PORT=8321"
if not exist ".venv\.ownit-ready" (
  echo Run start.cmd once first. It installs what is needed.
  exit /b 1
)
set "OWNIT_DEV_ORIGIN=http://127.0.0.1:5173"
start "OwnIt API" ".venv\Scripts\python.exe" -m uvicorn ownit.api.app:create_app --factory --reload --reload-dir backend\ownit --host 127.0.0.1 --port %OWNIT_PORT%
cd frontend
call npm run dev
