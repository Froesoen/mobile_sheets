"""Gueltige Windows-Dateinamen und Button "Ausgabeordner oeffnen"."""
import re, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app  # noqa: E402

CASES = {
    'Der "Alte" Marsch': "Der „Alte“ Marsch",
    'Polka 5"': "Polka 5'",
    "Teil 1: Intro": "Teil 1 - Intro",
    "AC/DC | Medley": "AC - DC - Medley",
    "Was?*<Wo>": "WasWo",
    "Zeile1\nZeile2\t": "Zeile1 Zeile2",
    "Ende...  ": "Ende",
    "CON": "_CON",
    "nul.txt": "_nul.txt",
    "com1": "_com1",
    "Console": "Console",
    "": "song",
    ' " :: ': "'",
    "Rock-n-Roll": "Rock-n-Roll",
    "Grüße aus München": "Grüße aus München",
}
INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class SafeName(unittest.TestCase):
    def setUp(self):
        self._old = app.SETTINGS.get("filename_underscores")
        app.SETTINGS["filename_underscores"] = False

    def tearDown(self):
        app.SETTINGS["filename_underscores"] = self._old

    def test_cases(self):
        for raw, want in CASES.items():
            with self.subTest(raw=raw):
                got = app.safe_name(raw)
                self.assertEqual(got, want)
                self.assertFalse(INVALID.search(got))
                self.assertFalse(got.endswith((" ", ".")))

    def test_length_and_underscores(self):
        self.assertLessEqual(len(app.safe_name("x" * 300)), 120)
        app.SETTINGS["filename_underscores"] = True
        self.assertEqual(app.safe_name('Der "Alte": Marsch'), "Der_„Alte“_-_Marsch")

    def test_file_can_be_written(self):
        with tempfile.TemporaryDirectory() as d:
            for raw in CASES:
                (Path(d) / (app.safe_name(raw) + ".pdf")).write_bytes(b"")


class OpenOutput(unittest.TestCase):
    def test_open(self):
        from fastapi.testclient import TestClient
        c = TestClient(app.app)
        old = app.SETTINGS.get("output_dir")
        try:
            app.SETTINGS["output_dir"] = ""
            self.assertEqual(c.post("/api/open_output").status_code, 400)
            with tempfile.TemporaryDirectory() as d:
                target = str(Path(d) / "neu")
                app.SETTINGS["output_dir"] = target
                calls = []
                with mock.patch.object(app.os, "startfile", calls.append, create=True):
                    r = c.post("/api/open_output")
                self.assertEqual(r.status_code, 200)
                self.assertEqual(calls, [target])
                self.assertTrue(Path(target).is_dir())
        finally:
            app.SETTINGS["output_dir"] = old


if __name__ == "__main__":
    unittest.main()
