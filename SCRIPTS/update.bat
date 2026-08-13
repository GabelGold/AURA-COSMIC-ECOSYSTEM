@echo off
echo Dieses Skript aktualisiert eine bestehende AURA_ECO-Kopie aus der Blaupause.
echo Live-Ordner C:\Users\cschm\NOVA und AI_SYSTEM werden nicht angefasst.
set SRC=%~dp0..
set /p DST=Ziel (Enter fuer %USERPROFILE%\AURA_ECO): 
if "%DST%"=="" set DST=%USERPROFILE%\AURA_ECO
if not exist "%DST%" (
  echo Ziel fehlt: %DST%
  exit /b 1
)
robocopy "%SRC%" "%DST%" /E /XD .git __pycache__ LOGS /XO /NFL /NDL /NJH /NJS
echo Update fertig.
echo %DATE% %TIME% update from %SRC% >> "%DST%\LOGS\system.log"
