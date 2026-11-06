@echo off
setlocal
title JPEGsnoop RAW diagnostics
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Collect_RAW_Diagnostics.ps1"
echo.
pause
