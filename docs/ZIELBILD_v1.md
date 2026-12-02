# Zielbild: MobileSheets-Import-Tool

Stand: 01.12.2026 · Status: Grundgerüst läuft (Oberfläche erreichbar), Tests am MobileSheets-Rechner stehen aus.

## 1. Zweck

Neue PDFs mit Noten sollen ohne händisches Eintippen in MobileSheets (Windows) gelangen. Das Tool bereitet PDFs per OCR auf, schlägt Metadaten vor, lässt sie prüfen und legt PDF + CSV mit gleichem Namen in einem Ausgabeordner ab. Der Import in MobileSheets bleibt ein manueller Schritt.

**Erfolgskriterien**
- Vorschläge für Titel und Seiten liegen überhaupt vor (bereits Erfolg).
- Zielwert Trefferquote: ca. 85 % der vorbelegten Felder ohne Korrektur. Wird an echten Stapeln gemessen.
- Das Tool läuft vollständig ohne KI (Rückfall auf Heuristik und Inhaltsverzeichnis).

## 2. Abgrenzung: zwei getrennte Werkzeuge

| | Werkzeug A: Import neuer Noten | Werkzeug B: Bereinigung der Datenbank |
|---|---|---|
| Häufigkeit | regelmäßig | einmalig |
| Anspruch | sauber ausgearbeitet, robust | mehr händisches Eingreifen erlaubt |
| Status | in Arbeit (dieses Dokument) | später, eigene Planung |

Gemeinsam nutzbar sind OCR, Extraktion, Namensabgleich und Recherche. Sie werden als Module geschrieben, damit B sie später wiederverwendet.

## 3. Ablauf (Pipeline)

1. **Start:** Bibliothek (Datenbank) wählen, nur beim Start. Ausgabeordner wählen.
2. **Auswahl:** PDFs per Dateidialog oder Drag&Drop.
3. **Modus einmalig wählen:** alle gewählten PDFs zu einer zusammenfügen oder einzeln lassen.
4. **Aufbereitung:** OCR bei Bedarf, dann Extraktion.
5. **KI-Vorschlag:** Die KI füllt die Eingabefelder der Oberfläche. Optional mit Recherche und Abgleich.
6. **Prüfung:** Du kontrollierst und korrigierst. Unsichere Werte und Abweichungen sind markiert.
7. **Startknopf:** Erst jetzt werden PDF und CSV im Ausgabeordner abgelegt.
8. **Zurücksetzen:** Nach der Ausführung oder per Knopf wird alles geleert und eine neue Runde beginnt.

Nach dem Export ist das Tool nicht mehr zuständig. Es löscht oder archiviert nichts im Ausgabeordner.

## 4. Eingabe und Aufbereitung

- **Eingabe:** mehrere PDFs, Dateidialog oder Drag&Drop.
- **OCR:** OCRmyPDF mit Tesseract. Startwert wie bisher bewährt: `-l deu --tesseract-pagesegmode 11 --force-ocr`. Sprachen einstellbar. Berücksichtigt werden Deutsch und Englisch als Standard sowie Latein, Französisch und Spanisch.
- **Modus „auto“:** OCR nur, wenn kaum Text vorhanden ist.
- **Originale** bleiben unverändert. OCR-Kopien dienen nur als Textquelle.
- **Zusatzinfos pro PDF:** Freitext, Inhaltsverzeichnis, Seitenverschiebung (Druckseite → PDF-Seite).
- **Sammel-PDFs:** Eine PDF mit vielen Songs wird nicht zerteilt. Jeder Song erhält einen Seitenbereich in der CSV.
- **Zusammenfügen:** Reihenfolge in der Oberfläche änderbar. Seitenbereiche werden beim Zusammenfügen verschoben. Pro Lauf entweder alle zusammen oder alle einzeln.

## 5. Metadaten

**Pflichtfelder:** `title`, `pages`. Alle anderen sind optional.

**Felder laut vorhandener Import-CSV (Referenz):**
`title, albums, artists, genres, composers, keys, signatures, custom, tempos, song-id, pages, setlists, collections`

| Feld | Bedeutung / Regel |
|---|---|
| title | Titel des Stücks |
| pages | Seitenbereich, mehrere mit Komma |
| composers | mehrere mit `\|`, Schreibweise „Vorname Nachname“ |
| artists | hier landet auch der Arrangeur |
| albums | Heft / Sammlung als Album |
| genres, keys, signatures, tempos | optional |
| custom | z. B. Stimmenangabe wie `2+3`; mehrere mit `\|` |
| setlists, collections | mehrere mit `\|` |
| song-id | wird vom Tool nicht gesetzt (nur für Re-Import vorhandener Songs) |

**Verlag** wird ignoriert.

**Namensschreibweise:** „Vorname Nachname“, ausgeschrieben, mit Leerzeichen. Neue Namen werden an diese Form angepasst. Siehe offene Punkte zu bestehenden Einträgen.

## 6. Setlisten, Sammlungen, Profile

- Setlisten und Sammlungen werden aus der gewählten Bibliothek vorgeschlagen. Neue Einträge sind möglich und werden von MobileSheets beim Import angelegt.
- **Profile** („Bläserkreis“, „Sinfonieorchester“ usw.) belegen pro Feld einen oder mehrere Werte. Sie **ergänzen**, überschreiben nicht.
- Profile werden in der Oberfläche bearbeitbar sein (bisher nur in `profiles.json`).

## 7. KI und Recherche

- **Aufruf:** Claude in der Kommandozeile (`claude -p`), über Abo. Die KI schreibt Vorschläge in die Felder, sie speichert nichts selbst.
- **Optional:** ohne KI vollständig lauffähig.
- **Quellen:** BlechWiki (zentral für Posaunenchorliteratur), IMSLP (Orchestermusik), ergänzend Wikipedia und allgemeine Websuche.
- **Abgleich:** Gefundene Werte werden gegen die OCR-Ergebnisse geprüft. Bei Zweifel oder Abweichung wird der Nutzer gefragt (beide Werte, Quelle und Konfidenz sichtbar).
- **Komponistenabgleich:** Vorhandene Schreibweisen der Bibliothek haben Vorrang, damit keine Dubletten entstehen.
- **Datenschutz:** Seitentext und Dateinamen gehen an Claude (vom Nutzer akzeptiert).

## 8. Datenbank und Duplikate

- Das Tool liest nur **Kopien** der MobileSheets-Datenbank, nie das Original.
- Mehrere Datenbanken möglich. Auswahl nur beim Start.
- Duplikatwarnung (Titel, Komponist). Der Import bleibt trotzdem möglich.
- Das Schreiben direkt in die Datenbank ist **nicht** Teil dieses Werkzeugs.

## 9. Ausgabe

- Im Ausgabeordner liegen pro Ergebnis `Name.pdf` und `Name.csv` (gleicher Name, Titelname).
- Kollidierende Namen erhalten ein Suffix.
- Der manuelle Import in MobileSheets erfolgt durch den Nutzer.

## 10. Nicht-funktionale Anforderungen

- Läuft lokal unter Windows, Bedienung im Browser (alternativ Tkinter, falls einfacher).
- Läuft ohne KI.
- Nur ein Nutzer vorgesehen. Weitergabe an IT-affine Musikerfreunde ist denkbar. Daher: klare Installationsanleitung, verständliche Fehlermeldungen, keine festen Pfade im Code, Einstellungen in einer Datei.

## 11. Priorisierung

**Muss**
- Mehrfach-Upload, OCR, Extraktion (mit und ohne KI), editierbare Felder
- Sammel-PDF mit Seitenbereichen
- Export PDF + CSV, Zurücksetzen
- Zusammenfügen mit Reihenfolge
- Setlisten- und Sammlungsauswahl aus der Bibliothek
- Duplikatwarnung

**Soll**
- Profile mit Bearbeitung in der Oberfläche
- BlechWiki-, IMSLP-, Wikipedia-Recherche mit Abgleichsansicht
- Namensabgleich gegen die Bibliothek
- Messung der Trefferquote

**Später**
- Werkzeug B (Bereinigung der Datenbank)
- Weitergabe-Paket (Installer)
- direktes Schreiben in die Datenbank (nur falls der CSV-Weg scheitert)

## 12. Offene Tests und Fragen

1. **Probeimport am MobileSheets-Rechner:** Gehen mehrere PDFs mit CSV in einem Durchgang? Greifen `setlists` und `collections`?
2. **CSV-Format:** Das Beispiel ist tabulatorgetrennt. Das Tool nutzt bisher `;`. Trennzeichen festlegen und testen. Spaltennamen und Kodierung (BOM) prüfen.
3. **Namensschreibweise:** Dein Beispiel enthält „Veil, Friedrich“ (Nachname zuerst), die Zielform ist „Vorname Nachname“. Klären: Gilt die Zielform nur für neue Einträge, oder soll das Tool auch bestehende Namen angleichen? Ein Mischzustand erzeugt Dubletten.
4. **Feld `custom`:** Bedeutung festlegen (Stimmenverteilung?) und ob die KI es befüllen soll.
5. **Feld `albums`:** Bedeutet es immer das Heft, und entspricht die Setliste dem Heft (wie im Beispiel)?
6. **DB-Schema:** `.schema` für Auswahllisten und Duplikatprüfung.
7. **BlechWiki-Schnittstelle:** Anbindung und Nutzungsbedingungen prüfen.
8. **Claude-Aufruf:** Ausgabeformat und Berechtigungen im Skript testen.

## 13. Entscheidungen und Begründungen

| Entscheidung | Grund |
|---|---|
| Zwei getrennte Werkzeuge | Neuimport ist regelmäßig und braucht Robustheit, die Bereinigung ist einmalig und darf händisch sein. |
| CSV statt DB-Schreiben | Offiziell unterstützter Weg, kein Risiko für die Datenbank. |
| Originale unverändert | Annotationen und Dateigrößen in MobileSheets bleiben stabil. |
| KI optional | Das Tool muss ohne Abo und Netz funktionieren. |
| KI füllt nur Felder | Der Nutzer behält die Kontrolle bis zum Startknopf. |
| Ergänzen statt Überschreiben bei Profilen | Keine versehentlichen Verluste von Werten. |
| Recherche über feste Quellen | BlechWiki und IMSLP sind für das Repertoire belastbarer als freie Websuche. |

## 14. Änderungsliste

- 01.12.2026: Erste Fassung nach Klärung der Rückfragen.
