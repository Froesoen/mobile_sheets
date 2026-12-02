# ZIELBILD – Werkzeug A: Import neuer Noten für MobileSheets

Fassung 3 (02.12.2026). Ersetzt Fassung 2.

## 1. Zweck und Erfolgskriterien
- Stapel von PDFs auswählen, die Metadaten werden vorbelegt, der Nutzer prüft und startet. Danach liegen PDF und CSV gleichen Namens im Ausgabeordner.
- Zielwert: mindestens 85 % der Titel und Komponisten richtig vorbelegt. Schon überhaupt Vorschläge zu haben gilt als Erfolg.
- Das Werkzeug läuft auch ohne KI, ohne Internet und ohne DB-Zugriff (Rückfallstufen, siehe 7).

## 2. Abgrenzung
- **Werkzeug A (dieses Dokument):** regelmäßiger Import neuer Noten, sauber ausgearbeitet.
- **Werkzeug B (später):** einmalige Bereinigung des Bestands mit mehr Handarbeit. Gleicht auch alte Namen ("Nachname, Vorname") auf "Vorname Nachname" an.
- Beide teilen später OCR, Extraktion und Abgleich, bleiben aber getrennte Werkzeuge.

## 3. Ablauf eines Laufs
1. **Start:** Das Werkzeug sucht MobileSheets-Datenbanken (siehe 4). Bei mehreren Bibliotheken wählt der Nutzer eine. Die Wahl gilt für den ganzen Lauf.
2. **Dateien wählen:** Dateiauswahl oder Drag&Drop, mehrere PDFs.
3. **Moduswahl, einmal pro Lauf:** alle PDFs zu einer zusammenfügen oder alle einzeln lassen. Bei Zusammenfügen bestimmt der Nutzer die Reihenfolge in der Oberfläche.
4. **Aufbereitung:** OCR bei Bedarf, Songerkennung, Metadaten-Extraktion, Abgleich mit DB und Quellen.
5. **Prüfen:** Die KI füllt die Eingabefelder der Oberfläche, der Nutzer kontrolliert und korrigiert.
6. **Start-Knopf:** Erzeugt PDFs und CSVs im Ausgabeordner.
7. **Zurücksetzen:** Setzt alles zurück, ein neuer Lauf beginnt.
Das Werkzeug löscht oder archiviert nichts im Ausgabeordner. Alles Weitere erledigt der Nutzer.

## 4. Datenbank-Zugriff (neu)
**Zweck:** (a) Namensabgleich gegen vorhandene Schreibweisen, (b) Duplikatwarnung, (c) Auswahllisten für Setlisten, Sammlungen, Besetzung usw. Für den CSV-Weg selbst ist die DB nicht zwingend.

**Ablauf:**
1. Suche im Ordner `%LOCALAPPDATA%\Packages\41730Zubersoft.MobileSheets_*\LocalState` (in den Einstellungen änderbar; Pfad nicht geprüft).
2. Mehrere Datenbanken: Auswahl beim Start.
3. Kopie nach `work/db/`, inklusive `-wal` und `-shm`, falls vorhanden. Öffnen nur lesend (`mode=ro`). Nie in die Original-DB schreiben.
4. Auslesen in einen Zwischenspeicher (Listen und Titelindex).
5. Kein Fund, Zugriff verweigert oder unpassendes Schema: Hinweis anzeigen, Rückfall auf Bibliotheks-CSV oder Betrieb ohne Abgleich.
6. Prüfung beim Start: Es müssen die erwarteten Tabellen vorhanden sein (siehe 4.1), sonst Rückfall.

### 4.1 Verwendete Tabellen (aus dem Schema)
| Zweck | Tabelle (Name) | Verknüpfung | CSV-Spalte |
|---|---|---|---|
| Songs | `Songs` (Title, SortTitle, Keywords, Custom, Custom2, Duration, Difficulty) | – | title, sorttitle, keywords, custom, custom2, duration, difficulty |
| Komponisten | `Composer` (Name) | `ComposerSongs` (ComposerId, SongId) | composers |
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

Hinweise:
- Die Zuordnung `albums` zu `Books` ist eine Annahme, weil das Schema keine Tabelle namens Albums enthält. Der Probeimport klärt das.
- Es gibt keine Tabelle für Verlag oder Arrangeur. Der Arrangeur geht nach `artists`, der Verlag wird ignoriert.
- Das Feld `Custom` im Songs-Datensatz ist ein einzelnes Textfeld (255 Zeichen). Die Besetzung (z. B. `2+3`) steht dort.

### 4.2 Was das Werkzeug ausliest
- Alle Namen der Listentabellen (für Auswahl und Schreibweisenabgleich), mit Häufigkeit.
- Titelindex: Titel (normalisiert) mit zugehörigen Komponisten, für die Duplikatprüfung.
- Dateiindex: Dateinamen aus `Files.Path` als zusätzlicher Hinweis auf Duplikate.

### 4.3 Duplikatprüfung
- Treffer bei gleichem normalisierten Titel plus gleichem Komponisten (auch bei Schreibvarianten). Ein gleicher Titel ohne Komponistentreffer gilt als schwacher Treffer.
- Anzeige als Warnung mit Verweis auf den vorhandenen Eintrag. Der Import bleibt immer erlaubt.

## 5. Felder und CSV
- Trennzeichen `;` (einstellbar), Mehrfachwerte mit `|`, Seitenbereiche mit Komma. Kodierung UTF-8 mit BOM (zu testen).
- **Pflicht:** `title`, `pages`. Alles andere optional.
- Weitere Spalten: `composers`, `artists`, `albums`, `genres`, `keys`, `signatures`, `custom`, `tempos`, `setlists`, `collections`, `customgroups`, `keywords`.
- `custom` enthält die Besetzung, geliefert von BlechWiki. Leer lassen, wenn nicht vorhanden.
- `albums` entspricht bei großen PDFs meist der Setliste. Die Setliste trägt der Nutzer meist selbst ein.
- Verlag wird ignoriert. Arrangeur kommt nach `artists`.
- **Namen:** "Vorname Nachname", ausgeschrieben, mit Leerzeichen. Ist in der DB schon eine Variante desselben Namens vorhanden, wird sie als Hinweis angezeigt. Für neue Stücke gilt trotzdem die Zielform. Alte Namen bereinigt Werkzeug B.
- **Ausgabe:** Pro Ergebnis eine PDF und eine CSV mit gleichem Namen im gewählten Ausgabeordner. Namenskollisionen bekommen ein Suffix.

## 6. Oberfläche
- Dateiauswahl und Drag&Drop, Tabelle mit einer Zeile pro Song, alle Felder editierbar.
- **Songerkennung pro PDF:** Vorschlag "ein Song" oder "mehrere Songs", manuell überschreibbar (z. B. bei mehrsätzigen Stücken). Bei mehreren Songs gibt es Seitenbereiche pro Song.
- **"Für alle übernehmen"** pro Feld (z. B. Setlisten). Ergänzt Werte, überschreibt keine.
- **Profile** (z. B. Bläserkreis, Sinfonieorchester): pro Feld ein oder mehrere Werte, ergänzen nur. Werte aus der DB-Auswahl, neue Werte frei eintragbar.
- Setlisten-Auswahl: Mehrfachauswahl aus der DB, neue Einträge anlegbar.
- Zusatzinfos pro PDF: Freitext, Inhaltsverzeichnis, Seitenverschiebung, "Neu analysieren".
- Warnmarkierungen für Duplikate, niedrige Konfidenz und Abweichungen zwischen OCR und Quelle.
- Start-Knopf und Zurücksetzen-Knopf.

## 7. KI, Recherche und Rückfallstufen
| Stufe | Voraussetzung | Leistung |
|---|---|---|
| 0 | nichts | Erste sinnvolle Zeile als Titel, manuelle Eingabe |
| 1 | OCR, Inhaltsverzeichnis | unscharfer Titelabgleich, Seitenbereiche |
| 2 | DB-Kopie | Namensabgleich, Duplikatwarnung, Auswahllisten |
| 3 | `claude -p` | Extraktion mit Konfidenz, Songerkennung |
| 4 | Internet | BlechWiki, IMSLP, Wikipedia, Websuche |

- Die KI füllt die Felder, der Nutzer bestätigt. Kein Automatikmodus.
- Fremdwerte werden gegen den OCR-Text abgeglichen. Bei Zweifel fragt das Werkzeug den Nutzer, mit Quelle und Konfidenz.
- Quellen: BlechWiki (Posaunenchor, liefert Besetzung), IMSLP (Orchester), Wikipedia, Websuche.
- Sprachen: deutsch, englisch, selten Latein, Französisch, Spanisch. OCR-Standard `deu`, einstellbar (z. B. `deu+eng+lat`).
- OCR-Standardbefehl: `-l deu --tesseract-pagesegmode 11 --force-ocr`. OCR nur auf Arbeitskopien, das Original bleibt unverändert.
- Der KI wird die DB-Namensliste (verdichtet, Top-N nach Häufigkeit) und das Inhaltsverzeichnis mitgegeben.

## 8. Priorisierung
**Muss:** Lauf-Ablauf (3), Upload, OCR, Heuristik ohne KI, editierbare Tabelle, CSV+PDF-Export, Zusammenfügen mit Reihenfolge, Zurücksetzen, `;`-Trennzeichen, DB-Kopie mit Rückfall.
**Soll:** Claude-Extraktion, Songerkennung mit Überschreiben, "Für alle übernehmen", Profile, Duplikatwarnung, Namensabgleich, Setlisten-Auswahl aus der DB.
**Später:** BlechWiki-Anbindung, IMSLP, Wikipedia und Websuche, Profil-Editor in der Oberfläche, Weitergabe an andere (Installer, Doku).

## 9. Offene Tests und Fragen
1. Probeimport auf dem MobileSheets-Rechner: mehrere PDFs und CSVs in einem Durchgang, Wirkung von `setlists`, `collections`, `albums`, `customgroups`, Zeichensatz und Trennzeichen.
2. Ist `albums` wirklich `Books`? Das Schema hat keine Albums-Tabelle.
3. Pfad des `LocalState`-Ordners und Dateiname der DB prüfen, auch ob die Datei lesbar ist, solange MobileSheets läuft.
4. Regeln der Songerkennung (ein Song oder mehrere), vor allem bei mehrsätzigen Stücken.
5. Erreichte Trefferquote an einem Testsatz messen (Ziel 85 %).
6. Zusammengeführte PDFs: Seitenbereiche nach dem Zusammenfügen prüfen.
7. BlechWiki-Schnittstelle prüfen (später).

## 10. Entscheidungen
- Zwei getrennte Werkzeuge (A Import, B Bereinigung).
- CSV und PDF gleichen Namens als Import-Weg. DB nur lesend, immer über eine Kopie.
- Ein Modus pro Lauf (alles zusammen oder einzeln).
- Namensform "Vorname Nachname" für Neues, Altes später in Werkzeug B.
- Verlag ignoriert, Arrangeur in `artists`. `custom` = Besetzung, nur wenn vorhanden.
- Profile und "Für alle übernehmen" ergänzen nur.
- KI schlägt vor, Nutzer bestätigt. Betrieb auch ohne KI, Internet und DB.
- Duplikate warnen, nicht blockieren.

## 11. Änderungsliste
- F1: Erstfassung.
- F2: Lauf-Modus, Songerkennung, "Für alle übernehmen", Namensform, Trennzeichen, Besetzung.
- F3: DB-Zugriff per Kopie, Tabellen-Mapping aus dem Schema, Rückfallstufen, Prüfung beim Start.
