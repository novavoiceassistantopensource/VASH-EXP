[Setup]
AppName=Nova
AppVersion=2.0
DefaultDirName={localappdata}\Programs\Nova
DefaultGroupName=Nova
OutputDir=dist
OutputBaseFilename=Nova_Setup
SetupIconFile=nova_logo.ico
Compression=lzma2/max
SolidCompression=yes
DisableProgramGroupPage=yes
DisableDirPage=no

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\Nova\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Nova"; Filename: "{app}\Nova.exe"
Name: "{userdesktop}\Nova"; Filename: "{app}\Nova.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Nova.exe"; Description: "{cm:LaunchProgram,Nova}"; Flags: nowait postinstall skipifsilent

; Hide internal files from customers after installation
Filename: "{sys}\attrib.exe"; Parameters: "+h ""{app}\_internal"""; Flags: runhidden waituntilterminated
Filename: "{sys}\attrib.exe"; Parameters: "+h ""{app}\unins000.dat"""; Flags: runhidden waituntilterminated
Filename: "{sys}\attrib.exe"; Parameters: "+h ""{app}\unins000.exe"""; Flags: runhidden waituntilterminated
