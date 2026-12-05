# Zielbild: MobileSheets-Import-Tool (Werkzeug A)

Stand: 05.12.2026 · Fassung 5 (Fälle eines Laufs) · Status: Grundgerüst mit Lauf-Ablauf und DB-Kopie im Repository, Tests am MobileSheets-Rechner stehen aus.

## 1. Zweck und Erfolgskriterien

Neue PDFs mit Noten sollen ohne händisches Eintippen in MobileSheets (Windows) gelangen. Das Tool bereitet PDFs per OCR auf, schlägt Metadaten vor, lässt sie prüfen und legt PDF + CSV mit gleichem Namen in einem Ausgabeordner ab. Der Import in MobileSheets bleibt ein manueller Schritt.

**Erfolgskriterien**
- Vorschläge für Titel und Seiten liegen überhaupt vor (bereits Erfolg).
- Zielwert Trefferquote: ca. 85 % der vorbelegten Felder (Titel, Komponisten) ohne Korrektur. Wird an echten Stapeln gemessen.
- Das Tool läuft vollständig ohne KI, ohne Internet und ohne DB-Zugriff (Rückfallstufen, siehe 8).

## 2. Abgrenzung: zwei getrennte Werkzeuge

| | Werkzeug A: Import neuer Noten | Werkzeug B: Bereinigung der Datenbank |
|---|---|---|
| Häufigkeit | regelmäßig | einmalig |
| Anspruch | sauber ausgearbeitet, robust | mehr händisches Eingreifen erlaubt |
| Status | in Arbeit (dieses Dokument) | später, eigene Planung |

Gemeinsam nutzbar sind OCR, Extraktion, Namensabgleich und Recherche. Sie werden als Module geschrieben, damit B sie später wiederverwendet. Werkzeug B gleicht auch alte Namen („Nachname, Vorname“) an „Vorname Nachname“ an.

## 3. Ablauf eines Laufs (Pipeline)

1. **Start:** Das Tool sucht MobileSheets-Datenbanken (siehe 4). Bei mehreren Bibliotheken wählt der Nutzer eine, die Wahl gilt für den ganzen Lauf. Der Ausgabeordner ist in den Einstellungen gesetzt.
2. **Fall, einmal pro Lauf und vor der Auswahl:** (1) mehrere einzelne PDFs, je ein Song; (2) mehrere PDFs ergeben einen Song; (3) eine PDF mit mehreren Songs, nur hier Heft-Auswahl und Inhaltsverzeichnis; (4) mehrere PDFs, je ein Song, zu einer Sammel-PDF verbinden. Keine Mischung. Bei (2) und (4) bestimmt der Nutzer die Reihenfolge.
3. **Auswahl:** PDFs per Dateidialog oder Drag&Drop, bei (3) genau eine.
4. **Aufbereitung:** OCR bei Bedarf, Songerkennung, Extraktion, Abgleich mit DB und Quellen.
5. **Vorschlag:** Die KI (oder die Heuristik) füllt die Eingabefelder der Oberfläche.
6. **Prüfung:** Der Nutzer kontrolliert und korrigiert. Unsichere Werte, Duplikate und Abweichungen sind markiert.
7. **Startknopf:** Erst jetzt entstehen PDF und CSV im Ausgabeordner.
8. **Zurücksetzen:** Nach der Ausführung oder per Knopf wird alles geleert, die DB-Kopie wird frisch gezogen, und eine neue Runde beginnt.

Nach dem Export ist das Tool nicht mehr zuständig. Es löscht oder archiviert nichts im Ausgabeordner.

## 4. Datenbank-Zugriff

**Zweck:** (a) Namensabgleich gegen vorhandene Schreibweisen, (b) Duplikatwarnung, (c) Auswahllisten für Setlisten, Sammlungen, Besetzung usw. Für den CSV-Weg selbst ist die DB nicht zwingend.

**Ablauf**
1. Suche im Ordner `%LOCALAPPDATA%\Packages\41730Zubersoft.MobileSheets_*\LocalState` (in den Einstellungen änderbar, Pfad noch nicht am Rechner geprüft).
2. Mehrere Datenbanken: Auswahl beim Start, nur dann.
3. Kopie nach `work/db/` samt `-wal` und `-shm`. Öffnen nur lesend (`mode=ro`). Das Original wird nie beschrieben.
4. Auslesen in einen Zwischenspeicher (Listen und Titelindex).
5. Kein Fund, Zugriff verweigert oder unpassendes Schema: Hinweis anzeigen, Rückfall auf Bibliotheks-CSV oder Betrieb ohne Abgleich.
6. Prüfung beim Start: Mindestens `Songs`, `Composer` und `ComposerSongs` müssen vorhanden sein.

Das Schreiben direkt in die Datenbank ist **nicht** Teil dieses Werkzeugs (nur Option, falls der CSV-Weg scheitert).

### 4.1 Tabellen-Mapping (aus dem Schema)

| Zweck | Tabelle (Namensspalte) | Verknüpfung | CSV-Spalte |
|---|---|---|---|
| Songs | `Songs` (Title, SortTitle, Keywords, Custom, Custom2, Duration, Difficulty) | – | title, sorttitle, keywords, custom, custom2, duration, difficulty |
| Komponisten | `Composer` (Name) | `ComposerSongs` | composers |
| Künstler / Arrangeur | `Artists` (Name) | `ArtistsSongs` | artists |
| Genres | `Genres` (Type) | `GenresSongs` | genres |
| Tonarten | `Key` (Name) | `KeySongs` | keys |
| Taktarten | `Signature` (Name) | `SignatureSongs` | signatures |
| Sammlungen | `Collections` (Name) | `CollectionSong` | collections |
| Setlisten | `Setlists` (Name) | `SetlistSong` | setlists |
| Alben | `Books` (Title) | `BookSongs` | albums (Annahme, zu testen) |
| Eigene Gruppen | `CustomGroup` (Name) | `CustomGroupSongs` | customgroups |
| Quellentypen | `SourceType` (Type) | `SourceTypeSongs` | sourcetypes |
| Jahre | `Years` (Name) | `YearsSongs` | years |
| Tempi | `Tempos` (Tempo, TempoIndex) | SongId | tempos |
| Dateien | `Files` (Path, PageOrder, SourceFilePageCount, FileHash) | SongId | pages |

Hinweise: Das Schema hat keine Tabelle `Albums`, vermutlich ist `Books` gemeint (Test nötig). Es gibt keine Felder für Verlag oder Arrangeur. `Songs.Custom` ist ein einzelnes Textfeld (255 Zeichen) und nimmt die Besetzung auf.

### 4.2 Ausgelesene Daten
- Alle Namen der Listentabellen mit Häufigkeit (Auswahl und Schreibweisenabgleich).
- Titelindex: normalisierter Titel mit Komponisten (Duplikatprüfung).
- Dateiindex aus `Files.Path` als zusätzlicher Duplikathinweis.

### 4.3 Duplikatprüfung
- Treffer bei gleichem normalisierten Titel plus passendem Komponisten (auch bei Schreibvarianten). Gleicher Titel mit anderem Komponisten gilt als schwacher Treffer.
- Anzeige als Warnung mit Verweis auf den Eintrag. Der Import bleibt immer erlaubt.

## 5. Eingabe und Aufbereitung

- **Eingabe:** mehrere PDFs, Dateidialog oder Drag&Drop.
- **OCR:** OCRmyPDF mit Tesseract. Startwert wie bewährt: `-l deu --tesseract-pagesegmode 11 --force-ocr`. Sprachen, Modus und Seiten einstellbar. Standard Deutsch und Englisch, dazu Latein, Französisch und Spanisch (z. B. `deu+eng+lat`).
- **Modus „auto“:** OCR nur, wenn kaum Text vorhanden ist.
- **Originale** bleiben unverändert. OCR-Kopien dienen nur als Textquelle, die ausgegebene PDF ist das Original.
- **Zusatzinfos pro PDF:** Freitext, Inhaltsverzeichnis, Seitenverschiebung (Druckseite → PDF-Seite), Knopf „Neu analysieren“.
- **Sammel-PDFs:** Eine PDF mit vielen Songs wird nicht zerteilt. Jeder Song erhält einen Seitenbereich in der CSV.
- **Songerkennung:** folgt aus dem Fall. In (1), (2) und (4) ist jede PDF ein Song. In (3) ordnet das Tool die Stücke eines BlechWiki-Hefts den Seiten zu, ohne Heft über Inhaltsverzeichnis, KI oder Heuristik. Einzelne Songs lassen sich hinzufügen und löschen.
- **Zusammenfügen:** in (2) und (4), Reihenfolge in der Oberfläche änderbar, Seitenbereiche werden verschoben.

## 6. Metadaten und CSV

- Trennzeichen `;` (einstellbar), Mehrfachwerte mit `|`, Seitenbereiche mit Komma. Kodierung UTF-8 mit BOM (zu testen). Das tabulatorgetrennte Referenzbeispiel hat beim Kopieren das Semikolon verloren.
- **Pflichtfelder:** `title`, `pages`. Alle anderen optional.
- Referenzspalten der vorhandenen CSV: `title, albums, artists, genres, composers, keys, signatures, custom, tempos, song-id, pages, setlists, collections`. Das Tool schreibt zusätzlich `customgroups` und `keywords`, aber kein `song-id` (nur für Re-Import vorhandener Songs).

| Feld | Bedeutung / Regel |
|---|---|
| title | Titel des Stücks |
| pages | Seitenbereich, mehrere mit Komma |
| composers | mehrere mit `\|`, Schreibweise „Vorname Nachname“ |
| artists | hier landet auch der Arrangeur |
| albums | Heft; bei großen PDFs gleich der Setliste (Vorbelegung mit Dateiname) |
| genres, keys, signatures, tempos | optional |
| custom | Besetzung wie `2+3`, mehrere mit `\|`. Kommt von BlechWiki, leer lassen, wenn nicht vorhanden |
| setlists, collections | mehrere mit `\|`; die Setliste trägt der Nutzer meist selbst ein |

- **Verlag** wird ignoriert.
- **Namen:** „Vorname Nachname“, ausgeschrieben, mit Leerzeichen, für alle neu importierten Stücke. Ist in der DB eine andere Variante desselben Namens, erscheint ein Hinweis. Alte Einträge bereinigt später Werkzeug B.

## 7. Oberfläche, Setlisten, Profile

- Tabelle mit einer Zeile pro Song, alle Felder editierbar. Songs lassen sich hinzufügen und löschen.
- **„Für alle übernehmen“** pro Feld (z. B. Setlisten): ergänzt Werte, überschreibt keine.
- Setlisten und Sammlungen werden aus der gewählten Bibliothek vorgeschlagen. Neue Einträge sind möglich und werden von MobileSheets beim Import angelegt.
- **Profile** („Bläserkreis“, „Sinfonieorchester“ usw.) belegen pro Feld einen oder mehrere Werte. Sie **ergänzen**, überschreiben nicht. Bearbeitung bisher nur in `profiles.json`, später in der Oberfläche.
- Warnmarkierungen für Duplikate, niedrige Konfidenz und Abweichungen zwischen OCR und Quelle.
- Start- und Zurücksetzen-Knopf. Der Lauf wird bisher nicht gespeichert.

## 8. KI, Recherche und Rückfallstufen

| Stufe | Voraussetzung | Leistung |
|---|---|---|
| 0 | nichts | erste sinnvolle Zeile als Titel, manuelle Eingabe |
| 1 | OCR, Inhaltsverzeichnis | unscharfer Titelabgleich, Seitenbereiche |
| 2 | DB-Kopie | Namensabgleich, Duplikatwarnung, Auswahllisten |
| 3 | `claude -p` | Extraktion mit Konfidenz, Songerkennung |
| 4 | Internet | BlechWiki, IMSLP, Wikipedia, Websuche |

- **Aufruf:** Claude in der Kommandozeile (`claude -p`), über Abo. Die KI schreibt Vorschläge in die Felder, speichert aber nichts. Kein Automatikmodus: Der Nutzer bestätigt per Startknopf.
- **Quellen:** BlechWiki (zentral für Posaunenchorliteratur, liefert die Besetzung), IMSLP (Orchestermusik), ergänzend Wikipedia und Websuche.
- **Abgleich:** Gefundene Werte werden gegen die OCR-Ergebnisse geprüft. Bei Zweifel oder Abweichung wird der Nutzer gefragt (beide Werte, Quelle, Konfidenz sichtbar).
- **Komponistenabgleich:** Vorhandene DB-Schreibweisen werden als Hinweis angezeigt, damit keine Dubletten entstehen. Die Zielform bleibt „Vorname Nachname“.
- **Kontext für die KI:** Zusatzinfos, Inhaltsverzeichnis und eine verdichtete Liste bekannter Komponisten.
- **Datenschutz:** Seitentext und Dateinamen gehen an Claude (vom Nutzer akzeptiert).

## 9. Ausgabe

- Pro Ergebnis `Name.pdf` und `Name.csv` mit gleichem Namen im gewählten Ausgabeordner. Der Import in MobileSheets erfolgt manuell.
- Kollidierende Namen erhalten ein Suffix.
- Eine CSV gehört zu genau einer PDF. Die Ausgabeschicht bleibt austauschbar, falls der Test einen anderen Weg nahelegt.

## 10. Nicht-funktionale Anforderungen

- Läuft lokal unter Windows, Bedienung im Browser (Tkinter nur, falls einfacher).
- Läuft ohne KI, ohne Internet und ohne DB.
- Ein Nutzer vorgesehen. Weitergabe an IT-affine Musikerfreunde ist denkbar. Daher: klare Installationsanleitung, verständliche Fehlermeldungen, keine festen Pfade im Code, Einstellungen in einer Datei.
- Sprachen der Noten: überwiegend Deutsch und Englisch, selten Latein, Französisch, Spanisch.

## 11. Priorisierung

**Muss**
- Lauf-Ablauf (3), Mehrfach-Upload, OCR, Heuristik ohne KI, editierbare Tabelle
- Sammel-PDF mit Seitenbereichen
- Export PDF + CSV, Zurücksetzen, `;`-Trennzeichen
- Zusammenfügen mit Reihenfolge
- DB-Kopie mit Rückfall, Setlisten-/Sammlungsauswahl aus der Bibliothek
- Duplikatwarnung

**Soll**
- Claude-Extraktion, Songerkennung mit Überschreiben, „Für alle übernehmen“
- Profile (später mit Bearbeitung in der Oberfläche)
- Namensabgleich
- BlechWiki-, IMSLP-, Wikipedia-Recherche mit Abgleichsansicht
- Messung der Trefferquote

**Später**
- Werkzeug B (Bereinigung der Datenbank)
- Weitergabe-Paket (Installer, Doku)
- Direktes Schreiben in die Datenbank (nur falls der CSV-Weg scheitert)

## 12. Offene Tests und Fragen

Erledigt seit Fassung 1: Namensform (nur neu, Altes später in B), Trennzeichen `;`, Bedeutung von `custom` (Besetzung), `albums`/Setliste (bei großen PDFs gleich), DB-Schema (liegt vor).

1. **Probeimport am MobileSheets-Rechner:** mehrere PDFs mit CSV in einem Durchgang? Greifen `setlists`, `collections`, `albums`, `customgroups`? Zeichensatz und Trennzeichen prüfen.
2. **`albums`:** Entspricht die Spalte der Tabelle `Books`? Das Schema hat keine Albums-Tabelle.
3. **DB-Pfad:** `LocalState`-Ordner und Dateiname prüfen, ebenso ob die Datei lesbar ist, solange MobileSheets läuft.
4. **Songerkennung:** Regeln für ein oder mehrere Songs, besonders bei mehrsätzigen Stücken.
5. **Trefferquote:** an einem Testsatz messen (Ziel 85 %).
6. **Zusammengeführte PDFs:** Seitenbereiche nach dem Zusammenfügen prüfen.
7. **BlechWiki-Schnittstelle:** Anbindung und Nutzungsbedingungen prüfen.
8. **Claude-Aufruf:** Ausgabeformat und Berechtigungen im Skript testen.

## 13. Entscheidungen und Begründungen

| Entscheidung | Grund |
|---|---|
| Zwei getrennte Werkzeuge | Neuimport ist regelmäßig und braucht Robustheit, die Bereinigung ist einmalig und darf händisch sein. |
| CSV statt DB-Schreiben | Offiziell unterstützter Weg, kein Risiko für die Datenbank. |
| DB nur lesend und nur als Kopie | Das Original bleibt unberührt, laufende Schreibzugriffe von MobileSheets stören nicht. |
| Originale unverändert | Annotationen und Dateigrößen in MobileSheets bleiben stabil. |
| Ein Fall pro Lauf, vor dem Hochladen gewählt | Klare Oberfläche je Workflow ohne unsinnige Kombinationen, ein weiterer Lauf ist jederzeit möglich. |
| KI optional und nur Vorschläge | Das Tool muss ohne Abo und Netz funktionieren, der Nutzer behält die Kontrolle bis zum Startknopf. |
| Profile und „Für alle übernehmen“ ergänzen nur | Keine versehentlichen Verluste von Werten. |
| Namensform „Vorname Nachname“ für Neues | Einheitlich für neue Stücke, Altbestand später in Werkzeug B. |
| Verlag ignoriert, Arrangeur in `artists` | MobileSheets hat dafür keine eigenen Felder. |
| `custom` = Besetzung, nur wenn vorhanden | Kommt von BlechWiki, kein Raten. |
| Duplikate warnen, nicht blockieren | Bewusste Doppelungen bleiben möglich. |
| Recherche über feste Quellen | BlechWiki und IMSLP sind für das Repertoire belastbarer als freie Websuche. |

## 14. Änderungsliste

- 01.12.2026, Fassung 1: Erste Fassung nach Klärung der Rückfragen.
- Fassung 2: Lauf-Modus, Songerkennung, „Für alle übernehmen“, Namensform, Trennzeichen, Besetzung.
- Fassung 3: DB-Zugriff per Kopie, Tabellen-Mapping, Rückfallstufen.
- 02.12.2026, Fassung 4: Zusammenführung von Fassung 1 und 3. Zweck, Begründungen, nicht-funktionale Anforderungen und Datenschutz aus Fassung 1 wieder aufgenommen, erledigte offene Fragen als geklärt markiert.
- 05.12.2026, Fassung 5: Vier Fälle eines Laufs statt Modus plus Songerkennung pro PDF.
