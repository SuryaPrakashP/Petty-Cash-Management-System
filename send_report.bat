@echo off
chcp 65001 >nul 2>&1

REM ========================================
REM Send Daily Email Report - UTF-8 Version
REM ========================================

REM Full paths
set PROJECT_DIR=D:\PettyCash26\Petty_Cash
set VENV_PYTHON=%PROJECT_DIR%\env\Scripts\python.exe
set LOG_DIR=%PROJECT_DIR%\logs
set LOG_FILE=%LOG_DIR%\email_report.log

REM Create logs directory
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

REM Start logging
echo ======================================== >> "%LOG_FILE%"
echo Started at: %date% %time% >> "%LOG_FILE%"
echo ======================================== >> "%LOG_FILE%"
echo Project Dir: %PROJECT_DIR% >> "%LOG_FILE%"
echo Python Path: %VENV_PYTHON% >> "%LOG_FILE%"
echo. >> "%LOG_FILE%"

REM Check if Python exists
if not exist "%VENV_PYTHON%" (
    echo ERROR: Python not found at %VENV_PYTHON% >> "%LOG_FILE%"
    exit /b 1
)

REM Change to project directory
cd /d "%PROJECT_DIR%"

REM Check if manage.py exists
if not exist "manage.py" (
    echo ERROR: manage.py not found >> "%LOG_FILE%"
    exit /b 1
)

REM Set UTF-8 encoding for Python output
set PYTHONIOENCODING=utf-8

REM Run the Django command
echo Running command... >> "%LOG_FILE%"
"%VENV_PYTHON%" manage.py send_daily_report >> "%LOG_FILE%" 2>&1

if errorlevel 1 (
    echo ERROR: Command failed >> "%LOG_FILE%"
    exit /b 1
) else (
    echo SUCCESS: Email report sent >> "%LOG_FILE%"
)

echo. >> "%LOG_FILE%"
echo Completed at: %date% %time% >> "%LOG_FILE%"
echo ======================================== >> "%LOG_FILE%"

exit /b 0