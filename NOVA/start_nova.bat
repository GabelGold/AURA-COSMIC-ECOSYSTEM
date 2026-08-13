@echo off
title NOVA 8.0-ULTIMATE / 9.0-modular
cd /d "%~dp0"
where python >nul 2>&1
if errorlevel 1 (
    echo Python nicht im PATH. Bitte Python 3.11+ installieren.
    pause
    exit /b 1
)
:: Port 18793 vermeidet Kollision mit der Live-Nova auf 18791
set NOVA_ALLOW_MULTI_SERVE=1
python nova.py --serve --port 18793
if errorlevel 1 python nova.py --port 18793
pause
