; Inno Setup script for the Computer Basics installer.
; Built by build-windows.ps1, which passes the version as /DAppVersion=x.y.z.
; It installs for the current Windows user only, so it never asks for an administrator password.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{4EC7D428-4BA8-440C-BAE6-8305EADC750E}
AppName=Computer Basics
AppVersion={#AppVersion}
AppPublisher=ramzafftdk
AppPublisherURL=https://github.com/ramzafftdk/FurryBallsPloppedMenacinglyontheTableInc
DefaultDirName={autopf}\Computer Basics
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\installer
OutputBaseFilename=ComputerBasics-Setup-{#AppVersion}
SetupIconFile=..\src\computer_basics\content\icon.ico
UninstallDisplayIcon={app}\ComputerBasics.exe
UninstallDisplayName=Computer Basics
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes

[Tasks]
Name: "desktopicon"; Description: "Put a Computer Basics icon on the desktop"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\ComputerBasics\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Computer Basics"; Filename: "{app}\ComputerBasics.exe"
Name: "{autodesktop}\Computer Basics"; Filename: "{app}\ComputerBasics.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ComputerBasics.exe"; Description: "Open Computer Basics now"; Flags: nowait postinstall skipifsilent
