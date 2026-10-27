@echo off
cd /d "%~dp0"
python -I -X utf8 tools\live_launch.py
if errorlevel 1 (
    echo.
    echo Something crashed - see the error above. Press any key to close.
    pause >nul
)
