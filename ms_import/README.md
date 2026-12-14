# MobileSheets-Import

Lokales Werkzeug („Werkzeug A“), das neue Noten-PDFs für **MobileSheets (Windows)** aufbereitet: OCR, Metadaten-Vorschläge mit oder ohne KI, Prüfung in einer Browseroberfläche und Ausgabe als PDF mit eingebetteten Metadaten oder als PDF + CSV. Der eigentliche Import in MobileSheets bleibt ein manueller Schritt.

Dieses Dokument hat zwei Zielgruppen:
- **Nutzer:** Kapitel 1 bis 8 (Installation, Bedienung, Ausgabe, Fehlersuche).
- **Entwickler und KI-Agenten:** Kapitel 9 bis 16 (Architektur, Datenmodell, API, Erkennungslogik, Entscheidungen mit Begründung, Regeln für Änderungen, Grenzen, Historie).

Stand der Doku: Dezember 2026, mit Installer. Das Zielbild mit Anforderungen und offenen Fragen steht in `docs/ZIELBILD.md`.

---

## Inhalt

1. Überblick
2. Installation und Start
3. Bedienung
4. Modi eines Laufs
5. Ausgabe und Import in MobileSheets
6. Feldreferenz
7. Einstellungen
8. Fehlersuche
9. Architektur
10. Datenmodell
11. HTTP-API
12. Erkennungslogik im Detail
13. Entscheidungen und Begründungen
14. Regeln für Änderungen (für KI-Agenten)
15. Grenzen, offene Tests, Ausblick
16. Änderungshistorie

---

## 1. Überblick

**Problem:** PDFs in MobileSheets zu importieren heißt, Titel, Komponist, Setlisten usw. von Hand einzutragen. Der CSV-Import hilft, erwartet aber pro PDF eine CSV mit passendem Namen.

**Lösung:** Eine lokale Web-App (Python, FastAPI), die
1. PDFs per Drag&Drop entgegennimmt,
2. bei Bedarf OCR ausführt (OCRmyPDF und Tesseract),
3. Metadaten vorschlägt (`claude -p` als KI, sonst Heuristik),
4. diese mit der MobileSheets-Datenbank abgleicht (Namensschreibweise, Duplikate, Auswahllisten),
5. dich prüfen und korrigieren lässt,
6. PDFs (mit Metadaten) und gegebenenfalls CSVs in einen Ausgabeordner schreibt.

**Leitplanken:**
- Läuft vollständig lokal unter Windows, Bedienung im Browser.
- Läuft auch ohne KI, ohne Internet und ohne Datenbank (Rückfallstufen, Kapitel 12.1).
- Die MobileSheets-Datenbank wird nur als **Kopie** und nur **lesend** geöffnet.
- Die Originale im Upload bleiben unverändert. Das Tool löscht oder archiviert nichts im Ausgabeordner.
- Ein Nutzer, eine Sitzung. Der Lauf liegt im Arbeitsspeicher.

**Nicht Teil des Tools:** Schreiben direkt in die MobileSheets-Datenbank, Bereinigung des Bestands („Werkzeug B“, später), Recherche in IMSLP (geplant).

---

## 2. Installation und Start

### 2.1 Mit Installer (empfohlen für die Weitergabe)

Der Installer `MobileSheets-Import-<Version>-windows-x64.exe` bringt alles mit: Python, Tesseract mit den Sprachen Deutsch, Englisch, Latein, Französisch, Spanisch und Italienisch, OCRmyPDF und PyMuPDF. Es muss nichts weiter installiert werden, auch kein Ghostscript.

1. Installer starten. Er braucht Administratorrechte und installiert nach `C:\Program Files\MobileSheets-Import`.
2. Windows SmartScreen meldet „Der Computer wurde durch Windows geschützt“, weil der Installer nicht signiert ist. Weiter über „Weitere Informationen“ und dann „Trotzdem ausführen“.
3. Start über das Startmenü oder das Desktop-Symbol „MobileSheets-Import“.
4. Beim ersten Start öffnen sich die Einstellungen. Dort den Ausgabeordner wählen. Die MobileSheets-Datenbank findet das Programm selbst, wenn MobileSheets aus dem Microsoft Store installiert ist.
5. **Update:** den neuen Installer einfach ausführen. Er beendet ein laufendes Programm und ersetzt die alte Version. Einstellungen und Profile bleiben erhalten.
6. **Deinstallation:** über „Apps“ in den Windows-Einstellungen. Einstellungen und Arbeitsdateien im Benutzerprofil bleiben liegen (siehe Ablageorte).

Die KI-Vorschläge brauchen zusätzlich Claude Code (`claude`) mit eigener Anmeldung. Ohne Claude arbeitet das Programm mit den übrigen Quellen (Dateiname, PDF-Text, OCR, BlechWiki).

**Lizenz:** Das Programm steht unter Apache 2.0. Das Paket enthält PyMuPDF (AGPL 3.0) und wird deshalb als Ganzes unter den Bedingungen der AGPL weitergegeben. Der Quelltext liegt im Installationsordner unter `programm`. Details stehen in `LIZENZHINWEIS.txt` und `DRITTANBIETER.txt` im Installationsordner.

### 2.2 Installer bauen

Den Installer baut GitHub Actions (`.github/workflows/paket.yml`) bei jedem Pull Request und bei jedem Tag `v*`:

1. `pixi install --locked` richtet die Umgebung aus `pixi.toml` und `pixi.lock` ein (alles aus conda-forge).
2. `deploy/bauen.py` kopiert die Umgebung nach `dist/MobileSheets-Import/umgebung`, kürzt die Tesseract-Sprachen, schreibt `DRITTANBIETER.txt` und `LIZENZHINWEIS.txt` und legt den Quelltext nach `programm`.
3. Inno Setup (`deploy/ms_import.iss`) baut den Installer.
4. Der Workflow installiert ihn still, prüft ein Update über ein laufendes Programm und führt `deploy/pruefen.py` mit dem Python des Pakets ohne System-`PATH` aus (Werkzeuge, OCR eines erzeugten Scans, Start von `launcher.pyw --ohne-fenster`).
5. Der Installer liegt danach 14 Tage als Artefakt am Workflow-Lauf. Bei einem Tag `vX.Y.Z` hängt der Workflow ihn an das GitHub-Release.

Ein Release legt man auf GitHub unter „Releases“ → „Draft a new release“ mit einem neuen Tag `vX.Y.Z` an. Für die Entwicklung mit Pixi: `pixi run start` startet das Programm, `pixi run test` die Tests.

### 2.3 Ohne Installer (aus dem Repository)

#### Voraussetzungen

| Komponente | Zweck | Hinweis |
|---|---|---|
| Python 3 | Laufzeit | |
| Tesseract mit Sprache `deu` | OCR | Windows-Installer der UB Mannheim. Für Latein, Französisch, Spanisch die passenden Sprachpakete. Ordner (`C:\Program Files\Tesseract-OCR`) in den `PATH` aufnehmen. Das Tool erkennt den Standardordner auch ohne `PATH`. |
| Ghostscript | nur für OCRmyPDF vor Version 17 | Ab OCRmyPDF 17 nicht mehr nötig, die Statuszeile zeigt es dann nicht an. |
| Claude Code (`claude`) | optionale KI | Muss im `PATH` liegen, Anmeldung per Abo. |

Die Python-Pakete stehen in `ms_import/requirements.txt`: `fastapi`, `uvicorn`, `python-multipart`, `pymupdf`, `ocrmypdf`, `pypdf`. Der Start installiert fehlende Pakete automatisch.

#### Start

1. **Einmalig:** Verknüpfungen anlegen mit `pythonw ms_import\launcher.pyw --verknuepfung`. Danach gibt es „MobileSheets-Import“ auf dem Desktop und im Startmenü.
2. **Starten:** Verknüpfung öffnen (alternativ Doppelklick auf `launcher.pyw` oder `start.bat`). Das Programm öffnet ein eigenes Fenster ohne Tabs und Adresszeile. Eine Konsole bleibt nicht offen.
3. **Beenden:** Fenster schließen. Der Hintergrunddienst endet mit dem letzten Fenster.
4. Ein zweiter Start, während das Programm läuft, öffnet nur ein weiteres Fenster.
5. **Fehlersuche:** `start_konsole.bat` startet wie früher mit sichtbarer Konsole und normalem Browser. Meldungen des normalen Starts stehen in `server.log` im Arbeitsordner (siehe Ablageorte).
6. Die Statuszeile oben zeigt, welche Werkzeuge gefunden wurden (Tesseract, OCRmyPDF, Claude, pypdf, bei älterem OCRmyPDF auch Ghostscript) und woher die Bibliothek stammt (`db`, `csv`, `none`).
7. Unter **Einstellungen** den Ausgabeordner wählen (Knopf „Wählen…“ öffnet einen Windows-Dialog auf dem Rechner).

> **Wichtig:** Der Ausgabeordner sollte keine Leerzeichen im Pfad haben. Mit Leerzeichen fand MobileSheets die importierte PDF nicht. Die Option „Leerzeichen in Dateinamen durch _ ersetzen“ betrifft nur Dateinamen, nicht den Ordnerpfad.

### Ordnerstruktur

```
mobile_sheets/
├── README.md               diese Datei
├── docs/
│   └── ZIELBILD.md         Anforderungen, Entscheidungen, offene Fragen
└── ms_import/
    ├── app.py              Server, Verarbeitung, Export
    ├── dbread.py           Lesezugriff auf die Datenbankkopie
    ├── blechwiki.py        Abfrage von BlechWiki (Besetzung, Heft-Nr., Komponisten)
    ├── profiles.default.json  mitgelieferte Profile (Vorlage für profiles.json)
    ├── requirements.txt
    ├── launcher.pyw        Start ohne Konsole: Server im Hintergrund, App-Fenster, Verknüpfungen
    ├── start.bat           ruft launcher.pyw auf
    ├── start_konsole.bat   Start mit Konsole (Fehlersuche)
    ├── tests/              Grundtests (unittest)
    ├── static/index.html   gesamte Oberfläche (HTML, CSS, JavaScript)
    ├── static/icon.*       Programmsymbol (Fenster, Verknüpfung)
    ├── paths.py            Ablageorte für Einstellungen und Arbeitsdateien
    └── tools.py            Suche und Aufruf externer Werkzeuge (Tesseract, OCRmyPDF, Claude)
pixi.toml, pixi.lock        Umgebung für Installer und Entwicklung (conda-forge)
deploy/
    ├── bauen.py            Installationspaket aus der Pixi-Umgebung bauen
    ├── ms_import.iss       Inno-Setup-Skript für den Windows-Installer
    └── pruefen.py          Prüfung des gebauten bzw. installierten Pakets
```

### Ablageorte

Der Programmordner wird nur gelesen. So läuft das Programm auch aus einem schreibgeschützten Installationsordner. Veränderliche Dateien liegen im Benutzerprofil:

| Was | Windows | sonst |
|---|---|---|
| Einstellungen (`settings.json`, `profiles.json`) | `%APPDATA%\MobileSheets-Import` | `~/.config/ms_import` |
| Arbeitsdateien (siehe unten) | `%LOCALAPPDATA%\MobileSheets-Import` | `~/.local/state/ms_import` |

Die Umgebungsvariablen `MS_IMPORT_CONFIG` und `MS_IMPORT_WORK` legen andere Orte fest (Tests, Fehlersuche). Liegen aus früheren Versionen `settings.json`, `profiles.json` oder `work/blechwiki_cache.json` noch im Programmordner, übernimmt der erste Start sie einmalig. Die alten Dateien bleiben liegen und werden danach nicht mehr gelesen.

Arbeitsordner:

```
MobileSheets-Import/
├── uploads/            hochgeladene PDFs
├── ocr/                OCR-Versionen
├── db/                 Kopie der MobileSheets-Datenbank (lib.db)
├── browser-profile/    eigenes Browserprofil des App-Fensters
├── blechwiki_cache.json
└── server.log          Meldungen des Starts ohne Konsole
```

---

## 3. Bedienung

### 3.1 Ablauf eines Laufs

1. **Datenbank wählen** (in der Kopfzeile; der Punkt ist grün, wenn eine Datenbank geladen ist, Details im Tooltip). Daneben zeigt ein Abzeichen, ob Werkzeuge fehlen. Beim Start sucht das Tool im `LocalState`-Ordner von MobileSheets nach SQLite-Dateien. Es lädt automatisch die zuletzt gewählte Datenbank, falls sie noch existiert, sonst die einzige gefundene. Gibt es mehrere, wählst du oben aus. „Neu kopieren“ lädt die Datenbank erneut, „Suchen“ scannt den Ordner neu. Ohne Datenbank läuft das Tool ohne Abgleich weiter.
2. **Fall wählen.** Oben stehen vier Schaltflächen (Kapitel 4). Erst danach erscheint die Ablagefläche. Der Fall bestimmt die Songerkennung, die Ansicht und die Ausgabe. Gemischte Läufe gibt es nicht.
3. **PDFs hinzufügen** per Drag&Drop oder Klick auf die Fläche. Im Fall „Eine PDF mit mehreren Songs“ geht genau eine PDF. Jede PDF wird im Hintergrund verarbeitet (Status: wartet, OCR läuft, Analyse läuft, bereit, Fehler). Spinner und Balken zeigen die Aktivität, oben steht ein Gesamtfortschritt.
4. **Zusatzinfos für die KI** (einklappbar, gelten für alle Dateien des Laufs): Hinweis. Nur im Fall „Eine PDF mit mehreren Songs“ zusätzlich Inhaltsverzeichnis (eine Zeile pro Stück, optional mit Seitenzahl am Ende) und Seitenverschiebung (Druckseite 1 = PDF-Seite 1 + Wert). Danach „Neu analysieren“.
5. **Prüfen und korrigieren**, je nach Fall:
   - **Einzelne PDFs:** eine Tabelle mit einer Zeile pro PDF (= ein Song). Spalten: Datei mit Status, Titel, alle Felder, Ausgabeart, Hinweise, ↻ (neu analysieren) und ✕ (entfernen). Sieht eine PDF mit vielen Seiten nach einem BlechWiki-Heft aus, steht bei den Hinweisen, dass dafür der Fall „Eine PDF mit mehreren Songs“ passt.
   - **Mehrere PDFs zu einer Sammel-PDF:** dieselbe Tabelle, zusätzlich ↑ ↓ für die Reihenfolge, dazu der Dateiname der Sammel-PDF.
   - **Ein Song aus mehreren PDFs:** eine Liste der Dateien mit ↑ ↓, Seiten im Ergebnis und erkanntem Titel. Darunter der Dateiname und der Block „Ergebnis: Dieser Song wird geschrieben“ (Kapitel 4).
   - **Eine PDF mit mehreren Songs:** der Dateiblock mit einer Zeile pro Song (Titel, Seiten, alle Felder). `+ Song` fügt einen Song hinzu, `–` löscht ihn. Im Feld **Heft (BlechWiki)** steht das Heft, das aus dem Dateinamen geraten wurde; es lässt sich suchen und ändern (ohne Umlaute tippen, siehe 12.9). Alle Stücke des Hefts werden den Seiten zugeordnet, mit Komponisten, Besetzung und Heft als Album. Die blaue Zeile nennt, wie viele Stücke zugeordnet wurden und welche fehlen. „Ohne Heft“ erkennt die Songs stattdessen über Inhaltsverzeichnis, KI oder Heuristik.
   - Mehrfachwerte mit `|` trennen (zum Beispiel `Lammel, Helmut|Bicheler, Urs`). Das ⇉ in der Spaltenüberschrift übernimmt den Wert der ersten Zeile für alle Songs (ergänzend).
   - **Spalten:** Standardmäßig erscheinen Titel, Seiten, Komponisten, Künstler/Arr., Setlisten, Alben und Besetzung. „Alle Felder anzeigen“ blendet die übrigen ein; die Wahl merkt sich der Browser. Datei und Titel bleiben beim seitlichen Scrollen links stehen.
   - **Hinweise** stehen als Abzeichen mit Anzahl in der Spalte Hinweise, der Text erscheint beim Darüberfahren oder per Klick. Orange: Duplikat (blockiert den Export nicht), gelb: bitte prüfen, blau: Information. Unsichere Felder sind gelb hinterlegt (Titel mit niedriger Konfidenz, Namen mit abweichender DB-Schreibweise). Wer den Titel von Hand ändert, bestätigt ihn; die Markierung verschwindet.
   - **Herkunft:** Ein farbiger Strich unter jedem Feld zeigt, woher der Wert stammt (Legende über der Tabelle, Schalter „Herkunft anzeigen“). Bei mehreren Werten ist der Strich geteilt. Der Tooltip nennt pro Wert Quelle und Detail. Stimmen zwei unabhängige Quellen überein, steht ein grünes ✓, und der Titel gilt nicht mehr als unsicher. Kürzel: DN Dateiname, TX PDF-Text nach Regeln (Textebene oder OCR, das Detail sagt welche), IV Inhaltsverzeichnis, KI Claude, BW BlechWiki, WEB Websuche (später), ABL abgeleitet, PR Profil, ALL „Für alle ergänzen“, HAND von Hand.
6. **Für alle Songs ergänzen** (unten, nicht im Fall „Ein Song aus mehreren PDFs“): wählt ein Feld und fügt einen Wert in jedem Song hinzu. Überschreibt nichts. Daneben **Profile**: „Auf alle anwenden“ ergänzt mehrere Felder gleichzeitig.
7. **Ausgabe:** Die Leiste unten bleibt beim Scrollen sichtbar und zeigt Dateien, Songs und Songs mit Hinweis. **Start** ist gesperrt, solange noch analysiert wird, und schreibt die Ausgabe. Darüber erscheint ein Ergebnisfeld mit ✔ (geschrieben) oder ⚠ (Hinweis) pro Datei. Der Export wird abgelehnt, wenn ein Song keinen Titel oder keine gültigen Seiten hat.
8. **Zurücksetzen / neuer Lauf** leert Dateien und Zusatzinfos und zieht eine frische Datenbankkopie. Der gewählte Fall bleibt stehen.
9. **Ausgabeordner öffnen** öffnet den Ausgabeordner im Explorer (legt ihn an, falls er noch fehlt). Ohne gesetzten Ausgabeordner ist der Knopf ausgegraut.

**Dateinamen** werden immer in gültige Windows-Namen umgewandelt, im Vorschlag und beim Schreiben: `"Titel"` wird zu `„Titel“`, ein einzelnes `"` zu `'`, `:` und `/ \ |` zu ` - `, `< > ? *` und Steuerzeichen (Zeilenumbrüche, Tabs) fallen weg, Punkte und Leerzeichen am Ende werden entfernt, reservierte Namen wie `CON`, `NUL`, `COM1` bekommen ein `_` davor, und der Name wird auf 120 Zeichen gekürzt.

### 3.2 Profile

Ein Profil ist eine Zuordnung Feld → Liste von Werten, z. B. für ein Ensemble. Ein Profil **ergänzt** Werte, überschreibt nichts.

- **Verwalten:** Einstellungen → Reiter **Profile** (oder in Schritt 1 „Profile bearbeiten …“). Links die Liste mit **+ Neu**, **Duplizieren** und **Löschen**, rechts Name und Werte pro Feld. Werte mit Enter übernehmen; Vorschläge kommen aus der Datenbank, Werte, die es dort noch nicht gibt, sind blau. Gespeichert wird mit „Speichern“ zusammen mit den übrigen Einstellungen.
- **Profil für den Lauf:** In Schritt 1 lässt sich ein Profil vorwählen. Es wird auf alle schon vorhandenen und auf jeden neu analysierten Song angewendet und bleibt für den nächsten Lauf stehen. Abwählen entfernt bereits ergänzte Werte nicht.
- **Nachträglich:** unten „Profil: … Auf alle anwenden“.
- Ergänzte Werte tragen die Herkunft **PR** (Profil).

Die Profile liegen in `profiles.json` im Einstellungsordner (siehe Ablageorte). Diese Datei ist lokal und nicht im Git, damit ein `git pull` sie nicht überschreibt. Fehlt sie, legt das Werkzeug sie aus der mitgelieferten `profiles.default.json` an:

```json
{
  "DHBW": {"collections": ["Sinfonieorchester"], "customgroups": ["DHBW"], "sourcetypes": ["Einzelstimme"]},
  "Bläserkreis": {"collections": ["Bläserkreis"], "customgroups": ["Blech"]}
}
```

Gültige Feldnamen: `composers, artists, albums, genres, keys, signatures, custom, tempos, setlists, collections, customgroups, sourcetypes, keywords`. Unbekannte Felder und leere Werte werden beim Laden verworfen.

### 3.3 Einstellungen

Der Dialog „Einstellungen“ hat vier Reiter: **Ordner & Datenbank** (Ausgabeordner, LocalState-Ordner, Bibliotheks-CSV, je mit „Wählen …“), **Analyse** (OCR, KI, BlechWiki), **Ausgabe** (PDF-Metadaten, Dateinamen, CSV-Trennzeichen) und **Profile**. Jede Option hat einen kurzen Erklärtext. Beim Speichern wird geprüft, ob Ordner und CSV existieren; sonst erscheint ein Hinweis. Abbrechen oder Esc fragt nach, wenn etwas geändert wurde.

---

## 4. Fälle eines Laufs

Der Fall wird vor dem Hochladen gewählt und gilt für alle PDFs des Laufs. Er legt die Songerkennung fest; einen eigenen Schalter pro PDF gibt es nicht.

| Fall (Oberfläche) | `STATE["mode"]` | Songerkennung | Ergebnis |
|---|---|---|---|
| Einzelne PDFs | `each` | jede PDF ist ein Song über alle Seiten | Jede PDF bleibt eine eigene Datei mit eingebetteten Metadaten (keine CSV). Schlägt das Einbetten fehl: PDF + CSV. |
| Ein Song aus mehreren PDFs | `onesong` | jede PDF ein Song, zusammengefasst zu einem | Alle PDFs werden zu einer Datei mit **einem** Song verbunden, zum Beispiel mehrere Stimmen eines Stücks. Titel und Einzelwerte stammen vom ersten Song der ersten Datei, Listenwerte aller Dateien werden ergänzt (Kapitel 12.8). Der Song ist im Ergebnis-Block anpassbar. Der Dateiname folgt dem Titel, bis du ihn änderst. Ausgabe: eine PDF mit eingebetteten Metadaten. Schlägt das fehl: PDF + CSV. |
| Eine PDF mit mehreren Songs | `multi` | BlechWiki-Heft (12.10), ohne Heft Inhaltsverzeichnis, KI oder Heuristik | Genau eine PDF. Ausgabe: PDF + CSV mit Seitenbereichen. |
| Mehrere PDFs zu einer Sammel-PDF | `merge` | jede PDF ist ein Song | Alle PDFs werden in der gewählten Reihenfolge zu einer Datei verbunden, jede PDF wird ein Song mit ihrem Seitenbereich. Ausgabe: PDF + CSV mit allen Songs. |

`STATE["merge"]` ist `True` bei `merge` und `onesong`. Bestehender Code prüft weiterhin diese Bool.

Wechsel nach dem Hochladen: Zwischen `each`, `onesong` und `merge` bleiben die Dateien und ihre Tabellen erhalten. Der Wechsel nach `multi` geht nur mit genau einer Datei; beim Wechsel von oder nach `multi` wird neu analysiert.

In `onesong` zeigt der Block „Ergebnis: Dieser Song wird geschrieben“ den zusammengefassten Song als editierbare Tabelle, dazu Dateiname und Ausgabeart. Die Tabelle funktioniert wie die Dateitabellen (Auswahllisten, Namensprüfung, Hinweise). Die Seiten ergeben sich aus der Gesamtseitenzahl und sind nicht editierbar. Sobald du dort etwas änderst, gilt deine Fassung, und Änderungen in den Dateitabellen wirken nicht mehr auf das Ergebnis. „Aus den Dateien neu übernehmen“ verwirft die Anpassung.

---

## 5. Ausgabe und Import in MobileSheets

### 5.1 Zwei Ausgabearten

| Art | Wann | Was entsteht |
|---|---|---|
| **Metadaten in der PDF** | genau ein Song, der alle Seiten abdeckt, Option „Metadaten in die PDF schreiben“ an | `Name.pdf` mit Info-Dictionary und optional XMP. Keine CSV. |
| **PDF + CSV** | mehrere Songs, Seitenbereiche, Modus `merge` oder Fehler beim Einbetten | `Name.pdf` (unverändert, ohne Metadaten) und `Name.csv` mit gleichem Namen |

Doppelte Namen bekommen ein Suffix (`_2`, `_3`). Das Tool überschreibt nichts.

### 5.2 Import von PDFs mit Metadaten

1. In MobileSheets **Einstellungen → Importeinstellungen → PDF-Metadaten extrahieren** aktivieren. Die Option ist standardmäßig aus (ab Version 3.8.6 vorhanden).
2. Die PDFs per Batch-Import hinzufügen. Pro PDF entsteht ein Song.
3. Ein Titel in den Metadaten überschreibt die Titel-Logik des Importdialogs. Das ist gewollt.

### 5.3 Import von PDF + CSV

- Eine CSV gehört zu genau einer PDF (gleicher Name, gleicher Ordner). Mehrere Paare lassen sich nach bisherigem Wissen nur einzeln importieren.
- Pflichtspalten: `title`, `pages`. Das Tool schreibt Semikolon als Trennzeichen (einstellbar), UTF-8 mit BOM, Mehrfachwerte mit `|`, Seitenbereiche mit Komma, kein `song-id`.
- Neue Einträge (Setlisten, Komponisten usw.) legt MobileSheets beim Import selbst an.

### 5.4 Voraussetzungen auf der MobileSheets-Seite

- MobileSheets für Windows ist eine UWP-App und greift nur auf Dateien im eingestellten **Speicherort** zu. Der Ausgabeordner sollte dort liegen oder einer sein, den MobileSheets als Speicherort nutzt.
- **Der Pfad zum Ausgabeordner darf keine Leerzeichen enthalten.** Beobachtet: Import aus einem Ordner mit Leerzeichen führte zu „Datei nicht gefunden“, ohne Leerzeichen lief alles.
- Die Datenbank liegt unter `C:\Users\<Name>\AppData\Local\Packages\41730Zubersoft.MobileSheets_*\LocalState`. Das Tool liest nur eine Kopie.

---

## 6. Feldreferenz

Interne Feldnamen sind identisch mit den CSV-Spalten. Alle Listenfelder sind Strings mit `|` als Trenner.

| Feld im Tool | CSV-Spalte | PDF-Metadaten | MobileSheets-Tabelle |
|---|---|---|---|
| Titel | `title` | `Title` | `Songs.Title` |
| Seiten | `pages` | – | `Files.PageOrder` |
| Komponisten | `composers` | `Author` | `Composer` / `ComposerSongs` |
| Künstler/Arrangeur | `artists` | `Artist` | `Artists` / `ArtistsSongs` |
| Alben | `albums` | `Album` | `Books` / `BookSongs` (Annahme) |
| Genres | `genres` | `Subject` | `Genres` / `GenresSongs` |
| Tonarten | `keys` | `Key` | `Key` / `KeySongs` |
| Taktarten | `signatures` | `Signature` | `Signature` / `SignatureSongs` |
| Besetzung | `custom` | `Custom` | `Songs.Custom` |
| Tempi | `tempos` | `Tempo` (Name unbestätigt) | `Tempos` |
| Setlisten | `setlists` | `Setlist` | `Setlists` / `SetlistSong` |
| Sammlungen | `collections` | `Collection` | `Collections` / `CollectionSong` |
| Benutzerdefinierte Gruppe | `customgroups` | `CustomGroup` | `CustomGroup` / `CustomGroupSongs` |
| Typen | `sourcetypes` | `SourceType` | `SourceType` / `SourceTypeSongs` |
| Schlagwörter | `keywords` | `Keywords` | `Songs.Keywords` |

Regeln:
- **Namen** (Komponisten, Künstler) in der Form „Vorname Nachname“. „Nachname, Vorname“ wird beim Prüfen automatisch gedreht. Weicht die Schreibweise in der Datenbank ab, erscheint ein Hinweis, die Zielform bleibt.
- **Künstler** enthält nur Arrangeure (Kapitel 12.5). Der Verlag wird ignoriert.
- **Besetzung** (`custom`) stammt aus BlechWiki (Kapitel 12.9) oder von dir, zum Beispiel `2+3` oder `2+2|3+2`. Leer lassen, wenn unbekannt. In den PDF-Metadaten steht der Wert unverändert.
- **PDF-Metadaten:** Mehrfachwerte kommagetrennt (einstellbar). Die Standardfelder `Title`, `Author`, `Subject`, `Keywords` werden immer geschrieben, auch leer, damit Altwerte (zum Beispiel ein Scanner-Autor) verschwinden. Die übrigen Felder nur, wenn sie Werte haben. Zusätzlich schreibt das Tool ein XMP-Paket mit `dc:title` und den Zusatzfeldern im Namensraum `pdfx` (`http://ns.adobe.com/pdfx/1.3/`). MobileSheets liest die Zusatzfelder aus dem XMP-Paket, dekodiert es aber als Latin-1 statt UTF-8 (aus „Bläserkreis“ wurde „BlÃ¤serkreis“). Nicht-ASCII-Zeichen stehen im XMP deshalb als XML-Zeichenreferenzen (`Bl&#228;serkreis`), das Paket ist reines ASCII. Am MobileSheets-Rechner bestätigt. Im Info-Dictionary bleiben die Werte normal kodiert.

---

## 7. Einstellungen

Gespeichert in `settings.json` im Einstellungsordner (siehe Ablageorte), änderbar in der Oberfläche. Fehlende Schlüssel erhalten die Standardwerte aus `DEFAULTS` in `app.py`.

| Schlüssel | Standard | Bedeutung |
|---|---|---|
| `output_dir` | leer | Ausgabeordner. Ohne Eintrag lehnt „Start“ ab. |
| `localstate_dir` | automatisch | Ordner, in dem nach Datenbanken gesucht wird. |
| `last_db` | leer | Zuletzt gewählte Datenbank. Wird automatisch geladen. |
| `lib_csv` | leer | Rückfall: Bibliothek aus einer MobileSheets-CSV, wenn keine DB nutzbar ist. |
| `ocr_mode` | `auto` | `auto` (nur bei kaum Text), `always`, `never`. |
| `ocr_lang` | `deu` | Tesseract-Sprachen, zum Beispiel `deu+eng+lat`. |
| `ocr_psm` | `11` | Tesseract-Seitenmodus (11 = verstreuter Text). |
| `ocr_pages` | leer | OCR nur auf diesen Seiten (`1-3`), leer = alle. |
| `ocr_output` | an | Lief OCR, wird die OCR-Version in den Ausgabeordner geschrieben. |
| `use_ai` | an | KI-Unterstützung mit `claude -p`. |
| `claude_cmd` | `claude` | Befehl der Claude-Kommandozeile. |
| `ai_timeout` | 300 | Zeitlimit des KI-Aufrufs in Sekunden. |
| `csv_delimiter` | `;` | Trennzeichen der CSV. |
| `embed_single` | an | Einzel-PDFs mit einem Song: Metadaten einbetten statt CSV. |
| `pdf_meta_xmp` | an | Zusätzlich XMP schreiben. |
| `pdf_multi_sep` | `, ` | Trenner für Mehrfachwerte in PDF-Metadaten. |
| `filename_underscores` | aus | Leerzeichen in Dateinamen durch `_` ersetzen. |
| `use_blechwiki` | an | BlechWiki abfragen (Kapitel 12.9). Braucht Internet; ohne Verbindung läuft die Analyse ohne. |

Hinweis zu `ocr_output`: `--force-ocr` rastert die Seiten neu. Größe und Bildqualität können sich gegenüber dem Original ändern.

---

## 8. Fehlersuche

| Symptom | Ursache und Abhilfe |
|---|---|
| Fenster öffnet sich nicht | `server.log` im Arbeitsordner lesen. Zur Fehlersuche `start_konsole.bat` verwenden. |
| Programm läuft nach dem Schließen weiter | Läuft noch ein App-Fenster (auch minimiert)? Ohne erkennbaren Browserprozess endet der Dienst nach 10 Minuten ohne Anfrage. |
| „Tesseract: fehlt“ | Nicht installiert oder nicht im `PATH`. `tesseract --version` und `tesseract --list-langs` prüfen. `deu.traineddata` muss vorhanden sein. |
| „pypdf: fehlt“ | `pip install pypdf` oder `start.bat` verwenden. Ohne `pypdf` fällt das Einbetten auf PDF + CSV zurück (Meldung unter dem Start-Knopf). |
| Nur der Titel wird vorgeschlagen | Die PDF hat keinen Text und OCR schlug fehl. Graue Zeile neben dem Dateinamen lesen („OCR fehlgeschlagen: …“, „Heuristik (KI-Fehler: …)“). |
| KI liefert nichts | Zeile „Heuristik (…)“ nennt den Grund. Ist `claude` nicht im `PATH`, wird die Heuristik genutzt. |
| MobileSheets findet die PDF nicht | Ausgabepfad ohne Leerzeichen wählen. Außerdem Speicherort prüfen (Kapitel 5.4). |
| MobileSheets zeigt keine Metadaten | Option „PDF-Metadaten extrahieren“ aktivieren. Datei mit `python check_meta.py datei.pdf` oder `exiftool` prüfen. Meldungen unter „Start“ lesen. |
| Komponist oder Arrangeur fehlt | Arrangeure werden nur übernommen, wenn sie im OCR-Text hinter einem Stichwort stehen (Kapitel 12.5). |
| Dateien gehen nach Neustart verloren | Der Lauf liegt im Arbeitsspeicher. Neustart verwirft ihn. |

---

## 9. Architektur

### 9.1 Bausteine

```
launcher.pyw (pythonw, ohne Konsole)
   ├── startet uvicorn im selben Prozess
   └── öffnet Edge/Chrome im App-Modus (--app, eigenes Profil) und wartet auf dessen Ende
Browser (static/index.html, JavaScript, kein Framework)
   │  HTTP/JSON, Polling /api/state alle 1,5 s
   ▼
FastAPI-Server (app.py, uvicorn, 127.0.0.1:8765)
   ├── Verarbeitung: ThreadPoolExecutor (2 Worker)
   │     ├── PyMuPDF  → Text, Schriftgrößen, PDF-Zusammenfügen
   │     ├── OCRmyPDF → Unterprozess (python -m ocrmypdf)
   │     └── claude -p → Unterprozess (optional)
   ├── pypdf          → Schreiben der PDF-Metadaten
   ├── dbread.py      → SQLite-Kopie lesen (Listen, Titelindex)
   ├── blechwiki.py   → BlechWiki abfragen (urllib, Zwischenspeicher blechwiki_cache.json im Arbeitsordner)
   └── Ausgabeordner  → PDF, CSV
```

### 9.2 Ablauf pro PDF (`process`)

1. Upload speichert die Datei in `uploads/<id>_<name>` (Arbeitsordner). Der Eintrag (`item`) erhält die Seitenzahl und den Status `wartet`.
2. `process` extrahiert den Text mit PyMuPDF. Ist der Text sehr kurz (unter 40 Zeichen pro Seite im Mittel) und `ocr_mode` ist `auto`, läuft OCR. Das Ergebnis liegt in `ocr/<id>.pdf`, `item["textpdf"]` zeigt darauf, und der Text wird aus der OCR-Version neu gelesen. Schlägt OCR fehl, bleibt der Originaltext und `item["ocr"]` enthält die Meldung.
3. `analyze` bestimmt die Songs: zuerst KI (`ai_extract`), bei Fehler oder Abwesenheit die Heuristik. Danach folgen die Arrangeur-Prüfung, `collapse_single` (in allen Fällen außer `multi`) und `check_song` für Namen, Duplikate und Hinweise.
4. Der Status wird `bereit` oder `fehler`. Jede Änderung ruft `bump()` auf. Die Oberfläche merkt die erhöhte Versionsnummer beim nächsten Poll und zeichnet neu.

### 9.3 Export (`do_export`)

- **Fälle `each` und `multi`:** pro PDF `output_mode(item)`: `meta` → `write_pdf_meta` (bei Fehler Meldung, danach Rückfall auf Kopie + CSV), `csv` → Kopie plus `write_csv`.
- **Fall `merge`:** PyMuPDF verbindet die Quellen (`export_src(item)`), Seitenbereiche werden mit `song_row(s, shift)` verschoben, eine CSV.
- **Fall `onesong`:** wie `merge`, aber mit einem Song aus `combined_song()`. Zuerst wird die verbundene PDF unter einem temporären Namen gespeichert, dann schreibt `write_pdf_meta` die Metadaten in die Zieldatei. Bei Fehler wird zurückbenannt und eine CSV geschrieben.
- `export_src(item)` liefert die OCR-Version, wenn vorhanden und `ocr_output` an ist, sonst das Original.

### 9.4 Oberfläche

Eine Datei ohne Build-Schritt. Globale Variable `S` hält den letzten Serverzustand. `render()` zeichnet bei neuer Version neu, aber nicht, solange du in einem Feld des Dateibereichs tippst (dann wird `pending` gesetzt und nach dem Verlassen nachgeholt). Eingaben speichert `ed()` bei `change` per `PUT /api/item/{id}/songs`. Die Antwort enthält nur Warnungen und Duplikat-Flag, damit die Eingabefelder nicht überschrieben werden. Wichtige Funktionen: `render`, `renderCases`, `setCase`, `renderItems` (verteilt auf `rowsHtml` für `each`/`merge`, `filesHtml` für `onesong`, `itemHtml` für `multi`), `renderResult`, `renderProg`, `renderCtx`, `renderAll`, `syncName`, `runOpts`, `startRun`, `openSettings`, `renderFoot` (Leiste unten), `warnHtml`/`wkind` (Hinweis-Abzeichen, Art aus dem Text), `fcls`/`markRow` (gelbe Felder), `VF` (sichtbare Spalten, Kernspalten in `CORE`).

---

## 10. Datenmodell

### 10.1 Globaler Zustand (`app.py`)

```python
STATE = {
  "ver": int, "libver": int,           # Zähler; ver steigt bei jeder sichtbaren Änderung, libver bei neuer Bibliothek
  "items": [item, ...],
  "merge": bool, "merge_name": str,    # merge ist True bei mode "merge" und "onesong"
  "mode": "" | "each" | "onesong" | "multi" | "merge",   # "" = noch kein Fall gewählt
  "db": {"selected": str, "msg": str, "dbs": [{"path","name","size","mtime"}]},
  "done": [str, ...],                  # Meldungen des letzten Exports
  "ctx": {"note": str, "toc": str, "offset": int},   # gemeinsame Zusatzinfos
  "combined_edit": dict | None,        # onesong: angepasster Song (title + Listenfelder), None = berechnet
}
SETTINGS   # Dict aus DEFAULTS + settings.json
LIB        # aktuelle Bibliothek (siehe 10.4)
TEXTS      # item-id -> Liste der Seitentexte (nicht serialisiert)
LOCK, POOL # RLock, ThreadPoolExecutor(max_workers=2)
```

### 10.2 Eintrag (`item`)

| Feld | Typ | Bedeutung |
|---|---|---|
| `id` | str | 8 Zeichen, vergeben beim Upload |
| `name` | str | ursprünglicher Dateiname |
| `path` | str | Pfad der hochgeladenen Kopie (wird nicht an die Oberfläche gesendet) |
| `npages` | int | Seitenzahl |
| `status` | str | `wartet`, `ocr`, `analyse`, `bereit`, `fehler` |
| `msg` | str | Fehlermeldung |
| `ocr` | str | Ergebnis der OCR-Entscheidung |
| `how` | str | „KI“ oder „Heuristik (…)“ |
| `detected` | str | „ein Song“ oder „mehrere“ |
| `mode` | str | Songerkennung, abgeleitet aus dem Fall (`song_mode`): `single`, in `multi` `book` (BlechWiki-Heft) oder `multi` (ohne Heft oder BlechWiki abgeschaltet) |
| `book`, `book_name` | str | Fall `multi`: Kennung und Name des BlechWiki-Hefts (leer = aus dem Dateinamen raten, `-` = ohne Heft) |
| `info` | str | Hinweiszeile der Analyse (Heft-Zuordnung, Heft-Vorschlag) |
| `ctx` | dict | **dieselbe Instanz wie `STATE["ctx"]`** (siehe 14) |
| `songs` | list | Songs (10.3) |
| `textpdf` | str | Pfad der OCR-Version, leer ohne OCR (nicht an die Oberfläche gesendet) |
| `out` | str | wird nur in `/api/state` ergänzt: `meta` oder `csv` |

### 10.3 Song

```python
{"title": str, "pages": "1-3,5", "conf": float|None, "warn": [str], "dup": bool, "note": [str],
 "composers": "A|B", "artists": "", "albums": "", "genres": "", "keys": "", "signatures": "",
 "custom": "", "tempos": "", "setlists": "", "collections": "", "customgroups": "",
 "sourcetypes": "", "keywords": ""}
```

`note` trägt Hinweise der Analyse (zum Beispiel „Titel aus Dateiname“). `check_song` hängt sie vor die berechneten Warnungen. Der Wert `conf` unter 0,7 erzeugt „Unsicher (…)“.

### 10.3a Herkunft (`song["src"]`)

```python
"src":  {"composers": {"bach johann sebastian": [["TX", "PDF-Text: Position unter dem Titel"], ["BW", "BlechWiki: Heft, Nr. 3"]]}, ...}
"srcv": {"composers": [[["TX", "..."], ["BW", "..."]]], ...}   # gleiche Daten in Reihenfolge der Werte, nur für die Oberfläche
```

- Schlüssel ist `vkey(feld, wert)`: bei Namen `dbread.name_key` (unabhängig von „Nachname, Vorname“), sonst normalisierter Text. `title` und `pages` gelten als ein Wert.
- `tag(song, feld, kürzel, detail, werte)` vermerkt eine Quelle; ein zweites unabhängiges Kürzel (`INDEPENDENT`) für denselben Wert heißt bestätigt (`confirmed`).
- `sync_src(song, vorgabe)` gleicht mit den aktuellen Werten ab: entfernte Werte fallen weg, neue bekommen die Vorgabe. `analyze` nutzt `TX`, `put_songs`, „Für alle“, Profile und der zusammengefasste Song nutzen `HAND`. So erkennt der Server Handänderungen ohne Zeilenabgleich.
- `check_song` berechnet `srcv`, weil die Oberfläche `vkey` (z. B. `casefold`) nicht exakt nachrechnen kann.
- Nur Anzeige: `src` und `srcv` gehen nie in CSV oder PDF. Eine neue Quelle braucht ein Kürzel in `SRC` (`static/index.html`) und gegebenenfalls in `INDEPENDENT`.

### 10.4 Bibliothek (`dbread.py`)

```python
{"source": "db"|"csv"|"none", "msg": str, "songs": int,
 "lists":  {feld: [[name, anzahl], ...]},        # sortiert nach Häufigkeit
 "keymap": {feld: {name_key: name}},             # für Namensabgleich
 "titles": {norm_title: [{"title","composers": {name_key,...}}]},
 "files":  {basename.casefold(), ...}}           # Dateinamen aus Files.Path
```

`name_key` sortiert die Wörter eines Namens (ohne Komma und Punkt, kleingeschrieben). So passen „Veil, Friedrich“ und „Friedrich Veil“ zusammen.

### 10.5 Datenbanktabellen (`dbread.TABLES`)

Feld → (Tabelle, Namensspalte, Verknüpfungstabelle, Verknüpfungsspalte):
`composers`: Composer/Name, ComposerSongs, ComposerId · `artists`: Artists/Name, ArtistsSongs, ArtistId · `albums`: Books/Title, BookSongs, BookId · `genres`: Genres/Type, GenresSongs, GenreId · `keys`: Key/Name, KeySongs, KeyId · `signatures`: Signature/Name, SignatureSongs, SignatureId · `setlists`: Setlists/Name, SetlistSong, SetlistId · `collections`: Collections/Name, CollectionSong, CollectionId · `customgroups`: CustomGroup/Name, CustomGroupSongs, GroupId · `sourcetypes`: SourceType/Type, SourceTypeSongs, SourceTypeId.
Pflichttabellen: `Songs`, `Composer`, `ComposerSongs`. Fehlt eine davon, gilt die Datenbank als unbrauchbar (Rückfall). Fehlende Zusatztabellen werden übersprungen.

---

## 11. HTTP-API

Alles unter `http://127.0.0.1:8765`. JSON, keine Authentifizierung (nur lokal).

| Methode und Pfad | Zweck |
|---|---|
| `GET /` | liefert `static/index.html` |
| `GET /favicon.ico` | Programmsymbol |
| `GET /api/ping` | Erkennung durch `launcher.pyw` (`{"app": "ms_import"}`) |
| `GET /api/state` | gesamter Zustand (Items, Einstellungen, Werkzeugstatus, Profile, `ctx`, `combined`) |
| `GET /api/lib` | Vorschlagslisten pro Feld |
| `GET /api/blechwiki/books?q=` | Heftsuche in BlechWiki (`id`, `name`, `ok` = abrufbar) |
| `GET /api/combined` | der Song des Modus `onesong` (Feld `edited` = angepasst) |
| `PUT /api/combined` | angepassten Song des Modus `onesong` speichern (`song`), liefert Warnungen und Duplikat-Flag |
| `DELETE /api/combined` | Anpassung verwerfen, Song wieder aus den Dateien berechnen |
| `POST /api/settings` | Einstellungen speichern (nur bekannte Schlüssel); `warn` nennt fehlende Ordner/Dateien |
| `POST /api/db/scan` | Datenbanken neu suchen |
| `POST /api/db/select` | Datenbank wählen, kopieren, lesen, `last_db` speichern |
| `POST /api/upload` | PDFs hochladen (multipart, Feld `files`). 400 ohne gewählten Fall und im Fall `multi` bei mehr als einer PDF |
| `PUT /api/item/{id}/songs` | Songs eines Eintrags ersetzen (prüft Namen, Duplikate) |
| `PUT /api/item/{id}/ctx` | Heft eines Eintrags (`book`, `book_name`, `-` = ohne Heft), Zusatzinfos |
| `POST /api/item/{id}/reanalyze` | Eintrag neu analysieren |
| `DELETE /api/item/{id}` | Eintrag entfernen |
| `POST /api/move` | Reihenfolge ändern (`id`, `dir` = up/down) |
| `PUT /api/ctx` | gemeinsame Zusatzinfos setzen |
| `POST /api/reanalyze_all` | alle fertigen Einträge neu analysieren |
| `POST /api/run/options` | Fall (`mode`) und Dateiname (`merge_name`) setzen. 400 bei `multi` mit mehr als einer Datei; analysiert neu, wenn sich die Songerkennung ändert |
| `POST /api/apply_all` | Wert in allen Songs ergänzen (`field`, `value`) |
| `POST /api/apply_profile` | Profil auf alle Songs anwenden (`name`) |
| `GET /api/profiles` | alle Profile |
| `PUT /api/profiles` | alle Profile ersetzen (`profiles`, optional `renamed` alt → neu) |
| `POST /api/run/profile` | Profil für den Lauf vorwählen (`name`, leer = keins) |
| `POST /api/pick` | Ordner- oder Dateidialog öffnen (`kind` = dir/file, `initial`) |
| `POST /api/run/start` | Export ausführen (400 bei Fehlern in den Daten) |
| `POST /api/run/reset` | Lauf leeren, Datenbank neu kopieren |

---

## 12. Erkennungslogik im Detail

### 12.1 Rückfallstufen

| Stufe | Voraussetzung | Leistung |
|---|---|---|
| 0 | nichts | Dateiname als Titel, manuelle Eingabe |
| 1 | Text oder OCR | Titel aus Schriftgröße und Dateiname, Komponist aus der Position, Inhaltsverzeichnis |
| 2 | Datenbankkopie | Namensabgleich, Duplikatwarnung, Auswahllisten |
| 3 | `claude -p` | Extraktion mit Konfidenz, Songerkennung |
| 4 | Internet | BlechWiki: Besetzung, Heft-Nr., fehlende Komponisten (12.9). IMSLP geplant. |

Jede Stufe ist optional. Jeder Fehler einer höheren Stufe führt zur niedrigeren, nie zum Abbruch.

### 12.2 Titel bei einem Song (`single_song_guess`)

1. `clean_stem(name)`: Dateiname ohne Endung, `_` zu Leerzeichen, führende Nummerierung („08 “, „3 - “) entfernt. Generische Namen (`scan0012`, `IMG_2034`, `Dokument1`) ergeben leer.
2. `title_candidates(pdf)`: Textzeilen der ersten beiden Seiten mit Schriftgröße. Gleich große, direkt aufeinanderfolgende Zeilen werden verbunden (zweizeilige Titel). `plausible_title` verwirft Instrumentennamen, Copyright, Seitenzahlen.
3. `name_sim(kandidat, dateiname)`: Ähnlichkeit 0 bis 1. Leerzeichen werden ignoriert. Enthaltensein zählt mindestens 0,8, wenn die kürzere Zeichenkette mindestens 4 Zeichen und 40 % der längeren hat. Bei „A - B“ werden die Teile einzeln geprüft.
4. Entscheidung: Ähnlichkeit ≥ 0,75 → Textzeile als Titel (Konfidenz 0,85). Sonst Dateiname (0,55, Hinweis mit der größten Schrift). Ohne Dateiname die größte Schrift der ersten Seite (0,4). Zuletzt die erste Textzeile (0,2).

### 12.3 Komponist und Arrangeur ohne KI

- `guess_people`: Zeilen in den ersten 25 Zeilen, die mit „Musik:“, „Komponist“, „Melodie“ (Komponist) oder „Satz:“, „Arr.“, „Bearb.“ (Arrangeur) beginnen.
- `people_below_title`: Falls dort nichts steht, werden rechtsbündige Zeilen kurz unter dem Titel genommen (rechte Hälfte der Seite, Abstand unter dem Titel höchstens `max(120, 6 × Schriftgröße)`). „Satz:“ und „Arr.“ ergeben einen Arrangeur, „Text:“ wird übersprungen, die erste unbeschriftete Zeile ist der Komponist. Klammern und Jahreszahlen werden entfernt, Großbuchstaben normalisiert.

### 12.4 Mehrere Stücke pro PDF (`heuristic`)

- **Inhaltsverzeichnis mit Seitenzahlen** und genau einer PDF: Songs mit Bereich bis zur nächsten Startseite. Die Seitenverschiebung wird addiert.
- **Inhaltsverzeichnis nur mit Titeln:** Jeder Titel wird per `best_page_for` (unscharf, Reihenfolge erzwungen) im Text gesucht. Nicht gefundene Titel werden bei genau einer PDF als Songs ohne Seiten angehängt (Konfidenz 0,3), bei mehreren PDFs ignoriert.
- **Album:** Der bereinigte Dateiname (Heftname) kommt in `albums`.
- Ohne Verzeichnis gilt „ein Song“ (12.2). Im Fall `multi` wird zuerst das BlechWiki-Heft versucht (12.10).
- In den Fällen `each`, `onesong` und `merge` fasst `collapse_single` Mehrfach-Ergebnisse zu einem Song zusammen, im Fall `multi` wird nichts erzwungen.

### 12.5 Arrangeur-Regel

Arrangeure werden nur übernommen, wenn sie im OCR-Text direkt hinter oder unter einem Stichwort stehen (`ARR_CTX`: Bearb., Bearbeitung, Arr., Arrangement, arranged, Satz, transcribed, Instrumentation, Setting, Harm.). Der Name wird unscharf geprüft (Nachname, Ähnlichkeit ≥ 0,85, wegen OCR-Fehlern). Alle anderen Namen in `artists` werden entfernt und im Hinweis genannt. Hintergrund: Die KI setzte den Komponisten aus dem Notenkopf fälschlich als Arrangeur. Vorhandene PDF-Metadaten fließen nirgends in die Erkennung ein.

### 12.6 KI-Aufruf (`ai_extract`)

- Aufruf: `claude -p --output-format json --tools "" --strict-mcp-config --no-session-persistence`, der Prompt geht über die Standardeingabe. Die Optionen schalten alle eingebauten Werkzeuge und MCP-Server ab und verhindern, dass Sitzungen gespeichert werden. Das Tool wertet das Feld `result` aus und sucht darin das erste bis letzte `{ … }`.
- Der Prompt enthält: Antwortformat (JSON mit `songs`), Regeln (Namen „Vorname Nachname“, nichts erfinden, Arrangeur-Regel), Dateiname mit Hinweis (Titel bei einem Stück, Heftname bei mehreren), Zusatzinfos, Inhaltsverzeichnis, Seitenverschiebung, die 300 häufigsten Komponisten der Datenbank und den OCR-Text (je Seite 1500 Zeichen, insgesamt höchstens 60.000).
- Die KI hat keine Werkzeuge (keine Websuche) und schreibt nichts. Jeder Fehler wird in `item["how"]` sichtbar und führt zur Heuristik.

### 12.7 Namens- und Duplikatprüfung (`check_song`)

- Komponisten und Künstler werden auf „Vorname Nachname“ gedreht.
- Hinweise: „in DB als »…«“ bei abweichender Schreibweise, „ähnlich in DB“ bei Tippfehlern (Ähnlichkeit ≥ 0,9).
- Duplikat: normalisierter Titel stimmt überein und die Komponisten überlappen (oder eine Seite hat keine). Anderer Komponist ergibt nur einen Hinweis. Ein Dateiname aus `Files.Path` ergibt „Dateiname bereits in DB“. Nichts davon blockiert den Export.

### 12.8 Zusammengefasster Song (`combined_song`, Modus `onesong`)

Basis ist der erste Song der ersten Datei. Für `composers, artists, setlists, collections, customgroups, sourcetypes, genres, keywords` wird die Vereinigung aller Songs aller Dateien gebildet (ohne Dubletten, ohne Beachtung der Groß-/Kleinschreibung). Für `albums, keys, signatures, custom, tempos` gilt der Wert der Basis, sonst der erste vorhandene. `pages` ist `1-N` über die Summe aller Seiten.

Hat der Nutzer den Song im Ergebnis-Block angepasst, liegt seine Fassung in `STATE["combined_edit"]` und ersetzt die Berechnung vollständig (nur `pages` wird weiter berechnet). `PUT /api/combined` bumpt absichtlich nicht (wie `PUT /api/item/{id}/songs`). „Zurücksetzen / neuer Lauf“ und `DELETE /api/combined` setzen den Wert auf `None`.

### 12.9 BlechWiki (`blechwiki.py`, `enrich_blechwiki`)

BlechWiki (www.blechwiki.de) hat keine offizielle Schnittstelle. Genutzt werden die Ajax-Suchen der Website (`/ajax/ajaxtitelsuche/`, `/ajax/ajaxbuchsuche/`, jeweils mit `/` am Ende) und die Detailseiten (`/titel/titel-details/?titel=…`, `/buecher/buecher-details/?buch=…`). Jeder Eintrag dort ist ein Satz in einem Heft: Heft, Nr., Vorzeichen, Besetzung, Komponisten.

**Ablauf pro Song** (nach KI bzw. Heuristik, vor `check_song`):
1. Heft bestimmen: Feld Alben des Songs, sonst der Hinweis aus den Zusatzinfos.
2. **Über das Heft:** Buchsuche, Heft mit Ähnlichkeit ≥ 0,6 wählen, in dessen Inhaltsliste den Titel suchen (≥ 0,85). Findet auch Titel mit Umlaut.
3. **Über den Titel:** Titelsuche, besten Titel wählen (≥ 0,85), Detailseite lesen. Mit Heftangabe bleiben nur die Sätze des am besten passenden Hefts.
4. **Eindeutig** ist ein Satz, wenn nur einer übrig bleibt, oder nach Abgleich der Nachnamen mit den erkannten Komponisten. Sonst wird nichts eingetragen.

**Was übernommen wird** (nie überschreibend): Besetzung in `custom`, wenn leer. Komponisten nur, wenn keine erkannt wurden (BlechWiki trennt Melodie und Satz nicht, „A // B“ wird zu beiden). Heft, Nr. und Vorzeichen stehen im Hinweis. Mehrdeutige Fälle ergeben einen Hinweis mit den möglichen Besetzungen. `item["how"]` zeigt „BlechWiki 3/5“ (Songs mit Treffer) oder „BlechWiki nicht erreichbar“.

**Eigenheit von BlechWiki:** Jede Anfrage mit Umlaut oder ß endet mit Serverfehler 500, in jeder Kodierung. Gesucht wird deshalb mit der längsten umlautfreien Wortfolge (`search_term`), abgeglichen wird lokal. Detailseiten von Titeln oder Heften mit Umlaut in der Kennung sind nicht abrufbar; dann bleibt nur der jeweils andere Weg.

**Netz:** Zeitlimit 8 s, Antworten 30 Tage im Zwischenspeicher `blechwiki_cache.json` im Arbeitsordner. Nach einem Netzfehler wird 60 s lang nicht neu versucht. Fehler brechen die Analyse nie ab. Abschaltbar mit `use_blechwiki`.

### 12.10 Ganzes Heft (`heft_songs`, Fall `multi`, Songmodus `book`)

Für PDFs, die ein komplettes Heft enthalten. KI und Heuristik werden übersprungen, die Inhaltsliste des Hefts aus BlechWiki ist die Grundlage.

1. **Heft:** gewählt (`item["book"]`) oder aus dem Dateinamen geraten (`guess_book`, Ähnlichkeit ≥ 0,6). Hefte mit Umlaut in der Kennung liefert BlechWiki nicht aus.
2. **Textsuche:** Die Stücke werden nach Nummer sortiert und der Reihe nach mit `best_page_for` gesucht (Reihenfolge erzwungen).
3. **Verschiebung:** Passt bei mindestens der Hälfte der gefundenen Stücke (mindestens zwei) „Seite = Nr. + d“ mit demselben d, gilt die Nummer als Seitenangabe. Dann bekommen nicht gefundene Stücke ihre Seite aus der Nummer (Konfidenz 0,6, Hinweis), und gleiche Titel mehrerer Sätze landen auf der Seite ihrer Nummer statt zweimal auf derselben. Bei Liednummern (EG) passt kein d; dann zählt nur die Textsuche.
4. **Seitenbereiche:** Ein Stück reicht bis vor den nächsten Beginn, das letzte bis zum Ende. Mehrere Stücke auf einer Seite bekommen dieselbe Seite.
5. **Felder:** Titel, Komponisten, Besetzung (`custom`) und Heft (`albums`) aus BlechWiki; Nr. und Vorzeichen im Hinweis. Nicht zugeordnete Stücke stehen in `item["info"]` und werden nicht als Songs angelegt.

Schlägt der Modus fehl (kein Heft, nicht erreichbar, kein Titel im Text), läuft die normale Analyse mit Hinweis in `how`.

---

## 13. Entscheidungen und Begründungen

| Entscheidung | Begründung |
|---|---|
| Zwei getrennte Werkzeuge (A Import, B Bereinigung) | Der Import ist regelmäßig und muss robust sein, die Bereinigung ist einmalig und darf händisch sein. Module (OCR, Extraktion, Abgleich) bleiben wiederverwendbar. |
| CSV beziehungsweise PDF-Metadaten statt Schreiben in die Datenbank | Offiziell unterstützte Wege. Kein Risiko für die Datenbank, kein Schemazwang bei App-Updates. Direktes Schreiben nur, falls beide Wege scheitern. |
| Datenbank nur als Kopie, nur lesend (`mode=ro`, inklusive `-wal`/`-shm`) | Das Original bleibt unberührt. Laufende Schreibzugriffe von MobileSheets stören nicht. |
| Mehrere Datenbanken, Wahl einmal pro Lauf, letzte Wahl wird gemerkt | MobileSheets kann mehrere Bibliotheken haben. Beim Start soll nichts abgefragt werden müssen. |
| Eine CSV pro PDF, gleicher Name | So verlangt es der MobileSheets-Import. Mehrere Paare in einem Durchgang sind nicht belegt. |
| Einzel-PDFs mit Metadaten statt CSV | MobileSheets liest die PDF-Metadaten beim Batch-Import. Das spart die Handarbeit pro Datei. Mehrstück-PDFs brauchen Seitenbereiche, die nur die CSV kennt. |
| Standardfelder der PDF-Metadaten immer schreiben | Scanner und Autorenprogramme hinterlassen Autor und Titel. Die müssen verschwinden, sonst landen sie als Komponist in MobileSheets. |
| Nach dem Schreiben wird der Titel zurückgelesen | Ein Test an der echten Datei ist billig. Ohne ihn blieb ein stiller Rückfall unentdeckt. |
| Fehler bei Metadaten sind sichtbar (⚠ mit Fehlerart) | Früher stand der Hinweis unauffällig in einer Zeile, und der Nutzer sah nur eine PDF ohne Metadaten. |
| Namensform „Vorname Nachname“ für Neues | Einheitlich für neue Importe. Alte Namen („Nachname, Vorname“) bereinigt später Werkzeug B. Der Namensabgleich warnt nur, er ändert nichts. |
| Arrangeure nur mit OCR-Beleg | Fehler traten wiederholt auf (Komponist als Arrangeur). Ein deterministischer Test ist verlässlicher als eine Prompt-Anweisung. |
| Verlag wird ignoriert | MobileSheets hat dafür kein Feld. |
| KI schlägt vor, Nutzer bestätigt, KI optional | Kontrolle bleibt beim Nutzer. Das Tool muss ohne Abo, Netz und Datenbank laufen. |
| KI ohne Werkzeuge | Ausgaben bleiben reproduzierbar. Web-Recherche kommt kontrolliert vom Tool (BlechWiki per Python), nicht frei von der KI. |
| BlechWiki-Abgleich fest im Code, nicht über die KI | Nachvollziehbar und ohne Abo nutzbar. Übernommen wird nur ein eindeutiger Satz; sonst ein Hinweis. Die Besetzung hängt vom konkreten Satz ab, ein Titel allein reicht nicht. |
| Profile und „Für alle“ ergänzen nur | Verhindert den Verlust von Werten. |
| `custom` = Besetzung, nur wenn vorhanden | Nicht raten. Der Wert kommt aus BlechWiki, wenn der Satz eindeutig ist. |
| Ein Fall pro Lauf, vor dem Hochladen gewählt, kein Schalter pro PDF | Einfachere Oberfläche ohne unsinnige Kombinationen (früher Lauf-Modus × Songmodus pro PDF). Ein weiterer Lauf ist jederzeit möglich. |
| Lauf im Arbeitsspeicher | Einfachheit. Nutzer ist allein, Läufe sind kurz. |
| Kein Frontend-Framework, eine HTML-Datei | Keine Build-Kette, einfache Weitergabe. |
| Start über `launcher.pyw`, App-Fenster mit eigenem Browserprofil | Soll sich wie ein Desktop-Programm anfühlen: keine Konsole, keine Tabs, ein eigenes Symbol. Das eigene Profil erzwingt eine eigene Browserinstanz, deren Ende das Ende des Programms anzeigt. Rückfall ohne Edge/Chrome: Standardbrowser und Ende nach Leerlauf. |
| OCR-Version als Ausgabe (Option) | Die Datei mit Textebene ist für Nutzer und Fehlersuche besser. Preis: neu gerasterte Seiten. |
| Ordner- und Dateiauswahl über tkinter auf dem Server | Browser liefern aus Sicherheitsgründen keine vollständigen Pfade. Server und Browser laufen auf demselben Rechner. |
| Gemeinsame Zusatzinfos für alle Dateien | Ein Inhaltsverzeichnis gehört meist zu einem Heft, nicht zu einer einzelnen Datei. |

---

## 14. Regeln für Änderungen (für KI-Agenten)

**Grundsätze**
- Das Tool muss ohne KI, ohne Internet und ohne Datenbank funktionieren. Neue Funktionen brauchen einen Rückfall und dürfen den Lauf nie abbrechen.
- Nie in die MobileSheets-Datenbank oder in den `LocalState`-Ordner schreiben. Nur Kopien lesen.
- Originale (`uploads/` im Arbeitsordner) nicht verändern. Ausgaben nur in den Ausgabeordner und nur mit neuem Namen (`unique_stem`).
- Nutzerdaten nie stillschweigend überschreiben: „Für alle“, Profile und Zusammenführen ergänzen nur.
- Fehler sichtbar machen (Hinweis in der Oberfläche), nicht verschlucken.

**Fallstricke im Code**
- `item["ctx"]` ist **dasselbe Objekt** wie `STATE["ctx"]`. Nur mit `update()` ändern, nie neu zuweisen, sonst verlieren die Einträge die Verbindung.
- Listenfelder sind Strings mit `|`. Zugriff über `split_vals` und `join_vals`, nicht über `split("|")`.
- `STATE["merge"]` bleibt als Bool erhalten und ist `True` bei `merge` und `onesong`. Neue Prüfungen auf den Modus verwenden `STATE["mode"]`.
- Änderungen an `STATE["items"]` und an Songs laufen unter `LOCK`. `/api/state` gibt eine `deepcopy` zurück, die unter der Sperre entsteht, weil FastAPI erst nach dem `return` serialisiert. Neue Item-Schlüssel beim Upload anlegen, nicht erst während der Verarbeitung.
- Änderungen mit sichtbarer Wirkung rufen `bump()` auf. `PUT /api/item/{id}/songs` bumpt absichtlich nicht, sonst überschreibt die Oberfläche laufende Eingaben.
- Wo der Code einen Wert setzt, mit `tag()` die Herkunft vermerken. Sonst landet der Wert über `sync_src` unter der Vorgabe (`TX` in der Analyse, `HAND` danach).
- Neue Songfelder müssen an vier Stellen ergänzt werden: `LIST_FIELDS`, `CSV_COLUMNS`, `write_pdf_meta` und in `static/index.html` die Listen `F` und `L`. Für Auswahllisten außerdem `dbread.TABLES`.
- `new_song` definiert die Grundfelder. `put_songs` übernimmt nur Schlüssel, die dort vorkommen. Ein neues Songfeld ohne Eintrag in `new_song` geht beim Bearbeiten verloren.
- OCR und KI laufen in Unterprozessen. Deren Ausgaben sind Windows-Codepages: immer `encoding="utf-8", errors="replace"` setzen.
- Jeder Unterprozess braucht `creationflags=NO_WINDOW`. Python-Module als Unterprozess mit `console_python()` starten, nicht mit `sys.executable` (unter `launcher.pyw` ist das `pythonw.exe`, dessen Kindprozesse wie Tesseract und Ghostscript sonst je ein eigenes Konsolenfenster öffnen).
- Pfade sind Windows-Pfade. `pathlib` verwenden, keine festen Laufwerksbuchstaben außer als Zusatzprüfung (Tesseract).
- Sichtbare Texte sind Deutsch. Der Python-Code nutzt in Meldungen teils `\u`-Escapes. Dateien sind UTF-8.

**Entwicklungsablauf**
- Das Projekt entstand bisher über Patch-Skripte (`patch_v2.py` bis `patch_v7.py`), die Textstellen ersetzen und bei nicht eindeutigen Ankern abbrechen. Mit dem Git-Repository sind direkte Änderungen an den Dateien vorzuziehen. Danach diese README und `docs/ZIELBILD.md` anpassen.
- Grundtests: in `ms_import/` `python -m unittest discover tests` (Seitenangaben, Namen, zusammengefasster Song mit Export, Umlaute im XMP, Kopie von `/api/state`). Sie ersetzen nicht den Praxistest: `python -m uvicorn app:app`, eine Test-PDF hochladen, Ausgabe kontrollieren. Für Metadaten `python check_meta.py datei.pdf` (liest Info-Dictionary und XMP mit `pypdf`) oder `exiftool`.
- Wo FastAPI oder PyMuPDF fehlen (zum Beispiel in einer Sandbox), lassen sich reine Funktionen (`heuristic`, `check_song`, `name_sim`, `write_pdf_meta`, `dbread.read_library`) mit Stub-Modulen testen.
- Die Ausgabe von MobileSheets (Import, Mehrfachwerte, Feldnamen) lässt sich nur am MobileSheets-Rechner prüfen. Das Verhalten ist aus Forenbeiträgen abgeleitet, nicht dokumentiert.

**Bevor eine Entscheidung aus Kapitel 13 geändert wird:** Begründung lesen. Die Tabelle nennt, was früher schiefging.

---

## 15. Grenzen, offene Tests, Ausblick

**Bekannte Grenzen**
- Der Lauf wird nicht gespeichert. Server-Neustart verwirft ihn.
- Mehrfachwerte in Auswahlfeldern vervollständigt der Browser nur für den ganzen Feldinhalt, nicht pro Wert.
- Vorschlagslisten sind auf 500 Werte begrenzt.
- OCR-Fortschritt ist nicht messbar (Balken zeigen Aktivität, keinen Prozentwert).
- Die Songerkennung „ein oder mehrere“ ist einfach: ein Inhaltsverzeichnis mit mindestens zwei Einträgen ergibt mehrere Songs, sonst einer.
- BlechWiki findet die Besetzung nur, wenn das Heft bekannt ist (Album oder Hinweis) oder der Titel nur einen Satz hat. Titel mit Umlaut gehen nur über das Heft (Serverfehler bei BlechWiki).
- Nicht umgesetzt: IMSLP, Wikipedia, Websuche, Profil-Editor, Werkzeug B.

**Am MobileSheets-Rechner zu prüfen**
1. Werden Mehrfachwerte bei Sammlungen und Setlisten aus den PDF-Metadaten aufgeteilt oder als ein Name behandelt?
2. Entstehen Doppelungen durch Info-Dictionary plus XMP? Gegebenenfalls `pdf_meta_xmp` abschalten.
3. Heißt das Tempo-Feld wirklich `Tempo`?
4. Ist die Spalte `albums` die Tabelle `Books`?
5. Mehrere PDF + CSV in einem Durchgang importieren: geht das?
6. Wirken `sourcetypes` und `customgroups` im CSV-Import?
7. Wo muss der Ausgabeordner liegen, damit MobileSheets importierte PDFs findet (Speicherort)?

**Ausblick (nach Priorität)**
1. Modus „ganzes Heft“ an echten Heft-Scans prüfen (Trefferquote der Titelsuche nach OCR). Danach IMSLP für Orchestermusik.
2. Messung der Trefferquote an einem Testsatz (Ziel: etwa 85 % der Felder Titel und Komponist ohne Korrektur).
3. Profil-Editor und Speichern des Laufs.
4. Werkzeug B zur Bereinigung des Bestands (Namensform, Dubletten).

---

## 16. Änderungshistorie

| Stand | Änderung |
|---|---|
| Grundgerüst | Upload, OCR, Heuristik und KI, editierbare Tabelle, Zusammenfügen, Export PDF + CSV, Profile. |
| Patch 2 | Ordner- und Dateidialog, gemeinsame Zusatzinfos, Fortschrittsanzeige, Option „Leerzeichen ersetzen“, Tesseract-Prüfung auch ohne `PATH`. |
| Patch 3 | Titel aus Dateiname und Schriftgröße, Metadaten in Einzel-PDFs, Übersicht aller Stücke, Spalte Setlisten nach Künstler. |
| Patch 4 | `pypdf`-Anzeige, Prüfung der geschriebenen Metadaten, sichtbare Warnungen, Start-Knopf „Start“, `check_meta.py`. |
| Patch 5 | Letzte Datenbank merken, Profile „DHBW“ und „Bläserkreis“, Feld Typen (`sourcetypes`), OCR-Version als Ausgabe, Komponist aus der Position unter dem Titel. |
| Patch 6 | „Für alle“ nach unten, Modus „Ein Song aus PDFs“ (heute „Ein Song aus mehreren PDFs“), Arrangeur-Prüfung gegen den OCR-Text. |
| Patch 7 | Dateiname aus dem ersten Song, Ergebnis-Zeile, Lauf-Einstellungen oberhalb von Start, diese Dokumentation. |
| Dezember 2026 | BlechWiki-Anbindung (`blechwiki.py`): Besetzung, Heft-Nr., fehlende Komponisten. Einstellung `use_blechwiki`. Modus „ganzes Heft“ (`heft_songs`). Unterprozesse ohne Konsolenfenster. |
| Dezember 2026 | Korrekturen aus der Code-Analyse (Upload-Reihenfolge, Konfidenz, KI ohne Werkzeuge, Sperren, `lifespan`, Grundtests). |
| Dezember 2026 | Start ohne Konsole als App-Fenster (`launcher.pyw`), Verknüpfungen, Programmsymbol, `/api/ping`. |
| Dezember 2026 | Modus umbenannt in „Ein Song aus mehreren PDFs“, Ergebnis-Tabelle des Modus editierbar (`PUT`/`DELETE /api/combined`). |
| Dezember 2026 | Oberfläche nach vier Fällen: Fallwahl vor dem Hochladen, Songmodus pro PDF entfällt (`song_mode`), Fall `multi` mit genau einer PDF und Heft-Auswahl, eine Tabelle für einzelne PDFs und Sammel-PDF, Übersicht entfällt. Tests in `tests/test_cases.py`. |
| Dezember 2026 | Optik: Schritte ① bis ④, Kernspalten mit Schalter „Alle Felder“, fixierte Datei- und Titelspalte, Hinweis-Abzeichen nach Art, gelbe unsichere Felder, feste Ausgabe-Leiste mit Zusammenfassung, Werkzeuge und Datenbank in der Kopfzeile. |
| Dezember 2026 | Herkunft jedes Werts (`song["src"]`): farbiger Strich, Tooltip, ✓ bei zwei übereinstimmenden Quellen, Schalter „Herkunft anzeigen“. Tests in `tests/test_herkunft.py`. |
| Dezember 2026 | Einstellungen und Arbeitsdateien im Benutzerprofil (`paths.py`, Übernahme vom alten Ort), Werkzeugsuche in der eigenen Umgebung (`tools.py`), Ghostscript nur noch für OCRmyPDF vor 17, Tests in GitHub Actions unter Windows und Linux. Vorbereitung für den Installer. |
| Dezember 2026 | Windows-Installer: Pixi-Umgebung (`pixi.toml`), `deploy/bauen.py`, Inno Setup, Prüfung in GitHub Actions, Lizenzhinweis (AGPL wegen PyMuPDF). Erster Start öffnet die Einstellungen, wenn kein Ausgabeordner gesetzt ist. `launcher.pyw --ohne-fenster`. |
