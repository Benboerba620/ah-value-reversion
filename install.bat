@echo off
chcp 65001 >nul
rem 双击安装（Windows）：调用同一文件夹里的 install.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
pause
