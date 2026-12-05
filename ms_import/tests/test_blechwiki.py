"""BlechWiki-Abgleich ohne Netz: fetch wird durch feste HTML-Ausschnitte ersetzt."""
import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blechwiki as bw  # noqa: E402

TITEL_SUCHE = ('<h2>Suchergebnis</h2><div class="ergListe"><a href="/titel/titel-details/?titel=Nun danket alle Gott">'
               'Nun danket alle Gott</a></div><br>')
TITEL_DETAILS = (
    '<h2>Titel Details</h2><div class="kachel"><h3>Bl&auml;serheft 2006 Bayern - <span class="klein">Alte und neue</span></h3>'
    '<p><br>Nr: 39 | Vorzeichen: 3b | Besetzung: 3+2<br>Komponist: F&uuml;nfgeld, Traugott</p></div>'
    '<div class="kachel"><h3>Bläserheft 2006 Bayern - <span class="klein">Alte und neue</span></h3>'
    '<p><br>Nr: 42 | Vorzeichen: 3b | Besetzung: 3+3<br>Komponist: Mendelssohn Bartholdy, Felix</p></div>'
    '<div class="kachel"><h3>Bläserheft 2022 Bayern</h3><p><br>Nr: 5 | Vorzeichen: k. A. | Besetzung: 2+2<br>'
    'Komponist: Bach, Johann Sebastian // Hofmann, Monika</p></div>')
BUCH_SUCHE = '<div class="ergListe"><a href="/buecher/buecher-details/?buch=Bach Posau">Bach Posaunenchoralbuch</a></div>'
BUCH_DETAILS = (
    '<h2>Bücher - Details</h2><a class="button">zurück</a></div><img src="index.php?rex_media_file=x.jpg" style="a" />'
    '<p>Bach Posaunenchoralbuch<span class="klein"><br>Herausgeber: X</span></p>'
    '<div class="kachelBuch"><h3>Gottes Sohn ist kommen</h3><p>Komponist: Bach, Johann Sebastian<br>'
    'Nr: 8 | Vorzeichen: k. A. | Besetzung: 2+2</p></div>'
    '<div class="kachelBuch"><h3>Großer Gott, wir loben dich</h3><p>Komponist: NN<br>Nr: 9 | Vorzeichen: 1b | Besetzung: 2+3</p></div>')
PAGES = {"/ajax/ajaxtitelsuche/": TITEL_SUCHE, "/titel/titel-details/": TITEL_DETAILS,
         "/ajax/ajaxbuchsuche/": BUCH_SUCHE, "/buecher/buecher-details/": BUCH_DETAILS}


class BlechWiki(unittest.TestCase):
    def setUp(self):
        self.orig = bw.fetch
        bw.fetch = lambda path, **params: PAGES.get(path)

    def tearDown(self):
        bw.fetch = self.orig

    def test_helpers(self):
        self.assertEqual(bw.search_term("Großer Gott, wir loben dich"), "Gott wir loben dich")
        self.assertEqual(bw.split_composers("Bach, Johann Sebastian // NN"), ["Johann Sebastian Bach"])

    def test_book_path_with_umlaut_title(self):
        r = bw.lookup("Großer Gott, wir loben dich", "Bach Posaunenchoralbuch")
        self.assertEqual((r["via"], r["match"]["nr"], r["match"]["scoring"], r["match"]["book"]),
                         ("heft", "9", "2+3", "Bach Posaunenchoralbuch"))
        self.assertEqual(r["match"]["composers"], [])

    def test_title_path_needs_composer_when_ambiguous(self):
        r = bw.lookup("Nun danket alle Gott", "Bläserheft 2006 Bayern")
        self.assertIsNone(r["match"])
        self.assertEqual(sorted(c["nr"] for c in r["candidates"]), ["39", "42"])  # nicht das Heft von 2022
        r = bw.lookup("Nun danket alle Gott", "Bläserheft 2006 Bayern", ["Felix Mendelssohn Bartholdy"])
        self.assertEqual((r["match"]["nr"], r["match"]["scoring"], r["match"]["key"]), ("42", "3+3", "3b"))

    def test_unknown_title(self):
        bw.fetch = lambda path, **params: ""
        self.assertEqual(bw.lookup("Xyzzy")["note"], "Titel nicht gefunden")


if __name__ == "__main__":
    unittest.main()
