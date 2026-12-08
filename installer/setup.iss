; Inno Setup script for Bangla Voice Typing (Per-user Windows 10/11 64-bit)
; No administrator privileges required. Performs 100% clean uninstall and fresh reinstall.

#define MyAppName "Bangla Voice Typing"
#define MyAppVersion "1.0.0"
#define MyAppExeName "BanglaVoiceTyping.exe"
#define MyAppRegName "BanglaVoiceTyping"

[Setup]
AppId={{8F2A91B4-4E73-4C6A-9D81-7B3E2A190F52}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Maulana Mahmudul Hasan Arman
VersionInfoVersion=1.0.0.0
VersionInfoCompany=Maulana Mahmudul Hasan Arman
VersionInfoDescription=Universal Voice Typing Windows Installer
VersionInfoProductName={#MyAppName}
VersionInfoCopyright=Copyright (c) 2026 Maulana Mahmudul Hasan Arman
DefaultDirName={localappdata}\Programs\BanglaVoiceTyping
DefaultGroupName={#MyAppName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=BanglaVoiceTyping-Setup
SetupIconFile=..\assets\icons\app.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
CloseApplications=yes
CloseApplicationsFilter=*.exe
Compression=lzma2
WizardStyle=modern

[Languages]
; Official Inno Setup does not bundle a built-in Bengali .isl file.
; English is enabled so CI compiles reliably; you can add a community Bengali.isl later if desired.
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "startup"; Description: "Start Bangla Voice Typing automatically when Windows starts"; GroupDescription: "Startup options:"; Flags: unchecked

[Files]
; Includes BanglaVoiceTyping.exe, _internal\, runtime DLLs, bundled Zipformer + Silero VAD models, icons, and fonts
Source: "..\dist\BanglaVoiceTyping\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#MyAppRegName}"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: startup

[UninstallDelete]
; Remove all user settings, logs, downloaded models, and any leftover files in the install folder
Type: filesandordirs; Name: "{userappdata}\BanglaVoiceTyping"
Type: filesandordirs; Name: "{localappdata}\BanglaVoiceTyping"
Type: filesandordirs; Name: "{app}"
Type: files; Name: "{autodesktop}\{#MyAppName}.lnk"
Type: filesandordirs; Name: "{group}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure KillRunningBanglaVoice();
var
  ResultCode: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM {#MyAppExeName}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(350);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  KillRunningBanglaVoice();
  Result := '';
end;

function InitializeUninstall(): Boolean;
begin
  KillRunningBanglaVoice();
  Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    { Remove Windows startup entry even if enabled later from inside Settings }
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', '{#MyAppRegName}');
    { Double-check AppData, LocalAppData, and install directory are completely removed }
    DelTree(ExpandConstant('{userappdata}\BanglaVoiceTyping'), True, True, True);
    DelTree(ExpandConstant('{localappdata}\BanglaVoiceTyping'), True, True, True);
    DelTree(ExpandConstant('{app}'), True, True, True);
  end;
end;
