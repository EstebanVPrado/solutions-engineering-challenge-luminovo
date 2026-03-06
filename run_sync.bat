@echo off
REM ERP to Luminovo Stock Sync - Windows batch launcher
REM Use with Task Scheduler for daily runs.
REM Ensure .env or environment variables are set before running.

REM Project root = directory containing erp_luminovo_sync package
cd /d "%~dp0"

REM Activate virtual environment if it exists
if exist ".venv\Scripts\activate.bat" (
    call .venv\Scripts\activate.bat
)

REM Run the sync (package is in current directory)
python -m erp_luminovo_sync.main

exit /b %ERRORLEVEL%
