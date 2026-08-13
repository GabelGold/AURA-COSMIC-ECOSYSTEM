@echo off
set SRC=%~dp0..
set STAMP=%DATE:~-4%%DATE:~-7,2%%DATE:~-10,2%_%TIME:~0,2%%TIME:~3,2%%TIME:~6,2%
set STAMP=%STAMP: =0%
set DST=%USERPROFILE%\AURA_ECO_BACKUPS\blueprint_%STAMP%
mkdir "%DST%" 2>nul
robocopy "%SRC%" "%DST%" /E /XD .git __pycache__ /NFL /NDL /NJH /NJS
echo Backup: %DST%
echo %DATE% %TIME% backup to %DST% >> "%SRC%\LOGS\system.log"
