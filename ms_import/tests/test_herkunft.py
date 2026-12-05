"""Herkunft der Werte (song["src"]): Markieren, Abgleich, Handaenderungen, Bestaetigung."""
import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app  # noqa: E402
import blechwiki  # noqa: E402
import dbread  # noqa: E402


def codes(song, f, v):
    return [c for c, _ in song["src"][f][app.vkey(f, v)]]


class Herkunft(unittest.TestCase):
    def setUp(self):
        self.lib, app.LIB = app.LIB, dbread.empty_library()
        self.items = app.STATE["items"]

    def tearDown(self):
        app.LIB = self.lib
        app.STATE["items"] = self.items

    def test_tag_per_value_and_sync(self):
        s = app.new_song(title="Choral", composers="Bach, Johann Sebastian|Max Reger")
        app.tag(s, "composers", "TX", "Muster", ["Johann Sebastian Bach"])
        app.tag(s, "composers", "BW", "Heft", ["Max Reger", "Nicht drin"])
        app.sync_src(s, "KI")
        self.assertEqual(codes(s, "composers", "Bach, Johann Sebastian"), ["TX"])  # Namensform egal
        self.assertEqual(codes(s, "composers", "Max Reger"), ["BW"])
        self.assertEqual(codes(s, "title", "Choral"), ["KI"])  # ohne Herkunft: Vorgabe
        self.assertNotIn(app.vkey("composers", "Nicht drin"), s["src"]["composers"])

    def test_confirmed_title_is_not_unsure(self):
        s = app.new_song(title="Choral", conf=0.5)
        app.tag(s, "title", "DN")
        self.assertTrue(any(w.startswith("Unsicher") for w in app.check_song(s)["warn"]))
        app.tag(s, "title", "BW")
        self.assertFalse(any(w.startswith("Unsicher") for w in app.check_song(s)["warn"]))
        app.tag(s, "title", "HAND")
        self.assertEqual(s["srcv"]["title"][0][0][0], "DN")

    def test_edit_marks_only_changed_values_as_hand(self):
        s = app.new_song(title="Choral", composers="Johann Sebastian Bach")
        app.tag_song(s, "KI")
        it = {"id": "h1", "name": "h.pdf", "npages": 1, "songs": [s]}
        app.STATE["items"] = [it]
        sent = dict(s, composers="Johann Sebastian Bach|Max Reger")
        r = app.put_songs("h1", {"songs": [sent]})
        got = it["songs"][0]
        self.assertEqual(codes(got, "composers", "Johann Sebastian Bach"), ["KI"])
        self.assertEqual(codes(got, "composers", "Max Reger"), ["HAND"])
        self.assertEqual([[c for c, _ in v] for v in r["songs"][0]["srcv"]["composers"]], [["KI"], ["HAND"]])

    def test_apply_all_and_profile(self):
        s = app.new_song(title="A", pages="1")
        app.STATE["items"] = [{"id": "h2", "name": "a.pdf", "npages": 1, "songs": [s]}]
        app.apply_all({"field": "setlists", "value": "Advent"})
        self.assertEqual(codes(s, "setlists", "Advent"), ["ALL"])

    def test_heft_tags_blechwiki_and_text(self):
        orig = blechwiki.book_entries
        blechwiki.book_entries = lambda bid: ("Testheft", [
            {"title": "Lobe den Herren", "nr": "1", "key": "", "scoring": "2+2", "composers": ["Max Reger"], "book": "", "sub": ""}])
        try:
            s = app.heft_songs({"name": "x.pdf", "book": "t", "book_name": "", "info": ""}, ["Lobe den Herren", "Noten"])[0]
        finally:
            blechwiki.book_entries = orig
        self.assertEqual(codes(s, "title", "Lobe den Herren"), ["BW", "TX"])
        self.assertTrue(app.confirmed(s, "title", "Lobe den Herren"))
        self.assertEqual(codes(s, "custom", "2+2"), ["BW"])
        self.assertEqual(codes(s, "pages", s["pages"]), ["TX"])


if __name__ == "__main__":
    unittest.main()
