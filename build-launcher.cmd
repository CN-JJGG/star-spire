@echo off
setlocal
pushd "%~dp0" || exit /b 1
call pnpm --dir apps/web build
if not errorlevel 1 dotnet publish apps/host/Launcher.csproj -c Release -r win-x64 --self-contained false -p:RepositoryLauncher=true -t:Rebuild,Publish
set "STATUS=%ERRORLEVEL%"
popd
exit /b %STATUS%
