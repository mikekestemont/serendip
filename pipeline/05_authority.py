#!/usr/bin/env python3
"""
Stage 4 — Authority control for places and libraries, plus a normalised
shelfmark and a grouping key for reconstructing manuscripts.

Design notes
------------
* Munk Olsen's signalling is  CITY, [LIBRARY,] fonds cote .
  For the Vatican the holding library (Biblioteca Apostolica Vaticana) is
  omitted, so the comma split in stage 3b put the fonds+cote in the library
  field. We repair that here.
* City names follow Kristeller (upper case). We fix a small, explicit set of
  OCR-damaged spellings and fold diacritic OCR noise, but keep the raw.
* Library spellings that differ only by OCR diacritic noise are merged to the
  most frequent spelling *within the same city* (so 'Biblîoteca Laurenziana'
  collapses into 'Biblioteca Laurenziana').
* Everything is written to reviewable CSVs under data/authorities/ so a
  specialist can correct them; the build reads those CSVs back if present.

Writes: pipeline/_raw/notices_auth.json
        data/authorities/places.csv   (raw -> canonical, editable)
        data/authorities/libraries.csv
"""
import os, re, json, csv, unicodedata
from collections import Counter, defaultdict
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "_raw")
AUTH = os.path.join(HERE, "..", "data", "authorities")
elements = SourceFileLoader("elements", os.path.join(HERE, "elements.py")).load_module()
vols = SourceFileLoader("volumes", os.path.join(HERE, "volumes.py")).load_module()

# ---- explicit city corrections (raw -> canonical) --------------------------
CITY_FIX = {
    "ENGELBERGr": "ENGELBERG",
    "SANKT Gr ALLEN": "SANKT GALLEN",
    "SANKT G ALLEN": "SANKT GALLEN",
    "MLLANO": "MILANO",
    "ÂLBI": "ALBI",
    "EUES": "KUES",                 # OCR dropped the initial K (Bernkastel-Kues)
    "K0BENHAVN": "KØBENHAVN",
    "KÔLN": "KÖLN",
    "ANTWERPEN Museum Plantin-Moretus": "ANTWERPEN",
    "FIRENZE. Biblioteca Riccardiana": "FIRENZE",
    "Y ATI CAN": "VATICAN", "YATICAN": "VATICAN", "VATIC4N": "VATICAN",
    # Tome II OCR (checked against the notices' libraries)
    "A UT UN": "AUTUN", "AYRAXCHES": "AVRANCHES", "CHARLETOLE": "CHARLEVILLE",
    "EINSJEDELN": "EINSIEDELN", "EINSIEDEIN": "EINSIEDELN", "ESCORTAI": "ESCORIAL",
    "K0BEHNAVN": "KØBENHAVN", "K0BENHÀVN": "KØBENHAVN", "LED) EN": "LEIDEN",
    "LEEDEN": "LEIDEN", "LEEUWABDEN": "LEEUWARDEN", "LE MAX S": "LE MANS",
    "LYRE UX": "ÉVREUX", "ËYREUX": "ÉVREUX", "MAD RED": "MADRID",
    "MELANO": "MILANO", "NEW HAVEN (Con.)": "NEW HAVEN", "NEW HAVEN (Conn.)": "NEW HAVEN",
    "SALZBURO": "SALZBURG", "SANKT O ALLEN": "SANKT GALLEN",
    "VGRAVENHAGE": "’s-GRAVENHAGE", "’s-GRAYENHAGE": "’s-GRAVENHAGE",
    "VI CH": "VIC", "WÜJRZBURG": "WÜRZBURG", "ËPINAL": "ÉPINAL",
    "PËRIGUEUX": "PÉRIGUEUX", "SËLESTAT": "SÉLESTAT", "S ËL ESTAT": "SÉLESTAT",
    "SËL ESTAT": "SÉLESTAT", "VENDÖME": "VENDÔME", "CAVA": "CAVA DEI TIRRENI",
}

def levenshtein(a, b):
    if a == b:
        return 0
    if abs(len(a) - len(b)) > 2:
        return 3
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j-1] + 1, prev[j-1] + (ca != cb)))
        prev = cur
    return prev[-1]

def load_overrides():
    """Read curated correction tables if present, so hand-edits propagate."""
    place, lib = {}, {}
    pf = os.path.join(AUTH, "place_overrides.csv")
    lf = os.path.join(AUTH, "library_overrides.csv")
    if os.path.exists(pf):
        for row in csv.DictReader(open(pf, encoding="utf-8")):
            if row.get("raw_city") and row.get("canonical_city"):
                place[row["raw_city"]] = row["canonical_city"]
    if os.path.exists(lf):
        for row in csv.DictReader(open(lf, encoding="utf-8")):
            if row.get("city") and row.get("raw_library") and row.get("canonical_library"):
                lib[(row["city"], row["raw_library"])] = row["canonical_library"]
    return place, lib
def load_shelf_overrides():
    """Hand corrections where the parse put city, library and shelfmark in the
    wrong fields: (raw city, raw library, raw shelfmark) -> (city, library, shelfmark)."""
    out = {}
    f = os.path.join(AUTH, "shelfmark_overrides.csv")
    if os.path.exists(f):
        for row in csv.DictReader(open(f, encoding="utf-8")):
            out[(row["raw_city"], row["raw_library"], row["raw_shelfmark"])] = (
                row["city"], row["library"], row["shelfmark"])
    return out


# libraries that these merged-in cities actually name (so we don't lose them)
CITY_ABSORBED_LIB = {
    "ANTWERPEN Museum Plantin-Moretus": "Museum Plantin-Moretus",
    "FIRENZE. Biblioteca Riccardiana": "Biblioteca Riccardiana",
}

VATICAN_FONDS = ("Vat. lat", "Reg. lat", "Pal. lat", "Palat. lat", "Palat",
                 "Barb. lat", "Ottoboni lat", "Ott. lat", "Urbinate lat",
                 "Urb. lat", "Chigi", "Borghese", "Borgia lat", "Rossi",
                 "Archivio di San Pietro", "Vat. gr")

# ---- OCR misreadings inside library names, word by word ---------------------
# The 1982/1985 typescript's ä reads as â ('Universitâtsbibliothek'), v as y
# ('Uniyersitäts'), Ö as Ô; the edit-distance clustering below merges such
# variants but may keep the misread one as the canonical name, so they are
# corrected first. Each rule is specific to the word it repairs.
LIB_OCR_FIX = [
    (r"\bU\s?ni\s?ver\s?sit", "Universit"), (r"\bUni versit", "Universit"),
    (r"\b[UuüÜ]ni[yY]ersi(?:fc|t)", "Universit"), (r"\bUmyersit", "Universit"),
    (r"\büniversit", "Universit"),
    (r"Universit[aâàä]ts(?=[-\s]|bib)", "Universitäts"), (r"der Universit[aâàä]t\b", "der Universität"),
    (r"bibli ?ot(?:ii|li) ?ek\b", "bibliothek"), (r"bibli oth ?ek\b", "bibliothek"), (r"bibliotbek\b", "bibliothek"),
    (r"([Bb])ibliothck\b", r"\1ibliothek"), (r"Sâchsisch", "Sächsisch"), (r"\bZameck[aâ] knihovna", "Zámecká knihovna"), (r"b[iî]b[lî][iîü]othek\b", "bibliothek"), (r"bibüothek\b", "bibliothek"),
    (r"Niedersâch(?:s)?ische", "Niedersächsische"), (r"Westfâlisch", "Westfälisch"),
    (r"Steiermârkisch", "Steiermärkisch"),
    (r"\b[ÔôOÖ]f[fîïl][eïî]?ntli[ce]he", "Öffentliche"),
    (r"\bFiirstlich", "Fürstlich"), (r"\bHoîbibliothek", "Hofbibliothek"),
    (r"\b[ÜOÖ]sterrei(?:clii|ehi|chi)s(?:cli|eh|ch)e(?: N ?ation ?al)?", lambda m: "Österreichische" + (" National" if "ation" in m.group(0) else "")),
    (r"Erzbisch[ôoëö]fliche Di[ôoöb]z?esan", "Erzbischöfliche Diözesan"),
    (r"\bSt[aâ]t(?:ni|nî|m)\s+kniho[vy]na\s+(?:[CÛ]SR)", "Státní knihovna ČSR"),
    (r"\bBiblioteca [Cc]atedr[aâ]l(?:ic)?(?:i)?ca\b", "Biblioteca Catedralicia"),
    (r"\bOrsz[àâa]g[ao]s [Ss]zéchényi [Kk][oôö]nyvt[aâ]r", "Országos Széchényi Könyvtár"),
    (r"\bRi ?jks(?:iini|uni) ?versit ?eit", "Rijksuniversiteit"),
    (r"Wissenscha[îf]tlich", "Wissenschaftlich"), (r"\bSti[îf]ts", "Stifts"), (r"\bGr[aàâä][îf]lich", "Gräflich"),
    (r"\bBischOflich", "Bischöflich"), (r"\bArchiYio\b", "Archivio"), (r"\bKônigl", "Königl"),
    (r"\bSch[ôo]nbornsche", "Schönbornsche"), (r"([Bb])ib[üU]oth", r"\1iblioth"), (r"([Bb])ibKoth", r"\1iblioth"),
    (r"\bR(?:y|i ?j) ?ksuni ?[vy] ?ersiteit", "Rijksuniversiteit"), (r"\bGonyiüe\b", "Gonville"),
    (r"\bP Université", "l’Université"), (r"\bdelPItalia", "dell’Italia"),
    (r"metropolitnî kapituli", "metropolitní kapituly"), (r"\bÔsterreichische", "Österreichische"),
    (r"(?<=\w)-und\b", "- und"), (r"Sachsen Anhalt", "Sachsen-Anhalt"),
    (r"\bStads- ?o[fî] ", "Stads- of "), (r"\bConmnale\b", "Comunale"),
    # found by the OCR pilot of 2026-12-04, checked against page images
    (r"\bde PArsenal\b", "de l’Arsenal"), (r"\bdei Monumento\b", "del Monumento"),
    (r"\bIlerzog\b", "Herzog"), (r"\bBibliot(?:li|b)ek\b|\bBibbothek\b", "Bibliothek"),
    # found by the olmOCR re-read of every heading (2026-12-05), each checked
    # against the page image
    (r"\bUniversity ol\b", "University of"), (r"\bBiblioteea\b", "Biblioteca"),
    (r"\bErmitazli\b", "Ermitazh"), (r"\bArchiyio\b|\bArchhio\b", "Archivio"),
    (r"\bLandcsbibliothek\b", "Landesbibliothek"), (r"\bSeminarinm\b", "Seminarium"),
    (r"\bBisclibfliche\b", "Bischöfliche"), (r"\bStiftsarchiy\b", "Stiftsarchiv"),
    (r"\bÔsterreicMsclie\b", "Österreichische"), (r"\bFragmentsamlingcn\b", "Fragmentsamlingen"),
    (r"\bArcheoloskog\b", "Archeološkog"), (r"\bBad[îï]a della\b", "Badia della"),
    (r"\bBischdflichen\b", "Bischöflichen"), (r"\bGericlits\b", "Gerichts"),
    (r"\bdel(?:P|l’|l')Accademia [Nn]azionale dei Lincei\b", "dell’Accademia Nazionale dei Lincei"),
    (r"\bJagiellonska\b", "Jagiellońska"), (r"\bStatni oblastni archiv\b", "Státní oblastní archiv"),
    (r"\bErzbischofliches\b", "Erzbischöfliches"), (r"\bArchivio Capitulare\b", "Archivio Capitolare"),
    (r"\bR[yi]ks[na]niversiteit\b", "Rijksuniversiteit"),
    (r"\bBibliotheek des Rijksuniversiteit\b", "Bibliotheek der Rijksuniversiteit"),   # printed 'des' (Cic. C. 204.5)
    (r"^Gasa madre dei Padri Maris ti$", "Casa madre dei Padri Maristi"),
    (r"\bBib lio the k\b", "Bibliothek"), (r"^Archivio Capitolare\. Cassetta\b", "Archivio Capitolare, Cassetta"),
]


def fix_library_ocr(lib):
    for pat, rep_ in LIB_OCR_FIX:
        lib = re.sub(pat, rep_, lib)
    return lib


def strip_diacritic_noise(s):
    """Fold the OCR circumflex/umlaut noise used as a key for clustering."""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().lower()


def city_cluster_key(c):
    """Cluster key for OCR variants of one city name: diacritics folded, the
    OCR's split words rejoined ('S ËL ESTAT', 'W OLFENB ÜTTEL', 'TORTO SA') and
    Y/V, 0/O, 1/I confusions folded ('PADOYA', 'YENEZ1A', 'K0BENHAVN')."""
    k = strip_diacritic_noise(c.replace("Ø", "O").replace("ø", "o"))
    k = re.sub(r"[^a-z0-9()]", "", k)
    return k.translate(str.maketrans({"y": "v", "0": "o", "1": "i"}))


def fix_vatican_shelfmark(rest):
    """rest = everything after 'VATICAN,'. Repair fonds spelling & stray comma."""
    s = rest.strip().rstrip(".")
    s = s.replace("Palat, lat.", "Palat. lat.").replace("Palat,lat.", "Palat. lat.")
    s = re.sub(r"\bYat\. lat", "Vat. lat", s)
    s = re.sub(r"\bBeg\. lat", "Reg. lat", s)
    s = re.sub(r",\s*lat\.", ". lat.", s)   # any 'Fonds, lat.' -> 'Fonds. lat.'
    return s.strip()


def normalise_shelf_key(city, shelfmark):
    """Grouping key for a manuscript: city + cote, diacritic/space-insensitive,
    element and membra suffixes removed."""
    sm = elements.strip_for_key(shelfmark or "")   # drops element/part/membrum
    sm = strip_diacritic_noise(sm)
    sm = re.sub(r"[^a-z0-9+]", "", sm)   # alphanumeric (+ membra joiner) only
    citykey = re.sub(r"[^a-z0-9]", "", strip_diacritic_noise(city))
    return f"{citykey}|{sm}"


# Letters the OCR confuses with each other or with digits in shelfmarks
# ('Voss. lat. O. 79' / 'Yoss. lat. 0. 79', 'Clm' / 'Cim', 'Rheinau' / 'Rheinan',
# 'Sankt Gallen' / 'Sankt Galien'). Folding them is used ONLY to decide that two
# keys name the same book; digit-for-digit differences ('Chartres 497' / '498',
# two genuine volumes) are never folded.
_CONFUSABLE = str.maketrans({"o": "0", "y": "v", "i": "1", "l": "1", "n": "u"})


def _fold(key):
    return key.translate(_CONFUSABLE)


# Fonds abbreviations written several ways ('Ottob. lat.' / 'Ottoboni lat.',
# 'Urbin. lat.' / 'Urbinate lat.', 'n. a. lat.' / 'nouv. acq. lat.',
# 'Z. L. 497 (coll. 1811)' / 'Z. L. 497 (1811)'): applied to the folded key.
_FONDS = [(re.compile(r"0tt0b(0u1)?1at"), "0tt0b1at"),
          (re.compile(r"urb1u(ate)?1at"), "urb1u1at"),
          (re.compile(r"(u0uvacq|ua1?)1at(?=\d)|ua1(?=\d)"), "ua1"),
          (re.compile(r"(?<=z1\d)c011|(?<=z1\d\d)c011|(?<=z1\d\d\d)c011"), ""),
          (re.compile(r"b0d1(ev)?(?=\d)"), "b0d1")]


def _fkey(key):
    k = key.translate(_CONFUSABLE)
    for rx, rep in _FONDS:
        k = rx.sub(rep, k)
    return k


def _digits(s):
    return re.sub(r"\D", "", s)


# an OCR-garbled element numeral left on the end of a key ('598vih' for
# '598-VIII', '864fdgi' for '864 FDG(i)', '1625m' for '1625-III')
_GARBLE = re.compile(r"^[1vxhmjfdgpe0-9]{1,6}$")


def _tail_split(raw):
    """'reglat598vih' -> ('reglat598', 'vih'): text up to the last digit, and a
    trailing letters-only remainder (a garbled element numeral)."""
    m = re.match(r"^(.*\d)([a-z]{0,5})$", raw)
    return (m.group(1), m.group(2)) if m else (raw, "")


def _same_book(sa, sb, ra="", rb=""):
    """Shelf parts (folded) of two keys that Munk Olsen's 'Vid.' says are one
    book: equal; one extends the other by an old number in parentheses or a
    garbled element; or the same digits with a small spelling difference
    (never a digit-for-digit difference such as 'Chartres 497' / '498')."""
    if sa == sb:
        return True
    short, long_ = sorted((sa, sb), key=len)
    if len(short) >= 3 and long_.startswith(short):
        ext = long_[len(short):]
        if (ext.isdigit() and len(ext) >= 2) or _GARBLE.match(ext):
            return True
    # digits from the UNFOLDED shelfmarks (folding turns 'l' into '1')
    if _digits(ra) and _digits(ra) == _digits(rb):
        if levenshtein(sa, sb) <= 3 or long_.endswith(short):
            return True
    # both carry a garbled element after the same text: '598vih' / '598yiii'
    (ha, ta), (hb, tb) = _tail_split(ra), _tail_split(rb)
    if ha and ha == hb and (ta or tb) and levenshtein(ta, tb) <= 3:
        return True
    return False


def merge_ocr_variants(notices):
    """Unite manuscripts whose keys differ only by OCR noise.

    1. City spellings that Munk Olsen's own 'Vid.' cross-reference (secondary
       notice -> principal notice of the same book) shows to be OCR variants
       ('HEUIGENKREUZ' -> 'HEILIGENKREUZ') are corrected everywhere.
    2. Keys identical after confusable folding are united.
    3. Keys joined by a 'Vid.' are united when the shelfmarks agree up to OCR
       noise (see _same_book).
    Each group takes its most frequent spelling (ties: the principal notice)."""
    by_ref = {n["ref"]: n for n in notices}
    city_n = Counter(n["city"] for n in notices)

    def vid_pairs():
        for n in notices:
            for x in n.get("xrefs", []):
                t = by_ref.get(x.get("target_ref") or "")
                if x.get("kind") == "Vid" and t and t is not n:
                    yield n, t

    # 1. Vid.-evidenced city corrections
    city_fix = {}
    for n, t in vid_pairs():
        if n["city"] == t["city"] or not n["city"] or not t["city"]:
            continue
        (ca, sa), (cb, sb) = (_fkey(n["shelf_key"]).split("|", 1),
                              _fkey(t["shelf_key"]).split("|", 1))
        ra, rb = n["shelf_key"].split("|", 1)[1], t["shelf_key"].split("|", 1)[1]
        if levenshtein(ca, cb) <= 2 and _same_book(sa, sb, ra, rb):
            bad, good = sorted((n["city"], t["city"]), key=lambda c: (city_n[c], c))
            city_fix.setdefault(bad, good)
    for c in list(city_fix):            # resolve chains A -> B -> C
        seen = {c}
        while city_fix[c] in city_fix and city_fix[c] not in seen:
            seen.add(city_fix[c])
            city_fix[c] = city_fix[city_fix[c]]
    for n in notices:
        if n["city"] in city_fix:
            n["city"] = city_fix[n["city"]]
            n["shelf_key"] = normalise_shelf_key(n["city"], n["shelfmark"])

    parent = {}

    def find(k):
        parent.setdefault(k, k)
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    def union(a, b):
        parent[find(a)] = find(b)

    # 2. confusable-folded identity
    by_fold = defaultdict(list)
    for n in notices:
        find(n["shelf_key"])
        by_fold[_fkey(n["shelf_key"])].append(n["shelf_key"])
    for keys in by_fold.values():
        for k in keys[1:]:
            union(keys[0], k)

    # 3. Vid.-confirmed joins
    n_vid = 0
    for n, t in vid_pairs():
        if find(n["shelf_key"]) == find(t["shelf_key"]):
            continue
        (ca, sa), (cb, sb) = (_fkey(n["shelf_key"]).split("|", 1),
                              _fkey(t["shelf_key"]).split("|", 1))
        ra, rb = n["shelf_key"].split("|", 1)[1], t["shelf_key"].split("|", 1)[1]
        if ca == cb and _same_book(sa, sb, ra, rb):
            union(n["shelf_key"], t["shelf_key"])
            n_vid += 1

    # a later source must not re-key (and so re-address) a book already known:
    # the spellings of Chronique VII, the latest, have no vote beside older ones
    groups = defaultdict(list)
    for n in notices:
        groups[find(n["shelf_key"])].append(n)
    n_merged = 0
    for nn in groups.values():
        voters = [n for n in nn if n["source_volume"] != vols.CHRONIQUE7["id"]] or nn
        cnt = Counter(n["shelf_key"] for n in voters)
        if len({n["shelf_key"] for n in nn}) == 1:
            continue
        principal = {n["shelf_key"] for n in voters if not n.get("is_secondary")}
        # ties: the spelling with fewer OCR tell-tales ('Yoss.', 'qi3', 'ady')
        def noise(k):
            return len(re.findall(r"y|(?<=[a-z])i(?=\d)|(?<=\d)[ilo]", k))
        rep = max(cnt, key=lambda k: (cnt[k], k in principal, -noise(k), len(k), k))
        for n in nn:
            if n["shelf_key"] != rep:
                n["shelf_key_raw"] = n["shelf_key"]
                n["shelf_key"] = rep
                n_merged += 1
    print(f"OCR-variant merge: {len(city_fix)} city spellings corrected "
          f"{sorted(city_fix.items())}; {n_merged} notices re-keyed "
          f"({n_vid} joins confirmed by 'Vid.')")


_V_WORDS = {"Yoss": "Voss", "Yindob": "Vindob", "Yesp": "Vesp", "Yerein": "Verein",
            "Yat": "Vat", "Yitt": "Vitt"}


def fix_v_as_y(sm):
    """'Yoss. lat. Q. 79' -> 'Voss. lat. Q. 79'; roman 'IY' / 'XXIY' / 'YIII'
    -> 'IV' / 'XXIV' / 'VIII' (a token of roman letters only, with a Y)."""
    if not sm or "Y" not in sm:
        return sm
    sm = re.sub(r"\b(" + "|".join(_V_WORDS) + r")\b", lambda m: _V_WORDS[m.group(1)], sm)
    return re.sub(r"\b(?=[IVXLCY]*[IVXL])(?=[IVXLC]*Y)[IVXLCY]{2,}\b",
                  lambda m: m.group(0).replace("Y", "V"), sm)


def _is_roman(t):
    return bool(t) and re.fullmatch(r"M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})", t.upper()) is not None


def fix_shelf_ocr(sm):
    """Display-only OCR repairs of a shelfmark, besides V-as-Y:
    'Voss. lat. 0. 79' -> 'Voss. lat. O. 79' (zero for the octavo O),
    'Vat. Iat 3869' -> 'Vat. lat 3869' (capital I for l after a fonds name),
    'Vat. lat 3 864' -> 'Vat. lat 3864' (a call-number split by a stray space)."""
    if not sm:
        return sm
    sm = fix_v_as_y(sm)
    # lower-case roman numerals with v read as y ('Royal 15 A. yi' = vi)
    sm = re.sub(r"(?<![A-Za-z])(?=[ivx]*y)[ivxy]{2,}(?![A-Za-z])",
                lambda m: m[0].replace("y", "v") if _is_roman(m[0].replace("y", "v")) else m[0], sm)
    # I read as L in a damaged roman numeral ('398-VIL' = VII, 'L.IIL13' = L.III.13)
    sm = re.sub(r"\b([IVX]+)L(?=\d)", r"\1I.", sm)
    sm = re.sub(r"(?<![A-Za-z])[IVX]+L+(?![A-Za-z])",
                lambda m: m[0].replace("L", "I") if not _is_roman(m[0]) and _is_roman(m[0].replace("L", "I")) else m[0], sm)
    sm = re.sub(r"\bVHI\.", "VIII.", sm)                 # 'VHI.H.ll' = VIII.H.11 (Praha)
    sm = re.sub(r"\b([IVX]+)L([A-Z])\.", r"\1I.\2.", sm)  # 'VIILH.9' = VIII.H.9
    sm = re.sub(r"\bFragm\. Ill /", "Fragm. III/", sm)
    sm = re.sub(r"(?<=\b[A-Z]\.)ll\b|(?<=[IVX]\.)ll\b", "11", sm)   # 'Dd.IV.ll', 'IV.Q.ll' = .11
    sm = re.sub(r"\bBoyal\b", "Royal", sm)
    sm = re.sub(r"\bEgerton 332 3- ", "Egerton 3323-", sm)
    sm = re.sub(r"\b(Voss\.\s*lat\.\s*)0\.", r"\1O.", sm)
    sm = re.sub(r"\b(Vat|Reg|Ottob|Pal|Urb|Barb|Ross|Chig)\.\s*Iat\b", r"\1. lat", sm)
    sm = re.sub(r"\b(lat\.?\s*)(\d) (\d{3})\b", r"\1\2\3", sm)
    # found by the OCR pilot of 2026-12-04, each checked against page images
    sm = re.sub(r"^62\.5\. Aug\. 4\S* \(3661\)$", "52.5 Aug. 4° (3561)", sm)   # Lucan. C. 199
    sm = re.sub(r"\bSJII\.", "S.III.", sm)                                    # Escorial S.III.5
    sm = re.sub(r"(?<=\.[A-Z]\.)I1\b", "11", sm)                              # Napoli IV.C.11
    sm = re.sub(r"FDG(\s*)\(([^)]*)\)",                                       # FDG(f), FDG (d + f)
                lambda m: "FDG" + m[1] + "(" + re.sub(r"\s-f\s", " + ", re.sub(r"[ÎîïÏ]", "f", m[2])) + ")", sm)
    sm = re.sub(r"\bMise\.(?=\s*\d)", "Misc.", sm)                            # Holkham Misc.
    sm = re.sub(r"\bExtray\b", "Extrav", sm)                                  # Wolfenbüttel Extrav.
    sm = re.sub(r"\bCony\.(?=\s*Soppr)", "Conv.", sm)                         # Conv. Soppr.
    sm = re.sub(r"\b[YV]itt\. Email\.", "Vitt. Eman.", sm)                    # Vitt. Eman.
    sm = re.sub(r"(?<=\s)([248])\s?(?:[»«]|<>)", r"\1°", sm)                  # 4° / 8° format
    sm = re.sub(r"(?<=-)VH\b", "VII", sm)                                     # Amplon. 2° 9 a-VII
    sm = re.sub(r"\(co(?:il|li)\.", "(coll.", sm)                              # Marciana (coll. ...)
    # Leiden shelfmarks confirmed in the Leiden catalogue (2026-12-04)
    sm = re.sub(r"^Toss\. lat\.", "Voss. lat.", sm)
    sm = re.sub(r"\b(Voss\.\s*lat\.\s*)0\.", r"\1O.", sm)
    sm = re.sub(r"^Gronoy\.", "Gronov.", sm)
    sm = re.sub(r"^Ruknken\b", "Ruhnken", sm)
    sm = re.sub(r"^B\. P\. L\. 21 7$", "B. P. L. 217", sm)
    # Paris nouvelles acquisitions latines (confirmed as NAL in Biblissima, 2026-12-04)
    sm = re.sub(r"^n\. a\. 1\. (?=\d)", "n. a. l. ", sm)
    sm = re.sub(r"^nou[vy]\. a[ce]q\. lat\.", "nouv. acq. lat.", sm)
    # headings checked on the page image (OCR benchmark, 2026-12-04)
    sm = re.sub(r"\bmise\. f\.", "misc. f.", sm)                             # Würzburg M. p. misc. f.
    sm = re.sub(r"^Sch[âa]ftlarn\b", "Schäftlarn", sm)
    sm = re.sub(r"^Diozesanbibl\.", "Diözesanbibl.", sm)
    # headings re-read with olmOCR (2026-12-05); every rule below was checked
    # against the page image of each notice it changes
    sm = re.sub(r"\bPhili\.(?=\s*\d)", "Phill.", sm)                         # Berlin Phill.
    sm = re.sub(r"\bA[nu]et\.(?=\s)", "Auct.", sm)                           # Bodleian Auct.
    sm = re.sub(r"\bSerin\.(?=\s*\d)", "Scrin.", sm)                         # Hamburg Scrin.
    sm = re.sub(r"\bPint\.(?=\s*\d)", "Plut.", sm)                           # Laurenziana Plut.
    sm = re.sub(r"\bC(?:Im|lin)(?=\s*\d)", "Clm", sm)                        # München Clm
    sm = re.sub(r"^G[LI]\.? kgl\. S\.", "Gl. kgl. S.", sm)                    # København Gl. kgl. S.
    sm = re.sub(r"(?:(?<=\s)|^)([248])\s?(?:[»«®]|<>)\s?(?=\d)", r"\1° ", sm)  # 4«528, 4<> 369
    sm = re.sub(r"(?<=\s)2®(?=\s)", "2°", sm)                                 # lat. 2® 35
    sm = re.sub(r"\bRep\. 1\.(?=\d)", "Rep. I.", sm)                          # Leipzig Rep. I.
    sm = re.sub(r"\bMemb\. (?:H|Il) (?=\d)", "Memb. II ", sm)                 # Gotha Memb. II
    sm = re.sub(r"\bMemb\. 1 (?=\d)", "Memb. I ", sm)
    sm = re.sub(r"^M H (?=\d)", "M II ", sm)                                   # Salzburg M II
    sm = re.sub(r"(?<=\(M\.)1V(?=\.)", "IV", sm)                              # Bamberg (M.IV.8)
    sm = re.sub(r"(?<=\.)IO\)", "10)", sm)
    sm = re.sub(r"(?<=\([A-Z]\.)(?:m|HI)(?=\.\d)", "III", sm)                 # (E.III.22)
    sm = re.sub(r"(?<=\.)l(?=[).\d]|\s\(|$)", "1", sm)                        # Gg.l.l0, P.l.IV, (M.V.l)
    sm = re.sub(r"(?:(?<=[\s.])|^)I(?=\d)", "1", sm)                          # lat. I3582, A.III.I3
    sm = re.sub(r"(?<=\d)O(?=\d)", "0", sm)                                   # Reg. lat 10O4
    sm = re.sub(r"(?<=\.)Y(?=\.)", "V", sm)                                   # a.Y.4, (M.Y.6), I.Y.27
    sm = re.sub(r"^Y(?=\.[A-Z]\.\d)", "V", sm)                                # Napoli V.A.12 bis
    sm = re.sub(r"(?<=^[A-Z]\.)(?:H|1I)(?=\.\d)", "II", sm)                   # F.II.23, T.II.17, T.II.10
    sm = re.sub(r"^MJII\.", "M.III.", sm)
    sm = re.sub(r"^Âmplon\.", "Amplon.", sm)
    sm = re.sub(r"^YHI\.", "VIII.", sm)                                       # Praha VIII.H.7
    sm = re.sub(r"\bAdy\.(?=\s*\d)", "Adv.", sm)                              # Edinburgh Adv.
    sm = re.sub(r"\bSeries noya\b", "Series nova", sm)
    sm = re.sub(r"\bRheinan\b", "Rheinau", sm)
    sm = re.sub(r"\bsnp$", "sup.", sm)
    sm = re.sub(r"\binî\.", "inf.", sm)
    sm = re.sub(r"\(coU\.", "(coll.", sm)
    sm = re.sub(r"\bHailey\b", "Harley", sm)
    sm = re.sub(r"^Barney\b", "Burney", sm)
    sm = re.sub(r"^God\.(?=\s*\d)", "Cod.", sm)
    sm = re.sub(r"\bGonv\.(?=\s*Soppr)", "Conv.", sm)
    sm = re.sub(r"\bMnseum\b", "Museum", sm)
    sm = re.sub(r"\bKupfersticbkabinett\b", "Kupferstichkabinett", sm)
    sm = re.sub(r"\(Hasten (?=\d)", "(Kasten ", sm)
    sm = re.sub(r"\bBartliol\.", "Barthol.", sm)
    sm = re.sub(r"\bPMllipps\b", "Phillipps", sm)
    sm = re.sub(r"^Relui\.", "Rehd.", sm)
    sm = re.sub(r"\bHandschriîten\b", "Handschriften", sm)
    sm = re.sub(r"\bmise\. o\.", "misc. o.", sm)
    sm = re.sub(r"\bFragm\. m ?/", "Fragm. III/", sm)
    sm = re.sub(r"\btorn\.(?=\s*[IVX])", "tom.", sm)
    sm = re.sub(r"^(?:E|[RB] )eg\. lat\b", "Reg. lat", sm)
    sm = re.sub(r"^F[îÎ]\.(?=\d)", "Ff.", sm)
    sm = re.sub(r"(?<=\b[Cc]lass\. )C(?=\.\d)", "c", sm)                     # Lat. class. c.2
    sm = re.sub(r"-lX\b", "-IX", sm)
    sm = re.sub(r"^n\. a\. I\. (?=\d)", "n. a. l. ", sm)
    sm = re.sub(r"\s+-$", "", sm)                                             # Metz '387 -'
    sm = re.sub(r"^s\. e$", "s. c", sm)
    sm = re.sub(r"-1 \+ IV$", "-I + IV", sm)                                  # Reg. lat 1560-I + IV
    sm = re.sub(r"-11 \+ III$", "-II + III", sm)                              # Clm 14685-II + III
    # single headings, as printed
    for pat, rep_ in ONE_OFF_SHELF_FIX:
        sm = re.sub(pat, rep_, sm)
    return sm


# Shelfmarks misread in a way no general rule covers; each checked against the
# page image of its notice (olmOCR re-read, 2026-12-05). Display only.
ONE_OFF_SHELF_FIX = [
    (r"^0\.1\.11$", "O.I.11"),                        # Modena, Apul. A. 2
    (r"^0\. 32 \(1470\)$", "O. 32 (1470)"),           # Rouen, Cato Min. C. 47
    (r"^0\.2\.24 \(1128\)$", "O.2.24 (1128)"),        # Trinity College, Cic. C. 624
    (r"^0\.4\.11 \(1242\)$", "O.4.11 (1242)"),        # Trinity College, Iuv. B. 18
    (r"^0\. No 3$", "O. N° 3"),                       # Leningrad, Verg. Cc. 39
    (r"^Periz\. 0\. 4 a$", "Periz. O. 4 a"),          # Leiden, Quint. C. 13
    (r"^97 Y$", "97 V"), (r"^CLXIH \(150\)$", "CLXIII (150)"), (r"^Cod\. A, 4, 45$", "Cod. Δ, 4, 45"),
    (r"^Voss\. lat\. F\. 12 p$", "Voss. lat. F. 12 β"), (r"^De 183$", "Dc 183"), (r"^13I$", "131"),
    (r"^338-m \(Msc\. 1321\)$", "338-III (Msc. 1321)"), (r"^NM\.9 \(Kk\.4\.5\)$", "N’.1.9 (Kk.4.5)"),
    (r"^93d-REL\(d \+ î\) \(a\) -j-$", "93d-REL(d + f) (α) + 93c (β)"), (r"^135-FDG \(t\)$", "135-FDG(f) (†)"),
    (r"^LUI$", "LIII"), (r"^Plut\. 89 inf\. 202do$", "Plut. 89 inf. 20²do"), (r"^GB IIe 229a$", "GB IIc 229a"),
    (r"^B\.n\.6$", "B.II.6"), (r"^1\.37 \(931\)$", "I.37 (931)"), (r"^lat\. 580 \(a\.0\.9\.19\)$", "lat. 580 (α.0.9.19)"),
    (r"^Roge Kirkes\b", "Køge Kirkes"), (r"^lat\. 17177-XI\.1V$", "lat. 17177-XLIV"),
    (r"^J 73 a-Y a$", "J 73 a-V a"), (r"^Aug\. CLXXXYl$", "Aug. CLXXXVI"),
    (r"^O\. No\. l\(XXAb/la\)$", "O. No. 1 (XXAb/1a)"), (r"^nouv\. acq\. lat\. 2389-$", "nouv. acq. lat. 2389-XXXI"),
    (r"^168 Gad$", "168 Gud. lat."),
]


def main():
    notices = json.load(open(os.path.join(RAW, "notices_parsed.json"), encoding="utf-8"))
    place_over, lib_over = load_overrides()
    shelf_over = load_shelf_overrides()

    # ---- repair Vatican-style shelfmarks & absorbed-library cities ----
    for n in notices:
        raw_city = n["shelf_city_raw"]
        if raw_city in CITY_ABSORBED_LIB and not n["shelf_library_raw"].strip():
            n["shelf_library_raw"] = CITY_ABSORBED_LIB[raw_city]
        fixed = place_over.get(raw_city) or CITY_FIX.get(raw_city)
        city = fixed or raw_city
        city = re.sub(r"^SANKT\s+G\w*\s+ALLEN$", "SANKT GALLEN", city)
        # the typescript's Ö reads as Ô ('KÔLN', 'GÔTTWEIG'); a city corrected
        # explicitly keeps its spelling (VENDÔME, whose Ô is real)
        if not fixed:
            city = city.replace("Ô", "Ö").replace("ô", "ö")
        n["city"] = city

        if city.upper().startswith("VATICAN"):
            # reassemble fonds+cote from library+shelfmark fields
            rest = n["shelf_library_raw"]
            if n["shelf_shelfmark_raw"]:
                rest = (rest + ", " + n["shelf_shelfmark_raw"]).strip(", ")
            rest = fix_vatican_shelfmark(rest)
            rest = re.sub(r"\s*,\s*", " ", rest).strip()   # drop stray fonds comma
            n["library"] = "Biblioteca Apostolica Vaticana"
            n["shelfmark"] = rest
        else:
            n["library"] = fix_library_ocr(n["shelf_library_raw"])
            n["shelfmark"] = n["shelf_shelfmark_raw"]
        ov = shelf_over.get((raw_city, n["shelf_library_raw"], n["shelf_shelfmark_raw"]))
        if ov:
            n["city"], n["library"], n["shelfmark"] = ov

        # finalise element: prefer one found in stage 4; else strip it here
        # (Vatican fonds carry the element inside the reassembled shelfmark)
        # element 'VII' read as 'VH' was not recognised, so the element stayed in
        # the shelfmark and split it from its volume (OCR pilot, 2026-12-04)
        n["shelfmark"] = re.sub(r"-VH$", "-VII", n["shelfmark"] or "")
        # numbers misread in the text layer, checked on the page image (2026-12-04)
        n["shelfmark"] = re.sub(r"^nouv\. aeq\. lat\. 1611(?=-|$)", "nouv. acq. lat. 1614", n["shelfmark"])
        n["shelfmark"] = re.sub(r"^lat\. 1303\$$", "lat. 13038", n["shelfmark"])
        n["shelfmark"] = re.sub(r"^C\. 129-13$", "C. 129-II", n["shelfmark"])   # Zürich, Sen. B. 273
        # Leiden 'Voss. lat. F. 70, tom. I': the fonds went into the library name
        mv = re.search(r",\s*([YV]oss\. lat\. [FQO]\. \d+)$", n["library"] or "")
        if n["city"] == "LEIDEN" and mv:
            n["library"] = n["library"][:mv.start()]
            n["shelfmark"] = "Voss" + mv.group(1)[4:] + ", " + n["shelfmark"]
            n["shelfmark"] = re.sub(r", tom\. H$", ", tom. II", n["shelfmark"])   # Q. 34, tom. II (page image)
        # Paris BN numbers printed without fonds are Latin (Munk Olsen cites
        # Delisle's Inventaire des manuscrits latins for them): 10401-V, 14499-II
        if n["city"] == "PARIS" and "nationale" in (n["library"] or "") \
                and re.fullmatch(r"\d{3,5}(?:-\S+)?", n["shelfmark"]):
            n["shelfmark"] = "lat. " + n["shelfmark"]
            n["library"] = re.sub(r",\s*lat\.?$", "", n["library"])   # 'nationale, lat' + '5763'
        bare, _eraw, ecanon, part = elements.split_element(n["shelfmark"])
        n["element"] = n.get("shelf_element") or ecanon or part
        n["shelfmark"] = bare

    # ---- city canonicalisation: merge diacritic-OCR variants of one city ----
    # Manuscript grouping already folds diacritics, but the place facet and the
    # per-place page slug key on the exact city string, so unmerged variants
    # (ZÜRICH / ZURICH) would double-count a city and collide at the same slug,
    # one page silently overwriting the other. Cluster by diacritic-folded form
    # and remap to a single representative; explicit place_overrides (applied
    # above) fix which spelling is canonical where frequency alone is wrong.
    city_count = Counter(n["city"] for n in notices)
    city_groups = defaultdict(list)
    for c in city_count:
        city_groups[city_cluster_key(c)].append(c)
    city_canon = {}
    for folded, variants in city_groups.items():
        # prefer a spelling without OCR tell-tales (a Y for V, a digit, a word
        # split by stray spaces) over a merely more frequent one
        def clean(c):
            return not re.search(r"\d|(?<=[AEIOU])Y|Y(?=[AEIOU])|\b\w{1,2} \w", c)
        rep = max(variants, key=lambda c: (clean(c), city_count[c], len(c), c))
        for c in variants:
            city_canon[c] = rep
    merged = {c: r for c, r in city_canon.items() if c != r}
    for n in notices:
        n["city"] = city_canon[n["city"]]

    # ---- library canonicalisation within a city ----
    # 1) explicit overrides, 2) cluster remaining spellings by edit distance <=2
    #    (merges OCR letter-swaps like Rijksuni[v/y]ersiteit, Sti[f/î]tsbibliothek)
    by_city_lib = defaultdict(Counter)
    for n in notices:
        by_city_lib[n["city"]][n["library"]] += 1
    lib_canon = {}
    for city, counter in by_city_lib.items():
        libs = sorted(counter, key=lambda l: (-counter[l], len(l)))  # frequent first
        reps = []            # chosen canonical representatives
        for lib in libs:
            folded = strip_diacritic_noise(lib)
            match = None
            for rep in reps:
                # never merge names that differ in their digits (Marciana Cl. 10
                # vs Cl. 14, Stiftsbibliothek 1394 vs 1396): those are shelfmark parts
                if re.sub(r"\D", "", lib) != re.sub(r"\D", "", rep):
                    continue
                if folded == strip_diacritic_noise(rep) or \
                   levenshtein(folded, strip_diacritic_noise(rep)) <= 2:
                    match = rep
                    break
            if match is None:
                reps.append(lib)
                match = lib
            lib_canon[(city, lib)] = match
    for n in notices:
        key = (n["city"], n["library"])
        n["library"] = lib_over.get(key) or lib_canon.get(key, n["library"])

    # ---- normalised shelfmark key for grouping ----
    for n in notices:
        n["shelf_key"] = normalise_shelf_key(n["city"], n["shelfmark"])
    # A notice may add the old number in parentheses ('Valenciennes 406 (388)').
    # Group it with the bare number when another notice in the city uses that.
    keys = {n["shelf_key"] for n in notices}
    n_old = 0
    for n in notices:
        m = re.match(r"^(.*\S)\s*\(\d+\)\s*$", n["shelfmark"] or "")
        if m:
            bare = normalise_shelf_key(n["city"], m.group(1))
            if bare != n["shelf_key"] and bare in keys:
                n["shelf_key"], n_old = bare, n_old + 1
    print(f"notices citing an old number grouped with the bare shelfmark: {n_old}")
    # An old signature in brackets ('Bamberg Class. 31 (E.III.22)') that the
    # OCR read two ways would split one manuscript in two: group notices whose
    # current shelfmark agrees when only that bracket differs. Part numbers
    # ('85 (vol. III)', 'Clm 29208 (7') are not old signatures and stay apart.
    RE_OLDSIG = re.compile(r"^(.*\S)\s*\((?!vol|pars|t\.)[A-Za-z]{1,3}\s*\.[^)]*\)\s*$", re.I)
    by_bare = defaultdict(set)
    for n in notices:
        m = RE_OLDSIG.match(n["shelfmark"] or "")
        if m:
            by_bare[(n["city"], n["library"], normalise_shelf_key(n["city"], m.group(1)))].add(n["shelf_key"])
    n_sig = 0
    for n in notices:
        m = RE_OLDSIG.match(n["shelfmark"] or "")
        if m:
            keys_ = by_bare[(n["city"], n["library"], normalise_shelf_key(n["city"], m.group(1)))]
            if len(keys_) > 1:
                n["shelf_key"], n_sig = min(keys_), n_sig + 1
    print(f"notices grouped across OCR variants of a bracketed old signature: {n_sig}")
    merge_ocr_variants(notices)

    # ---- fragments without a shelfmark number ('Fragm. s. c.', 's. c.') ----
    # Sharing 'MELK, Stiftsbibliothek, Fragm. s. c.' says only that two
    # fragments sit unnumbered in one library (or, with the library ignored by
    # the key, in two: Clare / Magdalene College, Cambridge). Such notices form
    # one book only where Munk Olsen links them (Vid. / cf.); otherwise each
    # stands alone. The component holding the earliest notice keeps the key.
    by_ref = {n["ref"]: n for n in notices}
    sc_groups = defaultdict(list)
    for n in notices:
        if not re.search(r"\d", n["shelf_key"].split("|", 1)[1]):
            sc_groups[n["shelf_key"]].append(n)
    n_split = 0
    for key, nn in sc_groups.items():
        if len(nn) < 2:
            continue
        parent = {n["ref"]: n["ref"] for n in nn}

        def find(r):
            while parent[r] != r:
                parent[r] = parent[parent[r]]
                r = parent[r]
            return r
        for n in nn:
            for x in n.get("xrefs", []):
                if x.get("target_ref") in parent:
                    parent[find(n["ref"])] = find(x["target_ref"])
        comps = defaultdict(list)
        for n in nn:
            comps[find(n["ref"])].append(n)
        order = lambda n: (vols.ORDER.index(n["source_volume"])
                           if n["source_volume"] in vols.ORDER else 99,
                           n["author_idx"], n["is_commentary"], float(n["number"]))
        ranked = sorted(comps.values(), key=lambda c: min(map(order, c)))
        for comp in ranked[1:]:
            first = min(comp, key=order)
            for n in comp:
                n["shelf_key_unsplit"] = n["shelf_key"]
                n["shelf_key"] = f'{key}|{first["ref"]}'
            n_split += 1
    print(f"unnumbered-fragment groups split into separate books: {n_split}")

    # ---- III.2 relocations: 'Voir Krakow, … (Apvl. B. 58.5**)' ----
    # The book of an earlier notice is now described under another notice (a
    # new location, or a part re-united with its codex): group the earlier
    # notice with that book, keeping its own shelfmark as a former one.
    by_ref = {n["ref"]: n for n in notices}
    for n in notices:
        t = by_ref.get(n.get("relocated_to"))
        if t and t["shelf_key"] != n["shelf_key"]:
            n["shelf_key_former"] = n["shelf_key"]
            n["shelf_key"] = t["shelf_key"]

    # ---- display shelfmark: the OCR reads V as Y ('Yoss. lat.' = Voss. lat.,
    # 'IY' = IV). Corrected after grouping, so keys and manuscript ids are
    # unchanged; the printed page (linked from each notice) is the authority.
    # Further display repairs in fix_shelf_ocr (0/O, I/l, split numbers).
    n_vy = 0
    for n in notices:
        fixed = fix_shelf_ocr(n["shelfmark"])
        if fixed != n["shelfmark"]:
            print(f"  shelfmark display fix: {n['shelfmark']!r} -> {fixed!r}") if fix_v_as_y(n["shelfmark"]) != fixed else None
            n["shelfmark"], n_vy = fixed, n_vy + 1
    print(f"shelfmarks OCR-corrected for display: {n_vy}")

    json.dump(notices, open(os.path.join(RAW, "notices_auth.json"), "w",
              encoding="utf-8"), ensure_ascii=False, indent=1)

    # ---- emit reviewable authority CSVs ----
    os.makedirs(AUTH, exist_ok=True)
    places = Counter((n["shelf_city_raw"], n["city"]) for n in notices)
    with open(os.path.join(AUTH, "places.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["raw_city", "canonical_city", "count"])
        for (raw, canon), c in sorted(places.items(), key=lambda x: -x[1]):
            w.writerow([raw, canon, c])
    libs = Counter((n["city"], n["shelf_library_raw"], n["library"]) for n in notices)
    with open(os.path.join(AUTH, "libraries.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["city", "raw_library", "canonical_library", "count"])
        for (city, raw, canon), c in sorted(libs.items(), key=lambda x: (-x[1])):
            w.writerow([city, raw, canon, c])

    # ---- report ----
    ncities = len({n["city"] for n in notices})
    nlibs = len({(n["city"], n["library"]) for n in notices})
    nkeys = len({n["shelf_key"] for n in notices})
    print(f"notices={len(notices)}  distinct cities={ncities}  "
          f"distinct (city,library)={nlibs}  distinct shelf_keys (manuscripts)={nkeys}")
    if merged:
        print("merged city spellings:", {k: v for k, v in sorted(merged.items())})
    vat = [n for n in notices if n["city"].upper().startswith("VATICAN")]
    print("\nVatican sample after repair:")
    for n in vat[:6]:
        print(f"  {n['ref']:12s} lib={n['library']!r} shelfmark={n['shelfmark']!r} key={n['shelf_key']!r}")
    print("\nLargest reconstructed manuscripts (most author-notices sharing a shelf_key):")
    keyc = Counter(n["shelf_key"] for n in notices)
    for k, c in keyc.most_common(8):
        refs = [n["ref"] for n in notices if n["shelf_key"] == k]
        print(f"  {c}x  {k}  -> {refs[:6]}")


if __name__ == "__main__":
    main()
