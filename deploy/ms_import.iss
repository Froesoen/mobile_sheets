; Inno-Setup-Skript fuer den Windows-Installer.
; Grundlage ist dist\MobileSheets-Import aus deploy\bauen.py.
; Aufruf: iscc /DVersion=1.0.0 deploy\ms_import.iss
; Ergebnis: dist\MobileSheets-Import-<Version>-windows-x64.exe

#ifndef Version
  #define Version "0.0.0"
#endif
#define Quelle "..\dist\MobileSheets-Import"
#define Name "MobileSheets-Import"
#define Start "{app}\umgebung\pythonw.exe"

[Setup]
AppId={{BA68BB95-A1A2-49A7-94C5-23A62D69945B}
AppName={#Name}
AppVersion={#Version}
AppVerName={#Name} {#Version}
AppPublisher=Froesoen
DefaultDirName={autopf}\{#Name}
DefaultGroupName={#Name}
DisableProgramGroupPage=yes
; Immer fuer alle Benutzer im Programme-Ordner. Bei waehlbarem Modus landete eine
; neue Version als zweites Programm, wenn beim Update anders gewaehlt wurde.
PrivilegesRequired=admin
; Laufendes Programm schliessen (Restart Manager), zusaetzlich [Code] unten
CloseApplications=force
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename={#Name}-{#Version}-windows-x64
SetupIconFile={#Quelle}\ms_import.ico
UninstallDisplayIcon={app}\ms_import.ico
LicenseFile={#Quelle}\LIZENZHINWEIS.txt
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Einstellungen liegen in %APPDATA%\MobileSheets-Import, Arbeitsdateien in
; %LOCALAPPDATA%\MobileSheets-Import, nie im Programmordner. Bei der
; Deinstallation bleiben sie deshalb erhalten.

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktop"; Description: "Symbol auf dem Desktop anlegen"; GroupDescription: "Zusaetzliche Symbole:"

[Files]
Source: "{#Quelle}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[InstallDelete]
; Alte Programmversion vollstaendig ersetzen (keine Reste aus frueheren Umgebungen)
Type: filesandordirs; Name: "{app}\umgebung"
Type: filesandordirs; Name: "{app}\programm"

[Icons]
Name: "{group}\{#Name}"; Filename: "{#Start}"; Parameters: """{app}\programm\launcher.pyw"""; WorkingDir: "{app}\programm"; IconFilename: "{app}\ms_import.ico"
Name: "{group}\{#Name} deinstallieren"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#Name}"; Filename: "{#Start}"; Parameters: """{app}\programm\launcher.pyw"""; WorkingDir: "{app}\programm"; IconFilename: "{app}\ms_import.ico"; Tasks: desktop

[Run]
Filename: "{#Start}"; Parameters: """{app}\programm\launcher.pyw"""; WorkingDir: "{app}\programm"; Description: "{#Name} jetzt starten"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
; Vorkompilierte Dateien, die nach der Installation entstanden sind
Type: filesandordirs; Name: "{app}\umgebung"
Type: filesandordirs; Name: "{app}\programm"

[Code]
const
  UNINST_KEY = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{BA68BB95-A1A2-49A7-94C5-23A62D69945B}_is1';

// Beendet ein noch laufendes Programm (Python aus einer installierten Umgebung mit
// launcher.pyw). Es haelt keine offenen Daten: Die MobileSheets-Datenbank wird nur als
// Kopie gelesen, Ausgaben sind beim Export bereits geschrieben.
procedure ProgrammBeenden();
var
  Code: Integer;
begin
  Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | ' +
    'Where-Object { $_.ExecutablePath -like ''*\umgebung\python*.exe'' -and $_.CommandLine -like ''*launcher.pyw*'' } | ' +
    'ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"',
    '', SW_HIDE, ewWaitUntilTerminated, Code);
  Sleep(1000);
end;

// Entfernt eine vorhandene Installation (fuer alle Benutzer oder nur fuer einen),
// damit ein Update nie als zweites Programm erscheint.
procedure AlteDeinstallieren(Wurzel: Integer);
var
  Befehl: String;
  Code: Integer;
begin
  if RegQueryStringValue(Wurzel, UNINST_KEY, 'UninstallString', Befehl) then
  begin
    Befehl := RemoveQuotes(Befehl);
    if FileExists(Befehl) then
      Exec(Befehl, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, Code);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  ProgrammBeenden();
  AlteDeinstallieren(HKLM64);
  AlteDeinstallieren(HKLM32);
  AlteDeinstallieren(HKCU);
  Result := '';
end;

function InitializeUninstall(): Boolean;
begin
  ProgrammBeenden();
  Result := True;
end;
