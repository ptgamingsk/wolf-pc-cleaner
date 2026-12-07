@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=py -3"
py -3 --version >nul 2>&1
if errorlevel 1 set "PYTHON=python"
%PYTHON% --version
if errorlevel 1 goto error
if not exist ".wolf-build\Scripts\python.exe" (
  %PYTHON% -m venv .wolf-build
  if errorlevel 1 goto error
)
".wolf-build\Scripts\python.exe" -m pip install pyinstaller==6.22.3 PySide6-Essentials==6.8.3
if errorlevel 1 goto error
".wolf-build\Scripts\python.exe" build_wolf_icon.py
if errorlevel 1 goto error
".wolf-build\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed --noupx --exclude-module tkinter --runtime-hook wolf_boot_log.py --icon wolf.ico --name "WOLF PC Cleaner" "WOLF_PC_Cleaner_1_2.pyw"
if errorlevel 1 goto error
if not exist "dist\WOLF PC Cleaner.exe" goto error
echo.
echo HOTOVO: dist\WOLF PC Cleaner.exe
explorer "%~dp0dist"
pause
exit /b 0
:error
echo.
echo CHYBA: EXE sa nepodarilo vytvorit. Skontroluj Python a internet.
pause
exit /b 1
