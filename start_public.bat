@echo off
title Sip ^& Chaos - Party Server + Public 4G/5G Voting Link
cd /d "%~dp0"
echo Starting Sip ^& Chaos with Public 4G/5G Voting Tunnel (zero-install)...
python server.py --port 8080 --public
pause
