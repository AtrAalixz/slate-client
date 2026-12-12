name: Build Slate Client installer
on:
  push:
    tags: ["v*"]
  workflow_dispatch:

jobs:
  windows:
    runs-on: windows-latest
    permissions:
      contents: write
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install customtkinter pillow minecraft-launcher-lib requests pyinstaller
      - run: pyinstaller --onefile --windowed --name SlateClient --icon assets\logo.ico --add-data "assets;assets" --collect-all customtkinter slate_launcher.py
      - run: choco install innosetup -y --no-progress
      - run: '& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer.iss'
      - uses: actions/upload-artifact@v4
        with:
          name: SlateClient-Setup
          path: installer/SlateClient-Setup.exe
      - uses: softprops/action-gh-release@v2
        if: startsWith(github.ref, 'refs/tags/')
        with:
          files: installer/SlateClient-Setup.exe
