@echo off
cd /d "%~dp0"
title GasFinder - build exe

REM --- find Python (python or the py launcher) ---
set PY=
python --version >nul 2>&1 && set PY=python
if not defined PY ( py --version >nul 2>&1 && set PY=py )
if not defined PY (
  echo [ERROR] Python is not installed or not in PATH.
  echo Install it from https://www.python.org/downloads/
  echo and TICK "Add python.exe to PATH" during setup, then run this again.
  pause
  exit /b 1
)
echo Using: & %PY% --version

echo.
echo [1/2] Installing requirements...
%PY% -m pip install --upgrade pip
%PY% -m pip install -r requirements.txt
if errorlevel 1 ( echo [ERROR] pip install failed - see the message above. & pause & exit /b 1 )

echo.
echo [2/2] Building GasFinder.exe ...
%PY% -m PyInstaller --noconfirm --onefile --windowed --name GasFinder --collect-data customtkinter --collect-data tkintermapview app.py
if errorlevel 1 ( echo [ERROR] Build failed - see the message above. & pause & exit /b 1 )

echo.
echo ===============================================
echo  DONE!  Your file is:  dist\GasFinder.exe
echo ===============================================
explorer dist
pause
