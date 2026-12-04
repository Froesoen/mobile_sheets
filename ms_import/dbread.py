"""Lesezugriff auf eine Kopie der MobileSheets-Datenbank."""
import os, re, glob, shutil, sqlite3, difflib
from pathlib import Path

# Feld -> (Tabelle, Namensspalte, Verknuepfungstabelle, Verknuepfungsspalte)
TABLES = {
    "composers":    ("Composer",    "Name",  "ComposerSongs",    "ComposerId"),
    "artists":      ("Artists",     "Name",  "ArtistsSongs",     "ArtistId"),
    "albums":       ("Books",       "Title", "BookSongs",        "BookId"),
    "genres":       ("Genres",      "Type",  "GenresSongs",      "GenreId"),
    "keys":         ("Key",         "Name",  "KeySongs",         "KeyId"),
    "signatures":   ("Signature",   "Name",  "SignatureSongs",   "SignatureId"),
    "setlists":     ("Setlists",    "Name",  "SetlistSong",      "SetlistId"),
    "collections":  ("Collections", "Name",  "CollectionSong",   "CollectionId"),
    "customgroups": ("CustomGroup", "Name",  "CustomGroupSongs", "GroupId"),
    "sourcetypes":  ("SourceType",  "Type",  "SourceTypeSongs",  "SourceTypeId"),
}
REQUIRED = ["Songs", "Composer", "ComposerSongs"]


def default_localstate():
    base = os.path.expandvars(r"%LOCALAPPDATA%\Packages")
    hits = glob.glob(os.path.join(base, "41730Zubersoft.MobileSheets_*", "LocalState"))
    return hits[0] if hits else ""


def is_sqlite(p):
    try:
        with open(p, "rb") as f:
            return f.read(16).startswith(b"SQLite format 3")
    except OSError:
        return False


def find_dbs(folder, max_depth=3):
    """Alle SQLite-Dateien unterhalb des Ordners (ohne -wal/-shm)."""
    out = []
    if not folder or not os.path.isdir(folder):
        return out
    root_depth = folder.rstrip("\\/").count(os.sep)
    for dp, dn, fn in os.walk(folder):
        if dp.count(os.sep) - root_depth >= max_depth:
            dn[:] = []
        for f in fn:
            if f.endswith(("-wal", "-shm", "-journal")):
                continue
            p = os.path.join(dp, f)
            if is_sqlite(p):
                st = os.stat(p)
                out.append({"path": p, "name": os.path.relpath(p, folder),
                            "size": st.st_size, "mtime": st.st_mtime})
    return sorted(out, key=lambda d: -d["mtime"])


def copy_db(src, dst_dir):
    """Kopiert DB samt -wal/-shm. Das Original wird nur gelesen."""
    dst_dir = Path(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)
    for old in dst_dir.glob("lib.db*"):
        old.unlink()
    dst = dst_dir / "lib.db"
    shutil.copy2(src, dst)
    for suf in ("-wal", "-shm"):
        if os.path.exists(src + suf):
            shutil.copy2(src + suf, str(dst) + suf)
    return str(dst)


def norm_title(t):
    t = re.sub(r"[^\w\s]", " ", (t or "").casefold())
    return " ".join(t.split())


def name_key(n):
    n = re.sub(r"[.,]", " ", (n or "").casefold())
    return " ".join(sorted(t for t in n.split() if t))


def _empty_lib(source, msg=""):
    return {"source": source, "msg": msg, "lists": {k: [] for k in TABLES},
            "keymap": {k: {} for k in TABLES}, "titles": {}, "files": set(), "songs": 0}


def _finish(lib):
    for f, items in lib["lists"].items():
        items.sort(key=lambda x: (-x[1], x[0].casefold()))
        lib["keymap"][f] = {name_key(n): n for n, _ in items}
    return lib


def read_library(db_copy):
    """Liest Listen und Titelindex. Wirft ValueError bei unpassendem Schema."""
    con = sqlite3.connect(f"file:{Path(db_copy).as_posix()}?mode=ro", uri=True)
    try:
        have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        missing = [t for t in REQUIRED if t not in have]
        if missing:
            raise ValueError("Tabellen fehlen: " + ", ".join(missing))
        lib = _empty_lib("db")
        for field, (tbl, col, link, lcol) in TABLES.items():
            if tbl not in have or link not in have:
                lib["msg"] += f"{tbl}/{link} fehlt; "
                continue
            q = (f'SELECT t."{col}", COUNT(l.Id) FROM "{tbl}" t '
                 f'LEFT JOIN "{link}" l ON l."{lcol}"=t.Id GROUP BY t.Id')
            lib["lists"][field] = [[r[0], r[1]] for r in con.execute(q) if r[0]]
        titles = {r[0]: r[1] for r in con.execute("SELECT Id, Title FROM Songs")}
        comps = {}
        q = ('SELECT cs.SongId, c.Name FROM ComposerSongs cs '
             'JOIN Composer c ON c.Id=cs.ComposerId')
        for sid, name in con.execute(q):
            comps.setdefault(sid, set()).add(name_key(name))
        for sid, t in titles.items():
            lib["titles"].setdefault(norm_title(t), []).append(
                {"title": t, "composers": comps.get(sid, set())})
        lib["songs"] = len(titles)
        if "Files" in have:
            for (p,) in con.execute("SELECT Path FROM Files"):
                if p:
                    lib["files"].add(os.path.basename(p.replace("\\", "/")).casefold())
        return _finish(lib)
    finally:
        con.close()


def read_library_csv(path, delimiter=";"):
    """Rueckfall: Bibliothek aus einer MobileSheets-CSV."""
    import csv
    lib = _empty_lib("csv")
    counts = {k: {} for k in TABLES}
    with open(path, newline="", encoding="utf-8-sig") as f:
        head = f.readline()
        f.seek(0)
        d = "\t" if head.count("\t") > head.count(delimiter) else delimiter
        for row in csv.DictReader(f, delimiter=d):
            row = {(k or "").strip().lower(): (v or "") for k, v in row.items()}
            for field in TABLES:
                for v in row.get(field, "").split("|"):
                    v = v.strip()
                    if v:
                        counts[field][v] = counts[field].get(v, 0) + 1
            t = row.get("title", "")
            if t:
                ck = {name_key(x) for x in row.get("composers", "").split("|") if x.strip()}
                lib["titles"].setdefault(norm_title(t), []).append({"title": t, "composers": ck})
                lib["songs"] += 1
    for field, c in counts.items():
        lib["lists"][field] = [[n, k] for n, k in c.items()]
    return _finish(lib)


def empty_library(msg=""):
    return _empty_lib("none", msg)


def similar(key, keymap, cutoff=0.9):
    m = difflib.get_close_matches(key, list(keymap), n=1, cutoff=cutoff)
    return keymap[m[0]] if m else None
