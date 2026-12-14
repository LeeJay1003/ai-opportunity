@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist "%~dp0runtime\python.exe" (
  "%~dp0runtime\python.exe" -I -B -X utf8 "%~dp0tools\start_demo.py"
) else (
  python -B -X utf8 "%~dp0tools\start_demo.py"
)
if errorlevel 1 (
  echo.
  echo 启动未完成，请查看上面的错误信息。
  pause
)
