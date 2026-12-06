; Instahoor Model Builder installer (built by GitHub Actions; see .github/workflows/modelbuilder.yml)
; Installs for the current Windows user only: no admin password needed, no "allow changes" prompt.
#ifndef MyVersion
  #define MyVersion "0.0.0"
#endif
#define MyName "Instahoor Model Builder"
#define MyExe "InstahoorModelBuilder.exe"

[Setup]
AppId={{B7E2C4A1-6F1D-4C55-9C3E-2B8F7A9D1E44}
AppName={#MyName}
AppVersion={#MyVersion}
AppPublisher=Instahoor
DefaultDirName={localappdata}\Programs\{#MyName}
DefaultGroupName={#MyName}
DisableProgramGroupPage=yes
DisableDirPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=InstahoorModelBuilder-Setup-{#MyVersion}
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#MyExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Put an icon on the desktop"; Flags: checkedonce

[Files]
Source: "..\dist\InstahoorModelBuilder\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\app\VERSION"; DestDir: "{app}"; DestName: "version.txt"; Flags: ignoreversion

[InstallDelete]
; old app files from an earlier version (the user's models live in C:\Instahoor and are never touched)
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{userprograms}\{#MyName}"; Filename: "{app}\{#MyExe}"
Name: "{userdesktop}\{#MyName}"; Filename: "{app}\{#MyExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyExe}"; Description: "Open {#MyName}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#MyExe}"; Flags: nowait; Check: Relaunch

[Code]
function Relaunch: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:RELAUNCH|0}') = '1');
end;
