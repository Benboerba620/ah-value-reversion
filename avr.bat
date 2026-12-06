@echo off
chcp 65001 >nul
setlocal
rem 用项目自己的 Python 环境（.venv）运行。双击或不带参数 = 打开看板。
rem 例：.\avr.bat run --limit 20    .\avr.bat check    .\avr.bat serve --demo
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" (
  echo 还没安装：先双击 install.bat
  pause
  exit /b 1
)
if "%~1"=="" (
  ".venv\Scripts\python.exe" -m avr serve --open
) else (
  ".venv\Scripts\python.exe" -m avr %*
)
if errorlevel 1 if "%~1"=="" pause
