@echo off
cd /d "%~dp0"
python mdviewer.py %*
if errorlevel 1 pause
