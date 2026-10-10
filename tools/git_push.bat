@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================================
echo   自动推送到 GitHub（带时间戳，自动合并远程变更）
echo ========================================================

:: 使用 PowerShell 获取干净的时间戳（避免中文系统带星期几）
for /f %%i in ('powershell -Command "Get-Date -Format 'yyyy-MM-dd HH:mm:ss'"') do set TIMESTAMP=%%i

echo.
echo [1/4] 添加所有变更...
git add .
if %errorlevel% neq 0 (
    echo ✘ git add 失败，请检查是否在 Git 仓库目录。
    pause
    exit /b 1
)

echo.
echo [2/4] 提交变更...
git commit -m "Auto Update: %TIMESTAMP%"
if %errorlevel% neq 0 (
    echo ⚠ 没有新的变更需要提交。
)

echo.
echo [3/4] 拉取远程最新变更（变基模式）...
git pull --rebase origin main
if !errorlevel! neq 0 (
    echo ✘ 拉取远程变更失败！可能存在代码冲突。
    echo    请手动执行以下命令解决冲突：
    echo      git status
    echo      git rebase --continue  （解决冲突后）
    echo      git rebase --abort     （放弃合并）
    pause
    exit /b 1
)

echo.
echo [4/4] 推送到 GitHub...
git push origin main
if !errorlevel! neq 0 (
    echo ✘ git push 失败，请检查网络或权限。
) else (
    echo ✔ 推送成功！时间戳：%TIMESTAMP%
)

echo.
pause