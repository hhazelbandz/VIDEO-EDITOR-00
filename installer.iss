; Inno Setup script: builds BeatForge-Setup.exe from the stage\ folder made by the workflow
[Setup]
AppName=Chicago Beats Studio
AppVersion=0.3.0
DefaultDirName={autopf}\BeatForge
DefaultGroupName=BeatForge
OutputDir=output
OutputBaseFilename=BeatForge-Setup
Compression=lzma
SolidCompression=yes
PrivilegesRequired=lowest
DisableProgramGroupPage=yes

[Files]
Source: "stage\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Chicago Beats Studio"; Filename: "{app}\BeatForge.exe"
Name: "{autodesktop}\Chicago Beats Studio"; Filename: "{app}\BeatForge.exe"

[Run]
Filename: "{app}\BeatForge.exe"; Description: "Launch Chicago Beats Studio"; Flags: nowait postinstall skipifsilent
