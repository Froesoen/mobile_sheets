"""Ablageorte fuer Einstellungen und Arbeitsdateien.

Der Programmordner kann schreibgeschuetzt sein (Installation unter "Programme").
Deshalb liegen veraenderliche Dateien im Benutzerprofil:

- CONFIG: settings.json, profiles.json
  Windows %APPDATA%\\MobileSheets-Import, sonst ~/.config/ms_import
- WORK:   uploads/, ocr/, db/, browser-profile/, server.log, Zwischenspeicher
  Windows %LOCALAPPDATA%\\MobileSheets-Import, sonst ~/.local/state/ms_import

Die Umgebungsvariablen MS_IMPORT_CONFIG und MS_IMPORT_WORK ueberschreiben die Orte
(Tests, Fehlersuche). Liegen aus frueheren Versionen settings.json oder profiles.json
noch im Programmordner, werden sie beim ersten Start einmalig uebernommen.
"""
import os, shutil
from pathlib import Path

APP_NAME = "MobileSheets-Import"
BASE = Path(__file__).resolve().parent  # Programmordner (nur lesen)
WINDOWS = os.name == "nt"


def _windows_dir(var, fallback):
    return Path(os.environ.get(var) or Path.home() / "AppData" / fallback) / APP_NAME


def config_dir():
    if os.environ.get("MS_IMPORT_CONFIG"):
        return Path(os.environ["MS_IMPORT_CONFIG"])
    if WINDOWS:
        return _windows_dir("APPDATA", "Roaming")
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "ms_import"


def work_dir():
    if os.environ.get("MS_IMPORT_WORK"):
        return Path(os.environ["MS_IMPORT_WORK"])
    if WINDOWS:
        return _windows_dir("LOCALAPPDATA", "Local")
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "ms_import"


CONFIG = config_dir()
WORK = work_dir()


def migrate_legacy(base=BASE, config=None, work=None):
    """Uebernimmt Dateien vom frueheren Ort im Programmordner, ohne Vorhandenes zu ueberschreiben.
    Die alten Dateien bleiben liegen. Liefert die Namen der uebernommenen Dateien."""
    config, work = Path(config or CONFIG), Path(work or WORK)
    moves = [(base / "settings.json", config / "settings.json"),
             (base / "profiles.json", config / "profiles.json"),
             (base / "work" / "blechwiki_cache.json", work / "blechwiki_cache.json")]
    done = []
    for src, dst in moves:
        if src.is_file() and not dst.exists() and src.resolve() != dst.resolve():
            try:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                done.append(src.name)
            except OSError:
                pass
    return done


def ensure_dirs():
    for d in (CONFIG, WORK):
        d.mkdir(parents=True, exist_ok=True)
