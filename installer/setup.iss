; Inno Setup script for Bangla Voice Typing (Per-user Windows 10/11 64-bit)
; No administrator privileges required.

#define MyAppName "Bangla Voice Typing"
#define MyAppVersion "1.0.0"
#define MyAppExeName "BanglaVoiceTyping.exe"
#define MyAppRegName "BanglaVoiceTyping"

[Setup]
AppId={{8F2A91B4-4E73-4C6A-9D81-7B3E2A190F52}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Bangla Voice Typing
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
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
; Official Inno Setup does not bundle a built-in Bengali .isl file.
; English is enabled so CI compiles reliably; you can add a community Bengali.isl later if desired.
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "startup"; Description: "Start Bangla Voice Typing automatically when Windows starts"; GroupDescription: "Startup options:"; Flags: unchecked

[Files]
; Includes BanglaVoiceTyping.exe, _internal\, sherpa-onnx DLLs, PortAudio DLLs, bundled Bengali model, icons, and fonts
Source: "..\dist\BanglaVoiceTyping\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#MyAppRegName}"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: startup

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
