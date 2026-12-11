#define AppName "JobSpy Studio"
#define AppVersion "1.3.0"
[Setup]
AppId={{C4ED9124-8A93-4DAD-9966-AB55068EE5A6}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\JobSpy Studio
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
OutputDir=..\release
OutputBaseFilename=JobSpyStudio-Setup-{#AppVersion}
SetupIconFile=..\jobspy-studio-icon.ico
UninstallDisplayIcon={app}\JobSpyStudio.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "..\dist\JobSpyStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\JobSpyStudio.exe"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\JobSpyStudio.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\JobSpyStudio.exe"; Description: "Open JobSpy Studio"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\JobSpyStudio.exe"; Parameters: "--background --disable"; Flags: runhidden waituntilterminated; RunOnceId: "DisableJobSpyBackground"

; Workspace data under LocalAppData\JobSpy Studio is deliberately preserved.
