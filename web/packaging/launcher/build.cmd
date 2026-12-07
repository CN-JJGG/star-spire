@echo off
rem Build the tiny launcher. Prefer MSVC (smallest), fall back to MinGW gcc.
setlocal
cd /d "%~dp0"
rem 产物直接落在仓库根（本目录是 web/packaging/launcher，向上三级）
set OUT=..\..\..\SlayLauncher.exe
where cl >nul 2>nul
if not errorlevel 1 goto msvc
if exist "%ProgramFiles%\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" call "%ProgramFiles%\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
where cl >nul 2>nul
if errorlevel 1 goto mingw
:msvc
rc /nologo /fo launcher.res launcher.rc
if errorlevel 1 exit /b 1
cl /nologo /utf-8 /O2 /MT /GS- /W3 /DUNICODE /D_UNICODE /D_CRT_SECURE_NO_WARNINGS /subsystem:windows main.c launcher.res /Fe:%OUT% /Fo:main.obj /link /OPT:REF /OPT:ICF /INCREMENTAL:NO user32.lib shell32.lib
if errorlevel 1 exit /b 1
del /q main.obj launcher.res 2>nul
goto done
:mingw
gcc -O2 -s -municode -mwindows main.c -o %OUT% -lshell32
if errorlevel 1 exit /b 1
:done
for %%F in (%OUT%) do echo BUILD_OK %%~zF bytes
