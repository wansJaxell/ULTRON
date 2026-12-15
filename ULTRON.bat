@echo off
chcp 65001 >nul
title ULTRON cekirdek
cd /d "%~dp0"
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
set HF_HUB_OFFLINE=1
set PYTHONIOENCODING=utf-8
rem Farkli bir Python icin: set ULTRON_PYTHON=C:\yol\python.exe
if defined ULTRON_PYTHON (set "PY=%ULTRON_PYTHON%") else (set "PY=python")

rem Tarayici: Chrome, yoksa Edge. Ayri profil: normal tarayicini etkilemez, mikrofon izni hatirlanir.
set "ULTRON_BROWSER="
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "ULTRON_BROWSER=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not defined ULTRON_BROWSER if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set "ULTRON_BROWSER=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not defined ULTRON_BROWSER if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" set "ULTRON_BROWSER=%LocalAppData%\Google\Chrome\Application\chrome.exe"
if not defined ULTRON_BROWSER if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" set "ULTRON_BROWSER=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
set "ULTRON_PROFILE=%LocalAppData%\ULTRON\tarayici"

echo ULTRON baslatiliyor... Sistem hazir olunca tam ekran acilacak (cikis: Alt+F4).
rem Sunucu portu acilinca tarayiciyi tam ekran uygulama modunda ac
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 180;$i++){try{(New-Object Net.Sockets.TcpClient('127.0.0.1',8765)).Close();break}catch{Start-Sleep -Milliseconds 700}}; if($env:ULTRON_BROWSER){Start-Process -FilePath $env:ULTRON_BROWSER -ArgumentList '--app=http://127.0.0.1:8765','--start-fullscreen','--no-first-run','--no-default-browser-check','--autoplay-policy=no-user-gesture-required',('--user-data-dir='+$env:ULTRON_PROFILE)}else{Start-Process 'http://127.0.0.1:8765'}"

"%PY%" -m voice.sunucu
pause
