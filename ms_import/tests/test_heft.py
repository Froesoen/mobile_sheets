"""Modus "ganzes Heft" ohne Netz: BlechWiki-Inhaltsliste und PDF-Text sind vorgegeben."""
import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app  # noqa: E402
import blechwiki  # noqa: E402


def entry(title, nr, scoring="2+2", composers=("Johann Sebastian Bach",)):
    return {"title": title, "nr": str(nr), "key": "", "scoring": scoring, "composers": list(composers), "book": "", "sub": ""}


def item():
    return {"name": "Testheft.pdf", "book": "test", "book_name": "", "info": ""}


class Heft(unittest.TestCase):
    def setUp(self):
        self.orig = blechwiki.book_entries

    def tearDown(self):
        blechwiki.book_entries = self.orig

    def use(self, entries):
        blechwiki.book_entries = lambda bid: ("Testheft", entries)

    def test_nr_is_page_with_offset_duplicates_and_unreadable(self):
        # Seite = Nr. + 2; "Gelobet" zweimal; Nr. 3 ohne lesbaren Titel
        self.use([entry("Nun komm, der Heiden Heiland", 1), entry("Gelobet seist du, Jesu Christ", 2),
                  entry("Gelobet seist du, Jesu Christ", 3, "2+3"), entry("Vom Himmel hoch, da komm ich her", 4)])
        texts = ["Vorwort", "Inhalt", "Nun komm, der Heiden Heiland\nNoten", "Gelobet seist du, Jesu Christ\nNoten",
                 "(unleserlich)", "Vom Himmel hoch, da komm ich her", "Noten"]
        it = item()
        songs = app.heft_songs(it, texts)
        self.assertEqual([(s["title"][:8], s["pages"], s["custom"]) for s in songs],
                         [("Nun komm", "3", "2+2"), ("Gelobet ", "4", "2+2"), ("Gelobet ", "5", "2+3"), ("Vom Himm", "6-7", "2+2")])
        self.assertEqual(songs[2]["conf"], 0.6)  # Seite aus der Nummer abgeleitet
        self.assertEqual(songs[0]["albums"], "Testheft")
        self.assertIn("4 von 4", it["info"])

    def test_nr_unrelated_to_pages(self):
        # Liednummern: keine Verschiebung, nur Textsuche; nicht gefundener Titel wird gemeldet
        self.use([entry("Lobe den Herren", 317), entry("Nun danket alle Gott", 321), entry("Ein feste Burg", 362),
                  entry("Morgenglanz der Ewigkeit", 450)])
        texts = ["Lobe den Herren\nNoten", "Noten", "Nun danket alle Gott", "Ein feste Burg ist unser Gott", "Noten"]
        it = item()
        songs = app.heft_songs(it, texts)
        self.assertEqual([(s["title"], s["pages"]) for s in songs],
                         [("Lobe den Herren", "1-2"), ("Nun danket alle Gott", "3"), ("Ein feste Burg", "4-5")])
        self.assertIn("nicht gefunden: Morgenglanz der Ewigkeit", it["info"])


if __name__ == "__main__":
    unittest.main()
