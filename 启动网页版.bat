@echo off
setlocal
set "ROOT=%~dp0"
if not defined SLAY_WEB_PORT set "SLAY_WEB_PORT=8771"
set "PY=%SLAY_PYTHON%"
if not defined PY if exist "%ROOT%runtime\Runtime\Python\python.exe" set "PY=%ROOT%runtime\Runtime\Python\python.exe"
if not defined PY if exist "%ROOT%.venv\Scripts\python.exe" set "PY=%ROOT%.venv\Scripts\python.exe"
if not defined PY set "PY=python"

if not exist "%ROOT%apps\web\dist\index.html" (
  pushd "%ROOT%apps\web" || exit /b 1
  call pnpm build
  if errorlevel 1 (
    popd
    exit /b 1
  )
  popd
)

"%PY%" -X utf8 -c "import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); runpy.run_module('slay_web',run_name='__main__',alter_sys=True)" "%ROOT%server" --open-browser %*
exit /b %ERRORLEVEL%
