@echo off
title Sip ^& Chaos - Drinking Game Server
cd /d "%~dp0"
echo Starting Sip ^& Chaos Drinking Game on http://localhost:8080 ...
python server.py --port 8080
pause
