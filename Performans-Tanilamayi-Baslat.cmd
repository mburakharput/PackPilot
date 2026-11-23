@echo off
setlocal
cd /d "%~dp0"
title PackPilot - MediaSist Performans Tanilama
where powershell.exe >nul 2>&1
if errorlevel 1 (
  echo HATA: Windows PowerShell bulunamadi.
  goto :finish
)
if not exist "%~dp0Test-Performans-Tanilama.ps1" (
  echo HATA: Test-Performans-Tanilama.ps1 bulunamadi.
  echo ZIP dosyasini once bir klasore cikarin. Dosyalari ZIP icinden tek tek acmayin.
  goto :finish
)
if not exist "%~dp0performans_tanilama.py" (
  echo HATA: performans_tanilama.py bulunamadi.
  echo ZIP dosyasini once bir klasore cikarin.
  goto :finish
)
echo PackPilot - MediaSist Performans Tanilama
echo =====================================
echo.
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Test-Performans-Tanilama.ps1" %*
set "code=%ERRORLEVEL%"
echo.
if not "%code%"=="0" echo Tanilama tamamlanamadi. Hata kodu: %code%
:finish
echo.
echo Bu pencereyi kapatmak icin bir tusa basin.
pause >nul
endlocal
