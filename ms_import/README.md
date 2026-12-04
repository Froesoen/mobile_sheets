# MobileSheets-Import (Werkzeug A)

Lokales Werkzeug, das neue Noten-PDFs für MobileSheets (Windows) vorbereitet: OCR, Metadaten-Vorschläge (mit oder ohne KI), Prüfung im Browser und Ausgabe als PDF mit eingebetteten Metadaten oder als PDF + CSV. Der Import in MobileSheets bleibt ein manueller Schritt. Die Ziele und Entscheidungen stehen in `docs/ZIELBILD.md`.

## Voraussetzungen

- Windows, Python 3
- [Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) mit Sprachpaket `deu` (für Latein, Französisch und Spanisch die passenden Pakete)
- Ghostscript (für OCRmyPDF)
- optional: Claude Code (`claude` im Pfad, über Abo) für die KI-Unterstützung

Die Python-Pakete (`fastapi`, `uvicorn`, `python-multipart`, `pymupdf`, `ocrmypdf`, `pypdf`) installiert `start.bat` beim Start.

## Starten

1. `ms_import/start.bat` ausführen. Der Browser öffnet `http://localhost:8765`. Ist der Server noch nicht bereit, die Seite neu laden.
2. Oben zeigt die Statuszeile, welche Werkzeuge gefunden wurden (Tesseract, Ghostscript, Claude, pypdf).
3. In den **Einstellungen** den Ausgabeordner wählen. Der Pfad sollte keine Leerzeichen enthalten, sonst findet MobileSheets die PDFs beim Import möglicherweise nicht.

## Ablauf eines Laufs

1. **Datenbank:** Das Tool sucht die MobileSheets-Datenbanken im `LocalState`-Ordner, kopiert die gewählte (nur Kopie, nur lesend) und merkt sich die Wahl. Sie liefert Vorschlagslisten, den Namensabgleich und die Duplikatwarnung. Ohne Datenbank läuft das Tool weiter, nur ohne diese Hilfen.
2. **PDFs hinzufügen:** per Drag&Drop oder Dateiauswahl.
3. **Aufbereitung:** Hat die PDF kaum Text, läuft OCR. Danach schlägt das Tool Titel, Seiten und Metadaten vor (mit KI, sonst per Heuristik).
4. **Prüfen:** Jede PDF hat eine editierbare Tabelle mit einer Zeile pro Song. Oben gibt es eine Übersicht aller Stücke, Warnungen (Duplikat, abweichende Namensschreibweise, unsichere Werte) sind markiert.
5. **Lauf-Einstellungen und Start:** Modus wählen, optional "Für alle" und Profile anwenden, dann **Start**.
6. **Zurücksetzen:** leert den Lauf und zieht eine frische Datenbankkopie.

### Modi

| Modus | Ergebnis |
|---|---|
| Einzelne PDFs | jede PDF bleibt eine eigene Datei |
| Eine PDF mit mehreren Songs | alle PDFs werden zu einer Datei verbunden (Reihenfolge mit ↑ ↓), die Songs erhalten verschobene Seitenbereiche, dazu eine CSV |
| Ein Song aus PDFs | alle PDFs werden zu einer Datei mit einem Song verbunden, zum Beispiel mehrere Stimmen eines Stücks. Titel und Werte kommen vom ersten Song der ersten Datei, Listenwerte der anderen werden ergänzt. Die Zeile "Ergebnis" zeigt, was geschrieben wird. Der Dateiname folgt dem Titel, bis du ihn änderst |

### Zusatzinfos für die KI

Hinweis, Inhaltsverzeichnis (eine Zeile pro Stück, optional mit Seitenzahl) und Seitenverschiebung gelten für alle Dateien des Laufs. Bei mehreren PDFs dient das Verzeichnis nur dem Titelabgleich, Seitenzahlen daraus gelten nur bei genau einer PDF. "Neu analysieren" wendet Änderungen an.

### Für alle übernehmen und Profile

"Für alle Songs ergänzen" fügt einen Wert in allen Songs hinzu, überschreibt aber nichts. Profile in `ms_import/profiles.json` belegen mehrere Felder gleichzeitig und ergänzen ebenfalls nur. Enthalten sind "DHBW" und "Bläserkreis". Mehrfachwerte werden mit `|` getrennt.

## Ausgabe

- **Einzel-PDF mit einem Song über alle Seiten:** Die Metadaten werden in die PDF geschrieben (Info-Dictionary und optional XMP). Es entsteht keine CSV. In MobileSheets muss dafür unter Einstellungen → Importeinstellungen die Option "PDF-Metadaten extrahieren" an sein. Mit mehreren PDFs geht der Import gesammelt (Batch-Import).
- **Alle anderen Fälle** (mehrere Songs, Seitenbereiche, verbundene PDFs): PDF + CSV mit gleichem Namen. Eine CSV gehört zu genau einer PDF und wird einzeln importiert.
- **OCR-Version:** Lief OCR, liegt die OCR-Version im Ausgabeordner (abschaltbar). Sie ist durch `--force-ocr` neu gerastert, Größe und Qualität können sich ändern.
- **CSV:** Trennzeichen `;`, UTF-8 mit BOM, Mehrfachwerte mit `|`.
- Das Tool löscht oder archiviert nichts im Ausgabeordner. Doppelte Namen bekommen ein Suffix.

### Feldzuordnung

| Feld im Tool | PDF-Metadaten | CSV-Spalte |
|---|---|---|
| Titel | Title | title |
| Komponisten | Author | composers |
| Genres | Subject | genres |
| Schlagwörter | Keywords | keywords |
| Künstler/Arrangeur | Artist | artists |
| Album | Album | albums |
| Tonart, Taktart | Key, Signature | keys, signatures |
| Besetzung | Custom | custom |
| Sammlungen, Setlisten | Collection, Setlist | collections, setlists |
| Benutzerdefinierte Gruppe, Typen | CustomGroup, SourceType | customgroups, sourcetypes |
| Tempo | Tempo | tempos |

Mehrfachwerte in den PDF-Metadaten stehen kommagetrennt (Trennzeichen einstellbar). Verlag wird ignoriert.

## Regeln der Erkennung

- Namen als "Vorname Nachname". Weicht die Schreibweise in der Datenbank ab, erscheint ein Hinweis.
- Titel bei Einzel-PDFs: bereinigter Dateiname, bestätigt oder ersetzt durch eine passende Zeile im PDF-Text. Bei PDFs mit mehreren Stücken wird der Dateiname zum Albumnamen.
- Komponist ohne KI: Stichwörter wie "Musik:" oder die rechtsbündige Zeile unterhalb des Titels.
- Arrangeure werden nur übernommen, wenn sie im OCR-Text hinter einem Stichwort wie "Satz", "Arr." oder "Bearb." stehen. Vorhandene PDF-Metadaten fließen nicht ein.
- Duplikate werden gemeldet, der Import bleibt erlaubt.

## Einstellungen

Die Einstellungen liegen in `settings.json` und lassen sich in der Oberfläche ändern: Ausgabeordner, `LocalState`-Ordner, Bibliotheks-CSV (Rückfall), OCR (Modus, Sprachen, Seitenmodus, Seiten), KI an/aus, Claude-Befehl, CSV-Trennzeichen, Metadaten einbetten, XMP, Trennzeichen für Mehrfachwerte, Dateinamen ohne Leerzeichen, OCR-Version ausgeben.

## Projektstruktur

```
ms_import/
├── app.py            Server, Verarbeitung, Export
├── dbread.py         Lesezugriff auf die Datenbankkopie
├── profiles.json     Profile
├── requirements.txt
├── start.bat
└── static/index.html Oberfläche
docs/                 Zielbild
```

`work/` und `settings.json` entstehen beim Betrieb und stehen in `.gitignore`.

## Stand und offene Tests

- Der Lauf wird nicht gespeichert. Ein Neustart des Servers verwirft ihn.
- Nicht umgesetzt: BlechWiki- und IMSLP-Recherche, Profil-Editor in der Oberfläche, Werkzeug B (Bereinigung der Bestandsdatenbank).
- Am MobileSheets-Rechner zu prüfen: Mehrfachwerte bei Sammlungen und Setlisten in den PDF-Metadaten, Doppelungen durch Info-Dictionary plus XMP, der Feldname für Tempo, Mehrfach-Import von PDF und CSV.
- Die Zuordnung "albums" zur Tabelle `Books` ist eine Annahme.
