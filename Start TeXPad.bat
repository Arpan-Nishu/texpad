@echo off
title TeXPad - offline LaTeX editor
cd /d "%~dp0"

rem ---- find Python (the "py" launcher first, then python on PATH)
set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY (
  where python >nul 2>nul && set PY=python
)
if not defined PY (
  echo.
  echo  Python 3 was not found on this computer.
  echo.
  echo  Install it once from https://www.python.org/downloads/
  echo  ^(tick "Add python.exe to PATH" during setup^), or run:
  echo      winget install Python.Python.3.12
  echo  then double-click this file again.
  echo.
  pause
  exit /b 1
)

rem ---- warn if TeX Live is missing (TeXPad also searches C:\texlive itself)
where pdflatex >nul 2>nul || if not exist "C:\texlive" (
  echo  Warning: TeX Live was not found. Compiling will not work until it is installed.
  echo.
)

echo  Starting TeXPad... your browser will open automatically.
echo  Keep this window open while you work. Close it to stop TeXPad.
echo.
%PY% server.py
if errorlevel 1 pause
