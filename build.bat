@echo off
rem Build with the Windows .NET compiler; includes the tracker and compiled EA.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deliver.ps1"
if errorlevel 1 (
  echo Build or verified installation failed. Check the error above.
  pause
  exit /b 1
)
pause
