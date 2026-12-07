; WOLF PC Cleaner, per-user installation
#ifndef AppVersion
  #error AppVersion must be supplied by the build
#endif
[Setup]
AppId={{F7930955-17BE-4706-94F3-3DD0F649889A}
AppName=WOLF PC Cleaner
AppVersion={#AppVersion}
AppPublisher=PTGamingSK
AppPublisherURL=https://ptgamingsk.github.io/
AppSupportURL=https://github.com/ptgamingsk/wolf-pc-cleaner/issues
DefaultDirName={localappdata}\Programs\WOLF PC Cleaner
DefaultGroupName=WOLF PC Cleaner
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0
UninstallDisplayIcon={app}\WOLF-PC-Cleaner.exe
OutputDir=release\v{#AppVersion}
OutputBaseFilename=WOLF-PC-Cleaner-Setup
SetupIconFile=wolf.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
VersionInfoVersion={#AppVersion}
VersionInfoCompany=PTGamingSK
VersionInfoDescription=WOLF PC Cleaner Setup
[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
#ifdef WithSlovak
Name: "slovak"; MessagesFile: "compiler:Languages\Slovak.isl"
#endif
#ifdef WithCzech
Name: "czech"; MessagesFile: "compiler:Languages\Czech.isl"
#endif
[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
[Files]
Source: "release\v{#AppVersion}\WOLF-PC-Cleaner.exe"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{autoprograms}\WOLF PC Cleaner"; Filename: "{app}\WOLF-PC-Cleaner.exe"; WorkingDir: "{app}"; AppUserModelID: "PTGamingSK.WOLF.PCCleaner"
Name: "{autodesktop}\WOLF PC Cleaner"; Filename: "{app}\WOLF-PC-Cleaner.exe"; WorkingDir: "{app}"; Tasks: desktopicon; AppUserModelID: "PTGamingSK.WOLF.PCCleaner"
[Run]
Filename: "{app}\WOLF-PC-Cleaner.exe"; Description: "{cm:LaunchProgram,WOLF PC Cleaner}"; Flags: nowait postinstall skipifsilent
[UninstallDelete]
Type: files; Name: "{app}\WOLF-PC-Cleaner.exe.previous"
Type: files; Name: "{app}\WOLF-PC-Cleaner.exe.update-error.txt"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Existing: String;
begin
  if CurUninstallStep = usUninstall then
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'WOLF PC Cleaner', Existing) then
      if CompareText(Existing, '"' + ExpandConstant('{app}\WOLF-PC-Cleaner.exe') + '"') = 0 then
        RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'WOLF PC Cleaner');
end;
