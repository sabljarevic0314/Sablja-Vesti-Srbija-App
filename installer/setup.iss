; Inno Setup script for Sablja Vesti Srbija. Build with build.ps1 (or: ISCC.exe /DAppVersion=1.1.0 installer\setup.iss).
#define AppName "Sablja Vesti Srbija"
#ifndef AppVersion
  #define AppVersion "1.1.0"
#endif
#define AppExe "SabljaVestiSrbija.exe"

[Setup]
AppId={{E069457F-C40C-45AF-82BA-6B8D3558CA29}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Sablja
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=SabljaVestiSrbija-Setup
ChangesAssociations=yes
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\build\app\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; after an update the app starts itself again (see vesti\updater.py)
Filename: "{app}\{#AppExe}"; Flags: nowait runasoriginaluser; Check: Relaunch

; Articles and settings live in %LOCALAPPDATA%\Sablja Vesti Srbija and are kept on uninstall.

[Code]
function Relaunch: Boolean;
begin
  Result := ExpandConstant('{param:relaunch|0}') = '1';
end;
