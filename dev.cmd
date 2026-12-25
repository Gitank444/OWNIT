@echo off
rem Development: API with reload on 8321, web app with hot reload on 5173.
setlocal
cd /d "%~dp0"
set "PYTHONPATH=%~dp0backend"
set "OWNIT_DEV_ORIGIN=http://127.0.0.1:5173"
start "OwnIt API" ".venv\Scripts\python.exe" -m uvicorn ownit.api.app:create_app --factory --reload --reload-dir backend\ownit --host 127.0.0.1 --port 8321
cd frontend
call npm run dev
