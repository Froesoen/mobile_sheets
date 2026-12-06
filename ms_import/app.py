"""ms_import - Werkzeug A: Import neuer Noten fuer MobileSheets (PDF + CSV)."""
import copy, csv, difflib, json, os, re, shutil, subprocess, sys, threading, uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

try:
    import pymupdf
except ImportError:  # aeltere PyMuPDF-Versionen
    import fitz as pymupdf
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

import blechwiki
import dbread

BASE = Path(__file__).parent
WORK = BASE / "work"
UPLOADS, OCRDIR, DBDIR = WORK / "uploads", WORK / "ocr", WORK / "db"
for d in (UPLOADS, OCRDIR, DBDIR):
    d.mkdir(parents=True, exist_ok=True)
blechwiki.set_cache_file(WORK / "blechwiki_cache.json")

LIST_FIELDS = ["composers", "artists", "albums", "genres", "keys", "signatures", "custom",
               "tempos", "setlists", "collections", "customgroups", "sourcetypes", "keywords"]
CSV_COLUMNS = ["title", "albums", "artists", "genres", "composers", "keys", "signatures",
               "custom", "tempos", "pages", "setlists", "collections", "customgroups", "sourcetypes", "keywords"]

DEFAULTS = {
    "output_dir": "", "localstate_dir": "", "lib_csv": "",
    "ocr_mode": "auto", "ocr_lang": "deu", "ocr_psm": "11", "ocr_pages": "",
    "use_ai": True, "claude_cmd": "claude", "ai_timeout": 300, "csv_delimiter": ";",
    "filename_underscores": False,
    "embed_single": True, "pdf_meta_xmp": True, "pdf_multi_sep": ", ",
    "ocr_output": True, "last_db": "", "use_blechwiki": True,
}

# Unterprozesse ohne Konsolenfenster. Ohne das oeffnet unter pythonw (launcher.pyw) jeder
# Konsolenprozess ein eigenes Fenster, bei OCR viele (Tesseract, Ghostscript pro Seite).
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def console_python():
    # python.exe neben pythonw.exe: dessen Kindprozesse erben die versteckte Konsole
    exe = Path(sys.executable)
    cand = exe.with_name("python.exe")
    return str(cand if cand.exists() else exe)


LOCK = threading.RLock()
POOL = ThreadPoolExecutor(max_workers=2)
TEXTS = {}  # item-id -> Liste Seitentexte
LIB = dbread.empty_library("Noch nicht geladen")
# Fall des Laufs (STATE["mode"]), vor dem Hochladen zu waehlen, keine Mischung:
#   each    = mehrere einzelne PDFs, je ein Song
#   onesong = mehrere PDFs ergeben einen Song
#   multi   = genau eine PDF mit mehreren Songs (Heft aus BlechWiki oder Inhaltsverzeichnis)
#   merge   = mehrere PDFs (je ein Song) zu einer Sammel-PDF mit CSV verbinden
#   ""      = noch kein Fall gewaehlt
RUN_MODES = ("each", "onesong", "multi", "merge")
NO_BOOK = "-"  # item["book"]: Fall multi ohne BlechWiki-Heft analysieren
STATE = {"ver": 0, "libver": 0, "items": [], "merge": False, "merge_name": "", "mode": "", "profile": "",
         "db": {"selected": "", "msg": "", "dbs": []}, "done": [],
         "ctx": {"note": "", "toc": "", "offset": 0},
         "combined_edit": None}  # Modus onesong: vom Nutzer angepasster Song (None = aus den Dateien berechnet)


def load_json(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


SETTINGS = {**DEFAULTS, **load_json(BASE / "settings.json", {})}
if not SETTINGS["localstate_dir"]:
    SETTINGS["localstate_dir"] = dbread.default_localstate()


# Profile: Feld -> Liste von Werten. Die Nutzerdatei profiles.json ist lokal (nicht im Git);
# fehlt sie, wird sie aus der mitgelieferten profiles.default.json angelegt.
PROFILES_FILE = BASE / "profiles.json"
PROFILES_DEFAULT = BASE / "profiles.default.json"


def clean_profile(prof):
    """Nur bekannte Listenfelder, Werte als getrimmte Strings ohne Leere und Dubletten."""
    out = {}
    for f in LIST_FIELDS:
        v = (prof or {}).get(f)
        vals = v if isinstance(v, list) else split_vals(v) if isinstance(v, str) else []
        vals = split_vals(join_vals([str(x).strip() for x in vals if str(x).strip()]))
        if vals:
            out[f] = vals
    return out


def load_profiles():
    if not PROFILES_FILE.exists() and PROFILES_DEFAULT.exists():
        try:
            shutil.copyfile(PROFILES_DEFAULT, PROFILES_FILE)
        except OSError:
            return load_json(PROFILES_DEFAULT, {})
    data = load_json(PROFILES_FILE, {})
    return {str(k): clean_profile(v) for k, v in data.items()} if isinstance(data, dict) else {}


def save_profiles(profiles):
    tmp = PROFILES_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(profiles, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, PROFILES_FILE)


def save_settings():
    (BASE / "settings.json").write_text(json.dumps(SETTINGS, indent=2, ensure_ascii=False), encoding="utf-8")


def bump(lib=False):
    with LOCK:
        STATE["ver"] += 1
        if lib:
            STATE["libver"] += 1


# ----------------------------------------------------------------- Datenbank
def scan_dbs():
    STATE["db"]["dbs"] = dbread.find_dbs(SETTINGS["localstate_dir"])
    return STATE["db"]["dbs"]


def load_db(path):
    """Kopiert die gewaehlte DB neu und liest sie. Rueckfall auf CSV oder leer."""
    global LIB
    db = STATE["db"]
    db["selected"] = path or ""
    if path:
        try:
            copy = dbread.copy_db(path, DBDIR)
            LIB = dbread.read_library(copy)
            db["msg"] = f"DB-Kopie geladen: {LIB['songs']} Songs. {LIB['msg']}".strip()
            bump(True)
            return
        except Exception as e:  # noqa: BLE001
            db["msg"] = f"DB nicht nutzbar ({e}). "
    else:
        db["msg"] = ""
    csvp = SETTINGS.get("lib_csv")
    if csvp and os.path.isfile(csvp):
        try:
            LIB = dbread.read_library_csv(csvp, SETTINGS["csv_delimiter"])
            db["msg"] += f"Rueckfall: Bibliotheks-CSV ({LIB['songs']} Songs)."
            bump(True)
            return
        except Exception as e:  # noqa: BLE001
            db["msg"] += f"CSV-Fehler: {e}. "
    LIB = dbread.empty_library()
    db["msg"] += "Ohne Abgleich (keine Bibliothek)."
    bump(True)


def startup_db():
    dbs = scan_dbs()
    last = SETTINGS.get("last_db", "")
    if last and any(d["path"] == last for d in dbs):
        load_db(last)
        return
    if len(dbs) == 1:
        load_db(dbs[0]["path"])
    elif len(dbs) > 1:
        STATE["db"]["msg"] = f"{len(dbs)} Datenbanken gefunden - bitte eine waehlen."
    else:
        load_db("")
        STATE["db"]["msg"] = "Keine MobileSheets-DB gefunden. " + STATE["db"]["msg"]


# ------------------------------------------------------------ Namen/Pruefung
def flip_name(n):
    n = n.strip()
    if n.count(",") == 1:
        a, b = [x.strip() for x in n.split(",")]
        if a and b:
            return f"{b} {a}"
    return n


def split_vals(s):
    return [v.strip() for v in (s or "").split("|") if v.strip()]


def join_vals(vals):
    seen, out = set(), []
    for v in vals:
        if v.casefold() not in seen:
            seen.add(v.casefold())
            out.append(v)
    return "|".join(out)


# ------------------------------------------------------------ Herkunft der Werte
# song["src"] = {feld: {wert-schluessel: [[kuerzel, detail], ...]}}; nur Anzeige, nie in CSV oder PDF.
# Kuerzel: DN Dateiname, TX PDF-Text nach Regeln (Textebene oder OCR), IV Inhaltsverzeichnis, KI Claude,
# BW BlechWiki, WEB Websuche/IMSLP, ABL abgeleitet, PR Profil, ALL "Fuer alle ergaenzen", HAND von Hand.
SINGLE_FIELDS = ("title", "pages")
INDEPENDENT = {"DN", "TX", "IV", "KI", "BW", "WEB"}  # zwei davon gleich = bestaetigt


def src_fields():
    return list(SINGLE_FIELDS) + LIST_FIELDS


def vkey(f, v):
    if f in ("composers", "artists"):
        return dbread.name_key(v)
    return re.sub(r"\s+", " ", v or "").strip().casefold()


def field_vals(song, f):
    if f in SINGLE_FIELDS:
        v = (song.get(f) or "").strip()
        return [v] if v else []
    return split_vals(song.get(f))


def tag(song, f, code, detail="", vals=None):
    """Vermerkt die Herkunft fuer Werte eines Felds (Standard: alle aktuellen Werte). Mehrfach = bestaetigt."""
    src = song.setdefault("src", {}).setdefault(f, {})
    for v in (field_vals(song, f) if vals is None else vals):
        if not v:
            continue
        lst = src.setdefault(vkey(f, v), [])
        if not any(c == code for c, _ in lst):
            lst.append([code, detail])


def tag_song(song, code, detail="", fields=None):
    for f in fields or src_fields():
        tag(song, f, code, detail)


def apply_profile_song(song, name, prof):
    """Ergaenzt die Werte eines Profils in einem Song (ueberschreibt nichts)."""
    for f, vals in prof.items():
        if f in LIST_FIELDS and vals:
            song[f] = join_vals(split_vals(song.get(f)) + vals)
            tag(song, f, "PR", "Profil \u00bb" + name + "\u00ab", vals)


def merge_src(dst, other):
    for f, d in (other.get("src") or {}).items():
        for k, lst in d.items():
            cur = dst.setdefault("src", {}).setdefault(f, {}).setdefault(k, [])
            for c, det in lst:
                if not any(c == x for x, _ in cur):
                    cur.append([c, det])


def sync_src(song, default="HAND", detail=""):
    """Gleicht src mit den Werten ab: entfernte Werte fallen weg, Werte ohne Herkunft bekommen default."""
    old = song.get("src") or {}
    src = {}
    for f in src_fields():
        keys = {vkey(f, v) for v in field_vals(song, f)}
        d = {k: [list(x) for x in v] for k, v in (old.get(f) or {}).items() if k in keys}
        for k in keys:
            d.setdefault(k, [[default, detail]])
        if d:
            src[f] = d
    song["src"] = src
    return song


def confirmed(song, f, v):
    codes = {c for c, _ in ((song.get("src") or {}).get(f) or {}).get(vkey(f, v), [])}
    return len(codes & INDEPENDENT) >= 2


def check_song(song, fname=""):
    """Setzt Namensform und erzeugt Warnungen (Duplikat, DB-Schreibweise)."""
    warn = []
    for f in ("composers", "artists"):
        names = [flip_name(v) for v in split_vals(song.get(f))]
        song[f] = join_vals(names)
        for n in names:
            k = dbread.name_key(n)
            hit = LIB["keymap"][f].get(k)
            if hit and hit != n:
                warn.append(f"{f}: in DB als \u00bb{hit}\u00ab")
            elif not hit and LIB["keymap"][f]:
                # Zwischenspeicher pro Bibliothek: /api/state ruft check_song alle 1,5 s auf (Modus onesong)
                cache = LIB.setdefault("_sim", {})
                if (f, k) not in cache:
                    cache[(f, k)] = dbread.similar(k, LIB["keymap"][f])
                sim = cache[(f, k)]
                if sim:
                    warn.append(f"{f}: \u00e4hnlich in DB \u00bb{sim}\u00ab")
    song["dup"] = False
    hits = LIB["titles"].get(dbread.norm_title(song.get("title")), [])
    if hits:
        mine = {dbread.name_key(n) for n in split_vals(song.get("composers"))}
        strong = [h for h in hits if not mine or not h["composers"] or (mine & h["composers"])]
        if strong:
            song["dup"] = True
            warn.append("Duplikat in DB: \u00bb" + strong[0]["title"] + "\u00ab")
        else:
            warn.append("Gleicher Titel mit anderem Komponisten in DB")
    if fname and fname.casefold() in LIB["files"]:
        warn.append("Dateiname bereits in DB")
    if song.get("conf") is not None and song["conf"] < 0.7 and not confirmed(song, "title", song.get("title", "")):
        warn.append(f"Unsicher ({song['conf']:.2f})")
    song["warn"] = list(song.get("note", [])) + warn
    # Herkunft in Reihenfolge der Werte fuer die Oberflaeche (Schluessel wie vkey sind dort nicht nachrechenbar)
    src = song.get("src") or {}
    song["srcv"] = {f: [(src.get(f) or {}).get(vkey(f, v), []) for v in field_vals(song, f)] for f in src_fields()}
    return song


def new_song(**kw):
    s = {"title": "", "pages": "", "conf": None, "warn": [], "dup": False, "note": [], "src": {}}
    s.update({f: "" for f in LIST_FIELDS})
    s.update(kw)
    return s


# ---------------------------------------------------------------------- PDF
def parse_pages(s, n):
    out = []
    for part in re.split(r"[,;]", s or ""):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", part)
        if not m:
            raise ValueError(f"Ungueltige Seitenangabe: {part}")
        a, b = int(m[1]), int(m[2] or m[1])
        out.append((max(1, a), min(n, b)))
    return out


def fmt_pages(ranges):
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in ranges)


def pdf_texts(path):
    with pymupdf.open(path) as doc:
        return [p.get_text("text") for p in doc]


def run_ocr(src, dst, cfg):
    cmd = [console_python(), "-m", "ocrmypdf", "-l", cfg["ocr_lang"],
           "--tesseract-pagesegmode", str(cfg["ocr_psm"]), "--force-ocr"]
    if cfg["ocr_pages"]:
        cmd += ["--pages", cfg["ocr_pages"]]
    cmd += [str(src), str(dst)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[-400:])


# ---------------------------------------------------------------- Heuristik
def norm(s):
    return " ".join(re.sub(r"[^\w\s]", " ", (s or "").casefold()).split())


TOC_LINE = re.compile(r"^(?P<t>.*?\w.*?)[\s.\-\u2013\u00b7\u2026_]*?(?P<p>\d{1,3})?\s*$")
COMP_RE = re.compile(r"^(?:Musik|Komponist|Komp\.|Melodie|Melodie und Satz|Text und Melodie|Music)\s*[:\-]?\s*(.+)$", re.I)
ARR_RE = re.compile(r"^(?:Satz|Arr\.|Arrangement|Bearb\.|Bearbeitung|Arranged by)\s*[:\-]?\s*(.+)$", re.I)


def parse_toc(text):
    out = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        m = TOC_LINE.match(line)
        title = (m.group("t") if m else line).strip(" .-\u2013\u00b7\u2026_\t")
        page = int(m.group("p")) if m and m.group("p") else None
        if len(title) >= 2:
            out.append((title, page))
    return out


def best_page_for(title, texts, start=0):
    nt = norm(title)
    best, bp = 0.0, None
    for i in range(start, len(texts)):
        lines = [norm(l) for l in texts[i].splitlines() if l.strip()]
        page_norm = " ".join(lines)
        if nt and nt in page_norm:
            return i, 1.0
        for l in lines[:12]:
            r = difflib.SequenceMatcher(None, nt, l).ratio()
            if r > best:
                best, bp = r, i
    return (bp, best) if best >= 0.8 else (None, best)


def first_title_line(text):
    for l in text.splitlines():
        l = l.strip()
        letters = sum(c.isalpha() for c in l)
        if 3 <= len(l) <= 80 and letters >= 0.6 * len(l):
            return l
    return ""


def guess_people(text):
    comp, arr = [], []
    for l in text.splitlines()[:25]:
        l = l.strip()
        if (m := COMP_RE.match(l)):
            comp.append(m.group(1).strip())
        elif (m := ARR_RE.match(l)):
            arr.append(m.group(1).strip())
    return "|".join(comp), "|".join(arr)


GENERIC_NAME = re.compile(r"^(scan|img|image|bild|dokument|document|doc|noten|file|datei|unbenannt|untitled|neu|new)?[\s_-]*\d*$", re.I)
NOT_TITLE = re.compile(
    r"^(?:©|\(c\)|copyright|www\.|http|seite\b|page\b|partitur\b|score\b|stimme\b)"
    r"|^(?:\d\.\s*)?(?:posaune|trompete|horn|tuba|euphonium|flöte|oboe|klarinette|fagott|violine|bratsche|cello"
    r"|kontrabass|schlagzeug|pauke|bariton|tenorhorn|flügelhorn)\s*[\dIVX]*(?:\s+in\s+\w+)?$", re.I)


def clean_stem(name):
    # Dateiname ohne Endung, Unterstriche als Leerzeichen, ohne fuehrende Nummerierung
    s = re.sub(r"_+", " ", Path(name).stem)
    s = re.sub(r"^\s*(?:\d{1,3}\s*[-.)]\s+|0\d\s+)", "", s)
    s = re.sub(r"\s+", " ", s).strip(" -.")
    return "" if GENERIC_NAME.match(s) else s


def plausible_title(t):
    t = t.strip()
    letters = sum(c.isalpha() for c in t)
    return 3 <= len(t) <= 90 and letters >= 0.6 * len(t) and not NOT_TITLE.match(t)


def name_sim(a, b):
    # Aehnlichkeit 0..1; ignoriert Leerzeichen und prueft bei "A - B" auch die Teile einzeln
    best = 0.0
    for pa in [a] + re.split(r"\s+[-\u2013]\s+", a):
        for pb in [b] + re.split(r"\s+[-\u2013]\s+", b):
            na, nb = norm(pa).replace(" ", ""), norm(pb).replace(" ", "")
            if not na or not nb:
                continue
            r = difflib.SequenceMatcher(None, na, nb).ratio()
            short, long_ = sorted((na, nb), key=len)
            if len(short) >= 4 and short in long_ and len(short) >= 0.4 * len(long_):
                r = max(r, 0.8)
            best = max(best, r)
    return best


def title_candidates(pdfpath, pages=2):
    # Textzeilen der ersten Seiten mit Schriftgroesse; benachbarte gleich grosse Zeilen werden verbunden
    out = []
    try:
        with pymupdf.open(pdfpath) as doc:
            for pno in range(min(pages, doc.page_count)):
                lines = []
                for b in doc[pno].get_text("dict").get("blocks", []):
                    for ln in b.get("lines", []):
                        spans = [sp for sp in ln.get("spans", []) if sp.get("text", "").strip()]
                        if spans:
                            lines.append(("".join(sp["text"] for sp in spans).strip(),
                                          max(sp["size"] for sp in spans), ln["bbox"][1]))
                lines.sort(key=lambda x: x[2])
                cur = None
                for txt, size, y in lines:
                    if cur and abs(cur[1] - size) < 0.8 and 1 <= y - cur[2] < 2.2 * size and len(cur[0]) + len(txt) < 90:
                        cur = (cur[0] + " " + txt, size, y)
                    else:
                        if cur:
                            out.append((*cur, pno))
                        cur = (txt, size, y)
                if cur:
                    out.append((*cur, pno))
    except Exception:  # noqa: BLE001
        pass
    return out


ARR_LABEL = re.compile(r"^(?:satz|arr\.?|arrangement|bearb\.?|bearbeitung|arranged by)\s*[:\-]?\s*(.+)$", re.I)
COMP_LABEL = re.compile(r"^(?:musik|komponist|komp\.?|melodie|composer|music|von)\s*[:\-]?\s*(.+)$", re.I)
SKIP_LABEL = re.compile(r"^(?:text|worte|dichter|lyrics|words)\b", re.I)


def clean_person(t):
    t = re.sub(r"\(.*?\)|\d{4}\s*[-\u2013]\s*\d{4}", "", t).strip(" ,;:-")
    if t.isupper():
        t = t.title()
    return t


def plausible_person(t):
    letters = sum(c.isalpha() for c in t)
    return 3 <= len(t) <= 60 and letters >= 0.7 * len(t) and len(t.split()) <= 6


def people_below_title(pdfpath, anchor):
    # Komponist/Arrangeur: rechtsbuendige Zeilen kurz unterhalb des Titels (anchor = Kandidat aus title_candidates)
    try:
        with pymupdf.open(pdfpath) as doc:
            page = doc[anchor[3]]
            width = page.rect.width
            lines = []
            for b in page.get_text("dict").get("blocks", []):
                for ln in b.get("lines", []):
                    spans = [sp for sp in ln.get("spans", []) if sp.get("text", "").strip()]
                    if spans:
                        x0, y0, x1, y1 = ln["bbox"]
                        lines.append(("".join(sp["text"] for sp in spans).strip(), x0, x1, y0))
    except Exception:  # noqa: BLE001
        return "", ""
    comp, arr, plain = [], [], 0
    near = [ln for ln in lines if 1 <= ln[3] - anchor[2] < max(120, 6 * anchor[1])]
    for txt, x0, x1, y0 in sorted(near, key=lambda ln: ln[3]):
        if x1 < 0.6 * width or (x0 + x1) / 2 < 0.5 * width or name_sim(txt, anchor[0]) >= 0.75:
            continue
        if SKIP_LABEL.match(txt):
            continue
        if (m := ARR_LABEL.match(txt)):
            name, kind = clean_person(m.group(1)), "arr"
        elif (m := COMP_LABEL.match(txt)):
            name, kind = clean_person(m.group(1)), "comp"
        else:
            name, kind = clean_person(txt), "plain"
        if not plausible_person(name):
            continue
        if kind == "plain":
            plain += 1
            if plain > 1 or comp:
                continue
            kind = "comp"
        (arr if kind == "arr" else comp).append(name)
    return "|".join(comp), "|".join(arr)


def single_song_guess(item, texts, n):
    # Titel aus Dateiname, bestaetigt oder ersetzt durch passende Zeile im PDF-Text
    fname = clean_stem(item["name"])
    cands = [c for c in title_candidates(item.get("textpdf") or item["path"]) if plausible_title(c[0])]
    comp, arr = guess_people("\n".join(texts[:2])) if texts else ("", "")
    best, bsim = "", 0.0
    for c in cands:
        s = name_sim(c[0], fname) if fname else 0.0
        if s > bsim:
            best, bsim = c[0], s
    first_page = min((c[3] for c in cands), default=0)
    firsts = [c for c in cands if c[3] == first_page]
    biggest = max(firsts, key=lambda c: c[1])[0] if firsts else ""
    note = []
    tx = "PDF-Text (OCR)" if item.get("textpdf") else "PDF-Text"
    if best and bsim >= 0.75:
        title, conf = best, 0.85
        tsrc = [("TX", tx + ": Zeile passt zum Dateinamen"), ("DN", "Dateiname")]
    elif fname:
        title, conf = fname, 0.55
        alt = f"; groesste Schrift im PDF: \u00bb{biggest}\u00ab" if biggest and name_sim(biggest, fname) < 0.75 else ""
        note.append("Titel aus Dateiname" + alt)
        tsrc = [("DN", "Dateiname")]
    elif biggest:
        title, conf = biggest, 0.4
        note.append("Titel aus der groessten Schrift")
        tsrc = [("TX", tx + ": gr\u00f6\u00dfte Schrift")]
    else:
        title, conf = (first_title_line(texts[0]) if texts else ""), 0.2
        tsrc = [("TX", tx + ": erste Textzeile")]
    pos_text = best if best and bsim >= 0.75 else biggest
    pos = next((c for c in cands if c[0] == pos_text), None)
    pdet = {"composers": tx + ": Muster im Text", "artists": tx + ": Muster im Text"}
    if pos and not (comp and arr):
        pc, pa = people_below_title(item.get("textpdf") or item["path"], pos)
        if pc and not comp:
            comp = pc
            note.append("Komponist aus der Position unter dem Titel")
            pdet["composers"] = tx + ": Position unter dem Titel"
        if pa and not arr:
            arr = pa
            note.append("Arrangeur aus der Position unter dem Titel")
            pdet["artists"] = tx + ": Position unter dem Titel"
    song = new_song(title=title, pages=f"1-{n}" if n else "", composers=comp, artists=arr, conf=conf)
    song["note"] = note
    for code, det in tsrc:
        tag(song, "title", code, det)
    tag(song, "pages", "ABL", "ganze PDF")
    for f, det in pdet.items():
        tag(song, f, "TX", det)
    return song


def heuristic(item, texts):
    n = len(texts)
    toc = parse_toc(item["ctx"].get("toc", ""))
    multi_files = len(STATE["items"]) > 1
    if multi_files:  # Seitenzahlen des gemeinsamen Verzeichnisses passen nur zu genau einer PDF
        toc = [(t, None) for t, _ in toc]
    off = int(item["ctx"].get("offset") or 0)
    album = clean_stem(item["name"])
    songs = []
    with_pages = [t for t in toc if t[1] is not None]
    if len(with_pages) >= 2:
        starts = sorted((max(1, min(n, p + off)), t) for t, p in with_pages)
        for i, (a, t) in enumerate(starts):
            b = starts[i + 1][0] - 1 if i + 1 < len(starts) else n
            pi, r = best_page_for(t, texts[a - 1:a])
            s = new_song(title=t, pages=fmt_pages([(a, max(a, b))]), albums=album,
                         conf=0.9 if pi is not None else 0.6)
            tag(s, "title", "IV", "Inhaltsverzeichnis")
            tag(s, "pages", "IV", "Seitenzahl im Inhaltsverzeichnis")
            if pi is not None:
                tag(s, "title", "TX", "Titel auf der Seite gefunden")
                tag(s, "pages", "TX", "Titel auf der Seite gefunden")
            tag(s, "albums", "ABL", "Dateiname")
            songs.append(s)
    elif len(toc) >= 2:
        pos, found = 0, []
        for t, _ in toc:
            pi, r = best_page_for(t, texts, pos)
            found.append((t, pi, r))
            if pi is not None:
                pos = pi
        valid = [i for i, f in enumerate(found) if f[1] is not None]
        for k, i in enumerate(valid):
            t, pi, r = found[i]
            start = pi + 1
            end = found[valid[k + 1]][1] if k + 1 < len(valid) else n
            s = new_song(title=t, pages=fmt_pages([(start, max(start, end))]), albums=album, conf=round(r, 2))
            tag(s, "title", "IV", "Inhaltsverzeichnis")
            tag(s, "pages", "TX", "Titel im Text gefunden")
            tag(s, "albums", "ABL", "Dateiname")
            songs.append(s)
        for t, pi, r in found:
            if pi is None and not multi_files:
                s = new_song(title=t, conf=0.3)
                tag(s, "title", "IV", "Inhaltsverzeichnis, im Text nicht gefunden")
                songs.append(s)
    if not songs:
        songs = [single_song_guess(item, texts, n)]
    return songs


# ----------------------------------------------------------------------- KI
def extract_json(txt):
    a, b = txt.find("{"), txt.rfind("}")
    if a < 0 or b < a:
        raise ValueError("kein JSON in der Antwort")
    return json.loads(txt[a:b + 1])


def ai_extract(item, texts, mode):
    cmd = shutil.which(SETTINGS["claude_cmd"])
    if not cmd:
        return None
    pages = "\n".join(f"--- Seite {i + 1} ---\n{t[:1500]}" for i, t in enumerate(texts))[:60000]
    known = ", ".join(n for n, _ in LIB["lists"]["composers"][:300])
    ctx = item["ctx"]
    hint = {"single": "Die PDF enthaelt genau EIN Stueck (ggf. mehrere Saetze).",
            "multi": "Die PDF enthaelt MEHRERE Stuecke.", "auto": "Bestimme selbst, ob ein oder mehrere Stuecke enthalten sind."}[mode]
    prompt = f"""Du extrahierst Metadaten aus OCR-Text von Noten-PDFs (Posaunenchor, Orchester u.a.).
Antworte NUR mit JSON: {{"songs":[{{"title":"","pages":"1-3","composers":"Vorname Nachname|...","artists":"Arrangeur","genres":"","keys":"","signatures":"","custom":"","tempos":"","confidence":0.0}}]}}
Regeln: Namen als "Vorname Nachname", mehrere Werte mit |. Nichts erfinden, unbekannte Felder leer lassen.
Arrangeure (artists) nur eintragen, wenn sie im OCR-Text ausdruecklich als Arrangeur genannt sind (z. B. "Satz", "Arr.", "Bearb."). Der Komponist gehoert nie in artists. Metadaten bereits vorhandener PDFs sind kein Teil des Textes und werden nicht verwendet.
Seiten sind PDF-Seiten (1 = erste). Konfidenz 0-1. {hint}
Dateiname: {item['name']}  Seitenzahl: {item['npages']}
Hinweis: Bei einer PDF mit einem Stueck steckt im Dateinamen oft der Titel, bei mehreren Stuecken meist der Heftname (Feld albums).
Zusatzinfos: {ctx.get('note', '')}
Seitenverschiebung (Druckseite 1 = PDF-Seite {int(ctx.get('offset') or 0) + 1})
Inhaltsverzeichnis:
{ctx.get('toc', '')}
Bereits in der Datenbank vorhandene Komponisten (Schreibweise beachten): {known}
OCR-Text:
{pages}"""
    # Ohne Werkzeuge (--tools ""), ohne MCP-Server (--strict-mcp-config ohne --mcp-config),
    # ohne gespeicherte Sitzung: die KI wertet nur den uebergebenen Text aus.
    args = [cmd, "-p", "--output-format", "json", "--tools", "", "--strict-mcp-config", "--no-session-persistence"]
    r = subprocess.run(args, input=prompt, capture_output=True, creationflags=NO_WINDOW,
                       text=True, encoding="utf-8", errors="replace", timeout=int(SETTINGS["ai_timeout"]))
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[-300:])
    try:
        outer = json.loads(r.stdout)
        body = outer.get("result", r.stdout) if isinstance(outer, dict) else r.stdout
    except ValueError:
        body = r.stdout
    data = extract_json(body if isinstance(body, str) else json.dumps(body))
    out = []
    for s in data.get("songs", []):
        try:  # 0 ist eine gueltige Konfidenz und darf nicht zu 0.5 werden
            conf = min(1.0, max(0.0, float(s.get("confidence"))))
        except (TypeError, ValueError):
            conf = 0.5
        song = new_song(title=str(s.get("title", "")).strip(), pages=str(s.get("pages", "")).strip(), conf=conf)
        for f in LIST_FIELDS:
            if f in s and s[f]:
                song[f] = "|".join(map(str, s[f])) if isinstance(s[f], list) else str(s[f])
        tag_song(song, "KI", f"Claude, Konfidenz {conf:.2f}")
        out.append(song)
    return out or None


# ---------------------------------------------------------------- Verarbeitung
ARR_CTX = re.compile(r"\b(?:bearb(?:\.|eitung|eitet)?|arr(?:\.|angement|anged|angiert)?|satz|transcri\w*|instrumentation|setting|harm(?:\.|onisation)?)\b", re.I)


def _name_in(line, name):
    words = norm(line).split()
    toks = [t for t in norm(name).split() if len(t) >= 3]
    return bool(toks) and bool(difflib.get_close_matches(toks[-1], words, n=1, cutoff=0.85))


def arranger_in_text(name, texts):
    # Arrangeure zaehlen nur, wenn sie im OCR-Text direkt hinter/unter einem Arrangeur-Stichwort stehen
    for t in texts:
        lines = [ln for ln in t.splitlines() if ln.strip()]
        for i, ln in enumerate(lines):
            m = ARR_CTX.search(ln)
            if not m:
                continue
            nxt = lines[i + 1] if i + 1 < len(lines) else ""
            if _name_in(ln[m.end():m.end() + 90], name) or _name_in(nxt, name):
                return True
    return False


def filter_arrangers(song, texts):
    keep, dropped = [], []
    for n in split_vals(song.get("artists")):
        (keep if arranger_in_text(flip_name(n), texts) else dropped).append(n)
    if dropped:
        song["artists"] = join_vals(keep)
        song.setdefault("note", []).append("Arrangeur nicht im OCR-Text belegt, entfernt: " + ", ".join(dropped))


def collapse_single(songs, item, n):
    s = songs[0]
    s["pages"] = f"1-{n}" if n else ""
    s.get("src", {}).pop("pages", None)
    tag(s, "pages", "ABL", "ganze PDF")
    for extra in songs[1:]:
        s["composers"] = join_vals(split_vals(s["composers"]) + split_vals(extra["composers"]))
        merge_src(s, {"src": {"composers": (extra.get("src") or {}).get("composers", {})}})
    return [s]


def enrich_blechwiki(item, songs):
    """Ergaenzt Besetzung (und fehlende Komponisten) aus BlechWiki. Ueberschreibt nichts.

    Heft fuer den Abgleich: Feld Alben des Songs, sonst der Hinweis aus den Zusatzinfos.
    Liefert eine Kurzinfo fuer item["how"] oder "" (abgeschaltet).
    """
    if not SETTINGS.get("use_blechwiki", True):
        return ""
    found = 0
    for s in songs:
        books = split_vals(s.get("albums")) or [item["ctx"].get("note", "").strip()]
        try:
            r = blechwiki.lookup(s["title"], books[0], split_vals(s.get("composers")))
        except blechwiki.Offline:
            return "BlechWiki nicht erreichbar"
        except Exception as e:  # noqa: BLE001
            return f"BlechWiki-Fehler: {str(e)[:80]}"
        note, m = s.setdefault("note", []), r["match"]
        if m:
            found += 1
            info = f"BlechWiki: {m['book']}, Nr. {m['nr']}"
            det = f"BlechWiki: {m['book']}, Nr. {m['nr']}"
            tag(s, "title", "BW", det)
            if m["scoring"]:
                info += f", Besetzung {m['scoring']}"
                if not s.get("custom"):
                    s["custom"] = m["scoring"]
                tag(s, "custom", "BW", det, [m["scoring"]])
            if m["key"]:
                info += f", Vorzeichen {m['key']}"
            if m["composers"] and not s.get("composers"):
                s["composers"] = join_vals(m["composers"])
                info += ", Komponisten übernommen"
            tag(s, "composers", "BW", det, m["composers"] or [])
            note.append(info)
        elif r["candidates"]:
            sc = sorted({c["scoring"] for c in r["candidates"] if c["scoring"]})
            txt = f"BlechWiki: {len(r['candidates'])} Sätze, nicht eindeutig (Heft als Album oder Hinweis angeben)"
            if sc:
                txt += "; Besetzungen: " + ", ".join(sc[:6]) + (" …" if len(sc) > 6 else "")
            note.append(txt)
        elif r["note"]:
            note.append("BlechWiki: " + r["note"])
    return f"BlechWiki {found}/{len(songs)}"


def guess_book(item):
    """Bestes BlechWiki-Heft zum Dateinamen: (Kennung, Name, Aehnlichkeit) oder None.

    Hefte mit Umlaut in der Kennung liefert BlechWiki nicht aus; sie werden uebergangen.
    """
    stem = clean_stem(item["name"])
    if not stem:
        return None
    cands = [(blechwiki.sim(name, stem), bid, name) for bid, name in blechwiki.search_books(stem)
             if not blechwiki.UMLAUT.search(bid)]
    if not cands:
        return None
    s, bid, name = max(cands)
    return bid, name, s


def _nr(e):
    m = re.match(r"\d+", e.get("nr") or "")
    return int(m.group()) if m else None


def heft_songs(item, texts):
    """Modus "ganzes Heft": Stuecke aus der BlechWiki-Inhaltsliste den PDF-Seiten zuordnen.

    1. Jeder Titel wird der Reihe nach im Text gesucht (best_page_for, Reihenfolge erzwungen).
    2. Passen die Heftnummern der gefundenen Stuecke ueberwiegend mit gleicher Verschiebung zu den
       Seiten, bekommen nicht gefundene Stuecke ihre Seite aus der Nummer.
    3. Ein Stueck reicht bis vor den naechsten Beginn. Nicht zuordenbare Stuecke stehen in item["info"].
    """
    n = len(texts)
    if not item.get("book"):
        g = guess_book(item)
        if not g or g[2] < 0.6:
            raise ValueError("kein passendes Heft gefunden, bitte Heft ausw\u00e4hlen")
        item["book"], item["book_name"] = g[0], g[1]
    got = blechwiki.book_entries(item["book"])
    if not got:
        raise ValueError("Heft in BlechWiki nicht abrufbar")
    name, entries = got
    item["book_name"] = name
    entries = sorted(entries, key=lambda e: (_nr(e) is None, _nr(e) or 0))
    placed, pos = [], 0
    for e in entries:
        pi, _r = best_page_for(e["title"], texts, pos)
        if pi is not None:
            pos = pi
        placed.append((e, pi))
    diffs = {}
    for e, pi in placed:
        if pi is not None and _nr(e) is not None:
            d = pi + 1 - _nr(e)
            diffs[d] = diffs.get(d, 0) + 1
    found = sum(1 for _, pi in placed if pi is not None)
    shift = None
    if diffs:
        d, c = max(diffs.items(), key=lambda kv: kv[1])
        if c >= max(2, found // 2):
            shift = d
    if shift is not None:
        # Gleiche Titel (mehrere Saetze) findet die Textsuche auf derselben Seite: steht der Titel auf der
        # Seite, die zur Nummer gehoert, gilt diese.
        # Liegt ein Satz auf derselben Seite wie ein frueherer mit gleichem Titel, gilt ebenfalls die Nummer.
        seen = set()
        for i, (e, pi) in enumerate(placed):
            q = _nr(e) + shift - 1 if _nr(e) is not None else None
            if q is not None and 0 <= q < n and pi != q:
                if best_page_for(e["title"], texts[q:q + 1])[0] is not None:
                    pi = q
                elif (norm(e["title"]), pi) in seen:
                    e, pi = dict(e, derived=True), q
                placed[i] = (e, pi)
            seen.add((norm(e["title"]), pi))
    songs, missing = [], []
    for e, pi in placed:
        note = [f"BlechWiki: {name}, Nr. {e['nr']}" + (f", Vorzeichen {e['key']}" if e["key"] else "")]
        conf = 0.6 if e.get("derived") else 0.9
        if e.get("derived"):
            note.append("Seite aus der Nummer im Heft abgeleitet")
        if pi is None and shift is not None and _nr(e) is not None and 1 <= _nr(e) + shift <= n:
            pi, conf = _nr(e) + shift - 1, 0.6
            note.append("Seite aus der Nummer im Heft abgeleitet")
        if pi is None:
            missing.append(e["title"])
            continue
        s = new_song(title=e["title"], composers=join_vals(e["composers"]), custom=e["scoring"],
                     albums=name, conf=conf, note=note)
        det = f"BlechWiki: {name}, Nr. {e['nr']}"
        tag_song(s, "BW", det, ["title", "composers", "custom", "albums"])
        derived = any("abgeleitet" in x for x in note)
        if not derived:
            tag(s, "title", "TX", "Titel im PDF-Text gefunden")
        s["_pagesrc"] = ("ABL", "aus der Nummer im Heft") if derived else ("TX", "Titel im PDF-Text gefunden")
        songs.append((pi, s))
    if not songs:
        raise ValueError(f"keine Titel aus \u00bb{name}\u00ab im PDF-Text gefunden")
    songs.sort(key=lambda x: x[0])
    starts = [pi for pi, _ in songs]
    for k, (pi, s) in enumerate(songs):
        nxt = next((q for q in starts[k + 1:] if q > pi), None)
        end = nxt if nxt is not None else n
        s["pages"] = fmt_pages([(pi + 1, max(pi + 1, end))])
        tag(s, "pages", *s.pop("_pagesrc"))
    info = f"Heft \u00bb{name}\u00ab: {len(songs)} von {len(entries)} St\u00fccken zugeordnet"
    if shift is not None:
        info += f" (Seite = Nr. {shift:+d})" if shift else " (Seite = Nr.)"
    if missing:
        info += "; nicht gefunden: " + ", ".join(missing[:8]) + (" \u2026" if len(missing) > 8 else "")
    item["info"] = info
    return [s for _, s in songs]


def song_mode(item):
    """Songerkennung pro PDF, abgeleitet aus dem Fall des Laufs: "single", "book" oder "multi"."""
    if STATE.get("mode") == "multi":
        use_book = SETTINGS.get("use_blechwiki", True) and item.get("book") != NO_BOOK
        return "book" if use_book else "multi"
    return "single"


def heft_hint(item):
    # Fall "einzelne PDFs": viele Seiten und Dateiname passt zu einem BlechWiki-Heft -> Hinweis
    if not SETTINGS.get("use_blechwiki", True) or item["npages"] < 6:
        return
    try:
        g = guess_book(item)
    except Exception:  # noqa: BLE001
        return
    if g and g[2] >= 0.8:
        item["info"] = (f"Sieht aus wie das Heft \u00bb{g[1]}\u00ab aus BlechWiki. "
                        "F\u00fcr alle St\u00fccke des Hefts den Fall \u00bbEine PDF mit mehreren Songs\u00ab w\u00e4hlen.")


def analyze(item):
    texts = TEXTS.get(item["id"], [])
    n = item["npages"]
    mode = item["mode"] = song_mode(item)
    item["info"] = ""
    songs, how = None, "Heuristik"
    if mode == "book":
        try:
            songs, how = heft_songs(item, texts), "Heft (BlechWiki)"
        except blechwiki.Offline:
            how = "Heuristik (BlechWiki nicht erreichbar)"
        except Exception as e:  # noqa: BLE001
            how = f"Heuristik (Heft: {str(e)[:120]})"
    if songs is None and SETTINGS["use_ai"]:
        try:
            songs = ai_extract(item, texts, "multi" if mode == "book" else mode)
            how = "KI" if songs else (how if how != "Heuristik" else "Heuristik (claude fehlt)")
        except Exception as e:  # noqa: BLE001
            how = f"Heuristik (KI-Fehler: {str(e)[:120]})"
            songs = None
    if not songs:
        songs = heuristic(item, texts)
    if mode != "book" or how != "Heft (BlechWiki)":
        for s in songs:
            filter_arrangers(s, texts)
        if mode == "single" and len(songs) > 1:
            songs = collapse_single(songs, item, n)
        bw = enrich_blechwiki(item, songs)
        if bw:
            how += " \u00b7 " + bw
        if mode == "single" and STATE.get("mode") == "each":
            heft_hint(item)
    for s in songs:
        if not s["pages"] and len(songs) == 1:
            s["pages"] = f"1-{n}"
            tag(s, "pages", "ABL", "ganze PDF")
        prof = load_profiles().get(STATE.get("profile") or "")
        if prof:  # fuer den Lauf vorgewaehltes Profil
            apply_profile_song(s, STATE["profile"], prof)
        sync_src(s, "TX", "PDF-Text")
        check_song(s, item["name"] if len(songs) == 1 else "")
    item["songs"] = songs
    item["how"] = how
    item["detected"] = "mehrere" if len(songs) > 1 else "ein Song"


def process(item):
    iid = item["id"]
    try:
        item["status"] = "ocr"
        bump()
        texts = pdf_texts(item["path"])
        chars = sum(len(t.strip()) for t in texts) / max(1, len(texts))
        mode = SETTINGS["ocr_mode"]
        if mode == "always" or (mode == "auto" and chars < 40):
            dst = OCRDIR / f"{iid}.pdf"
            try:
                run_ocr(item["path"], dst, SETTINGS)
                texts = pdf_texts(dst)
                item["textpdf"] = str(dst)
                item["ocr"] = "OCR durchgefuehrt"
            except Exception as e:  # noqa: BLE001
                item["ocr"] = f"OCR fehlgeschlagen: {str(e)[:150]}"
        else:
            item["ocr"] = "Text vorhanden, kein OCR"
        TEXTS[iid] = texts
        item["status"] = "analyse"
        bump()
        analyze(item)
        item["status"] = "bereit"
    except Exception as e:  # noqa: BLE001
        item["status"] = "fehler"
        item["msg"] = str(e)[:300]
        if not item["songs"]:
            item["songs"] = [new_song(title=Path(item["name"]).stem, pages=f"1-{item['npages']}")]
    bump()


def find_item(iid):
    for it in STATE["items"]:
        if it["id"] == iid:
            return it
    raise HTTPException(404, "Eintrag nicht gefunden")


# --------------------------------------------------------------------- Export
WIN_RESERVED = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {f"{p}{c}" for p in ("COM", "LPT") for c in "123456789\u00b9\u00b2\u00b3"}


def safe_name(s, maxlen=120):
    """Macht aus einem Vorschlag einen gueltigen Windows-Dateinamen (ohne Endung)."""
    s = str(s or "")
    s = re.sub(r"[\x00-\x1f\x7f]+", " ", s)                 # Steuerzeichen (Zeilenumbrueche, Tabs)
    s = re.sub(r'"([^"]*)"', "\u201e\\1\u201c", s)                 # "Titel" -> „Titel“
    s = s.replace('"', "'")                                 # einzelne " -> '
    s = re.sub(r"\s*:\s*", " - ", s)                         # Doppelpunkt -> Gedankenstrich
    s = re.sub(r"\s*[/\\|]+\s*", " - ", s)                    # Trenner -> Gedankenstrich
    s = re.sub(r"[<>?*]+", "", s)                           # sonst nicht erlaubt
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"(\s*-\s*){2,}", " - ", s).strip(" -")
    if len(s) > maxlen:
        s = s[:maxlen]
    s = s.rstrip(" .").lstrip(" ") or "song"
    if s.split(".")[0].strip().upper() in WIN_RESERVED:
        s = "_" + s                                         # CON, NUL, COM1 ... sind unter Windows gesperrt
    if SETTINGS.get("filename_underscores"):
        s = re.sub(r"\s+", "_", s)
    return s


def unique_stem(outdir, stem):
    cand, i = stem, 2
    while (outdir / f"{cand}.pdf").exists() or (outdir / f"{cand}.csv").exists():
        cand = f"{stem}_{i}"
        i += 1
    return cand


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=SETTINGS["csv_delimiter"], quoting=csv.QUOTE_MINIMAL)
        w.writerow(CSV_COLUMNS)
        for r in rows:
            w.writerow([r.get(c, "") for c in CSV_COLUMNS])


def song_row(s, shift=0, n=None):
    row = {c: s.get(c, "") for c in CSV_COLUMNS}
    if shift:
        row["pages"] = fmt_pages([(a + shift, b + shift) for a, b in parse_pages(s["pages"], 10**6)])
    return row


def validate_run():
    errs = []
    if STATE.get("mode") == "onesong":  # nur der zusammengefasste Song wird geschrieben
        return [] if combined_song()["title"].strip() else ["Der Song hat keinen Titel"]
    for it in STATE["items"]:
        for i, s in enumerate(it["songs"], 1):
            if not s["title"].strip():
                errs.append(f"{it['name']}: Song {i} ohne Titel")
            try:
                if not parse_pages(s["pages"], it["npages"]):
                    errs.append(f"{it['name']}: Song {i} ohne Seiten")
            except ValueError as e:
                errs.append(f"{it['name']}: Song {i}: {e}")
    return errs


def export_src(it):
    # OCR-Version, falls vorhanden und gewuenscht, sonst das Original
    p = it.get("textpdf")
    if SETTINGS.get("ocr_output", True) and p and os.path.exists(p):
        return p
    return it["path"]


def covers_all(it, s):
    try:
        ranges = parse_pages(s["pages"], it["npages"])
    except ValueError:
        return False
    return {p for a, b in ranges for p in range(a, b + 1)} >= set(range(1, it["npages"] + 1))


def output_mode(it):
    # "meta": Metadaten in die PDF schreiben (genau ein Song, alle Seiten); sonst PDF + CSV
    if SETTINGS.get("embed_single", True) and len(it["songs"]) == 1 and covers_all(it, it["songs"][0]):
        return "meta"
    return "csv"


def write_pdf_meta(src, dst, s):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, NameObject
    from xml.sax.saxutils import escape
    sep = SETTINGS.get("pdf_multi_sep", ", ")

    def j(f):
        return sep.join(split_vals(s.get(f)))

    std = {"Title": s["title"].strip(), "Author": j("composers"), "Subject": j("genres"), "Keywords": j("keywords")}
    custom = {"Artist": j("artists"), "Album": j("albums"), "Key": j("keys"), "Signature": j("signatures"),
              "Custom": s.get("custom", ""), "Collection": j("collections"), "Setlist": j("setlists"),
              "CustomGroup": j("customgroups"), "Tempo": j("tempos"), "SourceType": j("sourcetypes")}
    w = PdfWriter(clone_from=str(src))
    meta = {"/" + k: v for k, v in std.items()}  # Standardfelder immer setzen, damit Altwerte verschwinden
    meta.update({"/" + k: v for k, v in custom.items() if v})
    w.add_metadata(meta)
    if SETTINGS.get("pdf_meta_xmp", True):
        # MobileSheets liest das XMP-Paket als Latin-1 statt UTF-8 ("BlÃ¤serkreis"). Nicht-ASCII-Zeichen daher
        # als XML-Zeichenreferenzen (&#228;) schreiben: das Paket ist reines ASCII und unter jeder Kodierung gleich.
        def xml(v):
            return escape(v).encode("ascii", "xmlcharrefreplace").decode("ascii")
        fields = "".join(f"<pdfx:{k}>{xml(v)}</pdfx:{k}>" for k, v in custom.items() if v)
        title = xml(std["Title"])
        packet = ('<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>'
                  '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
                  '<rdf:Description rdf:about="" xmlns:pdfx="http://ns.adobe.com/pdfx/1.3/" '
                  'xmlns:dc="http://purl.org/dc/elements/1.1/">'
                  f'<dc:title><rdf:Alt><rdf:li xml:lang="x-default">{title}</rdf:li></rdf:Alt></dc:title>'
                  f'{fields}</rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="w"?>').encode("utf-8")
        st = DecodedStreamObject()
        st.set_data(packet)
        st[NameObject("/Type")] = NameObject("/Metadata")
        st[NameObject("/Subtype")] = NameObject("/XML")
        w._root_object[NameObject("/Metadata")] = w._add_object(st)
    with open(dst, "wb") as f:
        w.write(f)
    from pypdf import PdfReader
    got = PdfReader(str(dst)).metadata or {}
    if str(got.get("/Title", "")) != std["Title"]:
        raise RuntimeError("Titel nach dem Schreiben nicht lesbar")


COMBINED_KEYS = ["title"] + LIST_FIELDS


def combined_song():
    # Modus "Ein Song aus mehreren PDFs": Basis ist der erste Song der ersten Datei, Listenwerte aller Dateien
    # werden ergaenzt. Hat der Nutzer den Song angepasst (combined_edit), gilt seine Fassung.
    edit = STATE.get("combined_edit")
    if edit is not None:
        out = new_song(**{k: edit.get(k, "") for k in COMBINED_KEYS})
        out["src"] = copy.deepcopy(edit.get("src") or {})
        out["edited"] = True
    else:
        songs = [s for it in STATE["items"] for s in it["songs"]]
        base = songs[0] if songs else new_song()
        out = new_song(title=base["title"], conf=base.get("conf"), edited=False)
        for f in LIST_FIELDS:
            vals = [v for s in songs for v in split_vals(s.get(f))]
            if f in ("composers", "artists", "setlists", "collections", "customgroups", "sourcetypes", "genres", "keywords"):
                out[f] = join_vals(vals)
            else:
                out[f] = base.get(f, "") or (vals[0] if vals else "")
        for s in songs:
            merge_src(out, {"src": {f: d for f, d in (s.get("src") or {}).items() if f != "pages"}})
    out["pages"] = "1-%d" % sum(it["npages"] for it in STATE["items"])
    tag(out, "pages", "ABL", "alle PDFs zusammen")
    sync_src(out, "HAND", "von Hand")
    return check_song(out, "")


def do_export():
    out = Path(SETTINGS["output_dir"])
    out.mkdir(parents=True, exist_ok=True)
    written = []
    items = STATE["items"]
    if STATE["merge"]:
        stem = unique_stem(out, safe_name(STATE["merge_name"] or (combined_song()["title"] if STATE.get("mode") == "onesong" else Path(items[0]["name"]).stem + "_zusammen")))
        merged, rows, shift = pymupdf.open(), [], 0
        for it in items:
            with pymupdf.open(export_src(it)) as src:
                merged.insert_pdf(src)
            rows += [song_row(s, shift) for s in it["songs"]]
            shift += it["npages"]
        merged.save(out / f"{stem}.pdf")
        merged.close()
        if STATE.get("mode") == "onesong":
            song = combined_song()
            final = out / f"{stem}.pdf"
            tmp_in = out / f"{stem}.__tmp.pdf"
            if SETTINGS.get("embed_single", True):
                try:
                    final.replace(tmp_in)
                    write_pdf_meta(tmp_in, final, song)
                    tmp_in.unlink()
                    written.append(f"{stem}.pdf (ein Song aus {len(items)} PDFs, Metadaten eingebettet)")
                    return written
                except Exception as e:  # noqa: BLE001
                    if tmp_in.exists():
                        tmp_in.replace(final)
                    written.append(f"Hinweis: Metadaten fuer {stem} NICHT geschrieben ({type(e).__name__}: {e}); stattdessen PDF + CSV")
            rows = [song_row(song)]
        write_csv(out / f"{stem}.csv", rows)
        written += [f"{stem}.pdf", f"{stem}.csv"]
    else:
        for it in items:
            stem = unique_stem(out, safe_name(Path(it["name"]).stem))
            if output_mode(it) == "meta":
                try:
                    write_pdf_meta(export_src(it), out / f"{stem}.pdf", it["songs"][0])
                    written.append(f"{stem}.pdf (Metadaten eingebettet)")
                    continue
                except Exception as e:  # noqa: BLE001
                    hint = " - Paket fehlt: pip install pypdf" if isinstance(e, ImportError) else ""
                    written.append(f"Hinweis: Metadaten fuer {stem} NICHT geschrieben ({type(e).__name__}: {e}){hint}; stattdessen PDF + CSV")
            shutil.copy2(export_src(it), out / f"{stem}.pdf")
            write_csv(out / f"{stem}.csv", [song_row(s) for s in it["songs"]])
            written += [f"{stem}.pdf", f"{stem}.csv"]
    return written


# ------------------------------------------------------------------------ API
@asynccontextmanager
async def lifespan(_app):
    startup_db()
    yield


app = FastAPI(title="ms_import", lifespan=lifespan)


@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html")


@app.get("/favicon.ico")
def favicon():
    return FileResponse(BASE / "static" / "icon.png", media_type="image/png")


@app.get("/api/ping")
def ping():
    # Erkennungszeichen fuer launcher.pyw (laeuft auf dem Port wirklich ms_import?)
    return {"app": "ms_import"}


def public_item(it):
    return {k: v for k, v in it.items() if k not in ("path", "ctx", "textpdf")}


@app.get("/api/state")
def state():
    # deepcopy unter der Sperre: FastAPI serialisiert erst nach dem return, also ausserhalb von LOCK
    with LOCK:
        return copy.deepcopy({**{k: STATE[k] for k in ("ver", "libver", "merge", "merge_name", "mode", "profile", "db", "done")},
                "items": [{**public_item(i), "out": "csv" if STATE["merge"] else output_mode(i)} for i in STATE["items"]],
                "settings": SETTINGS, "lib_msg": LIB["msg"], "lib_source": LIB["source"], "ctx": STATE["ctx"],
                "combined": combined_song() if STATE.get("mode") == "onesong" and STATE["items"] else None,
                "tools": {"claude": bool(shutil.which(SETTINGS["claude_cmd"])),
                          "pypdf": __import__("importlib.util").util.find_spec("pypdf") is not None,
                          "tesseract": bool(shutil.which("tesseract")) or any(os.path.exists(p) for p in (
                              r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                              r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe")),
                          "ghostscript": bool(shutil.which("gswin64c") or shutil.which("gs"))},
                "profiles": load_profiles(), "fields": LIST_FIELDS})


@app.get("/api/combined")
def combined():
    with LOCK:
        return copy.deepcopy(combined_song()) if STATE["items"] else None


@app.put("/api/combined")
def put_combined(body: dict):
    # Speichert die Anpassung des zusammengefassten Songs. Kein bump(), damit laufende Eingaben bleiben.
    s = body.get("song") or {}
    with LOCK:
        edit = {k: str(s.get(k) or "") for k in COMBINED_KEYS}
        edit["src"] = s.get("src") if isinstance(s.get("src"), dict) else {}
        STATE["combined_edit"] = edit
        c = combined_song()
        edit["src"] = c["src"]  # neue Werte bleiben als "von Hand" vermerkt
    return {"warn": c["warn"], "dup": c["dup"], "title": c["title"], "src": c["src"], "srcv": c["srcv"]}


@app.delete("/api/combined")
def reset_combined():
    # Verwirft die Anpassung; der Song wird wieder aus den Dateien berechnet
    STATE["combined_edit"] = None
    bump()
    return {"ok": True}


@app.get("/api/blechwiki/books")
def bw_books(q: str = ""):
    # Heftsuche fuer den Modus "ganzes Heft"; ok=False: Kennung mit Umlaut, von BlechWiki nicht abrufbar
    try:
        res = blechwiki.search_books(q)
    except blechwiki.Offline:
        raise HTTPException(503, "BlechWiki nicht erreichbar")
    return [{"id": b, "name": n, "ok": not blechwiki.UMLAUT.search(b)} for b, n in res[:50]]


@app.get("/api/lib")
def lib():
    return {f: [n for n, _ in v] for f, v in LIB["lists"].items()}


@app.post("/api/settings")
def set_settings(body: dict):
    for k, v in body.items():
        if k in DEFAULTS:
            SETTINGS[k] = v
    save_settings()
    bump()
    warn = []
    for k, t in (("output_dir", "Ausgabeordner"), ("localstate_dir", "LocalState-Ordner")):
        if SETTINGS.get(k) and not os.path.isdir(SETTINGS[k]):
            warn.append(f"{t} existiert nicht: {SETTINGS[k]}")
    if SETTINGS.get("lib_csv") and not os.path.isfile(SETTINGS["lib_csv"]):
        warn.append(f"Bibliotheks-CSV nicht gefunden: {SETTINGS['lib_csv']}")
    return {"ok": True, "warn": warn}


@app.post("/api/db/scan")
def db_scan():
    scan_dbs()
    bump()
    return {"dbs": STATE["db"]["dbs"]}


@app.post("/api/db/select")
def db_select(body: dict):
    SETTINGS["last_db"] = body.get("path") or ""
    save_settings()
    load_db(body.get("path") or "")
    return {"ok": True}


@app.post("/api/upload")
async def upload(files: list[UploadFile] = File(...)):
    # Erst alle Eintraege anlegen, dann verarbeiten: heuristic() prueft len(STATE["items"]),
    # um zu erkennen, ob mehrere PDFs im Lauf sind.
    if STATE.get("mode") not in RUN_MODES:
        raise HTTPException(400, "Bitte zuerst oben den Fall w\u00e4hlen")
    pdfs = [f for f in files if f.filename.lower().endswith(".pdf")]
    if STATE["mode"] == "multi" and (len(pdfs) > 1 or STATE["items"]):
        raise HTTPException(400, "Im Fall \u00bbEine PDF mit mehreren Songs\u00ab geht genau eine PDF")
    new = []
    for f in pdfs:
        iid = uuid.uuid4().hex[:8]
        dst = UPLOADS / f"{iid}_{safe_name(Path(f.filename).stem, 80)}.pdf"
        dst.write_bytes(await f.read())
        try:
            with pymupdf.open(dst) as d:
                n = d.page_count
        except Exception:  # noqa: BLE001
            dst.unlink(missing_ok=True)
            continue
        it = {"id": iid, "name": f.filename, "path": str(dst), "npages": n, "status": "wartet", "msg": "",
              "ocr": "", "how": "", "detected": "", "mode": song_mode({}), "textpdf": "", "info": "",
              "book": "", "book_name": "",
              "ctx": STATE["ctx"], "songs": []}
        new.append(it)
    with LOCK:
        STATE["items"].extend(new)
    for it in new:
        POOL.submit(process, it)
    bump()
    return {"ok": True}


@app.put("/api/item/{iid}/songs")
def put_songs(iid: str, body: dict):
    it = find_item(iid)
    songs = []
    for s in body["songs"]:
        ns = new_song()
        ns.update({k: s.get(k, ns[k]) for k in ns if k not in ("warn", "dup")})
        ns["src"] = ns.get("src") if isinstance(ns.get("src"), dict) else {}
        sync_src(ns, "HAND", "von Hand")  # neue oder geaenderte Werte stammen vom Nutzer
        songs.append(check_song(ns, it["name"] if len(body["songs"]) == 1 else ""))
    with LOCK:
        it["songs"] = songs
    return {"songs": [{"warn": s["warn"], "dup": s["dup"], "src": s["src"], "srcv": s["srcv"]} for s in songs]}


@app.put("/api/item/{iid}/ctx")
def put_ctx(iid: str, body: dict):
    it = find_item(iid)
    it["ctx"].update({k: body[k] for k in ("note", "toc", "offset") if k in body})
    if "book" in body:  # Fall multi: gewaehltes BlechWiki-Heft oder NO_BOOK
        it["book"], it["book_name"] = str(body["book"] or ""), str(body.get("book_name") or "")
    return {"ok": True}


@app.post("/api/item/{iid}/reanalyze")
def reanalyze(iid: str):
    it = find_item(iid)
    it["status"] = "analyse"
    bump()

    def job():
        try:
            analyze(it)
            it["status"] = "bereit"
        except Exception as e:  # noqa: BLE001
            it["status"], it["msg"] = "fehler", str(e)[:300]
        bump()

    POOL.submit(job)
    return {"ok": True}


@app.put("/api/ctx")
def put_ctx_all(body: dict):
    STATE["ctx"].update({k: body[k] for k in ("note", "toc", "offset") if k in body})
    return {"ok": True}


@app.post("/api/reanalyze_all")
def reanalyze_all():
    for it in list(STATE["items"]):
        if it["status"] in ("bereit", "fehler"):
            reanalyze(it["id"])
    return {"ok": True}


@app.post("/api/pick")
def pick(body: dict):
    # Oeffnet auf dem Rechner des Servers einen Ordner- oder Dateidialog (tkinter)
    kind, init = body.get("kind", "dir"), body.get("initial", "") or ""
    start = init if os.path.isdir(init) else (os.path.dirname(init) if init and os.path.isdir(os.path.dirname(init)) else "")
    fn = "askdirectory" if kind == "dir" else "askopenfilename"
    code = ("import tkinter as tk\nfrom tkinter import filedialog\nr = tk.Tk()\nr.withdraw()\n"
            "r.attributes('-topmost', True)\n"
            "print(filedialog." + fn + "(initialdir=" + repr(start) + " or None))")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8",
                       creationflags=NO_WINDOW,
                       errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    path = r.stdout.strip()
    return {"path": os.path.normpath(path) if path else "", "err": r.stderr.strip()[-200:] if r.returncode else ""}


@app.delete("/api/item/{iid}")
def del_item(iid: str):
    it = find_item(iid)
    with LOCK:
        STATE["items"].remove(it)
    Path(it["path"]).unlink(missing_ok=True)
    (OCRDIR / f"{iid}.pdf").unlink(missing_ok=True)
    TEXTS.pop(iid, None)
    bump()
    return {"ok": True}


@app.post("/api/move")
def move(body: dict):
    with LOCK:
        items = STATE["items"]
        i = next((k for k, it in enumerate(items) if it["id"] == body["id"]), None)
        j = i + (-1 if body["dir"] == "up" else 1) if i is not None else None
        if i is not None and 0 <= j < len(items):
            items[i], items[j] = items[j], items[i]
    bump()
    return {"ok": True}


@app.post("/api/run/options")
def run_options(body: dict):
    mode = body.get("mode") or STATE.get("mode") or ""
    if mode not in RUN_MODES:
        raise HTTPException(400, "Unbekannter Fall")
    if mode == "multi" and len(STATE["items"]) > 1:
        raise HTTPException(400, "Der Fall \u00bbEine PDF mit mehreren Songs\u00ab geht nur mit genau einer PDF. "
                                 "Bitte erst die \u00fcbrigen Dateien entfernen.")
    old = STATE.get("mode")
    STATE["mode"] = mode
    STATE["merge"] = mode in ("merge", "onesong")
    STATE["merge_name"] = body.get("merge_name", "")
    if old != mode:
        # Songerkennung haengt am Fall: bei Wechsel von oder nach multi neu analysieren
        for it in list(STATE["items"]):
            if it["mode"] != song_mode(it) and it["status"] in ("bereit", "fehler"):
                reanalyze(it["id"])
        bump()
    return {"ok": True}


@app.post("/api/apply_all")
def apply_all(body: dict):
    """Ergaenzt Werte in allen Songs (ueberschreibt nichts)."""
    field, values = body["field"], split_vals(body.get("value", "")) if isinstance(body.get("value"), str) else body["value"]
    if field not in LIST_FIELDS:
        raise HTTPException(400, "Unbekanntes Feld")
    with LOCK:
        for it in STATE["items"]:
            for s in it["songs"]:
                s[field] = join_vals(split_vals(s[field]) + values)
                tag(s, field, "ALL", "F\u00fcr alle erg\u00e4nzt", values)
                sync_src(s, "HAND", "von Hand")
                check_song(s, "")
    bump()
    return {"ok": True}


def apply_profile_run(name, prof):
    with LOCK:
        for it in STATE["items"]:
            for s in it["songs"]:
                apply_profile_song(s, name, prof)
                sync_src(s, "HAND", "von Hand")
                check_song(s, "")
        if STATE.get("combined_edit") is not None:  # angepasster Song im Fall onesong
            apply_profile_song(STATE["combined_edit"], name, prof)


@app.post("/api/apply_profile")
def apply_profile(body: dict):
    prof = load_profiles().get(body.get("name") or "")
    if prof is None:
        raise HTTPException(404, "Profil nicht gefunden")
    apply_profile_run(body["name"], prof)
    bump()
    return {"ok": True}


@app.post("/api/run/profile")
def run_profile(body: dict):
    """Waehlt das Profil des Laufs vor ("" = keins); es wird auf jeden neu analysierten Song angewendet."""
    name = str(body.get("name") or "")
    prof = load_profiles().get(name) if name else None
    if name and prof is None:
        raise HTTPException(404, "Profil nicht gefunden")
    if name and name != STATE.get("profile"):
        apply_profile_run(name, prof)  # schon vorhandene Songs bekommen es gleich mit
    STATE["profile"] = name
    bump()
    return {"ok": True}


@app.get("/api/profiles")
def get_profiles():
    return load_profiles()


@app.put("/api/profiles")
def put_profiles(body: dict):
    """Ersetzt alle Profile (Anlegen, Umbenennen, Bearbeiten, Loeschen aus dem Einstellungsdialog)."""
    profs = body.get("profiles")
    if not isinstance(profs, dict):
        raise HTTPException(400, "Profile fehlen")
    out, seen = {}, set()
    for name, prof in profs.items():
        name = str(name).strip()
        if not name:
            raise HTTPException(400, "Ein Profil hat keinen Namen")
        if name.casefold() in seen:
            raise HTTPException(400, f"Der Profilname \u00bb{name}\u00ab kommt doppelt vor")
        seen.add(name.casefold())
        out[name] = clean_profile(prof if isinstance(prof, dict) else {})
    save_profiles(out)
    ren = body.get("renamed") or {}  # alter Name -> neuer Name, damit die Vorwahl des Laufs folgt
    cur = STATE.get("profile") or ""
    if cur in ren:
        cur = str(ren[cur]).strip()
    STATE["profile"] = cur if cur in out else ""
    bump()
    return out


@app.post("/api/run/start")
def run_start():
    if not STATE["items"]:
        raise HTTPException(400, "Keine Dateien")
    if any(i["status"] in ("wartet", "ocr", "analyse") for i in STATE["items"]):
        raise HTTPException(400, "Verarbeitung laeuft noch")
    if not SETTINGS["output_dir"]:
        raise HTTPException(400, "Kein Ausgabeordner gesetzt (Einstellungen)")
    errs = validate_run()
    if errs:
        raise HTTPException(400, "\n".join(errs))
    STATE["done"] = do_export()
    bump()
    return {"written": STATE["done"]}


@app.post("/api/open_output")
def open_output():
    # Oeffnet den Ausgabeordner im Explorer (auf dem Rechner, auf dem das Werkzeug laeuft)
    d = SETTINGS.get("output_dir") or ""
    if not d:
        raise HTTPException(400, "Kein Ausgabeordner gesetzt (Einstellungen)")
    try:
        os.makedirs(d, exist_ok=True)
        if hasattr(os, "startfile"):
            os.startfile(d)  # noqa: S606  (Windows)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", d])
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, f"Ordner konnte nicht ge\u00f6ffnet werden: {e}") from e
    return {"ok": True, "path": d}


@app.post("/api/run/reset")
def run_reset():
    with LOCK:
        old = list(STATE["items"])
        STATE["items"].clear()
    for it in old:
        Path(it["path"]).unlink(missing_ok=True)
        (OCRDIR / f"{it['id']}.pdf").unlink(missing_ok=True)
    STATE["done"] = []
    STATE["merge"], STATE["merge_name"] = False, ""
    STATE["ctx"].update({"note": "", "toc": "", "offset": 0})
    STATE["combined_edit"] = None  # der gewaehlte Fall bleibt fuer den naechsten Lauf
    TEXTS.clear()
    load_db(STATE["db"]["selected"])  # frische Kopie fuer den naechsten Lauf
    bump()
    return {"ok": True}
