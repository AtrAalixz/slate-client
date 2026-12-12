; Inno Setup script - builds SlateClient-Setup.exe
[Setup]
AppName=Slate Client
AppVersion=1.0
AppPublisher=Slate Client
DefaultDirName={autopf}\Slate Client
DefaultGroupName=Slate Client
OutputDir=installer
OutputBaseFilename=SlateClient-Setup
SetupIconFile=assets\logo.ico
UninstallDisplayIcon={app}\SlateClient.exe
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"

[Files]
Source: "dist\SlateClient.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Slate Client"; Filename: "{app}\SlateClient.exe"
Name: "{autodesktop}\Slate Client"; Filename: "{app}\SlateClient.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\SlateClient.exe"; Description: "Launch Slate Client"; Flags: nowait postinstall skipifsilent
