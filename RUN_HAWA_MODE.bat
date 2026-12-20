@echo off
REM ==========================================================================
REM  HAWA MODE - one-click local backend launcher (Windows CMD / PowerShell)
REM  Double-click this file. Optional argument:  RUN_HAWA_MODE.bat fixture
REM  No AWS account or credentials are needed or used.
REM ==========================================================================
setlocal EnableExtensions
title Hawa Mode Backend
cd /d "%~dp0"
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "HAWA_STORAGE_BACKEND=local"

echo.
echo ==========================================================================
echo   HAWA MODE  -  Pollution-aware route and departure planning
echo   Pilot corridor: Bandra West to Goregaon West, Mumbai
echo ==========================================================================
echo.

if not exist "%~dp0backend\api\app.py" goto err_not_extracted

REM ---------------------------------------------------------------- 1-2. Python
echo [1/7] Looking for Python 3.12, 3.13 or 3.14 (64-bit)...
set "PYEXE="
call :try_python "py -3.12"
if not defined PYEXE call :try_python "py -3.13"
if not defined PYEXE call :try_python "py -3.14"
if not defined PYEXE call :try_python "python"
if not defined PYEXE call :try_python "python3"
if not defined PYEXE goto err_python
echo       Using: %PYEXE%
%PYEXE% --version

REM ---------------------------------------------------------------- 3-4. venv
echo.
echo [2/7] Preparing virtual environment .venv ...
if exist ".venv\Scripts\python.exe" goto venv_exists
%PYEXE% -m venv .venv
if errorlevel 1 goto err_venv
:venv_exists
set "VPY=%CD%\.venv\Scripts\python.exe"
"%VPY%" scripts\check_setup.py --python
if not errorlevel 1 goto venv_ok
echo       Existing .venv uses an unsupported Python. Recreating it...
rmdir /s /q .venv
%PYEXE% -m venv .venv
if errorlevel 1 goto err_venv
"%VPY%" scripts\check_setup.py --python
if errorlevel 1 goto err_venv
:venv_ok
call ".venv\Scripts\activate.bat"

REM ---------------------------------------------------------------- 5. dependencies
echo.
echo [3/7] Checking pinned dependencies...
"%VPY%" scripts\check_requirements.py requirements.txt
if not errorlevel 1 goto deps_ok
echo       Installing requirements.txt - first run can take 3-10 minutes and needs internet.
"%VPY%" -m pip install --disable-pip-version-check --upgrade pip
"%VPY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto err_deps
"%VPY%" scripts\check_requirements.py requirements.txt --mark
:deps_ok
echo       Dependencies OK.

REM ---------------------------------------------------------------- 6. local init
echo.
echo [4/7] Local initialisation (folders, .env, SQLite store)...
if /I "%~1"=="fixture" goto choose_fixture
set "HAWA_DATA_MODE=live"
"%VPY%" scripts\setup_local.py
if errorlevel 1 goto err_init

REM ---------------------------------------------------------------- 7-8. graph / data
echo.
echo [5/7] Checking the real Mumbai road graph...
"%VPY%" scripts\check_setup.py --graph
if errorlevel 3 goto graph_problem
if errorlevel 2 goto graph_problem
goto graph_ok

:graph_problem
echo.
echo --------------------------------------------------------------------------
echo  The real OpenStreetMap road graph for Bandra West - Goregaon West is not
echo  present yet: data\graph\graph.json
echo.
echo  It is generated from OpenStreetMap with OSMnx. This needs internet access
echo  to the Overpass API and usually takes 1-5 minutes. Manual command:
echo     .venv\Scripts\python.exe -m backend.geospatial.extract_graph --out-dir data\graph
echo.
echo    1 = Download and build the REAL Mumbai graph now - recommended
echo    2 = Start in FIXTURE demo mode - synthetic data, NOT real Mumbai
echo    3 = Exit
echo --------------------------------------------------------------------------
choice /C 123 /N /M "Choose 1, 2 or 3: "
if errorlevel 3 goto end_exit
if errorlevel 2 goto choose_fixture
echo.
echo Building the real graph from OpenStreetMap...
"%VPY%" -m backend.geospatial.extract_graph --out-dir data\graph
if errorlevel 1 goto err_extract
"%VPY%" scripts\check_setup.py --graph
if errorlevel 1 goto err_extract
goto graph_ok

:choose_fixture
set "HAWA_DATA_MODE=fixture"
"%VPY%" scripts\setup_local.py
if errorlevel 1 goto err_init
echo.
echo  *** FIXTURE MODE: synthetic road graph and synthetic PM2.5 values. ***
echo  *** For software demonstration only - NOT real Mumbai data.        ***
if exist "data\fixtures\graph_FIXTURE\graph.json" goto start_server
echo  Fixture graph missing - rebuilding it from the bundled synthetic OSM XML...
"%VPY%" scripts\make_fixtures.py
if errorlevel 1 goto err_init
goto start_server

:graph_ok
echo.
echo  Live mode: the server fetches Open-Meteo PM2.5 + weather at startup and
echo  then every 60 minutes. Without internet, routes still compute but the
echo  lowest-exposure route is reported as unavailable. Check GET /forecast/status.

REM ---------------------------------------------------------------- 9-12. server
:start_server
echo.
echo [6/7] Checking that port 8000 is free...
"%VPY%" scripts\check_setup.py --port 8000
if errorlevel 1 goto err_port
echo.
echo [7/7] Starting the Hawa Mode API  -  data mode: %HAWA_DATA_MODE%
echo ==========================================================================
echo   API URL      : http://127.0.0.1:8000
echo   Swagger docs : http://127.0.0.1:8000/docs
echo   Status       : http://127.0.0.1:8000/forecast/status
echo   Stop server  : press CTRL+C in this window
echo ==========================================================================
echo.
start "" /min powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 8; Start-Process 'http://127.0.0.1:8000/docs'" >nul 2>&1
"%VPY%" -m uvicorn backend.api.app:app --host 127.0.0.1 --port 8000
echo.
echo The Hawa Mode server has stopped.
goto end_pause

REM ---------------------------------------------------------------- helpers
:try_python
%~1 -c "import sys; raise SystemExit(0 if (3,12) <= sys.version_info[:2] <= (3,14) and sys.maxsize > 2**32 else 1)" >nul 2>&1
if not errorlevel 1 set "PYEXE=%~1"
exit /b 0

REM ---------------------------------------------------------------- errors
:err_not_extracted
echo [ERROR] Please EXTRACT the ZIP file first (right-click - Extract All),
echo         then double-click RUN_HAWA_MODE.bat inside the extracted folder.
goto end_pause

:err_python
echo [ERROR] No supported Python found. Hawa Mode needs 64-bit Python 3.12, 3.13 or 3.14.
echo         Install Python 3.12 from https://www.python.org/downloads/windows/
echo         and tick "Add python.exe to PATH" during installation, then run this file again.
goto end_pause

:err_venv
echo [ERROR] Could not create the virtual environment in .venv
echo         Make sure this folder is writable and not inside OneDrive sync conflicts.
goto end_pause

:err_deps
echo [ERROR] Dependency installation failed. Check your internet connection and the
echo         messages above. You can retry by running this file again.
goto end_pause

:err_init
echo [ERROR] Local initialisation failed - see the messages above.
goto end_pause

:err_extract
echo.
echo [ERROR] Building the real Mumbai graph failed - see the messages above.
echo         Usually this means no internet access to the Overpass API, or Overpass is busy.
echo         Retry later, or run RUN_HAWA_MODE.bat fixture for the synthetic demo.
goto end_pause

:err_port
echo [ERROR] Port 8000 is already in use. Hawa Mode may already be running:
echo         open http://127.0.0.1:8000/docs  or close the other window and retry.
goto end_pause

:end_exit
echo Exiting without starting the server.
goto end_pause

:end_pause
echo.
pause
endlocal
exit /b 0
