@echo off
cd /d "%~dp0"
echo Verificando atualizacoes do yt-dlp (para salvar videos)...
python -m pip install -q --disable-pip-version-check -U -r requirements.txt
if errorlevel 1 echo Sem internet ou erro no pip: salvar videos pode nao funcionar.
python server.py
pause
