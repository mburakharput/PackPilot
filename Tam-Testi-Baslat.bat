@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Test-Tam-Regresyon.ps1" -Suite Full -InstallDependencies
set RESULT=%ERRORLEVEL%
echo.
echo Test komutu cikis kodu: %RESULT%
echo Gunlukler: test-sonuclari klasoru
pause
exit /b %RESULT%
