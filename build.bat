@echo off
pip install customtkinter pillow minecraft-launcher-lib requests pyinstaller
pyinstaller --onefile --windowed --name SlateClient --icon assets\logo.ico --add-data "assets;assets" --collect-all customtkinter slate_launcher.py
where iscc >nul 2>nul && iscc installer.iss
echo.
echo Portable app:  dist\SlateClient.exe
echo Installer:     installer\SlateClient-Setup.exe  (needs Inno Setup, jrsoftware.org)
