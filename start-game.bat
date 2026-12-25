@echo off
rem Double-click this file to play. It finds Python, then hands over to start_game.py.
setlocal
title AI Word Chain
pushd "%~dp0"

if not exist "start_game.py" goto not_extracted
if not exist "backend\requirements.txt" goto not_extracted

rem Only look for a Python that is already here, never let the launcher install one.
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "CHECK=import sys; sys.exit(sys.version_info < (3, 10))"
for %%P in ("py -3" "python" "py -3.14" "py -3.13" "py -3.12" "py -3.11" "py -3.10") do (
    %%~P -c "%CHECK%" >nul 2>&1 && set "PY=%%~P" && goto found
)
goto no_python

:found
%PY% start_game.py
if errorlevel 1 goto failed
exit /b 0

:not_extracted
echo.
echo   The rest of the game is not next to this file.
echo   If you opened it from inside the ZIP: right-click the ZIP, choose "Extract All",
echo   then double-click start-game.bat in the extracted folder.
goto failed

:no_python
echo.
echo   This game needs Python 3.10 or newer, and none was found.
echo   Install it from https://www.python.org/downloads/ then double-click this file again.
echo   If the installer shows "Add python.exe to PATH", tick it.

:failed
echo.
pause
exit /b 1
