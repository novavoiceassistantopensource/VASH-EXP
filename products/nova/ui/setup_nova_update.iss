; ============================================================
; setup_nova_update.iss — Nova Update/Patch Installer
; Overwrites only changed source files at existing install location.
; No full rebuild needed — just run this after changing .py files.
; ============================================================

[Setup]
AppName=Nova
AppVersion=2.1
AppId={{B1A2C3D4-E5F6-7890-ABCD-EF1234567890}
DefaultDirName={localappdata}\Programs\Nova
DefaultGroupName=Nova
OutputDir=dist
OutputBaseFilename=Nova_Update
SetupIconFile=nova_logo.ico
Compression=lzma2/max
SolidCompression=yes
DisableProgramGroupPage=yes
DisableDirPage=no
; Show "Update" message to user
AppComments=This patch updates Nova to the latest version.
; Don't create new shortcuts (update only)
CreateUninstallRegKey=no
UpdateUninstallLogAppName=no

[InstallDelete]
; Delete all variants of compiled .pyd files from both root and _internal
Type: files; Name: "{app}\nova*.pyd"
Type: files; Name: "{app}\_internal\nova*.pyd"
Type: files; Name: "{app}\ui_nova*.pyd"
Type: files; Name: "{app}\_internal\ui_nova*.pyd"
Type: files; Name: "{app}\prompt_nova*.pyd"
Type: files; Name: "{app}\_internal\prompt_nova*.pyd"
Type: files; Name: "{app}\activation*.pyd"
Type: files; Name: "{app}\_internal\activation*.pyd"
Type: files; Name: "{app}\window_capture*.pyd"
Type: files; Name: "{app}\_internal\window_capture*.pyd"
Type: files; Name: "{app}\code_agent*.pyd"
Type: files; Name: "{app}\_internal\code_agent*.pyd"
Type: files; Name: "{app}\detect*.pyd"
Type: files; Name: "{app}\_internal\detect*.pyd"
Type: files; Name: "{app}\enroll*.pyd"
Type: files; Name: "{app}\_internal\enroll*.pyd"
Type: files; Name: "{app}\Tools\*.pyd"
Type: files; Name: "{app}\_internal\Tools\*.pyd"
Type: files; Name: "{app}\_internal\Tools\__pycache__\*.*"
Type: files; Name: "{app}\Tools\__pycache__\*.*"

[Files]
; ── Compiled .pyd binaries (Cython output) ───────────────────
Source: "..\prompt_nova*.pyd"; DestDir: "{app}\_internal"; Flags: ignoreversion
Source: "..\nova*.pyd"; DestDir: "{app}\_internal"; Flags: ignoreversion
Source: "..\ui_nova*.pyd"; DestDir: "{app}\_internal"; Flags: ignoreversion
Source: "..\activation*.pyd"; DestDir: "{app}\_internal"; Flags: ignoreversion
Source: "..\code_agent*.pyd"; DestDir: "{app}\_internal"; Flags: ignoreversion
Source: "..\window_capture*.pyd"; DestDir: "{app}\_internal"; Flags: ignoreversion

; Tools compiled binaries and assets
Source: "..\Tools\*.pyd"; DestDir: "{app}\_internal\Tools"; Flags: ignoreversion
Source: "..\Tools\__init__.py"; DestDir: "{app}\_internal\Tools"; Flags: ignoreversion
Source: "..\Tools\*.ps1"; DestDir: "{app}\_internal\Tools"; Flags: ignoreversion
Source: "..\Tools\*.jpg"; DestDir: "{app}\_internal\Tools"; Flags: ignoreversion

; Frontend UI (HTML Assets)
Source: "index.html"; DestDir: "{app}\_internal"; Flags: ignoreversion
Source: "index.html"; DestDir: "{app}"; Flags: ignoreversion
Source: "nova_bg.jpg"; DestDir: "{app}\_internal"; Flags: ignoreversion
Source: "nova_bg.jpg"; DestDir: "{app}"; Flags: ignoreversion

[Run]
; Hide internal files again after update
Filename: "{sys}\attrib.exe"; Parameters: "+h ""{app}\_internal"""; Flags: runhidden waituntilterminated
Filename: "{sys}\attrib.exe"; Parameters: "+h ""{app}\unins000.dat"""; Flags: runhidden waituntilterminated
Filename: "{sys}\attrib.exe"; Parameters: "+h ""{app}\unins000.exe"""; Flags: runhidden waituntilterminated

; Launch Nova after update (optional)
Filename: "{app}\Nova.exe"; Description: "Launch Nova after update"; Flags: nowait postinstall skipifsilent

[Messages]
WelcomeLabel2=This will update Nova to the latest version.%n%nThe update will overwrite only the changed files. Your existing Nova installation and settings will be preserved.
FinishedLabel=Nova has been successfully updated!%n%nYou can now run Nova using your desktop shortcut.

[Code]
function InitializeSetup(): Boolean;
var
  ResultCode: Integer;
begin
  Exec('taskkill', '/f /im MJ.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Exec('taskkill', '/f /im MJ_Custom.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Exec('taskkill', '/f /im Nova.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Exec('taskkill', '/f /im Nova_Custom.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Exec('taskkill', '/f /im Eleven.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Result := True;
end;
