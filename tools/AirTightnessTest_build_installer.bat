@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================================
echo    AirTightnessTest Build Script
echo ========================================================

:: 从 tools\ 目录获取项目根目录
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
cd /d "%ROOT%"
echo 项目目录: %ROOT%
echo.

set APP_NAME=AirTightnessTest
set ICON_NAME=AirTightnessTest.ico
set ISCC_PATH="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
set "PACKAGES=%ROOT%\packages"

echo [1/5] Detecting version and cleaning old files...
set "APP_VERSION="
for /f "usebackq delims=" %%V in (`python -c "from core.version import APP_VERSION; print(APP_VERSION)" 2^>nul`) do set "APP_VERSION=%%V"
if not defined APP_VERSION (
    for /f "usebackq delims=" %%V in (`powershell -NoProfile -Command "$m=[regex]::Match([IO.File]::ReadAllText('%ROOT%\tools\AirTightnessTest.iss'),'(?m)^#define\s+MyAppVersion\s+""([^""]+)""'); if($m.Success){$m.Groups[1].Value}"`) do set "APP_VERSION=%%V"
)
if not defined APP_VERSION set "APP_VERSION=1.0.0"
echo Version: %APP_VERSION%

if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist installer rmdir /s /q installer
if exist packages rmdir /s /q packages
mkdir "%PACKAGES%"
echo Done.

echo.
echo [2/5] Building multi-file version...
python -m PyInstaller --noconfirm --clean -w -D --add-data "sdk\BPA700\BPA700x64.dll;sdk\BPA700" --add-data "sdk\BPA700\BPA700x86.dll;sdk\BPA700" --add-data "sdk\BPA700\BPA700.py;sdk\BPA700" -i %ICON_NAME% main.py -n %APP_NAME%

if not exist "dist\%APP_NAME%\%APP_NAME%.exe" (
    echo [ERROR] Multi-file build failed!
    pause
    exit /b 1
)
echo Done: dist\%APP_NAME%\

echo.
echo [3/5] Building single-file version...
python -m PyInstaller --noconfirm --clean -w -F --add-data "sdk\BPA700\BPA700x64.dll;sdk\BPA700" --add-data "sdk\BPA700\BPA700x86.dll;sdk\BPA700" --add-data "sdk\BPA700\BPA700.py;sdk\BPA700" -i %ICON_NAME% main.py -n %APP_NAME%_SingleFile

if not exist "dist\%APP_NAME%_SingleFile.exe" (
    echo [ERROR] Single-file build failed!
    pause
    exit /b 1
)
echo Done: dist\%APP_NAME%_SingleFile.exe

echo.
echo [4/5] Creating ZIP packages...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Compress-Archive -LiteralPath '%ROOT%\dist\%APP_NAME%' -DestinationPath '%PACKAGES%\%APP_NAME%_v%APP_VERSION%_MultiFile.zip' -CompressionLevel Optimal"
if errorlevel 1 (
    echo [ERROR] Failed to create multi-file ZIP.
    pause
    exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Compress-Archive -LiteralPath '%ROOT%\dist\%APP_NAME%_SingleFile.exe' -DestinationPath '%PACKAGES%\%APP_NAME%_v%APP_VERSION%_SingleFile.zip' -CompressionLevel Optimal"
if errorlevel 1 (
    echo [ERROR] Failed to create single-file ZIP.
    pause
    exit /b 1
)
echo Done: packages\

echo.
echo [5/5] Running Inno Setup compiler...
if exist %ISCC_PATH% (
    %ISCC_PATH% "/DMyAppVersion=%APP_VERSION%" "tools\AirTightnessTest.iss"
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
echo    Version    : %APP_VERSION%
echo    Multi-File : dist\%APP_NAME%\
echo    Single-File: dist\%APP_NAME%_SingleFile.exe
echo    ZIP Files  : packages\
echo    Installer  : installer\
echo ========================================================
pause
