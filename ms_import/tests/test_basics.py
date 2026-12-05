"""Grundtests ohne Zusatzpakete (unittest). Aufruf in ms_import/: python -m unittest discover tests"""
import shutil, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app  # noqa: E402
import dbread  # noqa: E402


def make_pdf(path, text, pages=1):
    d = app.pymupdf.open()
    for _ in range(pages):
        d.new_page().insert_text((72, 72), text)
    d.save(path)
    d.close()


class Helpers(unittest.TestCase):
    def test_parse_and_format_pages(self):
        self.assertEqual(app.parse_pages("1-3, 5", 10), [(1, 3), (5, 5)])
        self.assertEqual(app.fmt_pages([(1, 3), (5, 5)]), "1-3,5")
        with self.assertRaises(ValueError):
            app.parse_pages("a-b", 10)

    def test_names(self):
        self.assertEqual(app.flip_name("Bach, Johann Sebastian"), "Johann Sebastian Bach")
        self.assertEqual(app.join_vals(["A", "a", "B"]), "A|B")
        self.assertEqual(dbread.name_key("Veil, Friedrich"), dbread.name_key("Friedrich Veil"))


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.saved = (app.STATE["items"], app.STATE["mode"], app.STATE["merge"], app.STATE["combined_edit"],
                      app.SETTINGS["output_dir"], app.LIB)
        app.LIB = dbread.empty_library()
        items = []
        for i in range(2):
            p = self.tmp / f"src{i}.pdf"
            make_pdf(p, f"Stimme {i}")
            items.append({"id": f"t{i}", "name": p.name, "path": str(p), "npages": 1, "status": "bereit",
                          "msg": "", "ocr": "", "how": "", "detected": "", "mode": "auto", "textpdf": "",
                          "ctx": app.STATE["ctx"],
                          "songs": [app.new_song(title="Choral", pages="1", setlists=f"SL{i}")]})
        app.STATE.update(items=items, mode="onesong", merge=True, combined_edit=None)
        app.SETTINGS["output_dir"] = str(self.tmp / "out")

    def tearDown(self):
        (app.STATE["items"], app.STATE["mode"], app.STATE["merge"], app.STATE["combined_edit"],
         app.SETTINGS["output_dir"], app.LIB) = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_combined_computed(self):
        c = app.combined_song()
        self.assertEqual((c["title"], c["pages"], c["setlists"], c["edited"]), ("Choral", "1-2", "SL0|SL1", False))

    def test_combined_edit_export_and_reset(self):
        c = app.combined_song()
        app.put_combined({"song": {**c, "title": "Neu", "composers": "Bach, J. S."}})
        c = app.combined_song()
        self.assertEqual((c["title"], c["composers"], c["edited"]), ("Neu", "J. S. Bach", True))
        written = app.do_export()
        self.assertIn("Metadaten eingebettet", written[0])
        from pypdf import PdfReader
        pdf = next((self.tmp / "out").glob("*.pdf"))
        self.assertEqual(PdfReader(str(pdf)).metadata["/Title"], "Neu")
        app.reset_combined()
        self.assertEqual(app.combined_song()["title"], "Choral")

    def test_xmp_is_ascii_with_umlauts(self):
        # MobileSheets liest XMP als Latin-1: Umlaute muessen als Zeichenreferenzen im Paket stehen
        import xml.etree.ElementTree as ET
        from pypdf import PdfReader, PdfWriter
        src, dst = self.tmp / "u_src.pdf", self.tmp / "u_dst.pdf"
        w = PdfWriter()
        w.add_blank_page(100, 100)
        with open(src, "wb") as f:
            w.write(f)
        song = app.new_song(title="Grüß Gott & mehr", composers="Johann Crüger", collections="Bläserkreis")
        app.write_pdf_meta(src, dst, song)
        r = PdfReader(str(dst))
        packet = r.trailer["/Root"]["/Metadata"].get_object().get_data()
        body = packet.split(b"?>", 1)[1]  # xpacket-Kopf enthaelt absichtlich die UTF-8-BOM
        body.decode("ascii")
        self.assertIn(b"Bl&#228;serkreis", body)
        ns = {"pdfx": "http://ns.adobe.com/pdfx/1.3/"}
        root = ET.fromstring(packet.decode("latin-1").split("?>", 1)[1].rsplit("<?xpacket", 1)[0])
        self.assertEqual(root.find(".//pdfx:Collection", ns).text, "Bläserkreis")
        self.assertEqual((r.metadata["/Collection"], r.metadata["/Author"]), ("Bläserkreis", "Johann Crüger"))

    def test_state_is_copy(self):
        st = app.state()
        st["items"][0]["songs"][0]["title"] = "geaendert"
        self.assertEqual(app.STATE["items"][0]["songs"][0]["title"], "Choral")


if __name__ == "__main__":
    unittest.main()
