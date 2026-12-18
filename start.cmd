@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Run the Windows setup in README.md first.
    pause
    exit /b 1
)

if not exist "frontend\dist\index.html" (
    echo Build the frontend with npm ci and npm run build in the frontend folder.
    pause
    exit /b 1
)

if exist ".local\postgres\PG_VERSION" (
    call :start_database
    if errorlevel 1 goto failed
)

echo Open http://127.0.0.1:8020/ when the server is ready.
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8020
if errorlevel 1 goto failed
exit /b 0

:start_database
set /p pgVersion=<".local\postgres\PG_VERSION"
set "pgCtl=%ProgramFiles%\PostgreSQL\%pgVersion%\bin\pg_ctl.exe"
"%pgCtl%" status -D ".local\postgres" >nul 2>&1
if not errorlevel 1 exit /b 0
"%pgCtl%" start -D ".local\postgres" -l ".local\postgres.log" -o "-p 55432 -h 127.0.0.1" -w
exit /b %errorlevel%

:failed
echo Check the message above. If port 8020 is in use, open http://127.0.0.1:8020/
pause
exit /b 1
