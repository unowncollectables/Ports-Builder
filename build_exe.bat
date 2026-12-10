@echo off
rem Builds PortsBuilder.exe (run once on Windows with Python 3 installed from python.org).
rem The exe carries its own copy of the manifests, templates and port payloads, so it can live anywhere.
rem It contains no game data and no finished .cia - the installer is assembled on the user's PC at build time.
cd /d "%~dp0"
where python >nul 2>&1 || goto :nopy
python -m pip install --upgrade pyinstaller || goto :err
python -m PyInstaller --noconfirm --onefile --windowed --name PortsBuilder --icon assets/icon.ico ^
  --hidden-import pb.games.sam --hidden-import pb.games.jk --hidden-import pb.games.jak ^
  --add-data "data/manifests;data/manifests" --add-data "data/pins.json;data" --add-data "templates;templates" --add-data "assets/payload;assets/payload" --add-data "assets/icon.png;assets" ports_builder.py || goto :err
copy /y "dist\PortsBuilder.exe" "PortsBuilder.exe" >nul
echo.
echo Done: %~dp0PortsBuilder.exe
echo Double-click it, pick your game file(s) and your SD card, press "Build and install".
echo After you change the manifests, templates or payloads, run this again so the exe picks up the new copies.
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
