#!/usr/bin/env python3
"""
Stage 3d — the catalogue (Part 1) of Munk Olsen's Tome V (2020),
"Études et découvertes de 1987 à 2017".

Tome V is a 30-year update that folds in the six Chroniques (1991-2007) and
corrects them. Its first part is a catalogue built exactly like Tomes I-II:
fifty-eight author sections (Apicius-Vitruvius) plus the Florilèges and the
Essais de plume. Each author section runs

    Catvllvs                     <- author head (title case, U written V)
    Bibliographie                <- NOT read (cites sigla as '[C. 3]', '[A]')
      Éditions / Survie …
    Catalogue                    <- the block we read
      Manuscrits antérieurs au ixe siècle
      [A. 1] KÖLN, …  (I, p. 96).            <- supplement, back-ref to Tome I
      Manuscrits et fragments (s. ix-xii)
      [C. 1] BERN, …  (I, p. 96, III2, p. 12).
    • [Cc. 8] WOLFENBÜTTEL, …                <- bullet = a NEW manuscript
    Incipit et explicit                      <- NOT read
      #4. « … »

So, like III.2 and the Chroniques:
  * a siglum not yet known (Tomes I-II, III.2, a Chronique) -> a NEW notice;
  * a known siglum -> a SUPPLEMENT (new descriptions, datings, origins, a move).

Only the 'Catalogue' blocks are read; the 'Bibliographie' and 'Incipit et
explicit' blocks carry look-alike '[C. 3]' / '[Cc. 6]' tokens. The entry head
names the city, so a supplement is confirmed by the same shelfmark (OCR apart),
exactly as for the Chroniques. The scholars' datings quoted in '‘…’' inside
DESCR. lines are left to the reader; only Munk Olsen's own 'S. xii2.' line (read
in stage 4) revises the date facet.

Writes pipeline/_raw/tome5/{notices,supplements,qa}.json.
Run after 03c_chroniques.py (needs stage 02 of every volume, the addenda and the
chroniques, so a book first reported in a Chronique is supplemented, not doubled).
"""
import csv, difflib, json, os, re, unicodedata
import pymupdf
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
vols = SourceFileLoader("volumes", os.path.join(HERE, "volumes.py")).load_module()
seg = SourceFileLoader("seg", os.path.join(HERE, "02_segment.py")).load_module()
chr_ = SourceFileLoader("chr_", os.path.join(HERE, "03c_chroniques.py")).load_module()
CFG = vols.TOME5
OUT = os.path.join(vols.RAW, "tome5")

GREEK = chr_.GREEK
head_key = chr_.head_key
same_place = chr_.same_place
_city = chr_._city
head_line = chr_.head_line

# The catalogue is in a fixed author order (Apicius … Vitruvius, Florilèges),
# the same order as the Tome I-II chapters. We advance through that order and
# never jump back, so a work sub-head inside Cicero that happens to name an
# earlier author ('Cato Maior' = Cicero's De senectute) cannot reset the author.
ORDER_ABBR = [ab for ab, _n, _v, _i in vols.all_chapters()]
# acceptable normalised spellings of each author head (reverse of the Chroniques'
# HEADS map, plus the two the title-case gate there rejects)
KEYS = {}
for _k, _ab in chr_.HEADS.items():
    KEYS.setdefault(_ab, set()).add(_k)
KEYS.setdefault("Homer.", set()).update({"HOMERVS", "HOMERVSLATINVS"})
KEYS.setdefault("Ser. Samm.", set()).update({"QSERENVS", "SERENVS", "QVINTVSSERENVS"})

# a line that could be an author head: short, starts upper case, letters only
RE_HEADLIKE = re.compile(r"[A-ZÀ-Þ][A-Za-zÀ-ÿ. \xa0 ]{2,24}")


def head_match(s, pos):
    """If line s is the head of a forward author (within a short window of the
    current position pos), return that author's order index, else None."""
    if not RE_HEADLIKE.fullmatch(s.strip()):
        return None
    k = head_key(s)
    if not k:
        return None
    import difflib
    for j in range(pos + 1, min(pos + 4, len(ORDER_ABBR))):
        keys = KEYS.get(ORDER_ABBR[j], set())
        if k in keys or difflib.get_close_matches(k, keys, n=1, cutoff=0.86):
            return j
    return None

# running heads: the page number, the verso title, the recto catalogue title
RE_RUNHEAD = re.compile(
    r"^(\d{1,3}|L[’'`]étude des auteurs classiques.*|"
    r"Catalogue des manuscrits classiques latins.*)$", re.I)
# a reference back to an earlier volume on the heading line, Tome V's own form:
# '(I, p. 83)', '(I, p. 91, III2, p. 12)', '(II, p. 256)'
RE_BACKREF = re.compile(r"\(\s*(I{1,2}|III2|1{1,2})\s*,\s*p\.\s*(\d+)")
# one entry for consecutive notices of a book: '[C. 114-C. 115] MÜNCHEN, …'
RE_RANGE_HEAD = re.compile(
    r"^\s*\[\s*([ABC])\s*([ce])?\s*\.\s*(\d+(?:\.\d+)?)\s*[-–]\s*"
    r"(?:[ABC]\s*[ce]?\s*\.\s*)?(\d+(?:\.\d+)?)\s*\]")
# section heads, each alone on its line (exact, so the recto running head
# 'Catalogue des manuscrits …' and bibliographic 'Katalog …' never match)
SEC_CATALOGUE = "catalogue"
SEC_BIBLIO = "bibliographie"
# these end the catalogue block of an author
RE_INCIPIT = re.compile(r"^\s*(Incipit et explicit|Fragmenta|Essais de plume|"
                        r"Probationes pennae)\s*$", re.I)

# --- sigla quoted in prose (Part 3) and in the Table des planches -----------
# '[Cic. C. 175]', '[Ivst. B. 25]', '[Hor. Cc. 23.4]', '[Hor, C. 189]',
# '[III2, Floril. C. 11]', '[Lvcan. Cc. 5.5, Ov. Cc. 7.7]' (two in one bracket),
# '[Verg. 255.5]' (no class letter). Munk Olsen writes U as V ('Lvcan.').
# The second word of a two-word author is one of a CLOSED list, so a class
# token ('Cc.') can never be swallowed into the author ('Hor. Cc' -> wrong).
RE_BRACKET = re.compile(r"\[([^\[\]]{2,90})\]")
RE_SIG_IN = re.compile(
    r"(?:III[12]\s*,\s*)?"
    r"([A-Z][A-Za-z]{1,9})\.?(?:\s+(Min|Max|Fl|Samm|Sic|Flacc)\.?)?\s*[.,]?\s*"
    r"(?:([ABC])\s*(c)?\s*\.\s*)?"
    r"(\d+(?:\.\d+)?)")

# Munk Olsen catalogue abbreviation (as printed, V for U) -> Serendip chapter abbr
_ABBR_CANON = {}
for _ab in ([a for a, _n, _v, _i in vols.all_chapters()]):
    _ABBR_CANON[re.sub(r"[^A-Z]", "", _ab.upper().replace("U", "V"))] = _ab


def canon_abbr(tok):
    """'Ivst.' -> 'Iustin.', 'Lvcan.' -> 'Lucan.', 'Dictys' -> 'Dict.'; else None."""
    k = re.sub(r"[^A-Z]", "", tok.upper().replace("U", "V"))
    if not k:
        return None
    if k in _ABBR_CANON:
        return _ABBR_CANON[k]
    # a longer or shorter spelling of exactly one chapter key ('Ivst', 'Dictys')
    pref = {v for kk, v in _ABBR_CANON.items() if kk.startswith(k) or k.startswith(kk)}
    return next(iter(pref)) if len(pref) == 1 else None


def sigs_in(text):
    """Every siglum quoted in brackets in a text, as printed but with the author
    canonicalised: [(author, class or None, number, printed)]. Run on text whose
    line breaks are already spaces, so a bracket wrapped over two lines is read."""
    out = []
    for mb in RE_BRACKET.finditer(text):
        for m in RE_SIG_IN.finditer(mb.group(1)):
            a = m.group(1) + (f". {m.group(2)}." if m.group(2) else ".")
            ab = canon_abbr(a)
            if not ab:
                continue
            cls = (m.group(3) + ("c" if m.group(4) else "")) if m.group(3) else None
            out.append((ab, cls, m.group(5),
                        f"{ab} {cls}. {m.group(5)}" if cls else f"{ab} {m.group(5)}"))
    return out


def resolve(ab, cls, num, known):
    """The corpus ref a quoted siglum names, else None. No class letter: accept
    the one class that exists. A class that does not exist: try B<->C (Munk Olsen
    re-classed some books between volumes, e.g. Quint. B. 45 -> C. 45)."""
    if cls is None:
        hits = [f"{ab} {c}. {num}" for c in ("A", "B", "C", "Ac", "Bc", "Cc")
                if f"{ab} {c}. {num}" in known]
        return hits[0] if len(hits) == 1 else None
    ref = f"{ab} {cls}. {num}"
    if ref in known:
        return ref
    other = {"B": "C", "C": "B"}.get(cls[0])
    alt = f"{ab} {other}{cls[1:]}. {num}" if other else None
    return alt if alt in known else None


def norm(s):
    """Accent- and punctuation-free upper case, for gating a match by a token."""
    s = unicodedata.normalize("NFKD", s or "")
    return re.sub(r"[^A-Z0-9]", "", "".join(c for c in s if not unicodedata.combining(c)).upper())


def city_in(city, text):
    """Is this city named at the head of a notice? Compared with the heading's
    first segment (after the siglum, up to the first comma), allowing an OCR
    slip: '’s-Gravenhage' vs the heading '[C. 175] VGRAVENHAGE, …'."""
    c = norm(city)
    if not c or not text:
        return False
    head = re.sub(r"^\s*\[[^\]]*\]\s*", "", text.splitlines()[0])
    seg = norm(head.split(",")[0])
    return c in seg or difflib.SequenceMatcher(None, c, seg).ratio() >= 0.85


# --- Part 3, ch. I: "Manuscrits perdus, retrouvés ou déplacés" (pp. 503-505) --
# About thirty statements, each a different sentence shape, on three pages that
# will never change: read from a curated table (pipeline/tome5_part3.csv), which
# this stage VALIDATES against the page text rather than parsing the prose.
PART3_CSV = os.path.join(HERE, "tome5_part3.csv")
PART3_PDF = (501, 503)            # pdf indices; printed page = pdf index + 2
PLATES_PDF = 587                  # Table des planches, printed p. 589


def load_part3():
    if not os.path.exists(PART3_CSV):
        return []
    with open(PART3_CSV, encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if r.get("printed", "").strip()]


def validate_part3(doc, rows):
    """Every siglum on pp. 503-505 is covered by the table, and every table siglum
    is on its page. A mismatch stops the build: the table is out of step."""
    seen = set()
    for p in range(PART3_PDF[0], PART3_PDF[1] + 1):
        txt = re.sub(r"\s*\n\s*", " ", doc[p].get_text())
        for _ab, _c, _n, printed in sigs_in(txt):
            seen.add((p + 2, printed))
    table = set()
    for r in rows:
        pg = int(r["printed_page"])
        table.add((pg, r["printed"].strip()))
        if r.get("other", "").strip():
            table.add((pg, r["other"].strip()))
    missing, unseen = sorted(seen - table), sorted(table - seen)
    if missing or unseen:
        raise SystemExit(f"[Tome V] tome5_part3.csv out of step with pp. 503-505:\n"
                         f"  on the page, not in the table: {missing}\n"
                         f"  in the table, not on the page: {unseen}")
    return len(seen)


def parse_plates(doc):
    """Table des planches: 'Planche IV : Sankt Gallen, Stiftsbibliothek, 868,
    p. 55 : [Hor. Cc. 23.4]' -> [(plate, city, folio, [sigla])]. Rows VIII-X lack
    the colon before the bracket; row VI names two sigla."""
    out = []
    for ln in doc[PLATES_PDF].get_text().splitlines():
        m = re.match(r"^\s*Planche\s+([IVX]+)\s*:\s*(.+?),\s*((?:f|p)\.\s*[^,\[:]+?)\s*:?\s*(\[.+\])\s*$", ln)
        if m:
            out.append((m.group(1), m.group(2).split(",")[0].strip(),
                        m.group(3).replace("\xa0", " ").strip(), sigs_in(m.group(4))))
    return out


def printed_page(page_text, prev):
    for s in page_text.splitlines()[:3]:
        if re.fullmatch(r"\s*\d{1,3}\s*", s):
            return int(s)
    return prev + 1 if prev else None


def is_section_head(s):
    """A standalone 'Catalogue' / 'Bibliographie' heading -> its key, else None."""
    t = s.strip().rstrip(".").lower()
    if t == SEC_CATALOGUE:
        return "catalogue"
    if t == SEC_BIBLIO:
        return "biblio"
    return None


def flatten(doc):
    """[(stripped_line, raw_line, pdf_index, printed_page)] over Part 1, running
    heads dropped."""
    lo, hi = CFG["catalogue_pdf"]
    out, pp = [], None
    for p in range(lo, min(hi + 1, len(doc))):
        txt = doc[p].get_text()
        pp = printed_page(txt, pp)
        for raw_ln in txt.splitlines():
            s = raw_ln.strip()
            if not s or RE_RUNHEAD.match(s):
                continue
            out.append((s, raw_ln, p, pp))
    return out


def segment():
    doc = pymupdf.open(CFG["pdf"])
    lines = flatten(doc)
    entries = []
    pos, author, section, block = -1, None, None, 0
    cur = None

    def close():
        nonlocal cur
        if cur:
            cur["text"] = cur["text"].strip()
            entries.append(cur)
            cur = None

    def next_nonempty(i):
        return lines[i + 1][0] if i + 1 < len(lines) else ""

    for i, (s, raw_ln, p, pp) in enumerate(lines):
        # Part 2 (medieval libraries) begins: stop reading the catalogue
        if s.upper().startswith(CFG["part2_head"]):
            break
        # an author head: a forward author in the catalogue order whose section
        # opens (every author section is headed 'Name' then 'Bibliographie')
        j = head_match(s, pos)
        if j is not None and (j == pos + 1
                              or re.match(r"^Bibliographie\b", next_nonempty(i), re.I)):
            close()
            pos, author, section, block = j, ORDER_ABBR[j], None, block + 1
            continue
        sec = is_section_head(s)
        if sec is not None:
            close()
            section = sec
            continue
        if RE_INCIPIT.match(s):
            close()
            section = "incipit"
            continue
        if author is None or section != "catalogue":
            continue
        # a bullet marks a new manuscript: '• [Cc. 8] WOLFENBÜTTEL, …'
        ln_n = raw_ln.translate(GREEK)
        bullet = bool(re.match(r"^\s*[•·●▪]\s*(?=\[)", ln_n))
        ln_n = re.sub(r"^\s*[•·●▪]\s*(?=\[)", "", ln_n)
        sg = seg.match_siglum(ln_n)
        mr = RE_RANGE_HEAD.match(ln_n)
        if mr and not sg:
            sg = (mr.group(1), bool(mr.group(2)), mr.group(3), None)
        if sg:
            close()
            letter, comm, num, end = sg
            sig = f"{letter}{'c' if comm else ''}. {num}"
            head = ln_n if end is None else f"[{sig}] " + ln_n[end:]
            cur = {"source_volume": CFG["id"], "section": "tome5",
                   "author_abbr": author, "letter": letter,
                   "is_commentary": comm, "number": num, "siglum": sig,
                   "ref": f"{author} {sig}", "printed_page": pp,
                   "pdf_index": p, "block": block, "text": head.strip() + "\n"}
            if bullet:
                cur["bullet"] = True
            if mr:
                cur["range_to"] = mr.group(4)
        elif cur:
            cur["text"] += s + "\n"
    close()
    return entries


def main():
    os.makedirs(OUT, exist_ok=True)
    if not os.path.exists(CFG["pdf"]):
        print(f"[{CFG['label']}] PDF not found, skipping:", CFG["pdf"])
        return

    # the accumulated corpus so far: Tomes I-II, then III.2, then the Chroniques
    base, meta = {}, {}
    chap_vol = {ab: v for ab, _n, v, _i in vols.all_chapters()}
    for v in vols.ORDER:
        for n in json.load(open(os.path.join(vols.raw_dir(v), "notices.json"), encoding="utf-8")):
            base[n["ref"]] = n
        for c in json.load(open(os.path.join(vols.raw_dir(v), "chapters.json"), encoding="utf-8")):
            meta[c["abbr"]] = c
    for sub in ("addenda", "chroniques"):
        f = os.path.join(vols.RAW, sub, "notices.json")
        if os.path.exists(f):
            for n in json.load(open(f, encoding="utf-8")):
                base.setdefault(n["ref"], n)

    entries = segment()
    # expand '[C. 114-C. 115]' joint entries
    ex = []
    for e in entries:
        if e.get("range_to") and re.fullmatch(r"\d+", e["number"]) and re.fullmatch(r"\d+", e["range_to"]):
            cls = e["letter"] + ("c" if e["is_commentary"] else "")
            for k in range(int(e["number"]), int(e["range_to"]) + 1):
                ex.append({**e, "number": str(k), "siglum": f"{cls}. {k}",
                           "ref": f"{e['author_abbr']} {cls}. {k}", "joint": True})
        else:
            ex.append(e)

    # Index the corpus for the re-numbering fallback by (author, class, city,
    # shelfmark digits, ELEMENT). The element (-I … -VI, -FDG, -REL) matters:
    # St-Gallen 868-I and 868-IV are different notices, so they must not fold
    # together. The class (B / C / Cc) matters too, so a C is never folded into
    # a Cc. Only an exact match on all of these counts as a re-numbering.
    def cls_of(letter, comm):
        return letter + ("c" if comm else "")

    def shelf_key(txt):
        core = chr_._core(txt)
        if not core:
            return None
        head = re.split(r"\s?[({]\s?(?=[IVX1l]{1,3}\s*,?\s*p|III2|Chron|anc|olim)",
                        re.sub(r"^\s*\[[^\]]*\]\s*", "", txt.splitlines()[0]))[0]
        m = re.search(r"-\s*((?:[IVXL]+|FDG|REL|FG|GARDE)(?:\s?\([^)]*\))?)\s*[.,]?\s*$", head, re.I)
        elem = re.sub(r"\s", "", m.group(1).upper().replace("L", "I")) if m else ""
        return (_city(txt), core, elem)

    def key_of(n):
        k = shelf_key(n["text"])
        return (n.get("author_abbr"), cls_of(n.get("letter", ""), n.get("is_commentary")), k) if k else None

    by_shelf = {}
    for r, n in base.items():
        kk = key_of(n)
        if n.get("author_abbr") and kk:
            by_shelf.setdefault(kk, set()).add(r)

    # cities renamed between Munk Olsen's volumes are not a different place
    REN = {"SANKTPETERSBURG": "LENINGRAD", "SANKTPETERSBORG": "LENINGRAD",
           "STPETERSBURG": "LENINGRAD", "PETROGRAD": "LENINGRAD"}

    def city_like(a, b):
        ca, cb = _city(a), _city(b)
        ca, cb = REN.get(ca, ca), REN.get(cb, cb)
        return bool(ca and cb) and difflib.SequenceMatcher(None, ca, cb).ratio() >= 0.7

    new, supp, new_refs = [], {}, set()
    qa = {"letter_swaps": [], "resiglum": [], "unplaced": [], "collision": [],
          "ocr_variant": [], "new_bulleted": 0, "new_unbulleted": 0, "chronique_overlap": 0,
          "part3_alias": [], "part3_applied": [], "part3_review": [],
          "plates": [], "plates_unresolved": []}

    # Part 3 (pp. 503-505), from the curated table, checked against the page.
    # A book that moved AND was re-numbered, where Part 1 prints only the new
    # siglum (Münster 716 [Stat. C. 69] -> Düsseldorf K2 : F 49 [Stat. C. 21.5]):
    # the new siglum is an ALIAS of the old notice, so its Part 1 entry becomes a
    # supplement there (carrying the new shelfmark), not a second manuscript.
    doc = pymupdf.open(CFG["pdf"])
    p3rows = load_part3()
    n_p3_sigla = validate_part3(doc, p3rows) if p3rows else 0
    alias = {}
    for r in p3rows:
        if r["kind"] == "moved_alias":
            old = resolve(*sigs_in(f"[{r['printed']}]")[0][:3], base)
            if old:
                alias[r["other"].strip()] = (old, r["now_at"].strip())

    for e in ex:
        h = head_line(e["text"])
        has_back = bool(RE_BACKREF.search(h))
        kk = key_of(e)
        other = {"B": "C", "C": "B"}.get(e["letter"])
        alt = f"{e['author_abbr']} {other}{'c' if e['is_commentary'] else ''}. {e['number']}" if other else None
        shelf_cands = (by_shelf.get(kk, set()) - {e["ref"]}) if kk else set()

        decision = None
        if e["ref"] in base and same_place(base[e["ref"]]["text"], e["text"]):
            decision = ("supp", e["ref"])
        elif e["ref"] in alias and e["ref"] not in base and city_in(alias[e["ref"]][1].split(",")[0], e["text"]):
            old, now_at = alias[e["ref"]]
            qa["part3_alias"].append((e["ref"], old, now_at))
            e["siglum_as_printed"], e["ref"], e["now_at"] = e["siglum"], old, now_at
            decision = ("supp", old)
        elif alt and alt in base and same_place(base[alt]["text"], e["text"]):
            qa["letter_swaps"].append((e["ref"], alt))
            e["siglum_as_printed"], e["ref"] = e["siglum"], alt
            decision = ("supp", alt)
        elif e["ref"] not in base and len(shelf_cands) == 1:
            # same author, class, city, shelfmark AND element under a different
            # number: a genuine re-numbering of a notice already in the corpus.
            # Supplement it; its stored (clean) shelfmark is kept.
            ref2 = next(iter(shelf_cands))
            qa["resiglum"].append((e["ref"], ref2))
            e["siglum_as_printed"], e["ref"] = e["siglum"], ref2
            decision = ("supp", ref2)
        elif e["ref"] in base:
            # the siglum is already taken but the shelfmark differs. The entry's
            # back-reference to the Tome I/II page settles identity: if it names
            # the page the existing notice is printed on, it is that same notice
            # (a city renamed Leningrad->Sankt Peterburg, a heading the OCR
            # garbled CHARLETOLE->Charleville, or a shelfmark Munk Olsen
            # corrected) -> a supplement, the stored shelfmark kept. A bulleted
            # entry, or one that neither the page nor the city confirms, is a
            # collision we cannot resolve -> left for review.
            b = base[e["ref"]]
            mb = RE_BACKREF.search(h)
            same_notice = False
            if mb:
                vol = {"1": "I", "11": "II"}.get(mb.group(1), mb.group(1))
                same_notice = (vol in ("I", "II") and b.get("volume") == vol
                               and b.get("printed_page")
                               and abs(b["printed_page"] - int(mb.group(2))) <= 3)
            if e.get("bullet"):
                qa["collision"].append((e["ref"], e["text"].splitlines()[0][:90]))
                decision = ("unplaced", None)
            elif same_notice or city_like(b["text"], e["text"]):
                qa["ocr_variant"].append((e["ref"], e["text"].splitlines()[0][:90]))
                decision = ("supp", e["ref"])
            else:
                qa["collision"].append((e["ref"], e["text"].splitlines()[0][:90]
                                        + "  ||base: " + b["text"].splitlines()[0][:50]))
                decision = ("unplaced", None)
        elif has_back and not e.get("bullet"):
            # points back to an earlier volume but did not match: leave for review.
            # (A BULLETED entry is new by Munk Olsen's own mark; its back-reference
            # then names the same codex's other notices, e.g. '• [Floril. C. 15.5]
            # EDINBURGH, … D.b.IV.6-II (I, p. 14, 67)', so it is not held back.)
            qa["unplaced"].append((e["ref"], e["text"].splitlines()[0][:90]))
            decision = ("unplaced", None)
        else:
            decision = ("new", None)

        kind, ref = decision
        if kind == "supp":
            if str(base[ref].get("source_volume", "")).startswith("Chron."):
                qa["chronique_overlap"] += 1
            s_ = {f: e[f] for f in ("source_volume", "section", "printed_page", "pdf_index", "text")}
            if e.get("siglum_as_printed"):
                # Tome V printed this notice under a different siglum (a
                # re-numbering or a letter the OCR swapped): show it on the page
                s_["resiglum"] = e["siglum_as_printed"]
            if e.get("now_at"):
                # only a move confirmed by Part 3's table (see alias above)
                s_["now_at"] = e["now_at"]
            supp.setdefault(ref, []).append(s_)
        elif kind == "unplaced":
            continue
        else:
            if e["author_abbr"] not in meta or e["ref"] in base or e["ref"] in new_refs:
                qa["unplaced"].append((e["ref"], e["text"].splitlines()[0][:90]))
                continue
            c = meta[e["author_abbr"]]
            n = {**e, "volume": chap_vol.get(e["author_abbr"]),
                 "author_name": c.get("name", e["author_abbr"]),
                 "author_idx": c.get("idx"), "roman": c.get("roman")}
            new.append(n)
            base[e["ref"]] = n
            new_refs.add(e["ref"])
            if kk:
                by_shelf.setdefault(kk, set()).add(e["ref"])
            qa["new_bulleted" if e.get("bullet") else "new_unbulleted"] += 1

    # --- Part 3 statements, each gated: the resolved notice's own heading must
    # contain the table's 'match' token (a city or shelfmark), so a siglum the
    # page and the corpus disagree on (Liv. C. 27: Donaueschingen on the page,
    # München in Tome II) is held for review, never applied.
    def head_of(ref):
        return base[ref]["text"].splitlines()[0] if ref in base else ""

    def p3_supp(r, **kw):
        return {"source_volume": CFG["id"], "section": "part3",
                "printed_page": int(r["printed_page"]), "pdf_index": int(r["printed_page"]) - 2,
                "text": "", "p3_kind": r["kind"], **kw}

    aliased = {old for _new, old, _at in qa["part3_alias"]}
    for r in p3rows:
        if r["kind"] == "moved_alias":
            # the move itself was applied inside the catalogue loop; cite p. 505 too
            old = alias.get(r["other"].strip(), (None,))[0]
            if old in aliased and r.get("label", "").strip():
                supp.setdefault(old, []).append(p3_supp(r, p3_label=r["label"].strip()))
                qa["part3_applied"].append((r["printed_page"], r["printed"], r["kind"], old))
            elif old not in aliased:
                qa["part3_review"].append((r["printed_page"], r["printed"], r["kind"], old, "alias not applied"))
            continue
        ab, cls, num, _pr = sigs_in(f"[{r['printed']}]")[0]
        ref = resolve(ab, cls, num, base)
        tok = norm(r.get("match", ""))
        if not ref or (tok and tok not in norm(head_of(ref))):
            qa["part3_review"].append((r["printed_page"], r["printed"], r["kind"],
                                       ref, head_of(ref)[:70] if ref else None))
            continue
        if r["kind"] == "moved":
            o = sigs_in(f"[{r['other']}]")[0]
            tgt = resolve(o[0], o[1], o[2], base)
            if not tgt or tgt == ref:
                qa["part3_review"].append((r["printed_page"], r["printed"], r["kind"], tgt, "target"))
                continue
            s_ = p3_supp(r, relocated_to=tgt)
        else:
            # a note only. No shelfmark is rewritten here: a book that kept its
            # siglum may be a codex discissus of which only one part moved
            # (Liv. C. 27 = München Clm 29224 (2) + Donaueschingen A.II.16).
            s_ = p3_supp(r, p3_label=r["label"].strip())
        supp.setdefault(ref, []).append(s_)
        qa["part3_applied"].append((r["printed_page"], r["printed"], r["kind"], ref))

    # --- the plates (Table des planches, p. 589): plate number and folio only,
    # linked to Persée's 'Planches hors-texte'; the images are never copied.
    # Gate: the plate's city must be the resolved notice's city.
    for plate, city, folio, sl in parse_plates(doc):
        for ab, cls, num, printed in sl:
            ref = resolve(ab, cls, num, base)
            if ref and city_in(city, base[ref]["text"]):
                supp.setdefault(ref, []).append({
                    "source_volume": CFG["id"], "section": "planche", "printed_page": PLATES_PDF + 2,
                    "pdf_index": PLATES_PDF, "text": "", "plate": plate, "plate_folio": folio})
                qa["plates"].append((plate, printed, ref))
            else:
                qa["plates_unresolved"].append((plate, printed, ref, city))

    json.dump(new, open(os.path.join(OUT, "notices.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(supp, open(os.path.join(OUT, "supplements.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    n_cat = sum(1 for v in supp.values() for s_ in v if s_["section"] == "tome5")
    qa.update(n_entries=len(ex), n_new=len(new), n_supplemented=len(supp),
              n_supplements=sum(len(v) for v in supp.values()),
              n_supplements_catalogue=n_cat)
    json.dump(qa, open(os.path.join(OUT, "qa.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[{CFG['label']}] catalogue: {len(ex)} entries -> {len(new)} new notices "
          f"({qa['new_bulleted']} bulleted, {qa['new_unbulleted']} not), "
          f"{n_cat} supplements to known notices "
          f"({len(qa['resiglum'])} re-numbered, {len(qa['letter_swaps'])} letter swaps, "
          f"{qa['chronique_overlap']} supplementing a Chronique notice, {len(qa['unplaced'])} unplaced)")
    print(f"[{CFG['label']}] Part 3 (pp. 503-505): {n_p3_sigla} distinct sigla on the pages, all in the table; "
          f"{len(qa['part3_applied'])} statements applied, {len(qa['part3_alias'])} re-numbered moves, "
          f"{len(qa['part3_review'])} held for review")
    print(f"[{CFG['label']}] plates: {len(qa['plates'])} sigla linked, "
          f"{len(qa['plates_unresolved'])} unresolved")


if __name__ == "__main__":
    main()
