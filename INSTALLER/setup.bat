@echo off
title AURA COSMIC ECOSYSTEM – Windows Setup
echo ============================================================
echo  AURA COSMIC ECOSYSTEM – Windows Installer
echo ============================================================
echo.
echo Kopiert diese Blaupause an ein Zielverzeichnis.
echo Inhalt: NOVA 8.0-ULTIMATE / 9.0-modular, DESTINY 1.4.0, NLOS, AURA, ZOE, TRIO
echo.
echo Admin-Rechte nur noetig, wenn das Ziel ausserhalb Ihres Profils liegt.
echo Python 3.11+ wird benoetigt.
echo.
pause
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
if errorlevel 1 (
    echo Setup fehlgeschlagen.
    pause
    exit /b 1
)
pause
