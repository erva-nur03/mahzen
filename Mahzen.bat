@echo off
rem Yedek baslatici: .exe engellenirse bununla ac (cift tikla).
rem Sanal ortamdaki pythonw.exe ile arayuzu konsol penceresi olmadan baslatir.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo .venv bulunamadi. Once README'deki kurulum adimlarini uygula.
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" run_mahzen.py
