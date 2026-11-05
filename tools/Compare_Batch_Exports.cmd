@echo off
setlocal
title JPEGsnoop Batch Export Comparison
echo This comparison reads both folders and does not alter recovered files.
echo.
set /p "REFERENCE=Enter the old reference EXTRACTED folder: "
set /p "CANDIDATE=Enter the new EXTRACTED folder: "
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Compare_Batch_Exports.ps1" -ReferenceDirectory "%REFERENCE%" -CandidateDirectory "%CANDIDATE%"
echo.
pause
