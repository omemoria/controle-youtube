@echo off
rem Abre o YouTube no perfil do player para entrar na conta (ex.: YouTube Premium, sem anuncios).
rem Faca isso uma vez com o player fechado.
cd /d "%~dp0"
python server.py --login
pause
