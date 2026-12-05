"""Abfrage von BlechWiki (www.blechwiki.de), der Notendatenbank fuer Posaunenchoere.

Liefert zu einem Titel (und, wenn bekannt, dem Heft) Besetzung, Nummer im Heft, Vorzeichen und
Komponisten. Es gibt keine offizielle Schnittstelle; genutzt werden die Ajax-Suchen und die
Detailseiten der Website. Alles ist optional: jeder Fehler ergibt None, nie eine Ausnahme.

Eigenheit von BlechWiki (Stand Dezember 2026): Jede Anfrage mit Umlaut oder ß endet mit einem
Serverfehler (500), egal in welcher Kodierung. Deshalb wird nur mit umlautfreien Woertern gesucht
und lokal abgeglichen. Detailseiten von Titeln mit Umlaut sind nicht abrufbar; solche Titel werden
ueber die Inhaltsliste des Hefts gefunden.
"""
import difflib, html, json, re, threading, time, urllib.parse, urllib.request
from pathlib import Path

BASE_URL = "https://www.blechwiki.de"
TIMEOUT = 8
CACHE_DAYS = 30
UA = "Mozilla/5.0 (compatible; ms_import/1.0)"
_LOCK = threading.Lock()
_CACHE = None
_CACHE_FILE = None
_OFFLINE_UNTIL = [0.0]  # nach einem Netzfehler 60 s keine neuen Versuche (sonst je Datei 8 s Wartezeit)


class Offline(Exception):
    """BlechWiki nicht erreichbar (Netz, Zeitlimit)."""


# --------------------------------------------------------------------- Abruf
def set_cache_file(path):
    global _CACHE_FILE, _CACHE
    _CACHE_FILE, _CACHE = Path(path), None


def _cache():
    global _CACHE
    if _CACHE is None:
        _CACHE = {}
        if _CACHE_FILE and _CACHE_FILE.exists():
            try:
                _CACHE = json.loads(_CACHE_FILE.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                _CACHE = {}
    return _CACHE


def _save_cache():
    if _CACHE_FILE:
        try:
            _CACHE_FILE.write_text(json.dumps(_CACHE, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


def fetch(path, **params):
    """Seite holen (mit Zwischenspeicher). None bei Serverfehler, Offline bei Netzproblemen."""
    url = BASE_URL + path + "?" + urllib.parse.urlencode(params)
    with _LOCK:
        hit = _cache().get(url)
        if hit and time.time() - hit["t"] < CACHE_DAYS * 86400:
            return hit["body"]
    if time.time() < _OFFLINE_UNTIL[0]:
        raise Offline("kurz zuvor nicht erreichbar")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            body = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError:
        body = None  # z. B. 500 bei Umlauten
    except (urllib.error.URLError, OSError) as e:
        _OFFLINE_UNTIL[0] = time.time() + 60
        raise Offline(str(e)) from e
    if body is not None and "Ooops, something went wrong" in body:
        body = None
    with _LOCK:
        _cache()[url] = {"t": time.time(), "body": body}
        _save_cache()
    return body


# ------------------------------------------------------------------ Hilfen
UMLAUT = re.compile(r"[^\x00-\x7f]")


def norm(s):
    s = (s or "").casefold().replace("ß", "ss")
    return " ".join(re.sub(r"[^\w\s]", " ", s).split())


def sim(a, b):
    """Aehnlichkeit 0..1; Enthaltensein zaehlt mindestens 0.8 (gekuerzte Buchnamen)."""
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return 0.0
    r = difflib.SequenceMatcher(None, na, nb).ratio()
    short, long_ = sorted((na, nb), key=len)
    if len(short) >= 6 and short in long_:
        r = max(r, 0.8)
    return r


def search_term(text):
    """Laengste Folge umlautfreier Woerter (BlechWiki verkraftet keine Umlaute in Anfragen)."""
    best, cur = [], []
    for w in re.split(r"[\s,;:!?()\-]+", text or ""):
        if w and not UMLAUT.search(w):
            cur.append(w)
            if len(" ".join(cur)) > len(" ".join(best)):
                best = list(cur)
        else:
            cur = []
    term = " ".join(best)
    return term if len(term) >= 3 else ""


def _text(fragment):
    return html.unescape(re.sub(r"<[^>]+>", " ", fragment)).replace("\xa0", " ").strip()


def _field(block, name):
    m = re.search(name + r":\s*([^|<]*)", block)
    v = html.unescape(m.group(1)).strip() if m else ""
    return "" if v in ("k. A.", "-") else v


def split_composers(s):
    # "Bach, Johann Sebastian // Hofmann, Monika" -> ["Johann Sebastian Bach", "Monika Hofmann"]
    out = []
    for n in (s or "").split("//"):
        n = n.strip()
        if not n or n.upper() == "NN":
            continue
        if n.count(",") == 1:
            last, first = [x.strip() for x in n.split(",")]
            n = f"{first} {last}".strip()
        out.append(n)
    return out


def _links(body, key):
    # Ergebnisliste der Ajax-Suchen: [(Kennung, Anzeigetext)]
    out = []
    for m in re.finditer(r'<a href="[^"]*\?' + key + r'=([^"]*)">(.*?)</a>', body or ""):
        out.append((html.unescape(m.group(1)), _text(m.group(2))))
    return out


# -------------------------------------------------------------- Abfragen
def search_titles(title):
    term = search_term(title)
    if not term:
        return []
    return [t for t, _ in _links(fetch("/ajax/ajaxtitelsuche/", search=term), "titel")]


def title_entries(title):
    """Alle Saetze eines Titels: [{book, sub, nr, key, scoring, composers}] oder None."""
    if UMLAUT.search(title):
        return None
    body = fetch("/titel/titel-details/", titel=title)
    if not body:
        return None
    out = []
    for block in body.split('<div class="kachel">')[1:]:
        h3 = re.search(r"<h3>(.*?)</h3>", block, re.S)
        if not h3:
            continue
        book, sub = h3.group(1), ""
        m = re.match(r'(.*?)\s*-\s*<span class="klein">(.*?)</span>', book, re.S)
        if m:
            book, sub = m.group(1), m.group(2)
        out.append({"title": title, "book": _text(book), "sub": _text(sub), "nr": _field(block, "Nr"),
                    "key": _field(block, "Vorzeichen"), "scoring": _field(block, "Besetzung"),
                    "composers": split_composers(_field(block, "Komponist"))})
    return out


def search_books(name):
    term = search_term(name)
    if not term:
        return []
    return _links(fetch("/ajax/ajaxbuchsuche/", search=term), "buch")


def book_entries(book_id):
    """Inhalt eines Hefts: (Buchname, [{title, nr, key, scoring, composers}]) oder None."""
    if UMLAUT.search(book_id):
        return None
    body = fetch("/buecher/buecher-details/", buch=book_id)
    if not body:
        return None
    head = re.search(r'rex_media_file=[^"]*"[^>]*/>\s*<p>(.*?)<span', body, re.S)
    name = _text(head.group(1)) if head else book_id
    out = []
    for block in body.split('<div class="kachelBuch">')[1:]:
        h3 = re.search(r"<h3>(.*?)</h3>", block, re.S)
        if h3:
            out.append({"title": _text(h3.group(1)), "book": name, "sub": "", "nr": _field(block, "Nr"),
                        "key": _field(block, "Vorzeichen"), "scoring": _field(block, "Besetzung"),
                        "composers": split_composers(_field(block, "Komponist"))})
    return name, out


# ------------------------------------------------------------------ Abgleich
TITLE_MIN, BOOK_MIN = 0.85, 0.6


def _pick(entries, composers):
    """Eindeutigen Satz waehlen: Komponisten-Ueberschneidung, sonst nur wenn alle Saetze gleich besetzt sind."""
    if not entries:
        return None, entries
    if composers:
        mine = {norm(c).split()[-1] for c in composers if norm(c)}
        hit = [e for e in entries if mine & {norm(c).split()[-1] for c in e["composers"] if norm(c)}]
        if hit:
            entries = hit
    if len(entries) == 1 or len({e["scoring"] for e in entries}) == 1 and len({e["nr"] for e in entries}) == 1:
        return entries[0], entries
    return None, entries


def lookup(title, book="", composers=()):
    """Sucht einen Satz in BlechWiki.

    Rueckgabe: {"match": Eintrag oder None, "candidates": [Eintraege], "via": "heft"|"titel"|"", "note": str}
    Wirft Offline, wenn BlechWiki nicht erreichbar ist.
    """
    composers = list(composers)
    res = {"match": None, "candidates": [], "via": "", "note": ""}
    if not (title or "").strip():
        return res
    # 1) Ueber das Heft (findet auch Titel mit Umlaut, liefert genau den Satz aus diesem Heft)
    if book:
        books = sorted(((sim(name, book), bid, name) for bid, name in search_books(book)), reverse=True)
        for s, bid, _name in books[:3]:
            if s < BOOK_MIN:
                break
            got = book_entries(bid)
            if not got:
                continue
            _bname, entries = got
            scored = sorted(((sim(e["title"], title), i) for i, e in enumerate(entries)), reverse=True)
            if scored and scored[0][0] >= TITLE_MIN:
                best = scored[0][0]
                cands = [entries[i] for s2, i in scored if s2 >= best - 0.02]
                match, cands = _pick(cands, composers)
                res.update(match=match, candidates=cands, via="heft")
                return res
    # 2) Ueber den Titel (alle Hefte, in denen er vorkommt)
    titles = sorted(((sim(t, title), t) for t in search_titles(title)), reverse=True)
    if not titles or titles[0][0] < TITLE_MIN:
        res["note"] = "Titel nicht gefunden"
        return res
    entries = title_entries(titles[0][1])
    if entries is None:
        res["note"] = "Titel gefunden, Details wegen Umlaut nicht abrufbar"
        return res
    if book:  # nur das am besten passende Heft (aehnliche Namen wie "Blaeserheft 2006/2022 Bayern")
        score = [max(sim(e["book"], book), sim(e["sub"], book)) for e in entries]
        top = max(score, default=0)
        if top >= BOOK_MIN:
            entries = [e for e, sc in zip(entries, score) if sc >= top - 0.01]
    match, cands = _pick(entries, composers)
    res.update(match=match, candidates=cands, via="titel")
    return res
