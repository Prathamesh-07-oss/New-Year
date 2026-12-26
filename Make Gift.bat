@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0parts\build.ps1"
echo.
pause
