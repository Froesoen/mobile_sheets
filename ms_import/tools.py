"""Externe Werkzeuge finden und aufrufen, unabhaengig davon, wie das Programm installiert ist.

Suchreihenfolge:
1. neben dem laufenden Python (mitgelieferte Umgebung, z. B. Pixi/conda:
   <prefix>\\Library\\bin und <prefix>\\Scripts unter Windows, <prefix>/bin sonst),
2. im PATH,
3. in ueblichen Installationsordnern unter Windows (Tesseract der UB Mannheim,
   Claude Code ueber npm oder den eigenen Installer).

OCRmyPDF laeuft immer als Modul des laufenden Pythons (python -m ocrmypdf), nie ueber
ein Startskript: Startskripte enthalten feste Pfade und sind nach dem Kopieren einer
Umgebung unbrauchbar.
"""
import importlib.util, os, shutil, subprocess, sys
from functools import lru_cache
from pathlib import Path

WINDOWS = os.name == "nt"
# Unterprozesse ohne Konsolenfenster. Ohne das oeffnet unter pythonw (launcher.pyw) jeder
# Konsolenprozess ein eigenes Fenster, bei OCR viele (Tesseract pro Seite).
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def console_python():
    """python.exe neben pythonw.exe: dessen Kindprozesse erben die versteckte Konsole."""
    exe = Path(sys.executable)
    cand = exe.with_name("python.exe")
    return str(cand if cand.exists() else exe)


def _env_dirs():
    dirs = [Path(sys.executable).resolve().parent]
    for prefix in dict.fromkeys([Path(sys.prefix), Path(sys.base_prefix)]):
        dirs += [prefix / "Library" / "bin", prefix / "Scripts", prefix] if WINDOWS else [prefix / "bin"]
    return list(dict.fromkeys(dirs))


def _windows_dirs(name):
    if not WINDOWS:
        return []
    env = {v: Path(os.environ[v]) for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "APPDATA",
                                             "USERPROFILE") if os.environ.get(v)}
    sub = {"tesseract": [("ProgramFiles", "Tesseract-OCR"), ("ProgramFiles(x86)", "Tesseract-OCR"),
                         ("LOCALAPPDATA", "Programs/Tesseract-OCR")],
           "claude": [("APPDATA", "npm"), ("USERPROFILE", ".local/bin")]}.get(name, [])
    return [env[v] / s for v, s in sub if v in env]


@lru_cache(maxsize=None)
def find(name):
    """Voller Pfad eines Programms oder None."""
    if not name:
        return None
    if os.sep in name or "/" in name:
        return name if os.path.isfile(name) else None
    for d in _env_dirs():
        hit = shutil.which(name, path=str(d))
        if hit:
            return hit
    hit = shutil.which(name)
    if hit:
        return hit
    for d in _windows_dirs(name):
        hit = shutil.which(name, path=str(d))
        if hit:
            return hit
    return None


def tessdata():
    """Sprachdaten einer mitgelieferten Tesseract-Installation. conda-forge legt sie nach
    <prefix>/share/tessdata; ohne aktivierte Umgebung findet Tesseract sie nicht selbst."""
    exe = find("tesseract")
    if not exe:
        return None
    for prefix in Path(exe).resolve().parents[1:3]:
        cand = prefix / "share" / "tessdata"
        if any(cand.glob("*.traineddata")):
            return cand
    return None


def tesseract_langs():
    """Installierte Tesseract-Sprachen (ohne osd), leer wenn Tesseract fehlt."""
    exe = find("tesseract")
    if not exe:
        return []
    try:
        r = run([exe, "--list-langs"], timeout=20)
    except (OSError, subprocess.SubprocessError):
        return []
    lines = (r.stdout or "").splitlines()[1:]
    return sorted(x.strip() for x in lines if x.strip() and x.strip() != "osd")


def env():
    """Umgebung fuer Hilfsprogramme: gefundene Werkzeugordner vorn im PATH, TESSDATA_PREFIX gesetzt."""
    e = dict(os.environ)
    extra = [str(Path(p).parent) for p in (find("tesseract"),) if p]
    if extra:
        e["PATH"] = os.pathsep.join([*dict.fromkeys(extra), e.get("PATH", "")])
    data = tessdata()
    if data and not e.get("TESSDATA_PREFIX"):
        e["TESSDATA_PREFIX"] = str(data)
    e.setdefault("PYTHONIOENCODING", "utf-8")
    return e


def run(cmd, **kw):
    """subprocess.run mit UTF-8, ohne Konsolenfenster und mit den gefundenen Werkzeugen im PATH."""
    kw.setdefault("capture_output", True)
    kw.setdefault("env", env())
    kw.setdefault("text", True)
    if kw["text"]:
        kw.setdefault("encoding", "utf-8")
        kw.setdefault("errors", "replace")
    return subprocess.run(cmd, creationflags=NO_WINDOW, **kw)


def ocrmypdf_cmd():
    """Aufruf fuer OCRmyPDF als Modul des laufenden Pythons, None wenn nicht installiert."""
    if importlib.util.find_spec("ocrmypdf") is None:
        return None
    return [console_python(), "-m", "ocrmypdf"]


def ocrmypdf_major():
    try:
        from importlib.metadata import version
        return int(version("ocrmypdf").split(".")[0])
    except Exception:  # noqa: BLE001
        return None


def ghostscript_needed():
    """Ab OCRmyPDF 17 ist Ghostscript nicht mehr noetig (Seitenbilder ueber pypdfium2)."""
    major = ocrmypdf_major()
    return major is not None and major < 17


def status(claude_cmd="claude"):
    """Uebersicht fuer die Statuszeile. Ghostscript ist None, wenn es nicht gebraucht wird."""
    gs = None
    if ghostscript_needed():
        gs = bool(find("gswin64c") or find("gs"))
    return {"tesseract": find("tesseract") is not None,
            "ocrmypdf": ocrmypdf_cmd() is not None,
            "ghostscript": gs,
            "claude": find(claude_cmd) is not None,
            "pypdf": importlib.util.find_spec("pypdf") is not None}
