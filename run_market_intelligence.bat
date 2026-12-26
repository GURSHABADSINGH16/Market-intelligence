@echo off
setlocal
cd /d "%~dp0"
py -3 app.py
if errorlevel 1 (
  echo.
  echo Market Intelligence closed with an error.
  pause
)
endlocal
