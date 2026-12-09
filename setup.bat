@echo off
setlocal
chcp 65001 >nul
set "ROOT=%~dp0"
cd /d "%ROOT%"

if not exist "%ROOT%.env" (
    if not exist "%ROOT%.env.sample" (
        echo Missing .env.sample
        goto failed
    )
    copy /Y "%ROOT%.env.sample" "%ROOT%.env" >nul
    if errorlevel 1 goto failed
    echo Created .env from .env.sample
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%run.ps1" -PrepareOnly -AskDbUrl
if errorlevel 1 goto failed

echo.
echo Setup complete. To change the Supabase DB URL later, edit SUPABASE_URL in .env.
echo Then run run.bat to start the server.
echo.
pause
exit /b 0

:failed
echo.
echo Setup failed. Check the message above.
echo.
pause
exit /b 1
