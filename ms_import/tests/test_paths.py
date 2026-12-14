"""Ablageorte (paths.py) und Werkzeugsuche (tools.py)."""
import json, os, shutil, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import paths  # noqa: E402
import tools  # noqa: E402


class Paths(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_env_override(self):
        with mock.patch.dict(os.environ, {"MS_IMPORT_CONFIG": str(self.tmp / "c"), "MS_IMPORT_WORK": str(self.tmp / "w")}):
            self.assertEqual(paths.config_dir(), self.tmp / "c")
            self.assertEqual(paths.work_dir(), self.tmp / "w")

    def test_windows_dirs(self):
        env = {"APPDATA": str(self.tmp / "Roaming"), "LOCALAPPDATA": str(self.tmp / "Local")}
        with mock.patch.object(paths, "WINDOWS", True), mock.patch.dict(os.environ, env):
            os.environ.pop("MS_IMPORT_CONFIG", None)
            os.environ.pop("MS_IMPORT_WORK", None)
            self.assertEqual(paths.config_dir(), self.tmp / "Roaming" / "MobileSheets-Import")
            self.assertEqual(paths.work_dir(), self.tmp / "Local" / "MobileSheets-Import")

    def test_migrate_legacy_copies_once(self):
        base, cfg, work = self.tmp / "prog", self.tmp / "cfg", self.tmp / "work"
        (base / "work").mkdir(parents=True)
        (base / "settings.json").write_text(json.dumps({"output_dir": "D:/Noten"}), encoding="utf-8")
        (base / "profiles.json").write_text("{}", encoding="utf-8")
        (base / "work" / "blechwiki_cache.json").write_text("{}", encoding="utf-8")
        done = paths.migrate_legacy(base, cfg, work)
        self.assertEqual(sorted(done), ["blechwiki_cache.json", "profiles.json", "settings.json"])
        self.assertEqual(json.loads((cfg / "settings.json").read_text(encoding="utf-8"))["output_dir"], "D:/Noten")
        self.assertTrue((base / "settings.json").exists())  # Original bleibt liegen
        # Vorhandenes wird nie ueberschrieben
        (base / "settings.json").write_text(json.dumps({"output_dir": "X"}), encoding="utf-8")
        self.assertEqual(paths.migrate_legacy(base, cfg, work), [])
        self.assertEqual(json.loads((cfg / "settings.json").read_text(encoding="utf-8"))["output_dir"], "D:/Noten")


class Tools(unittest.TestCase):
    def setUp(self):
        tools.find.cache_clear()

    def tearDown(self):
        tools.find.cache_clear()

    def test_find_python_and_missing(self):
        self.assertIsNotNone(tools.find(Path(sys.executable).name))
        self.assertIsNone(tools.find("gibt-es-sicher-nicht-123"))
        self.assertIsNone(tools.find(""))

    def test_find_in_environment_first(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            exe = tmp / ("tesseract.exe" if os.name == "nt" else "tesseract")
            exe.write_text("")
            exe.chmod(0o755)
            with mock.patch.object(tools, "_env_dirs", lambda: [tmp]):
                self.assertEqual(Path(tools.find("tesseract")), exe)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_status_keys(self):
        st = tools.status("gibt-es-sicher-nicht-123")
        self.assertEqual(set(st), {"tesseract", "ocrmypdf", "ghostscript", "claude", "pypdf"})
        self.assertFalse(st["claude"])

    def test_ghostscript_only_for_old_ocrmypdf(self):
        with mock.patch.object(tools, "ocrmypdf_major", lambda: 17):
            self.assertIsNone(tools.status()["ghostscript"])
        with mock.patch.object(tools, "ocrmypdf_major", lambda: 16):
            self.assertIn(tools.status()["ghostscript"], (True, False))


if __name__ == "__main__":
    unittest.main()
