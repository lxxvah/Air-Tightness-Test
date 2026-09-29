@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================================
echo    自动推送到 GitHub（带时间戳）
echo ========================================================

:: 生成时间戳：2026-09-29 14:30:25
for /f "tokens=1-4 delims=/ " %%a in ('date /t') do (
    set YYYY=%%a
    set MM=%%b
    set DD=%%c
)
for /f "tokens=1-3 delims=:." %%a in ('echo %time%') do (
    set HH=%%a
    set MI=%%b
    set SS=%%c
)
:: 去掉日期里的星期（date /t 输出可能是 "周一 2026/09/29"）
for /f "tokens=1-3 delims=/" %%a in ("%date%") do (
    set YYYY=%%a
    set MM=%%b
    set DD=%%c
)
set TIMESTAMP=%YYYY%-%MM%-%DD% %HH%:%MI%:%SS%

echo.
echo [1/2] 添加所有变更...
git add .
if %errorlevel% neq 0 (
    echo ✘ git add 失败，请检查是否在 Git 仓库目录。
    pause
    exit /b 1
)

echo.
echo [2/2] 提交并推送...
git commit -m "Auto Update: %TIMESTAMP%"
if %errorlevel% neq 0 (
    echo ⚠ 没有新的变更，或提交失败。
) else (
    git push origin main
    if %errorlevel% neq 0 (
        echo ✘ git push 失败，请检查网络或远程分支配置。
    ) else (
        echo ✔ 推送成功！时间戳：%TIMESTAMP%
    )
)

echo.
pause