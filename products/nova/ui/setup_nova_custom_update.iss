; ============================================================
; setup_nova_custom_update.iss — Nova Custom Update/Patch Installer
; Overwrites only changed source files at existing install location.
; No full rebuild needed — just run this after changing .py files.
; ============================================================

[Setup]
AppName=Nova Custom
AppVersion=2.1
AppId={{C2B3D4E5-F6A7-8901-BCDE-F12345678901}
DefaultDirName={localappdata}\Programs\Nova_Custom
DefaultGroupName=Nova Custom
OutputDir=dist
OutputBaseFilename=Nova_Custom_Update
SetupIconFile=nova_logo.ico
Compression=lzma2/max
SolidCompression=yes
DisableProgramGroupPage=yes
DisableDirPage=no
AppComments=This patch updates Nova Custom to the latest version.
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
Source: "..\prompt_nova_custom*.pyd"; DestDir: "{app}\_internal"; Flags: ignoreversion
Source: "..\nova*.pyd"; DestDir: "{app}\_internal"; Flags: ignoreversion
Source: "..\nova_custom*.pyd"; DestDir: "{app}\_internal"; Flags: ignoreversion
Source: "..\ui_nova*.pyd"; DestDir: "{app}\_internal"; Flags: ignoreversion
Source: "..\ui_nova_custom*.pyd"; DestDir: "{app}\_internal"; Flags: ignoreversion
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

; Launch Nova Custom after update (optional)
Filename: "{app}\Nova_Custom.exe"; Description: "Launch Nova Custom after update"; Flags: nowait postinstall skipifsilent

[Messages]
WelcomeLabel2=This will update Nova Custom to the latest version.%n%nThe update will overwrite only the changed files. Your existing Nova Custom installation and settings will be preserved.
FinishedLabel=Nova Custom has been successfully updated!%n%nYou can now run Nova Custom using your desktop shortcut.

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
