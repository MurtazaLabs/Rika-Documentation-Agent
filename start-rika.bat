@echo off
REM Double-click to start Rika: infrastructure (Postgres, Redis, models), the
REM Celery worker and the Next.js UI in their own windows, the API in a window
REM titled "Rika API", then this script waits until the API reports ready and
REM opens the UI. Keep the "Rika API" window open; closing it stops the API.
setlocal enabledelayedexpansion
cd /d "%~dp0"
title Rika - starting

if not exist ".venv\Scripts\python.exe" (
    echo Virtual environment missing. Run scripts\setup.ps1 first.
    pause
    exit /b 1
)

REM Probe: 0 = ready, 2 = something answers but is not ready, 3 = nothing there.
call :probe
if "%errorlevel%"=="0" (
    echo Rika is already running.
    echo   UI:    http://localhost:3000
    echo   API:   http://localhost:8000/docs
    start "" http://localhost:3000
    exit /b 0
)
if "%errorlevel%"=="2" (
    echo Port 8000 is held by a Rika API that is not ready - usually an older
    echo instance whose database or models are stopped.
    echo.
    echo Run  scripts\stop.ps1  and then click this file again.
    pause
    exit /b 1
)

echo Starting Rika. Three windows open: "Rika API", a Celery worker and the UI.
start "Rika API" cmd /k powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1" -WithWorker -WithFrontend

echo.
echo Waiting for the API and models to answer...
set /a tries=0
:wait
call :probe
if "%errorlevel%"=="0" goto ready
set /a tries+=1
if %tries% GEQ 180 (
    echo.
    echo The API did not report ready within about six minutes.
    echo Check the "Rika API" window for the error, or run scripts\stop.ps1
    echo and try again.
    pause
    exit /b 1
)
<nul set /p "=."
ping -n 3 127.0.0.1 >nul
goto wait

:ready
echo.
echo Rika is up. Waiting for the UI to compile...
set /a uitries=0
:waitui
call :probeui
if "%errorlevel%"=="0" goto openui
set /a uitries+=1
if %uitries% GEQ 30 (
    echo.
    echo The API is ready but the UI did not answer on port 3000.
    echo Check the UI window for an error, then reload the page.
) else (
    <nul set /p "=."
    ping -n 3 127.0.0.1 >nul
    goto waitui
)

:openui
echo.
echo   UI:      http://localhost:3000
echo   API:     http://localhost:8000/docs
echo   Health:  http://localhost:8000/health/ready
start "" http://localhost:3000
ping -n 4 127.0.0.1 >nul
exit /b 0

:probe
powershell -NoProfile -Command "try { if ((Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 http://127.0.0.1:8000/health/ready).StatusCode -eq 200) { exit 0 } else { exit 2 } } catch { if ($_.Exception.Response) { exit 2 } else { exit 3 } }"
exit /b %errorlevel%

:probeui
REM The first request compiles the whole page, so this probe gets a long timeout.
powershell -NoProfile -Command "try { if ((Invoke-WebRequest -UseBasicParsing -TimeoutSec 20 http://127.0.0.1:3000/).StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }"
exit /b %errorlevel%
