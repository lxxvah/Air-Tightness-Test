@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================================
echo    AirTightnessTest Build Script
echo ========================================================

:: 从 tools/ 向上取父目录（%~dp0 是 tools\ 的绝对路径）
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
cd /d "%ROOT%"
echo 项目根：%ROOT%
echo.

set APP_NAME=AirTightnessTest
set ICON_NAME=AirTightnessTest.ico
set ISCC_PATH="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"

echo [1/4] Cleaning old files...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist installer rmdir /s /q installer
echo Done.

echo.
echo [2/4] Building multi-file version...
pyinstaller --noconfirm --clean -w -D --add-data "sdk\BPA700\BPA700x64.dll;sdk\BPA700" --add-data "sdk\BPA700\BPA700x86.dll;sdk\BPA700" --add-data "sdk\BPA700\BPA700.py;sdk\BPA700" -i %ICON_NAME% main.py -n %APP_NAME%

if not exist "dist\%APP_NAME%\%APP_NAME%.exe" (
    echo [ERROR] Multi-file build failed!
    pause
    exit /b 1
)
echo Done: dist\%APP_NAME%\

echo.
echo [3/4] Building single-file version...
pyinstaller --noconfirm --clean -w -F --add-data "sdk\BPA700\BPA700x64.dll;sdk\BPA700" --add-data "sdk\BPA700\BPA700x86.dll;sdk\BPA700" --add-data "sdk\BPA700\BPA700.py;sdk\BPA700" -i %ICON_NAME% main.py -n %APP_NAME%_SingleFile

if not exist "dist\%APP_NAME%_SingleFile.exe" (
    echo [ERROR] Single-file build failed!
    pause
    exit /b 1
)
echo Done: dist\%APP_NAME%_SingleFile.exe

echo.
echo [4/4] Running Inno Setup compiler...
if exist %ISCC_PATH% (
    %ISCC_PATH% "tools\AirTightnessTest.iss"
    if !errorlevel! neq 0 (
        echo [ERROR] Inno Setup compilation failed!
    ) else (
        echo Done: Installer generated in .\installer\
    )
) else (
    echo [WARN] Inno Setup compiler not found.
)

echo.
echo ========================================================
echo    All tasks completed!
echo    Multi-File : dist\%APP_NAME%\
echo    Single-File: dist\%APP_NAME%_SingleFile.exe
echo    Installer  : installer\
echo ========================================================
pause
