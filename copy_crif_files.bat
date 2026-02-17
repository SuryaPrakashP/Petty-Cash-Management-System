@echo off
setlocal enabledelayedexpansion

REM Set source and destination paths
set "SOURCE=D:\LeadConnectLive\LeadTemplateApplication\Uploads\crif_reports"
set "DEST=D:\CRIFAVA"

REM Create destination folder if it doesn't exist
if not exist "%DEST%" mkdir "%DEST%"

REM Copy all JSON files
echo Copying JSON files from %SOURCE% to %DEST%...
xcopy "%SOURCE%\*.json" "%DEST%\" /Y /I

echo.
echo Copy completed!
echo Total files in destination:
dir /b "%DEST%\*.json" | find /c ".json"

pause