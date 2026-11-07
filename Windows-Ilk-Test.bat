@echo off
setlocal
cd /d "%~dp0"
echo [1/3] Python surumu kontrol ediliyor...
py -3 --version || goto fail
echo [2/3] Gerekli kutuphaneler yukleniyor...
py -3 -m pip install -r requirements.txt || goto fail
echo [3/3] Testler calistiriliyor...
py -3 -m pytest -q tests || goto fail
echo Testler basarili. Paketleme Merkezi aciliyor...
py -3 main.py
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo.
echo Bir hata olustu. Yukaridaki hata mesajini paylasin.
pause
exit /b 1
