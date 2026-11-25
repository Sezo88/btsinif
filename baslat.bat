@echo off
chcp 65001 >nul
title BT Sınıf Asistanı
cd /d "%~dp0"

REM Yerel yapay zeka (Ollama) servisi çalışmıyorsa arka planda başlat
tasklist /FI "IMAGENAME eq ollama.exe" 2>NUL | find /I /N "ollama.exe">NUL
if "%ERRORLEVEL%" NEQ "0" (
    where ollama >nul 2>nul
    if "%ERRORLEVEL%" EQU "0" (
        start "" /B ollama serve >nul 2>&1
    )
)

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" app.py %*
) else (
    python app.py %*
)
