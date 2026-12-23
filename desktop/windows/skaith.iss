; Installer for Windows. Called by build.sh: ISCC /DVersion=1.2.3 windows/skaith.iss
; Installs for the current user only, so it never asks for an administrator.

[Setup]
AppId={{7B1C2D0E-52A4-4E0B-9C0B-6E1A5B3F4D27}
AppName=Skaith
AppVersion={#Version}
AppPublisher=Skaith contributors
AppPublisherURL=https://github.com/ara-mkr/Skaith
AppSupportURL=https://github.com/ara-mkr/Skaith/issues
VersionInfoVersion={#Version}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
DefaultDirName={autopf}\Skaith
DisableDirPage=yes
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=Skaith-windows-x86_64-setup
SetupIconFile=..\brand\app-icon.ico
UninstallDisplayIcon={app}\Skaith.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: desktop; Description: "Put a shortcut on the desktop"; Flags: unchecked

[InstallDelete]
; Files of an older version must not linger next to the new ones. Records live elsewhere.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Skaith\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Skaith"; Filename: "{app}\Skaith.exe"; AppUserModelID: "Skaith.Desktop"
Name: "{autodesktop}\Skaith"; Filename: "{app}\Skaith.exe"; AppUserModelID: "Skaith.Desktop"; Tasks: desktop

[Run]
Filename: "{app}\Skaith.exe"; Description: "Start Skaith"; Flags: nowait postinstall skipifsilent
