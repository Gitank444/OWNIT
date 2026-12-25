@echo off
rem Starts OwnIt. The first run also installs what it needs (a few minutes).
rem Options:  --rebuild     reinstall and rebuild everything
rem           --no-browser  do not open a browser tab
setlocal
cd /d "%~dp0"
set "APPARGS="
:args
if "%~1"=="" goto ready
if /i "%~1"=="--rebuild" (
  if exist ".venv\.ownit-ready" del ".venv\.ownit-ready"
  if exist "frontend\dist\index.html" del "frontend\dist\index.html"
) else (
  set "APPARGS=%APPARGS% %1"
)
shift
goto args
:ready
if not exist ".venv\Scripts\python.exe" (
  echo Creating the Python 3.12 environment...
  py -3.12 -m venv .venv || goto nopython
)
if not exist ".venv\.ownit-ready" (
  echo Installing Python packages...
  ".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r backend\requirements.txt || goto failed
  echo ready> ".venv\.ownit-ready"
)
if not exist "frontend\dist\index.html" (
  echo Building the web app...
  pushd frontend
  call npm ci --no-audit --no-fund || goto failed
  call npm run build || goto failed
  popd
)
set "PYTHONPATH=%~dp0backend"
".venv\Scripts\python.exe" -m ownit%APPARGS%
exit /b %errorlevel%
:nopython
echo Python 3.12 was not found. Install it from https://www.python.org/downloads/ and try again.
exit /b 1
:failed
echo Setup failed. Read the message above, fix it, and run start.cmd again.
exit /b 1
