[Setup]
AppId=DesignXDevelop.Crimson
AppName=Crimson
AppPublisher=Design X Develop LLC
AppVersion={#Version}
VersionInfoVersion={#Version}.0
DefaultDirName={localappdata}\Programs\Crimson
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
SetupIconFile=crimson.ico
UninstallDisplayIcon={app}\Crimson.exe
UninstallFilesDir={localappdata}\Programs\Crimson Uninstall
OutputBaseFilename=Crimson-Windows-x86_64-Setup
Compression=lzma2
SolidCompression=yes
ChangesEnvironment=yes
CloseApplications=no
WizardStyle=modern

[Files]
Source: "{#Stage}\Crimson\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Crimson"; Filename: "{app}\Crimson.exe"; WorkingDir: "{%USERPROFILE}"

[Run]
Filename: "{app}\bin\crimson.exe"; Parameters: "setup --skills-only"; StatusMsg: "Linking the Crimson agent skill..."; Flags: runhidden waituntilterminated
Filename: "{app}\Crimson.exe"; WorkingDir: "{%USERPROFILE}"; Description: "Open Crimson"; Flags: nowait postinstall skipifsilent

[Code]
function IsProcessorFeaturePresent(Feature: Cardinal): Integer;
  external 'IsProcessorFeaturePresent@kernel32.dll stdcall';

function InitializeSetup: Boolean;
var
  Version: TWindowsVersion;
begin
  { Windows added PF_AVX2_INSTRUCTIONS_AVAILABLE (40) in build 19041. }
  GetWindowsVersionEx(Version);
  Result := (Version.Build < 19041) or (IsProcessorFeaturePresent(40) <> 0);
  if not Result then
    SuppressibleMsgBox('Crimson needs a processor with AVX2. This computer cannot run it.', mbError, MB_OK, IDOK);
end;

{ Edit only Crimson's entry. Preserve unexpanded names such as %USERPROFILE%. }
procedure SetCommandPath(Add: Boolean);
var
  OldPath, NewPath, Part, Folder: String;
  I: Integer;
begin
  Folder := ExpandConstant('{app}\bin');
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', OldPath) then OldPath := '';
  NewPath := '';
  while OldPath <> '' do begin
    I := Pos(';', OldPath);
    if I = 0 then I := Length(OldPath) + 1;
    Part := Copy(OldPath, 1, I - 1);
    Delete(OldPath, 1, I);
    if (Part <> '') and (CompareText(RemoveBackslashUnlessRoot(Part), Folder) <> 0) then
      NewPath := NewPath + Part + ';';
  end;
  if Add then NewPath := NewPath + Folder
  else if NewPath <> '' then Delete(NewPath, Length(NewPath), 1);
  RegWriteExpandStringValue(HKCU, 'Environment', 'Path', NewPath);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then SetCommandPath(True);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then SetCommandPath(False);
end;
