@echo off
title Test Sona Xerox alert
cd /d "%~dp0"
python listener.py --test-alert
echo.
echo (To test the FAILED-print alert: python listener.py --test-alert error)
echo.
pause
