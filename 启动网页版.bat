@echo off
rem ============================================================
rem  star-spire web launcher (dev)
rem  double-click: starts backend, opens browser.
rem  closing this window ends the backend and its children.
rem  optional: --fixtures  (offline replay, no game runtime needed)
rem ============================================================
setlocal

set "ROOT=%~dp0"
if not defined SLAY_WEB_PORT set "SLAY_WEB_PORT=8771"
set "PORT=%SLAY_WEB_PORT%"
set "SLAY_PORTABLE_ROOT=%ROOT%runtime"
if not defined SC2PATH for %%I in ("%ROOT%..") do set "SC2PATH=%%~fI"
cd /d "%ROOT%server"

set "PY="
if exist "%ROOT%.venv\Scripts\python.exe" set "PY=%ROOT%.venv\Scripts\python.exe"
if not defined PY where python.exe >nul 2>&1 && set "PY=python.exe"
if not defined PY (
  where py.exe >nul 2>&1 && set "PY=py.exe"
)
if not defined PY (
  echo [ERROR] Python not found in PATH. Install Python 3.11+ first.
  pause
  exit /b 1
)

if not exist "%ROOT%apps\web\dist\index.html" (
  echo [WARN] frontend build missing, running pnpm build...
  pushd "%ROOT%apps\web"
  call pnpm build
  if errorlevel 1 (
    echo [ERROR] frontend build failed.
    popd
    pause
    exit /b 1
  )
  popd
)

echo.
echo   star-spire  http://127.0.0.1:%PORT%/
echo   close this window to stop the server (children are killed too).
echo.

start "" /b cmd /c "timeout /t 3 >nul & start "" http://127.0.0.1:%PORT%/"

"%PY%" -X utf8 -m slay_web --port %PORT% %*

echo.
echo server exited.
if not "%ERRORLEVEL%"=="0" pause
endlocal
