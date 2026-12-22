; Installazione per il solo utente corrente: nessun permesso di amministratore.
[Setup]
AppId={{6E0B8E0B-3B0C-4C57-9E5F-7D3A5C1B9F42}
AppName=DEV HUB
AppVersion={#Version}
AppPublisher=DEV HUB contributors
AppPublisherURL=https://github.com/Mats324/dev-hub
DefaultDirName={userpf}\DEV HUB
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
AppMutex=DevHubInstalled
OutputDir=..\dist
OutputBaseFilename=DevHub-{#Version}-setup
SetupIconFile=..\build\devhub.ico
UninstallDisplayIcon={app}\DevHub.exe
LicenseFile=..\LICENSE
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[InstallDelete]
; I file della versione precedente: i dati dell'utente stanno altrove.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\DevHub\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\DEV HUB"; Filename: "{app}\DevHub.exe"; AppUserModelID: "DevHub.DevHub"
Name: "{userdesktop}\DEV HUB"; Filename: "{app}\DevHub.exe"; AppUserModelID: "DevHub.DevHub"; Tasks: desktopicon

[Run]
Filename: "{app}\DevHub.exe"; Description: "{cm:LaunchProgram,DEV HUB}"; Flags: nowait postinstall skipifsilent

[Code]
const RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';

procedure CurUninstallStepChanged(Step: TUninstallStep);
var Command: String;
begin
  { Avvio con Windows: si toglie solo se porta a questa copia. }
  if (Step = usUninstall) and RegQueryStringValue(HKCU, RunKey, 'DEV HUB', Command) then
    if Pos(Lowercase(ExpandConstant('{app}')), Lowercase(Command)) > 0 then
      RegDeleteValue(HKCU, RunKey, 'DEV HUB');
end;
