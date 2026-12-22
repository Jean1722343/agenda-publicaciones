@echo off
cd /d "%~dp0"
python -m agenda
if errorlevel 1 pause
