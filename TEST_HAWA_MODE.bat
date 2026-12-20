@echo off
REM ==========================================================================
REM  HAWA MODE - one-click test runner (Windows CMD / PowerShell)
REM  Runs the full offline test suite, the original workstream suites, and
REM  optionally the LIVE Open-Meteo tests. Shows a final PASS/FAIL summary.
REM  No AWS account or credentials are needed or used.
REM ==========================================================================
setlocal EnableExtensions
title Hawa Mode Tests
cd /d "%~dp0"
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "HAWA_STORAGE_BACKEND=local"
set "MAIN_RESULT=FAIL"
set "ORIG_RESULT=NOT RUN"
set "LIVE_RESULT=NOT RUN"

echo.
echo ==========================================================================
echo   HAWA MODE  -  TEST SUITE
echo ==========================================================================
if not exist "%~dp0backend\api\app.py" goto err_not_extracted

echo [1/5] Looking for Python 3.12, 3.13 or 3.14 (64-bit)...
set "PYEXE="
call :try_python "py -3.12"
if not defined PYEXE call :try_python "py -3.13"
if not defined PYEXE call :try_python "py -3.14"
if not defined PYEXE call :try_python "python"
if not defined PYEXE call :try_python "python3"
if not defined PYEXE goto err_python
echo       Using: %PYEXE%

echo [2/5] Preparing virtual environment .venv ...
if exist ".venv\Scripts\python.exe" goto venv_exists
%PYEXE% -m venv .venv
if errorlevel 1 goto err_venv
:venv_exists
set "VPY=%CD%\.venv\Scripts\python.exe"
"%VPY%" scripts\check_setup.py --python
if not errorlevel 1 goto venv_ok
rmdir /s /q .venv
%PYEXE% -m venv .venv
if errorlevel 1 goto err_venv
:venv_ok
call ".venv\Scripts\activate.bat"

echo [3/5] Checking pinned test dependencies...
"%VPY%" scripts\check_requirements.py requirements.txt requirements-dev.txt
if not errorlevel 1 goto deps_ok
echo       Installing requirements-dev.txt - first run can take 3-10 minutes and needs internet.
"%VPY%" -m pip install --disable-pip-version-check --upgrade pip
"%VPY%" -m pip install --disable-pip-version-check -r requirements-dev.txt
if errorlevel 1 goto err_deps
"%VPY%" scripts\check_requirements.py requirements.txt requirements-dev.txt --mark
:deps_ok
if not exist reports mkdir reports

echo.
echo [4/5] Running the integrated offline test suite (no internet, no AWS)...
echo --------------------------------------------------------------------------
"%VPY%" -m pytest tests -rs --junitxml=reports\test_results.xml
"%VPY%" scripts\test_summary.py reports\test_results.xml
if not errorlevel 1 set "MAIN_RESULT=PASS"

echo.
echo [5/5] Running the ORIGINAL workstream test suites (archived, unchanged code)...
set "ORIG_RESULT=PASS"
pushd "archive\original_workstreams\tejaswee"
"%VPY%" -m pytest -q -p no:cacheprovider
if errorlevel 1 set "ORIG_RESULT=FAIL"
popd
pushd "archive\original_workstreams\rahul"
"%VPY%" -m pytest -q -p no:cacheprovider
if errorlevel 1 set "ORIG_RESULT=FAIL"
popd

echo.
echo --------------------------------------------------------------------------
echo  Optional: LIVE Open-Meteo tests make real HTTP requests (needs internet).
echo  They verify the provider response format and run a real ingestion.
echo --------------------------------------------------------------------------
choice /C YN /T 20 /D N /M "Run LIVE Open-Meteo tests now? Y/N (default N in 20 s)"
if errorlevel 2 goto summary
set "HAWA_LIVE_TESTS=1"
set "LIVE_RESULT=PASS"
"%VPY%" scripts\verify_providers.py
if errorlevel 1 set "LIVE_RESULT=FAIL"
"%VPY%" -m pytest tests\live -rs --junitxml=reports\test_results_live.xml
if errorlevel 1 set "LIVE_RESULT=FAIL"
set "HAWA_LIVE_TESTS="

:summary
echo.
echo ==========================================================================
echo   FINAL SUMMARY
echo   Integrated offline suite      : %MAIN_RESULT%
echo   Original workstream suites    : %ORIG_RESULT%
echo   Live Open-Meteo tests         : %LIVE_RESULT%
echo   JUnit report                  : reports\test_results.xml
echo ==========================================================================
goto end_pause

:try_python
%~1 -c "import sys; raise SystemExit(0 if (3,12) <= sys.version_info[:2] <= (3,14) and sys.maxsize > 2**32 else 1)" >nul 2>&1
if not errorlevel 1 set "PYEXE=%~1"
exit /b 0

:err_not_extracted
echo [ERROR] Please EXTRACT the ZIP file first, then run TEST_HAWA_MODE.bat from the extracted folder.
goto end_pause
:err_python
echo [ERROR] No supported Python found. Install 64-bit Python 3.12 from https://www.python.org/downloads/windows/
echo         and tick "Add python.exe to PATH", then run this file again.
goto end_pause
:err_venv
echo [ERROR] Could not create the virtual environment in .venv
goto end_pause
:err_deps
echo [ERROR] Installing test dependencies failed. Check your internet connection and retry.
goto end_pause

:end_pause
echo.
pause
endlocal
exit /b 0
