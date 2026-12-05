@echo off
rem Double-click to run setup.ps1 (Windows blocks double-clicked .ps1 files by default).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
pause
