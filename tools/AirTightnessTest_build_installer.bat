@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================================
echo    AirTightnessTest Build Script
echo ========================================================

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%.." >nul
set "ROOT=%CD%"
echo Project: %ROOT%
echo.

set "APP_NAME=AirTightnessTest"
set "ICON_NAME=%ROOT%\AirTightnessTest.ico"
set "ISCC_PATH=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
set "PACKAGES=%ROOT%\packages"

echo [1/5] Detecting version and cleaning old files...
set "APP_VERSION="
for /f "usebackq delims=" %%V in (`python -c "from core.version import APP_VERSION; print(APP_VERSION)"`) do set "APP_VERSION=%%V"

if not defined APP_VERSION (
    for /f "tokens=3 delims= " %%V in ('findstr /b /c:"#define MyAppVersion" "%ROOT%\tools\AirTightnessTest.iss"') do (
        set "APP_VERSION=%%~V"
    )
)

if not defined APP_VERSION set "APP_VERSION=1.0.0"
echo Version: %APP_VERSION%

if exist "%ROOT%\build" rmdir /s /q "%ROOT%\build"
if exist "%ROOT%\dist" rmdir /s /q "%ROOT%\dist"
if exist "%ROOT%\installer" rmdir /s /q "%ROOT%\installer"
if exist "%PACKAGES%" rmdir /s /q "%PACKAGES%"
mkdir "%PACKAGES%"
echo Done.

echo.
echo [2/5] Building multi-file version...
python -m PyInstaller --noconfirm --clean -w -D ^
    --add-data "%ROOT%\sdk\BPA700\BPA700x64.dll;sdk\BPA700" ^
    --add-data "%ROOT%\sdk\BPA700\BPA700x86.dll;sdk\BPA700" ^
    --add-data "%ROOT%\sdk\BPA700\BPA700.py;sdk\BPA700" ^
    -i "%ICON_NAME%" "%ROOT%\main.py" -n "%APP_NAME%"

if not exist "%ROOT%\dist\%APP_NAME%\%APP_NAME%.exe" (
    echo [ERROR] Multi-file build failed!
    popd
    pause
    exit /b 1
)
echo Done: dist\%APP_NAME%\

echo.
echo [3/5] Building single-file version...
python -m PyInstaller --noconfirm --clean -w -F ^
    --add-data "%ROOT%\sdk\BPA700\BPA700x64.dll;sdk\BPA700" ^
    --add-data "%ROOT%\sdk\BPA700\BPA700x86.dll;sdk\BPA700" ^
    --add-data "%ROOT%\sdk\BPA700\BPA700.py;sdk\BPA700" ^
    -i "%ICON_NAME%" "%ROOT%\main.py" -n "%APP_NAME%_SingleFile"

if not exist "%ROOT%\dist\%APP_NAME%_SingleFile.exe" (
    echo [ERROR] Single-file build failed!
    popd
    pause
    exit /b 1
)
echo Done: dist\%APP_NAME%_SingleFile.exe

echo.
echo [4/5] Creating ZIP packages...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Compress-Archive -LiteralPath '%ROOT%\dist\%APP_NAME%' -DestinationPath '%PACKAGES%\%APP_NAME%_v%APP_VERSION%_MultiFile.zip' -CompressionLevel Optimal"
if errorlevel 1 (
    echo [ERROR] Failed to create multi-file ZIP.
    popd
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Compress-Archive -LiteralPath '%ROOT%\dist\%APP_NAME%_SingleFile.exe' -DestinationPath '%PACKAGES%\%APP_NAME%_v%APP_VERSION%_SingleFile.zip' -CompressionLevel Optimal"
if errorlevel 1 (
    echo [ERROR] Failed to create single-file ZIP.
    popd
    pause
    exit /b 1
)
echo Done: packages\

echo.
echo [5/5] Running Inno Setup compiler...
if exist "%ISCC_PATH%" (
    "%ISCC_PATH%" "/DMyAppVersion=%APP_VERSION%" "%ROOT%\tools\AirTightnessTest.iss"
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

popd
pause
