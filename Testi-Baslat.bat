@echo off
setlocal
cd /d "%~dp0"
echo ======================================
echo PackPilot - Test Secimi
echo ======================================
echo 1 - Hizli kontrol (secili kritik testler)
echo 2 - Standart test (onerilen)
echo 3 - Tam regresyon (tum testler)
echo.
set "SUITE=Standard"
set /p "CHOICE=Secim [1/2/3, Enter=2]: "
if "%CHOICE%"=="1" set "SUITE=Quick"
if "%CHOICE%"=="2" set "SUITE=Standard"
if "%CHOICE%"=="3" set "SUITE=Full"
if not "%CHOICE%"=="" if not "%CHOICE%"=="1" if not "%CHOICE%"=="2" if not "%CHOICE%"=="3" (
  echo Gecersiz secim. Test baslatilmadi.
  pause
  exit /b 2
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Test-Tam-Regresyon.ps1" -Suite %SUITE% -InstallDependencies
set "RESULT=%ERRORLEVEL%"
echo.
echo Test cikis kodu: %RESULT%
echo Gunlukler: test-sonuclari klasoru
pause
exit /b %RESULT%
