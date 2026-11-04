@echo off
setlocal
cd /d "%~dp0"
echo.
echo JPEGsnoop Modern 1.8.6.4.6.7 - offline HEIC/AVIF runtime setup
echo This one-time setup needs Internet and may take a while.
echo It does NOT install Microsoft Store or system codecs.
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Setup_Codecs.ps1"
if errorlevel 1 (
    echo.
    echo ERROR: Codec runtime setup failed. Check the messages above.
    pause
    exit /b 1
)
echo.
echo READY. Now build Release x64 in Visual Studio 2022.
echo The DLLs will be copied beside JPEGsnoop.exe in the codecs folder.
pause
