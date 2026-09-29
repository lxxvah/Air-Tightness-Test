@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================================
echo    AirTightnessTest Build Script
echo ========================================================

set APP_NAME=AirTightnessTest
set ICON_NAME=AirTightnessTest.ico
set ISCC_PATH="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"

:: --------------------------------------------------------
:: 1. Clean old files
:: --------------------------------------------------------
echo.
echo [1/4] Cleaning old files...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist installer rmdir /s /q installer
echo Done.

:: --------------------------------------------------------
:: 2. Build multi-file version (for Inno Setup)
:: --------------------------------------------------------
echo.
echo [2/4] Building multi-file version...
pyinstaller --noconfirm --clean -w -D -i %ICON_NAME% main.py -n %APP_NAME%

if not exist "dist\%APP_NAME%\%APP_NAME%.exe" (
    echo [ERROR] Multi-file build failed! Check the output above.
    pause
    exit /b 1
)
echo Done: dist\%APP_NAME%\

:: --------------------------------------------------------
:: 3. Build single-file version
:: --------------------------------------------------------
echo.
echo [3/4] Building single-file version...
pyinstaller --noconfirm --clean -w -F -i %ICON_NAME% main.py -n %APP_NAME%_SingleFile

if not exist "dist\%APP_NAME%_SingleFile.exe" (
    echo [ERROR] Single-file build failed! Check the output above.
    pause
    exit /b 1
)
echo Done: dist\%APP_NAME%_SingleFile.exe

:: --------------------------------------------------------
:: 4. Compile Inno Setup script
:: --------------------------------------------------------
echo.
echo [4/4] Running Inno Setup compiler...
if exist %ISCC_PATH% (
    %ISCC_PATH% AirTightnessTest.iss
    if !errorlevel! neq 0 (
        echo [ERROR] Inno Setup compilation failed! Check the .iss script.
    ) else (
        echo Done: Installer generated in .\installer\
    )
) else (
    echo [WARN] Inno Setup compiler not found.
    echo        Please check ISCC_PATH or install Inno Setup 6.
)

echo.
echo ========================================================
echo    All tasks completed!
echo    Multi-File : dist\%APP_NAME%\
echo    Single-File: dist\%APP_NAME%_SingleFile.exe
echo    Installer  : installer\
echo ========================================================
pause