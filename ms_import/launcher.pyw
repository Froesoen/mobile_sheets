"""Startet ms_import wie ein Desktop-Programm.

- laeuft ohne Konsolenfenster (pythonw)
- startet den Server im Hintergrund und oeffnet die Oberflaeche als eigenes App-Fenster
  (Edge oder Chrome im App-Modus mit eigenem Profil: keine Tabs, keine Adresszeile)
- beendet den Server, sobald das Fenster geschlossen wird
- ein zweiter Start oeffnet nur ein weiteres Fenster zum laufenden Programm

Aufruf: Doppelklick auf launcher.pyw oder die Verknuepfung.
        pythonw launcher.pyw --verknuepfung   legt Verknuepfungen auf Desktop und im Startmenue an.
        python launcher.pyw --ohne-fenster [--port N]   nur Server, Ende nach Leerlauf (Paketpruefung)
"""
import importlib.util, json, os, socket, subprocess, sys, threading, time, urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import paths  # noqa: E402

paths.ensure_dirs()
WORK = paths.WORK  # Arbeitsdateien im Benutzerprofil, der Programmordner kann schreibgeschuetzt sein
WORK.mkdir(parents=True, exist_ok=True)
LOG = WORK / "server.log"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
PORT = 8765
TITLE = "MobileSheets-Import"
IDLE_EXIT = 600  # Rueckfall: Ende nach 10 min ohne Anfrage der Oberflaeche (Fenster minimiert pollt seltener)
MODULES = {"fastapi": "fastapi", "uvicorn": "uvicorn", "multipart": "python-multipart",
           "pymupdf": "pymupdf", "ocrmypdf": "ocrmypdf", "pypdf": "pypdf"}

# pythonw hat keine Konsole: Ausgaben (auch von uvicorn) landen in server.log im Arbeitsordner
if sys.stdout is None or sys.stderr is None or "pythonw" in Path(sys.executable).name.lower():
    _log = open(LOG, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = _log


def message(text, error=True):
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        (messagebox.showerror if error else messagebox.showinfo)(TITLE, text)
        root.destroy()
    except Exception:  # noqa: BLE001
        print(text)


def console_python():
    # python.exe neben pythonw.exe: fuer pip, ohne sichtbares Fenster (CREATE_NO_WINDOW)
    exe = Path(sys.executable)
    cand = exe.with_name("python.exe")
    return str(cand if cand.exists() else exe)


def ensure_packages():
    # PyMuPDF heisst in aelteren Versionen (z. B. conda-forge) nur "fitz"
    missing = [pkg for mod, pkg in MODULES.items() if importlib.util.find_spec(mod) is None
               and not (mod == "pymupdf" and importlib.util.find_spec("fitz") is not None)]
    if not missing:
        return True
    print("Installiere fehlende Pakete:", missing)
    r = subprocess.run([console_python(), "-m", "pip", "install", "-q", "-r", str(BASE / "requirements.txt")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    print(r.stdout, r.stderr)
    if r.returncode != 0:
        message("Die benoetigten Python-Pakete konnten nicht installiert werden:\n"
                + ", ".join(missing) + f"\n\nDetails stehen in:\n{LOG}")
        return False
    importlib.invalidate_caches()
    return True


def ping(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1) as r:
            return json.loads(r.read()).get("app") == "ms_import"
    except Exception:  # noqa: BLE001
        return False


def port_free(port):
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def find_browser():
    pf, pf86, local = (os.environ.get(k, "") for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"))
    for p in (Path(pf86) / "Microsoft/Edge/Application/msedge.exe", Path(pf) / "Microsoft/Edge/Application/msedge.exe",
              Path(pf) / "Google/Chrome/Application/chrome.exe", Path(pf86) / "Google/Chrome/Application/chrome.exe",
              Path(local) / "Google/Chrome/Application/chrome.exe"):
        if p.is_file():
            return str(p)
    return None


def open_window(url):
    """Oeffnet das App-Fenster. Liefert den Browserprozess oder None (Rueckfall: Standardbrowser)."""
    browser = find_browser()
    if not browser:
        import webbrowser
        webbrowser.open(url)
        return None
    # Eigenes Profil: eigene Browserinstanz, unabhaengig von offenen Browserfenstern des Nutzers.
    # Der Prozess lebt, bis das letzte App-Fenster geschlossen ist.
    profile = WORK / "browser-profile"
    args = [browser, f"--app={url}", f"--user-data-dir={profile}", "--no-first-run",
            "--no-default-browser-check", "--disable-sync", "--disable-background-mode",
            "--disable-features=msEdgeStartupBoost", "--window-size=1400,900"]
    return subprocess.Popen(args, creationflags=NO_WINDOW)


class InstanceLock:
    """Verhindert zwei Server gleichzeitig (Doppelklick waehrend des Starts)."""

    def __init__(self):
        self.f = open(WORK / "launcher.lock", "a+")

    def acquire(self):
        try:
            self.f.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False


def wait_for_running_instance():
    # Ein anderer Start laeuft: warten, bis dessen Server antwortet, dann nur ein Fenster oeffnen
    port_file = WORK / "launcher.port"
    for _ in range(120):
        try:
            port = int(port_file.read_text())
            if ping(port):
                open_window(f"http://127.0.0.1:{port}/")
                return
        except (OSError, ValueError):
            pass
        time.sleep(0.5)
    message("MobileSheets-Import laeuft bereits, reagiert aber nicht.\n"
            f"Details stehen in:\n{LOG}")


def run(window=True, wish=PORT):
    """window=False: ohne App-Fenster, Ende nach Leerlauf (Pruefung des Installationspakets)."""
    lock = InstanceLock()
    if not lock.acquire():
        wait_for_running_instance()
        return
    if ping(wish):  # Server laeuft schon (z. B. ueber start_konsole.bat)
        if window:
            open_window(f"http://127.0.0.1:{wish}/")
        return
    if not ensure_packages():
        return
    port = wish if port_free(wish) else free_port()
    (WORK / "launcher.port").write_text(str(port))

    import uvicorn
    os.chdir(BASE)
    import app as ms_app

    server = uvicorn.Server(uvicorn.Config(ms_app.app, host="127.0.0.1", port=port, log_level="warning"))
    last = [time.time()]

    @ms_app.app.middleware("http")
    async def touch(request, call_next):
        last[0] = time.time()
        return await call_next(request)

    def watch():
        while not server.started:
            if server.should_exit:
                return
            time.sleep(0.1)
        opened = time.time()
        proc = open_window(f"http://127.0.0.1:{port}/") if window else None
        if proc is not None:
            proc.wait()
            if time.time() - opened > 5:  # Fenster wurde geschlossen
                server.should_exit = True
                return
            print("Browserprozess endete sofort (Fenster an andere Instanz uebergeben); Ende nach Leerlauf")
        # Kein eigener Browserprozess erkennbar: beenden, wenn die Oberflaeche nicht mehr nachfragt
        while time.time() - last[0] < IDLE_EXIT:
            time.sleep(5)
        server.should_exit = True

    threading.Thread(target=watch, daemon=True).start()
    print(time.strftime("%Y-%m-%d %H:%M:%S"), f"Start auf Port {port}")
    try:
        server.run()
    except Exception as e:  # noqa: BLE001
        message(f"Der Server konnte nicht starten:\n{e}\n\nDetails stehen in:\n{LOG}")
        raise
    finally:
        print(time.strftime("%Y-%m-%d %H:%M:%S"), "Beendet")
        ms_app.POOL.shutdown(wait=False, cancel_futures=True)


def make_shortcuts():
    """Legt Verknuepfungen auf dem Desktop und im Startmenue an (ohne Konsolenfenster)."""
    pyw = Path(sys.executable).with_name("pythonw.exe")
    ps = ("$s=New-Object -ComObject WScript.Shell;"
          "foreach($d in @([Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs'))){"
          "$l=$s.CreateShortcut((Join-Path $d ($env:MSI_NAME + '.lnk')));"
          "$l.TargetPath=$env:MSI_TARGET;$l.Arguments=('\"' + $env:MSI_SCRIPT + '\"');"
          "$l.WorkingDirectory=$env:MSI_DIR;$l.IconLocation=$env:MSI_ICON;$l.Description=$env:MSI_NAME;$l.Save()}")
    env = {**os.environ, "MSI_NAME": TITLE, "MSI_TARGET": str(pyw), "MSI_SCRIPT": str(Path(__file__).resolve()),
           "MSI_DIR": str(BASE), "MSI_ICON": str(BASE / "static" / "icon.ico") + ",0"}
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], env=env,
                       capture_output=True, text=True, creationflags=NO_WINDOW)
    if r.returncode == 0:
        message("Verknuepfungen auf dem Desktop und im Startmenue angelegt.", error=False)
    else:
        message("Verknuepfungen konnten nicht angelegt werden:\n" + r.stderr[-400:])


if __name__ == "__main__":
    if "--verknuepfung" in sys.argv:
        make_shortcuts()
    else:
        args = sys.argv[1:]
        wish = int(args[args.index("--port") + 1]) if "--port" in args else PORT
        run(window="--ohne-fenster" not in args, wish=wish)
