"""Faelle eines Laufs: Fall steuert Songerkennung, Upload und Wechsel (ohne Netz, ohne KI)."""
import asyncio, io, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app  # noqa: E402
from fastapi import HTTPException, UploadFile  # noqa: E402


def fake_item(iid, **kw):
    return {"id": iid, "name": f"{iid}.pdf", "path": "", "npages": 1, "status": "bereit", "msg": "", "ocr": "",
            "how": "", "detected": "", "mode": "single", "textpdf": "", "info": "", "book": "", "book_name": "",
            "ctx": app.STATE["ctx"], "songs": [app.new_song(title=kw.get("title", "T"), pages="1")]}


class Cases(unittest.TestCase):
    def setUp(self):
        self.saved = {k: app.STATE[k] for k in ("items", "mode", "merge", "merge_name", "combined_edit")}
        self.bw = app.SETTINGS.get("use_blechwiki", True)
        app.SETTINGS["use_blechwiki"] = True
        self.reanalyzed = []
        self.orig_re = app.reanalyze
        app.reanalyze = lambda iid: self.reanalyzed.append(iid)
        app.STATE.update(items=[], mode="", merge=False, merge_name="", combined_edit=None)

    def tearDown(self):
        app.STATE.update(self.saved)
        app.SETTINGS["use_blechwiki"] = self.bw
        app.reanalyze = self.orig_re

    def test_song_mode_follows_case(self):
        it = fake_item("a")
        for mode, want in (("each", "single"), ("onesong", "single"), ("merge", "single"), ("multi", "book")):
            app.STATE["mode"] = mode
            self.assertEqual(app.song_mode(it), want, mode)
        it["book"] = app.NO_BOOK
        self.assertEqual(app.song_mode(it), "multi")
        it["book"] = ""
        app.SETTINGS["use_blechwiki"] = False
        self.assertEqual(app.song_mode(it), "multi")

    def test_merge_flag_and_unknown_case(self):
        app.run_options({"mode": "merge"})
        self.assertTrue(app.STATE["merge"])
        app.run_options({"mode": "each"})
        self.assertFalse(app.STATE["merge"])
        with self.assertRaises(HTTPException):
            app.run_options({"mode": "auto"})

    def test_multi_needs_exactly_one_pdf(self):
        app.STATE["items"] = [fake_item("a"), fake_item("b")]
        app.STATE["mode"] = "each"
        with self.assertRaises(HTTPException):
            app.run_options({"mode": "multi"})
        self.assertEqual(app.STATE["mode"], "each")

    def test_switch_reanalyzes_only_when_detection_changes(self):
        app.STATE["items"] = [fake_item("a")]
        app.STATE["mode"] = "each"
        app.run_options({"mode": "merge"})
        self.assertEqual(self.reanalyzed, [])
        app.run_options({"mode": "multi"})
        self.assertEqual(self.reanalyzed, ["a"])

    def test_upload_needs_case_and_multi_takes_one(self):
        def up(*names):
            return asyncio.run(app.upload([UploadFile(io.BytesIO(b"x"), filename=n) for n in names]))
        with self.assertRaises(HTTPException):
            up("a.pdf")
        app.STATE["mode"] = "multi"
        with self.assertRaises(HTTPException):
            up("a.pdf", "b.pdf")
        app.STATE["items"] = [fake_item("a")]
        with self.assertRaises(HTTPException):
            up("c.pdf")

    def test_onesong_validates_only_combined_song(self):
        a, b = fake_item("a", title="Choral"), fake_item("b", title="")
        app.STATE.update(items=[a, b], mode="onesong")
        self.assertEqual(app.validate_run(), [])
        app.STATE["mode"] = "merge"
        self.assertTrue(app.validate_run())


if __name__ == "__main__":
    unittest.main()
