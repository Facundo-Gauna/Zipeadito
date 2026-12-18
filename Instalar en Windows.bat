@echo off
rem Instala Zipeadito. Pide confirmacion antes de cada paso.
py -3 "%~dp0instalar.py" || python "%~dp0instalar.py"
pause
