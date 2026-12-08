; DesktopFoldBox Windows installer
; Requires Inno Setup 6. The installer is per-user and does not require admin rights.

#define AppName "DesktopFoldBox"
#define AppPublisher "AhTy"
#define AppExeName "DesktopFoldBox.exe"
#ifndef AppVersion
  #define AppVersion "1.1.2"
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\DesktopFoldBox"
#endif
#ifndef OutputDir
  #define OutputDir "..\release\v" + AppVersion + "\installer"
#endif

[Setup]
AppId={{B2C3B6E1-4A3A-4E54-9D80-DB7F22D9A111}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=DesktopFoldBox_Setup_v{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#AppExeName}
CloseApplications=yes
RestartApplications=no

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"

[Run]
Filename: "{app}\{#AppExeName}"; Description: "启动 {#AppName}"; Flags: postinstall nowait skipifsilent

; Do not delete config, data, logs, or user-created box directories on uninstall.
