"""Profile: Anlegen, Umbenennen, Loeschen, Vorwahl fuer den Lauf. Aufruf in ms_import/: python -m unittest discover tests"""
import shutil, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app  # noqa: E402
import dbread  # noqa: E402
from fastapi import HTTPException  # noqa: E402


class Profiles(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.saved = (app.PROFILES_FILE, app.PROFILES_DEFAULT, app.STATE["items"], app.STATE["profile"],
                      app.STATE["combined_edit"], app.LIB)
        app.PROFILES_FILE = self.tmp / "profiles.json"
        app.PROFILES_DEFAULT = self.tmp / "profiles.default.json"
        app.PROFILES_DEFAULT.write_text('{"Orchester": {"collections": ["Sinfonieorchester"], "xyz": ["weg"]}}', encoding="utf-8")
        app.LIB = dbread.empty_library()
        app.STATE.update(items=[{"id": "a", "name": "a.pdf", "songs": [app.new_song(title="Choral", pages="1", collections="Alt")]}],
                         profile="", combined_edit=None)

    def tearDown(self):
        (app.PROFILES_FILE, app.PROFILES_DEFAULT, app.STATE["items"], app.STATE["profile"],
         app.STATE["combined_edit"], app.LIB) = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_default_copied_and_cleaned(self):
        self.assertEqual(app.load_profiles(), {"Orchester": {"collections": ["Sinfonieorchester"]}})
        self.assertTrue(app.PROFILES_FILE.exists())

    def test_save_rename_delete(self):
        app.load_profiles()
        app.STATE["profile"] = "Orchester"
        out = app.put_profiles({"profiles": {" Hochschule ": {"collections": ["Sinfonieorchester", "sinfonieorchester", " "]},
                                             "Bläserkreis": {"customgroups": "Blech|Bläser"}},
                                "renamed": {"Orchester": "Hochschule"}})
        self.assertEqual(out, {"Hochschule": {"collections": ["Sinfonieorchester"]},
                               "Bläserkreis": {"customgroups": ["Blech", "Bläser"]}})
        self.assertEqual(app.load_profiles(), out)
        self.assertEqual(app.STATE["profile"], "Hochschule")  # Vorwahl folgt dem neuen Namen
        app.put_profiles({"profiles": {"Bläserkreis": {}}})
        self.assertEqual(app.STATE["profile"], "")  # geloeschtes Profil ist nicht mehr vorgewaehlt

    def test_invalid_names(self):
        with self.assertRaises(HTTPException):
            app.put_profiles({"profiles": {"": {}}})
        with self.assertRaises(HTTPException):
            app.put_profiles({"profiles": {"A": {}, " a": {}}})

    def test_run_profile_applies_and_tags(self):
        app.load_profiles()
        app.run_profile({"name": "Orchester"})
        s = app.STATE["items"][0]["songs"][0]
        self.assertEqual(s["collections"], "Alt|Sinfonieorchester")  # ergaenzt, ueberschreibt nichts
        self.assertIn("PR", [c for c, _ in s["src"]["collections"][app.vkey("collections", "Sinfonieorchester")]])
        with self.assertRaises(HTTPException):
            app.run_profile({"name": "Gibt es nicht"})
        app.run_profile({"name": ""})
        self.assertEqual(app.STATE["profile"], "")


if __name__ == "__main__":
    unittest.main()
