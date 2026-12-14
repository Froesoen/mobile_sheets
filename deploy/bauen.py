"""Baut das Installationspaket aus der Pixi-Umgebung.

Aufruf im Repo, nach `pixi install --locked`:

    python deploy/bauen.py --umgebung .pixi/envs/default --version 1.0.0

Ergebnis in dist/MobileSheets-Import/:

    umgebung/            Kopie der Umgebung (Python, Tesseract, OCRmyPDF, PyMuPDF ...),
                         Sprachdaten gekuerzt, vorkompiliert
    programm/            Quelltext von ms_import (launcher.pyw, app.py, static/ ...)
    LICENSE.txt          Lizenz des Programms (Apache 2.0)
    LIZENZHINWEIS.txt    Hinweis zur AGPL (PyMuPDF) und zum Quelltext
    DRITTANBIETER.txt    mitgelieferte Pakete mit Version und Lizenz
    version.txt

Unter Windows ist das die Grundlage fuer den Inno-Setup-Installer (deploy/ms_import.iss).
Die Umgebung wird kopiert, nicht neu aufgeloest: Python und die Programme aus conda-forge
sind verschiebbar, solange man sie ueber `python -m ...` startet.
"""
import argparse, compileall, json, os, shutil, sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
NAME = "MobileSheets-Import"
# Tesseract-Sprachen im Paket (osd: Seitenausrichtung)
LANGS = {"deu", "eng", "osd", "lat", "fra", "spa", "ita"}
# Dateien von ms_import, die ins Paket gehoeren
PROGRAM_FILES = ["launcher.pyw", "app.py", "dbread.py", "blechwiki.py", "paths.py", "tools.py",
                 "check_meta.py", "profiles.default.json", "README.md", "static"]


def trim_tessdata(env):
    gone = 0
    for f in (env / ("Library/share/tessdata" if WINDOWS else "share/tessdata")).glob("*.traineddata"):
        if f.stem not in LANGS:
            f.unlink()
            gone += 1
    # conda-forge legt die Sprachdaten je nach Plattform unter share/ oder Library/share/ ab
    for f in (env / "share" / "tessdata").glob("*.traineddata"):
        if f.stem not in LANGS:
            f.unlink()
            gone += 1
    return gone


THIRD_PARTY_HEAD = """Mitgelieferte Programme und Bibliotheken
=======================================

MobileSheets-Import selbst steht unter der Apache-Lizenz 2.0 (LICENSE.txt).
Das Paket enthaelt ausserdem die folgenden Programme und Bibliotheken aus
conda-forge (https://conda-forge.org), unveraendert und jeweils unter ihrer
eigenen Lizenz. Zum Quelltext der GPL/LGPL/AGPL-Pakete siehe LIZENZHINWEIS.txt.
Lizenztexte der Python-Bibliotheken liegen in umgebung/Lib/site-packages/*.dist-info.

Name | Version | Lizenz | Paketquelle
"""

LICENSE_NOTE = """Lizenzhinweis
=============

MobileSheets-Import (Ordner "programm") steht unter der Apache-Lizenz 2.0,
siehe LICENSE.txt.

Das Paket enthaelt PyMuPDF und MuPDF (Artifex Software), die unter der
GNU Affero General Public License 3.0 (AGPL) stehen. Das Paket als Ganzes wird
deshalb unter den Bedingungen der AGPL 3.0 weitergegeben:

- Der vollstaendige Quelltext von MobileSheets-Import liegt unveraendert im
  Ordner "programm" bei und steht im Repository
  https://github.com/Froesoen/mobile_sheets
- Der Quelltext von PyMuPDF/MuPDF: https://github.com/pymupdf/PyMuPDF und
  https://github.com/conda-forge/pymupdf-feedstock
- Den Text der AGPL 3.0 enthaelt PyMuPDF (umgebung/.../site-packages/PyMuPDF-*.dist-info),
  ausserdem https://www.gnu.org/licenses/agpl-3.0.html

Wer das Paket weitergibt, gibt es unter denselben Bedingungen weiter.

Die uebrigen Pakete und ihre Lizenzen stehen in DRITTANBIETER.txt. Der
Quelltext der conda-forge-Pakete steht im jeweiligen Rezept
(https://github.com/conda-forge/<name>-feedstock) und beim Hersteller bereit.
"""


def write_third_party(env, dst):
    """Liste der mitgelieferten conda-Pakete mit Lizenz (vor dem Loeschen von conda-meta)."""
    rows = []
    for f in sorted((env / "conda-meta").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        rows.append(f"{d['name']} | {d['version']} | {d.get('license') or '?'} | {d.get('url') or ''}")
    dst.write_text(THIRD_PARTY_HEAD + "\n".join(rows) + "\n", encoding="utf-8")


def clean(env):
    """Was zur Laufzeit nicht gebraucht wird (Header, statische Bibliotheken, Doku)."""
    for part in ("include", "Library/include", "share/doc", "share/man", "share/gtk-doc",
                 "Library/share/doc", "Library/share/man", "conda-meta"):
        shutil.rmtree(env / part, ignore_errors=True)
    for pattern in ("**/*.a", "Library/lib/*.lib"):
        for f in env.glob(pattern):
            f.unlink(missing_ok=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--umgebung", required=True, type=Path)
    ap.add_argument("--version", required=True)
    ap.add_argument("--ziel", type=Path, default=REPO / "dist")
    args = ap.parse_args()

    pkg = args.ziel / NAME
    shutil.rmtree(pkg, ignore_errors=True)
    pkg.mkdir(parents=True)
    env = pkg / "umgebung"
    print(f"Kopiere {args.umgebung} -> {env}")
    shutil.copytree(args.umgebung, env, symlinks=not WINDOWS)
    print(f"{trim_tessdata(env)} Sprachdateien entfernt")
    write_third_party(env, pkg / "DRITTANBIETER.txt")
    clean(env)
    compileall.compile_dir(str(env / ("Lib" if WINDOWS else "lib")), quiet=1, workers=0)

    prog = pkg / "programm"
    prog.mkdir()
    src = REPO / "ms_import"
    for name in PROGRAM_FILES:
        s = src / name
        (shutil.copytree if s.is_dir() else shutil.copy2)(s, prog / name)
    (prog / "version.txt").write_text(f"{args.version}\n", encoding="utf-8")
    compileall.compile_dir(str(prog), quiet=1)

    shutil.copy2(REPO / "LICENSE", pkg / "LICENSE.txt")
    (pkg / "LIZENZHINWEIS.txt").write_text(LICENSE_NOTE, encoding="utf-8")
    (pkg / "version.txt").write_text(f"{args.version} {datetime.now():%Y-%m-%d %H:%M}\n", encoding="utf-8")
    shutil.copy2(src / "static" / "icon.ico", pkg / "ms_import.ico")
    size = sum(f.stat().st_size for f in pkg.rglob("*") if f.is_file() and not f.is_symlink())
    print(f"Fertig: {pkg} ({size / 1e6:.0f} MB)")


if __name__ == "__main__":
    sys.exit(main())
