@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 goto no_python
python start_dashboard.py
set "SEMES_DASHBOARD_EXIT=%ERRORLEVEL%"
if not "%SEMES_DASHBOARD_EXIT%"=="0" goto launch_failed
exit /b 0

:no_python
echo Python was not found. Open Anaconda Prompt in this folder.
echo Run: python -m pip install -r requirements.txt
echo Then: python start_dashboard.py
pause
exit /b 1

:launch_failed
echo.
echo If packages are missing, open Anaconda Prompt in this folder.
echo Run: python -m pip install -r requirements.txt
echo Then: python start_dashboard.py
pause
exit /b %SEMES_DASHBOARD_EXIT%
