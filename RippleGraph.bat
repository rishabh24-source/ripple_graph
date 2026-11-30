@echo off
setlocal
cd /d "%~dp0"

echo Starting RippleGraph stack via Docker Compose...
docker compose up -d
if errorlevel 1 (
    echo Failed to start Docker Compose stack. Make sure Docker Desktop is running.
    pause
    exit /b 1
)

set "URL=http://localhost:5173"
echo Opening RippleGraph App at %URL% ...

where msedge >nul 2>&1
if %errorlevel%==0 (
    start "" msedge --app=%URL%
    exit /b 0
)

where chrome >nul 2>&1
if %errorlevel%==0 (
    start "" chrome --app=%URL%
    exit /b 0
)

start "" "%URL%"
