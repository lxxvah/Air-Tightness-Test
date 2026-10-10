cd D:\Python\nibp_tester
@'
@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================================
echo   Auto push to GitHub
echo ========================================================

set "REPO_ROOT=%~dp0"
:find_git
if exist "%REPO_ROOT%.git" goto found_git
for %%I in ("%REPO_ROOT%..") do set "REPO_ROOT=%%~fI\"
if "%REPO_ROOT:~-3%"==":\" goto not_git
goto find_git

:found_git
cd /d "%REPO_ROOT%"
echo [OK] Repo root: %REPO_ROOT%
goto start

:not_git
echo [ERR] .git not found
pause
exit /b 1

:start

for /f "tokens=*" %%i in ('git rev-parse --abbrev-ref HEAD 2^>nul') do set BRANCH=%%i
if "%BRANCH%"=="" (
    echo [ERR] Cannot detect branch
    pause
    exit /b 1
)
echo [OK] Branch: %BRANCH%

for /f %%i in ('powershell -Command "Get-Date -Format 'yyyy-MM-dd HH:mm:ss'"') do set TIMESTAMP=%%i

echo.
echo [1/4] git add ...
git add .
if %errorlevel% neq 0 (
    echo [ERR] git add failed
    pause
    exit /b 1
)

echo.
echo [2/4] git commit ...
git commit -m "Auto Update: %TIMESTAMP%"
if %errorlevel% neq 0 (
    echo [WARN] nothing to commit
)

echo.
echo [3/4] git pull --rebase ...
git pull --rebase origin %BRANCH%
if !errorlevel! neq 0 (
    echo [ERR] git pull failed
    pause
    exit /b 1
)

echo.
echo [4/4] git push ...
git push origin %BRANCH%
if !errorlevel! neq 0 (
    echo [ERR] git push failed
) else (
    echo [OK] Pushed
    echo      Branch: %BRANCH%
    echo      Time  : %TIMESTAMP%
)

echo.
pause
'@ | Set-Content -Path tools\git_push.bat -Encoding ASCII
Write-Host "OK git_push.bat" -ForegroundColor Green