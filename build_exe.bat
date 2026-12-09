@echo off
rem Builds PortsBuilder.exe (run once on Windows with Python 3 installed from python.org).
rem The exe carries its own copy of the manifests, templates and bundled CIAs, so it can live anywhere.
rem It contains no game data - users supply their own game files.
cd /d "%~dp0"
where python >nul 2>&1 || goto :nopy
python -m pip install --upgrade pyinstaller || goto :err
python -m PyInstaller --noconfirm --onefile --windowed --name PortsBuilder --icon assets/icon.ico ^
  --add-data "data/manifests;data/manifests" --add-data "data/pins.json;data" --add-data "templates;templates" --add-data "assets/cia;assets/cia" --add-data "assets/icon.png;assets" ports_builder.py || goto :err
copy /y "dist\PortsBuilder.exe" "PortsBuilder.exe" >nul
echo.
echo Done: %~dp0PortsBuilder.exe
echo Double-click it, pick your game file(s) and your SD card, press "Build and install".
echo After you change the manifests, templates or bundled CIAs, run this again so the exe picks up the new copies.
pause
exit /b 0
:nopy
echo Python 3 is not installed, or not on PATH.
echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH", then double-click this file again.
pause
exit /b 1
:err
echo Build failed - see messages above.
pause
exit /b 1
