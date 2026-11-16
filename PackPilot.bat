@echo off
setlocal
cd /d "%~dp0"
title PackPilot
py -3 main.py
if errorlevel 1 pause
