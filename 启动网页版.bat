@echo off
rem ============================================================
rem  star-spire 网页启动器（开发用）
rem
rem  双击运行：起后端 + 自动开浏览器；关掉这个窗口 = 结束后端与全部子进程。
rem  可选参数：--fixtures （离线回放，不需要游戏运行时）
rem
rem  前端产物用 apps\web\dist；改了前端先：
rem      cd apps\web ^&^& pnpm build
rem ============================================================
setlocal

set "ROOT=%~dp0"
set "PORT=8770"
set "SLAY_PORTABLE_ROOT=%ROOT%runtime"
set "SC2PATH=D:\Game\BLZ\StarCraft II"
cd /d "%ROOT%server"

rem 找一个能跑服务端的 Python（系统 3.11+；打包解释器没有 aiohttp，不能用来起服务）
set "PY="
for %%P in (python.exe py.exe) do (
  if not defined PY (
    where %%P >nul 2>&1 && set "PY=%%P"
  )
)
if not defined PY (
  echo [ERROR] 找不到 Python。请安装 Python 3.11+ 并加入 PATH。
  pause
  exit /b 1
)

rem 前端产物检查（没有就先构建，避免打开白屏）
if not exist "%ROOT%apps\web\dist\index.html" (
  echo [WARN] 没有前端产物，先执行 pnpm build...
  pushd "%ROOT%apps\web"
  call pnpm build || (echo [ERROR] 前端构建失败 & popd & pause & exit /b 1)
  popd
)

echo.
echo   star-spire  ^|  http://127.0.0.1:%PORT%/
echo   关掉这个窗口即可结束服务（子进程会一起结束）。
echo.

rem 服务起来后延迟开浏览器（不在服务端进程里做窗口操作）
start "" /b cmd /c "timeout /t 3 >nul & start "" http://127.0.0.1:%PORT%/"

rem 前台运行：关窗口 = 结束进程；子进程由 Windows 作业对象一并回收
%PY% -X utf8 -m slay_web --port %PORT% %*

echo.
echo 服务已退出。
if not "%ERRORLEVEL%"=="0" pause
endlocal
