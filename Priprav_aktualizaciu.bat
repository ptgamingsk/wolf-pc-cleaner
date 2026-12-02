@echo off
cd /d "%~dp0"
if not exist ".wolf-build\Scripts\python.exe" (
  echo Najprv spusti Vytvor_EXE.bat
  pause
  exit /b 1
)
".wolf-build\Scripts\python.exe" Priprav_aktualizaciu.py
pause
