"""Prueft ein gebautes oder installiertes Paket. Laeuft mit dem Python des Pakets:

    <paket>\\umgebung\\python.exe deploy\\pruefen.py      (Windows)
    <paket>/umgebung/bin/python deploy/pruefen.py         (Linux, nur Entwicklung)

Prueft: Lizenzdateien liegen bei, die Werkzeuge kommen aus dem Paket (ohne aktivierte
Umgebung, ohne PATH), ein erzeugter Scan wird per OCR erkannt, launcher.pyw startet den
Server und die Oberflaeche meldet alle Pflichtwerkzeuge.
"""
import json, os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

PKG = Path(sys.prefix).resolve().parent
PROG = PKG / "programm"


def check_files():
    for name in ("LICENSE.txt", "LIZENZHINWEIS.txt", "DRITTANBIETER.txt", "version.txt"):
        assert (PKG / name).is_file(), f"{name} fehlt im Paket"
    for name in ("launcher.pyw", "app.py", "paths.py", "tools.py", "static/index.html"):
        assert (PROG / name).is_file(), f"programm/{name} fehlt im Paket"


def check_tools():
    import tools

    exe = tools.find("tesseract")
    print("  Tesseract:", exe)
    assert exe, "Tesseract fehlt"
    assert Path(exe).resolve().is_relative_to(Path(sys.prefix).resolve()), "Tesseract nicht aus dem Paket"
    langs = tools.tesseract_langs()
    print("  Sprachen:", ", ".join(langs))
    assert {"deu", "eng", "lat"} <= set(langs), langs
    assert tools.ocrmypdf_cmd(), "OCRmyPDF fehlt"
    st = tools.status()
    assert st["ghostscript"] is None, "Ghostscript wird noch verlangt"
    assert st["tesseract"] and st["ocrmypdf"] and st["pypdf"], st


def check_ocr(tmp):
    from PIL import Image, ImageDraw, ImageFont

    import app

    img = Image.new("L", (2480, 1200), 255)
    d = ImageDraw.Draw(img)
    font = None
    for name in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            font = ImageFont.truetype(name, 60)
            break
        except OSError:
            pass
    font = font or ImageFont.load_default(size=60)
    for i, line in enumerate(("Lobe den Herren", "Satz: Johann Beispiel", "Posaunenchor Trompete 1")):
        d.text((200, 200 + i * 140), line, font=font, fill=0)
    scan, out = tmp / "scan.pdf", tmp / "ocr.pdf"
    img.save(scan, resolution=300)
    app.run_ocr(scan, out, {"ocr_lang": "deu", "ocr_psm": "11", "ocr_pages": ""})
    text = " ".join(app.pdf_texts(out))
    print("  erkannt:", " ".join(text.split())[:200])
    assert "Herren" in text and "Posaunenchor" in text, text


def ping(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=2) as r:
            return json.loads(r.read())
    except Exception:  # noqa: BLE001
        return None


def check_start(tmp):
    port = 8799
    env = {**os.environ, "MS_IMPORT_CONFIG": str(tmp / "config"), "MS_IMPORT_WORK": str(tmp / "work")}
    proc = subprocess.Popen([sys.executable, str(PROG / "launcher.pyw"), "--ohne-fenster", "--port", str(port)],
                            env=env, cwd=str(tmp))
    try:
        end = time.time() + 90
        while time.time() < end and not (ping(port) or {}).get("app") == "ms_import":
            assert proc.poll() is None, "launcher.pyw ist beendet"
            time.sleep(0.5)
        assert (ping(port) or {}).get("app") == "ms_import", "Server antwortet nicht"
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=30) as r:
            state = json.loads(r.read())
        print("  Werkzeuge:", state["tools"])
        assert all(state["tools"][k] for k in ("tesseract", "ocrmypdf", "pypdf")), state["tools"]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=30) as r:
            assert "MobileSheets-Import" in r.read().decode("utf-8")
        assert (tmp / "work" / "uploads").is_dir(), "Arbeitsordner nicht angelegt"
    finally:
        proc.terminate()
        proc.wait(timeout=60)


def main():
    print("Python:", sys.executable)
    sys.path.insert(0, str(PROG))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        tmp = Path(t)
        os.environ["MS_IMPORT_CONFIG"] = str(tmp / "config0")
        os.environ["MS_IMPORT_WORK"] = str(tmp / "work0")
        print("Dateien ...")
        check_files()
        print("Werkzeuge ...")
        check_tools()
        print("Texterkennung ...")
        check_ocr(tmp)
        print("Start ...")
        check_start(tmp)
    print("Paket in Ordnung.")


if __name__ == "__main__":
    main()
