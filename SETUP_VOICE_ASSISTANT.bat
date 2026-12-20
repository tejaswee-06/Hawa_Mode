@echo off
REM  Paste your ElevenLabs API key and Agent ID. They are saved only in backend\.env on this computer,
REM  then the agent is configured automatically (prompt, first message, 17 client tools, auth, languages).
setlocal EnableExtensions
title Hawa Assistant set-up
cd /d "%~dp0backend"
chcp 65001 >nul 2>&1
set "PYEXE="
if exist ".venv\Scripts\python.exe" set "PYEXE=.venv\Scripts\python.exe"
if not defined PYEXE py -3 -c "1" >nul 2>&1 && set "PYEXE=py -3"
if not defined PYEXE python -c "1" >nul 2>&1 && set "PYEXE=python"
if not defined PYEXE goto nopy
%PYEXE% scripts\set_voice_keys.py
goto done
:nopy
echo [ERROR] Python was not found. Run START_HAWA_MODE.bat once first.
:done
echo.
pause
endlocal
