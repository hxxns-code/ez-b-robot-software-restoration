@echo off
title Find EZ-B IP
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Find-EZB.ps1" -Seconds 60
echo.
pause
