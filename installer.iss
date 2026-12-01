; Inno Setup script: builds BeatForge-Setup.exe from the stage\ folder made by the workflow
[Setup]
AppName=BeatForge Studio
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
Name: "{autoprograms}\BeatForge Studio"; Filename: "{app}\BeatForge.exe"
Name: "{autodesktop}\BeatForge Studio"; Filename: "{app}\BeatForge.exe"

[Run]
Filename: "{app}\BeatForge.exe"; Description: "Launch BeatForge Studio"; Flags: nowait postinstall skipifsilent
