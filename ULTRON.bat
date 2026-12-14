@echo off
chcp 65001 >nul
title ULTRON
cd /d "%~dp0"
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
set HF_HUB_OFFLINE=1
set PYTHONIOENCODING=utf-8
rem Farkli bir Python kullanmak icin: set ULTRON_PYTHON=C:\yol\python.exe
if defined ULTRON_PYTHON (set "PY=%ULTRON_PYTHON%") else (set "PY=python")
echo ULTRON baslatiliyor... Tarayici birkac saniye icinde acilacak.
start "" /b cmd /c "timeout /t 6 /nobreak >nul & start "" http://127.0.0.1:8765"
"%PY%" -m voice.sunucu
pause
