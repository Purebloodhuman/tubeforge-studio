; TubeForge Studio — Inno Setup 6 Windows Installer Script
; Single smart installer supporting both NVIDIA GPU (CUDA) and CPU-only Windows PCs.
; Installs per-user into %LOCALAPPDATA%\TubeForge Studio (no Admin UAC needed, preserves venv on upgrade).

#ifndef AppVersion
  #define AppVersion "0.4.2"
#endif

#ifndef StageDir
  #define StageDir "..\dist\staging_tubeforge\TubeForge-Studio"
#endif

#ifndef OutputDir
  #define OutputDir "..\dist"
#endif

#ifndef OutputName
  #define OutputName "TubeForge-Studio-Setup-v0.4.2-Windows"
#endif

#define AppName "TubeForge Studio"
#define AppPublisher "Purebloodhuman"
#define AppURL "https://github.com/Purebloodhuman/tubeforge-studio"

[Setup]
AppId={{8F6D3C1E-9B42-4A71-9E25-3D4A1F7C2048}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} v{#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}/issues
AppUpdatesURL={#AppURL}/releases
DefaultDirName={localappdata}\TubeForge Studio
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename={#OutputName}
SetupIconFile=..\assets\tubeforge.ico
UninstallDisplayIcon={app}\assets\tubeforge.ico
UninstallDisplayName={#AppName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &Desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}\{#AppName}"; Filename: "{app}\start.bat"; WorkingDir: "{app}"; IconFilename: "{app}\assets\tubeforge.ico"; Comment: "Launch TubeForge Studio (YouTube Downloader + GPU Whisper Subtitle Studio)"
Name: "{autoprograms}\{#AppName}\Update yt-dlp"; Filename: "{app}\update_ytdlp.bat"; WorkingDir: "{app}"; IconFilename: "{app}\assets\tubeforge.ico"; Comment: "Update yt-dlp to the latest version"
Name: "{autoprograms}\{#AppName}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\start.bat"; WorkingDir: "{app}"; IconFilename: "{app}\assets\tubeforge.ico"; Comment: "Launch TubeForge Studio"; Tasks: desktopicon

[Run]
Filename: "{app}\start.bat"; WorkingDir: "{app}"; Description: "Launch {#AppName} now (runs automatic GPU/CPU setup on first launch)"; Flags: nowait postinstall skipifsilent shellexec

[UninstallDelete]
Type: filesandordirs; Name: "{app}\backend\.venv"
Type: filesandordirs; Name: "{app}\backend\temp"
Type: filesandordirs; Name: "{app}\backend\__pycache__"
Type: filesandordirs; Name: "{app}\backend\services\__pycache__"
Type: filesandordirs; Name: "{app}\backend\utils\__pycache__"
