@echo off
setlocal
chcp 65001 >nul
set "ROOT=%~dp0"
cd /d "%ROOT%"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%run.ps1" -PrepareOnly -ReleasePort %*
if errorlevel 1 goto failed

set "PORT=8000"
:parse_args
if "%~1"=="" goto start_server
if /I "%~1"=="-Port" (
    set "PORT=%~2"
    shift /1
)
shift /1
goto parse_args

:start_server
echo Open http://localhost:%PORT% (stop with Ctrl+C)
pushd "%ROOT%backend"
if exist "%ROOT%.env" (
    "%ROOT%.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port %PORT% --env-file "%ROOT%.env"
) else (
    "%ROOT%.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port %PORT%
)
set "RUN_EXIT_CODE=%ERRORLEVEL%"
popd
goto finished

:failed
set "RUN_EXIT_CODE=%ERRORLEVEL%"

:finished
echo.
echo Server stopped. Exit code: %RUN_EXIT_CODE%
echo Press any key to close this window.
pause >nul
exit /b %RUN_EXIT_CODE%
