@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\tests\Test-Windows.ps1" %*
exit /b %ERRORLEVEL%
