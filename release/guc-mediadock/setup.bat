@echo off
chcp 65001 >nul
title MediDock - 首次安装
where python >nul 2>&1
if errorlevel 1 (
  echo 没找到 python，请先装 Python 3.9+ 并勾选 Add to PATH
  pause
  exit /b 1
)
python "%~dp0mediadock.py" setup
echo.
pause
