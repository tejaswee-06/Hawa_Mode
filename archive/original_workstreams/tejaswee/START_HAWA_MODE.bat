@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Hawa Mode - Tejaswee Workstream

set "VENV_PY=%CD%\.venv\Scripts\python.exe"

:menu
cls
echo ============================================================
echo                 HAWA MODE - TEJASWEE WORKSTREAM
echo ============================================================
echo.
echo  1. First-time setup + open OSM graph notebook
echo 2. Run local Red vs Green demo (synthetic fixture)
echo  3. Run automated tests
echo 4. Build AWS Lambda deployment ZIP
echo 5. Open project folder in VS Code / Explorer
echo 6. Exit
echo.
choice /c 123456 /n /m "Choose an option [1-6]: "
set "MENU_CHOICE=%ERRORLEVEL%"
if "%MENU_CHOICE%"=="1" goto action_notebook
if "%MENU_CHOICE%"=="2" goto action_demo
if "%MENU_CHOICE%"=="3" goto action_tests
if "%MENU_CHOICE%"=="4" goto action_lambda
if "%MENU_CHOICE%"=="5" goto action_open
if "%MENU_CHOICE%"=="6" goto end

goto menu

:action_notebook
call :ensure_setup
if errorlevel 1 goto failed
call :open_notebook
goto done

:action_demo
call :ensure_setup
if errorlevel 1 goto failed
echo.
echo Running the local demo with SYNTHETIC test data...
"%VENV_PY%" scripts\run_local_demo.py
if errorlevel 1 goto failed
echo.
echo Demo result saved to assets\demo_route_result.json.
goto done

:action_tests
call :ensure_setup
if errorlevel 1 goto failed
echo.
echo Running automated tests...
"%VENV_PY%" -m pytest -q
if errorlevel 1 goto failed
goto done

:action_lambda
call :ensure_setup
if errorlevel 1 goto failed
echo.
echo Building Lambda ZIP using the installed NetworkX package...
"%VENV_PY%" scripts\package_lambda.py --reuse-installed --output build\hawa-mode-route-lambda.zip
if errorlevel 1 goto failed
echo.
echo Lambda ZIP created at build\hawa-mode-route-lambda.zip
goto done

:action_open
where code >nul 2>&1
if not errorlevel 1 (
    code --reuse-window .
) else (
    echo VS Code command-line launcher was not found in PATH.
    echo Opening the project folder in File Explorer instead.
    start "" explorer.exe "%CD%"
)
goto done

:ensure_setup
if not exist "%VENV_PY%" goto create_venv
if exist ".venv\.hawa_setup_complete" exit /b 0

echo.
echo Existing virtual environment found. Installing/updating project dependencies...
goto install_dependencies

:create_venv
if exist ".venv" (
    echo.
    echo ERROR: .venv exists but its Python executable is missing.
    echo Rename or remove the broken .venv folder, then run this launcher again.
    exit /b 1
)
call :detect_python
if not defined BASE_PY exit /b 1
echo.
echo Creating the project virtual environment with %BASE_PY% ...
%BASE_PY% -m venv .venv
if errorlevel 1 (
    echo ERROR: Could not create the virtual environment.
    exit /b 1
)

:install_dependencies
echo.
echo Installing backend, test, OSMnx and Jupyter dependencies.
echo This requires an internet connection and may take several minutes.
"%VENV_PY%" -m pip install --upgrade pip
if errorlevel 1 exit /b 1
"%VENV_PY%" -m pip install -r requirements-dev.txt -r requirements-geospatial.txt
if errorlevel 1 exit /b 1
echo Setup completed on %DATE% at %TIME%>.venv\.hawa_setup_complete
exit /b 0

:detect_python
set "BASE_PY="
where py >nul 2>&1
if not errorlevel 1 (
    py -3.13 --version >nul 2>&1
    if not errorlevel 1 set "BASE_PY=py -3.13"
)
if not defined BASE_PY (
    where py >nul 2>&1
    if not errorlevel 1 (
        py -3.12 --version >nul 2>&1
        if not errorlevel 1 set "BASE_PY=py -3.12"
    )
)
if not defined BASE_PY (
    where py >nul 2>&1
    if not errorlevel 1 (
        py -3.11 --version >nul 2>&1
        if not errorlevel 1 set "BASE_PY=py -3.11"
    )
)
if not defined BASE_PY (
    where python >nul 2>&1
    if not errorlevel 1 (
        python -c "import sys; raise SystemExit(0 if (3, 11) <= sys.version_info[:2] < (3, 14) else 1)" >nul 2>&1
        if not errorlevel 1 set "BASE_PY=python"
    )
)
if not defined BASE_PY (
    echo ERROR: Python 3.11, 3.12 or 3.13 was not found.
    echo Install Python 3.11-3.13 from https://www.python.org/downloads/windows/
    echo During installation, enable the Python Launcher and Add Python to PATH.
    exit /b 1
)
exit /b 0

:open_notebook
echo.
echo Opening backend\geospatial\01_osm_graph.ipynb ...
where code >nul 2>&1
if not errorlevel 1 (
    code --reuse-window "backend\geospatial\01_osm_graph.ipynb"
    if not errorlevel 1 exit /b 0
)
start "" "backend\geospatial\01_osm_graph.ipynb"
echo.
echo If the notebook did not open in VS Code, open this folder in VS Code
echo and select backend\geospatial\01_osm_graph.ipynb.
exit /b 0

:done
echo.
pause
goto menu

:failed
echo.
echo The selected action failed. Read the error above before continuing.
echo For dependency problems, check your internet connection and rerun option 1.
echo.
pause
goto menu

:end
echo.
echo Hawa Mode launcher closed.
endlocal
exit /b 0
