@echo off
REM ==========================================================================
REM  HAWA MODE - one-click launcher for the WHOLE website (Windows)
REM  Landing page + application + API + Hawa Assistant voice endpoint,
REM  all served by one local server at http://127.0.0.1:8000
REM
REM  Double-click this file.   Optional:  START_HAWA_MODE.bat fixture
REM  Needs: 64-bit Python 3.12-3.14 (offered automatically if missing).
REM  Node.js is NOT needed: the website is already built in frontend\dist.
REM ==========================================================================
setlocal EnableExtensions
title Hawa Mode
cd /d "%~dp0"
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "HAWA_STORAGE_BACKEND=local"
set "ROOT=%~dp0"
set "HAWA_FRONTEND_DIST=%ROOT%frontend\dist"

echo.
echo ==========================================================================
echo   HAWA MODE  -  Travel smarter. Breathe better.
echo   Pilot corridor: Bandra West to Goregaon West, Mumbai
echo ==========================================================================
echo.

if not exist "%ROOT%backend\backend\api\site.py" goto err_not_extracted

REM ---------------------------------------------------------------- 1. website build
echo [1/8] Checking the website build...
if exist "%HAWA_FRONTEND_DIST%\index.html" goto web_ok
echo       frontend\dist is missing. Trying to build it with Node.js...
where npm >nul 2>&1
if errorlevel 1 goto err_no_build
pushd "%ROOT%frontend"
call npm install --no-audit --no-fund
if errorlevel 1 goto err_build_pop
call npm run build
if errorlevel 1 goto err_build_pop
popd
if not exist "%HAWA_FRONTEND_DIST%\index.html" goto err_no_build
:web_ok
echo       Website build found.

cd /d "%ROOT%backend"

REM ---------------------------------------------------------------- 2. Python
echo.
echo [2/8] Looking for Python 3.12, 3.13 or 3.14 (64-bit)...
call :find_python
if defined PYEXE goto py_ok
echo.
echo       No supported Python was found on this computer.
where winget >nul 2>&1
if errorlevel 1 goto err_python
choice /C YN /N /M "      Install Python 3.12 now with winget (about 30 MB, needs internet)? [Y/N] "
if errorlevel 2 goto err_python
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
call :find_python
if not defined PYEXE goto err_python_after
:py_ok
echo       Using: %PYEXE%
%PYEXE% --version

REM ---------------------------------------------------------------- 3. venv
echo.
echo [3/8] Preparing the virtual environment (backend\.venv)...
if exist ".venv\Scripts\python.exe" goto venv_exists
%PYEXE% -m venv .venv
if errorlevel 1 goto err_venv
:venv_exists
set "VPY=%CD%\.venv\Scripts\python.exe"
"%VPY%" scripts\check_setup.py --python
if not errorlevel 1 goto venv_ok
echo       The existing .venv uses an unsupported Python. Recreating it...
rmdir /s /q .venv
%PYEXE% -m venv .venv
if errorlevel 1 goto err_venv
"%VPY%" scripts\check_setup.py --python
if errorlevel 1 goto err_venv
:venv_ok

REM ---------------------------------------------------------------- 4. dependencies
echo.
echo [4/8] Checking Python packages...
"%VPY%" scripts\check_requirements.py requirements.txt
if not errorlevel 1 goto deps_ok
echo       Installing packages - the first run takes 3-10 minutes and needs internet.
"%VPY%" -m pip install --disable-pip-version-check --upgrade pip
"%VPY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto err_deps
"%VPY%" scripts\check_requirements.py requirements.txt --mark
:deps_ok
echo       Packages OK.

REM ---------------------------------------------------------------- 5. local init
echo.
echo [5/8] Local set-up (folders, .env, SQLite store)...
if /I "%~1"=="fixture" goto choose_fixture
set "HAWA_DATA_MODE=live"
"%VPY%" scripts\setup_local.py
if errorlevel 1 goto err_init

REM ---------------------------------------------------------------- 6. road graph
echo.
echo [6/8] Checking the real Mumbai road graph...
"%VPY%" scripts\check_setup.py --graph
if errorlevel 2 goto graph_problem
goto graph_ok

:graph_problem
echo.
echo --------------------------------------------------------------------------
echo  The real OpenStreetMap road graph (Bandra West - Goregaon West) is not
echo  built yet. Building it needs internet and takes about 1-5 minutes, once.
echo.
echo    1 = Build the REAL Mumbai graph now  (recommended, chosen in 30 s)
echo    2 = Start the DEMO with synthetic data (not real Mumbai)
echo    3 = Exit
echo --------------------------------------------------------------------------
choice /C 123 /N /T 30 /D 1 /M "Choose 1, 2 or 3: "
if errorlevel 3 goto end_exit
if errorlevel 2 goto choose_fixture
echo.
echo Building the real graph from OpenStreetMap...
"%VPY%" -m backend.geospatial.extract_graph --out-dir data\graph
if errorlevel 1 goto extract_failed
"%VPY%" scripts\check_setup.py --graph
if errorlevel 1 goto extract_failed
goto graph_ok

:extract_failed
echo.
echo [WARNING] Building the real graph failed (no internet, or the OpenStreetMap
echo           Overpass service is busy). You can retry later.
choice /C YN /N /T 20 /D Y /M "Start the synthetic DEMO instead? (Y in 20 s) [Y/N] "
if errorlevel 2 goto end_exit
goto choose_fixture

:choose_fixture
set "HAWA_DATA_MODE=fixture"
"%VPY%" scripts\setup_local.py
if errorlevel 1 goto err_init
echo.
echo  *** DEMO (FIXTURE) MODE: synthetic road graph and synthetic PM2.5. ***
echo  *** For demonstration only - NOT real Mumbai data.                 ***
if exist "data\fixtures\graph_FIXTURE\graph.json" goto voice_check
"%VPY%" scripts\make_fixtures.py
if errorlevel 1 goto err_init
goto voice_check

:graph_ok
echo       Real graph found. Live mode: Open-Meteo PM2.5 + weather are fetched at
echo       start-up and every 60 minutes (needs internet).

REM ---------------------------------------------------------------- 7. voice assistant
:voice_check
echo.
echo [7/8] Hawa Assistant (ElevenLabs voice)...
set "VOICE=no"
findstr /R /C:"^ELEVENLABS_API_KEY=..*" .env >nul 2>&1 && findstr /R /C:"^ELEVENLABS_AGENT_ID=..*" .env >nul 2>&1 && set "VOICE=yes"
if "%VOICE%"=="yes" echo       Voice assistant configured.
if "%VOICE%"=="no" echo       Not configured - the website works without it. To enable it later,
if "%VOICE%"=="no" echo       double-click SETUP_VOICE_ASSISTANT.bat, then restart this launcher.

REM ---------------------------------------------------------------- 8. server
echo.
echo [8/8] Starting Hawa Mode  -  data mode: %HAWA_DATA_MODE%
"%VPY%" scripts\check_setup.py --port 8000
if errorlevel 1 goto err_port
echo ==========================================================================
echo   Website   : http://127.0.0.1:8000
echo   App       : http://127.0.0.1:8000/app
echo   API docs  : http://127.0.0.1:8000/api/docs
echo   Stop      : press CTRL+C in this window (or close it)
echo ==========================================================================
echo.
start "" /min powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 90;$i++){try{Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 'http://127.0.0.1:8000/api/health' | Out-Null; Start-Process 'http://127.0.0.1:8000/'; break}catch{Start-Sleep -Seconds 1}}" >nul 2>&1
"%VPY%" -m uvicorn backend.api.site:app --host 127.0.0.1 --port 8000
echo.
echo Hawa Mode has stopped.
goto end_pause

REM ---------------------------------------------------------------- helpers
:find_python
set "PYEXE="
call :try_python "py -3.12"
if not defined PYEXE call :try_python "py -3.13"
if not defined PYEXE call :try_python "py -3.14"
if not defined PYEXE call :try_python "python"
if not defined PYEXE call :try_python "python3"
if not defined PYEXE set "CAND=%LOCALAPPDATA%\Programs\Python\Python312\python.exe" & call :try_path
if not defined PYEXE set "CAND=%LOCALAPPDATA%\Programs\Python\Python313\python.exe" & call :try_path
exit /b 0

:try_path
if not exist "%CAND%" exit /b 0
"%CAND%" -c "import sys; raise SystemExit(0 if (3,12) <= sys.version_info[:2] <= (3,14) and sys.maxsize > 2**32 else 1)" >nul 2>&1
if not errorlevel 1 set PYEXE="%CAND%"
exit /b 0

:try_python
%~1 -c "import sys; raise SystemExit(0 if (3,12) <= sys.version_info[:2] <= (3,14) and sys.maxsize > 2**32 else 1)" >nul 2>&1
if not errorlevel 1 set "PYEXE=%~1"
exit /b 0

REM ---------------------------------------------------------------- errors
:err_not_extracted
echo [ERROR] Please EXTRACT the ZIP first (right-click - Extract All), then
echo         double-click START_HAWA_MODE.bat inside the extracted HawaMode folder.
goto end_pause

:err_build_pop
popd
:err_no_build
echo [ERROR] The website build (frontend\dist) is missing and could not be built.
echo         Re-extract the original ZIP (it contains the build), or install Node.js 20+
echo         and run:  cd frontend  ^&^&  npm install  ^&^&  npm run build
goto end_pause

:err_python
echo [ERROR] Hawa Mode needs 64-bit Python 3.12, 3.13 or 3.14.
echo         Install Python 3.12 from https://www.python.org/downloads/windows/
echo         and tick "Add python.exe to PATH", then run this file again.
goto end_pause

:err_python_after
echo [INFO]  Python was installed, but this window cannot see it yet.
echo         Close this window and double-click START_HAWA_MODE.bat again.
goto end_pause

:err_venv
echo [ERROR] Could not create backend\.venv. Make sure this folder is writable
echo         (not a read-only or OneDrive-locked folder).
goto end_pause

:err_deps
echo [ERROR] Installing the Python packages failed. Check the internet connection
echo         and the messages above, then run this file again.
goto end_pause

:err_init
echo [ERROR] Local set-up failed - see the messages above.
goto end_pause

:err_port
echo [ERROR] Port 8000 is already in use - Hawa Mode may already be running.
echo         Open http://127.0.0.1:8000 or close the other window and retry.
goto end_pause

:end_exit
echo Exiting without starting Hawa Mode.
goto end_pause

:end_pause
echo.
pause
endlocal
exit /b 0
