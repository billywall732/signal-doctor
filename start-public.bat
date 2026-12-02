@echo off
rem Signal Doctor for the Cloudflare Tunnel: listens on 127.0.0.1:7860 only, password required.
rem SD_PASSWORD and ANTHROPIC_API_KEY are read from .env by app.py. Never put secrets in this file.
rem cloudflared runs separately (Billy manages it); this script never touches the tunnel token.
cd /d "%~dp0"
".venv\Scripts\python.exe" app.py --public
