@echo off
chcp 65001 >nul
setlocal
title MediDock - 一个入口什么都能下

where python >nul 2>&1
if errorlevel 1 (
  echo 没找到 python，请先装 Python 3.9+ 并勾选 Add to PATH
  pause
  exit /b 1
)

echo ============================================
echo   MediDock  链接或歌名都能下
echo ============================================
echo.

set "INPUT="
set /p INPUT=粘贴链接或输入歌名: 
if "%INPUT%"=="" echo 没输入。& timeout /t 2 >nul & exit /b 1

echo.
python "%~dp0mediadock.py" "%INPUT%"
echo.
pause
