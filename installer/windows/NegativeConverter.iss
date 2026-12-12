; Negative Converter — Windows installer (Inno Setup 6.3+)
; Build the app first (build_windows.bat), then:
;   ISCC.exe installer\windows\NegativeConverter.iss
; Output: dist\NegativeConverter-<version>-Windows-Setup.exe

; version.iss is written by build_windows.bat / CI from APP_VERSION in negconvert.py
#if FileExists(AddBackslash(SourcePath) + "version.iss")
  #include "version.iss"
#endif
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#define AppName      "Negative Converter"
#define AppPublisher "RPI Photo Club"
#define AppExe       "Negative Converter.exe"

[Setup]
AppId={{8C3F2A51-6E2B-4D7A-9B1E-5A0C7D2E9F14}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppCopyright=Copyright (c) 2026 Andrew Dieu and the RPI Photo Club
AppComments=Film negative converter. Andrew Dieu, ECSE '29, with a little help from Claude (Anthropic).
VersionInfoVersion={#AppVersion}
VersionInfoDescription={#AppName} Setup
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableWelcomePage=no
LicenseFile=..\LICENSE.txt
; per-user install is offered, so club members don't need admin rights
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\dist
OutputBaseFilename=NegativeConverter-{#AppVersion}-Windows-Setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern
WizardSizePercent=110
WizardImageFile=wizard_large.bmp,wizard_large_2x.bmp
WizardSmallImageFile=wizard_small.bmp,wizard_small_2x.bmp
WizardImageStretch=yes
Compression=lzma2/max
SolidCompression=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
WelcomeLabel1=Welcome to [name]
WelcomeLabel2=This will install [name/ver] on your computer.%n%nA film negative converter made for the RPI Photo Club. Drop in your camera scans and get finished positives out.%n%nDesign and development by Andrew Dieu, ECSE '29, with a little help from Claude by Anthropic.%n%nClose other applications before continuing.
LicenseLabel3=Please read the license agreement and credits. You must accept the agreement to continue.
FinishedHeadingLabel=[name] is ready
FinishedLabel=[name] has been installed.%n%nPress H in the app for keyboard shortcuts.%n%nThanks for shooting film with the RPI Photo Club.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\..\dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\CHANGELOG.md"; DestDir: "{app}"; DestName: "CHANGELOG.txt"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\License and credits"; Filename: "{app}\LICENSE.txt"
Name: "{group}\What's new"; Filename: "{app}\CHANGELOG.txt"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#StringChange(AppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
// Uninstalling asks whether to remove the user's settings, saved-edit
// backups and preview cache too (never the photos or their .negconv.json files).
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and (not UninstallSilent) then
  begin
    if MsgBox('Also remove your {#AppName} settings, saved-edit backups and preview cache?' + #13#10#13#10 +
              'Keep them if you might install {#AppName} again. Your photos and the .negconv.json ' +
              'edit files next to them are never touched.',
              mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    begin
      DelTree(ExpandConstant('{userappdata}\RPI Photo Club\{#AppName}'), True, True, True);
      DelTree(ExpandConstant('{localappdata}\RPI Photo Club\{#AppName}'), True, True, True);
      RemoveDir(ExpandConstant('{userappdata}\RPI Photo Club'));
      RemoveDir(ExpandConstant('{localappdata}\RPI Photo Club'));
      RegDeleteKeyIncludingSubkeys(HKEY_CURRENT_USER, 'Software\RPI Photo Club\{#AppName}');
      RegDeleteKeyWithoutSubkeys(HKEY_CURRENT_USER, 'Software\RPI Photo Club');
    end;
  end;
end;
