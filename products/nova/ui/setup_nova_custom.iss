[Setup]
AppName=Nova Custom
AppVersion=2.0
DefaultDirName={localappdata}\Programs\Nova_Custom
DefaultGroupName=Nova Custom
OutputDir=dist
OutputBaseFilename=Nova_Custom_Setup
SetupIconFile=nova_logo.ico
Compression=lzma2/max
SolidCompression=yes
DisableProgramGroupPage=yes
DisableDirPage=no

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\Nova_Custom\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Nova Custom"; Filename: "{app}\Nova_Custom.exe"
Name: "{userdesktop}\Nova Custom"; Filename: "{app}\Nova_Custom.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Nova_Custom.exe"; Description: "{cm:LaunchProgram,Nova Custom}"; Flags: nowait postinstall skipifsilent

; Hide internal files from customers after installation
Filename: "{sys}\attrib.exe"; Parameters: "+h ""{app}\_internal"""; Flags: runhidden waituntilterminated
Filename: "{sys}\attrib.exe"; Parameters: "+h ""{app}\unins000.dat"""; Flags: runhidden waituntilterminated
Filename: "{sys}\attrib.exe"; Parameters: "+h ""{app}\unins000.exe"""; Flags: runhidden waituntilterminated
