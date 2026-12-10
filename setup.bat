@echo off
setlocal
chcp 65001 >nul
set "ROOT=%~dp0"
cd /d "%ROOT%"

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
