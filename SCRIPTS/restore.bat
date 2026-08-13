@echo off
echo Stellt eine mit backup.bat erzeugte Kopie wieder her.
echo NICHT nach C:\Users\cschm\NOVA oder AI_SYSTEM wiederherstellen.
set /p SRC=Backup-Ordner: 
set /p DST=Ziel (Enter fuer %USERPROFILE%\AURA_ECO): 
if "%DST%"=="" set DST=%USERPROFILE%\AURA_ECO
if /I "%DST%"=="%USERPROFILE%\NOVA" (
  echo Abbruch: Live-NOVA ist geschuetzt.
  exit /b 1
)
if not exist "%SRC%" (
  echo Backup fehlt.
  exit /b 1
)
mkdir "%DST%" 2>nul
robocopy "%SRC%" "%DST%" /E /XD .git __pycache__ /NFL /NDL /NJH /NJS
echo Restore fertig: %DST%
