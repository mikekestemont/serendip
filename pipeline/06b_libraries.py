#!/usr/bin/env python3
"""
Tome III.1, chapter III: medieval libraries of corporate bodies.

Munk Olsen's Tome III.1 (1987) lists, for every medieval library with a
known classical book, (a) the surviving manuscripts that can be traced to it
("Manuscrits conservés", each cited by its catalogue siglum, e.g. Verg. C. 77)
and (b) the medieval inventories of its books, with the classical items
they mention ("CLASS."). These are two different kinds of evidence:

  holding  a manuscript that survives and is described in Tomes I-II;
           joined to a Serendip manuscript through its siglum.
  mention  an item in a medieval book list; the book itself may be lost.
           Kept apart, and shown apart, on the site.

Facts only, as for the notices: library name, founding, diocese, the date
and shelfmark of each inventory, the author of each mention with a short
quotation of the medieval list's own words, and the kind of evidence for
each holding (ex-libris, copied there, listed in an inventory...). Munk
Olsen's prose (bibliographies, descriptions of the inventories, his
commentary on the evidence) is not published; the printed page is linked.

Input:  _raw/munk-olsen-tome3-1-bibliotheques.pdf (cached as _raw/t3/pages.json)
Output: site/data/libraries.json, _raw/t3/libraries_audit.txt
Run:    python3 -I 06b_libraries.py   (after 06_assemble.py, before 07_site.py)
"""
import json, os, re, unicodedata
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "_raw")
PDF = os.path.join(RAW, "munk-olsen-tome3-1-bibliotheques.pdf")
CACHE = os.path.join(RAW, "t3", "pages.json")
DATA = os.path.join(HERE, "..", "site", "data")
AUDIT = os.path.join(RAW, "t3", "libraries_audit.txt")
PERSEE = "https://www.persee.fr/doc/dirht_0073-8212_1987_cat_26_31"   # from the PDF's Persée cover sheet
PAGE_OFFSET = 5                       # pdf index = printed page + 5
CH3 = (28, 286)                       # pdf pages of chapter III (pp. 23-280)
QUOTE_MAX = 90                        # characters of a medieval list's own words

# ---------------------------------------------------------------- text

def pages():
    if not os.path.exists(CACHE):
        import pymupdf
        d = pymupdf.open(PDF)
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        json.dump([{"pdf": i, "text": d[i].get_text()} for i in range(len(d))],
                  open(CACHE, "w"), ensure_ascii=False)
    return json.load(open(CACHE, encoding="utf-8"))


RE_RUNHEAD = re.compile(r"^(\d{1,3}|BIBLIOTH[EÈ]QUES DE PERSONNES MO[RB]ALES|CHAPITRE III|"
                        r"LES BIBLIOTH[EÈ]QUES DES PERSONNES MORALES|"
                        r"[A-ZÀ-Ý][A-ZÀ-Ý'’ .()-]*[A-ZÀ-Ý)] [—-] [A-ZÀ-Ý][A-ZÀ-Ý'’ .()-]*[A-ZÀ-Ý)])$")


def lines():
    """(pdf, line) for chapter III, running heads removed."""
    out = []
    for p in pages()[CH3[0]:CH3[1]]:
        ls = [l.rstrip() for l in p["text"].split("\n")]
        for k, l in enumerate(ls):
            s = l.strip()
            if not s:
                continue
            if k < 4 and RE_RUNHEAD.match(s) and "," not in s:
                continue
            # a field can start mid-line ("... 1 col. LOC. F. 1 : ... CLASS. « ... »"): split it off
            for part in re.split(r"\s(?=(?:LOC|CLASS|GLASS)[.,]\s)", s):
                out.append((p["pdf"], part))
    return out


# ---------------------------------------------------------------- authors

def author_aliases():
    """Printed abbreviation (as OCR'd, with small-caps V) -> Serendip author abbr."""
    from importlib.machinery import SourceFileLoader
    VOLUMES = SourceFileLoader("volumes", os.path.join(HERE, "volumes.py")).load_module().VOLUMES
    abbrs = [a for v in VOLUMES.values() for a, _ in v.get("chapters", [])]
    al = {}
    for a in abbrs:
        al[a] = a
        al[a.replace("u", "v").replace("U", "V")] = a
    al.update({"Ivst.": "Iustin.", "Gic.": "Cic.", "Cie.": "Cic.", "Yerg.": "Verg.",
               "Vitb.": "Vitr.", "Florii.": "Floril.", "Apvi.": "Apul.", "Sale.": "Sall.",
               "Hvg.": "Hyg.", "Lvcr.": "Lucr.", "Qvint.": "Quint.",
               "Svet.": "Suet.", "Cvrt.": "Curt.", "Plavt.": "Plaut.", "Colvm.": "Colum.",
               "Pvblil.": "Publil.", "Ivv.": "Iuv.", "Iw.": "Iuv.", "Iyv.": "Iuv.",
               "Lvqan.": "Lucan.", "Gvrt.": "Curt.", "Dares.": "Dares",
               # authors outside Munk Olsen's author chapters, kept with their printed abbreviation
               "Sil.": "Sil.", "Sept. Ser.": "Sept. Ser.", "Apvl.": "Apul.", "Lvcan.": "Lucan."})
    return al


ALIAS = author_aliases()
_ab = "|".join(sorted((re.escape(a) for a in ALIAS), key=len, reverse=True))
RE_SIGLUM = re.compile(rf"(?<![A-Za-z])({_ab})\s+(Ac|Ae|Bc|Be|Cc|Ce|A|B|C|G)\.\s?(\d+(?:\.\d+)?)(\**)")
RE_MENTION_START = re.compile(rf"^(?:Cf\.\s+)?({_ab})\s*(?=«|comm\.|gl\.|\(|[A-Z]?[a-z]*\s*«)")


def sigla_in(txt):
    """All sigla in txt, including the abbreviated second half of a range: Cic. C. 141-C. 142."""
    out = []
    for m in RE_SIGLUM.finditer(txt):
        out.append(siglum_ref(m))
        tail = re.match(r"\s*[-–]\s*(Ac|Bc|Cc|Ce|Be|A|B|C)\.\s?(\d+(?:\.\d+)?)", txt[m.end():])
        if tail:
            letter = {"Ce": "Cc", "Be": "Bc"}.get(tail.group(1), tail.group(1))
            out.append(f"{ALIAS[m.group(1)]} {letter}. {tail.group(2)}")
    return out


def siglum_ref(m):
    a, letter, num = ALIAS[m.group(1)], m.group(2), m.group(3)
    # small-caps "c" of the commentary sigla (Cc., Bc., Ac.) is often read as "e"; G is an OCR C
    letter = {"G": "C", "Ce": "Cc", "Be": "Bc", "Ae": "Ac"}.get(letter, letter)
    return f"{a} {letter}. {num}"


# ---------------------------------------------------------------- segment

RE_HEAD = re.compile(r"^((?:(?:Le|La|Les|L['’])\s*)?[A-ZÀ-ÝŒ0-9][A-ZÀ-ÝŒ0-9a-zß'’\-\s]*?(?:\s*[({\[][^)}\]]*[)}\]])*)\s*[,.]?\s*(?:,\s*(.*)|[({\[](.*)|\.?\s*)$")
RE_FOND = re.compile(r"^(Fond\.|Dioc\.|Voir\s)")
RE_NOT_HEAD = re.compile(r"^(DESCR|DESGR|INV|INY|LOC|CLASS|GLASS|ÉD|ED|ËD|FACS|BIBL|MBK|CAT|II|III|IV|XI|XII|S\.|A\.|\d)")


def capsy(s):
    """Does s open with a headword in capitals (allowing OCR digits and stray letters)?"""
    w = re.sub(r"^(?:Le|La|Les|L['’])\s*", "", s)
    run = re.match(r"[A-ZÀ-ÝŒ0-9'’ \-]*", w).group(0)
    return sum(c.isalpha() for c in run) >= 3


RE_SEC_LINE = re.compile(r"^(Bibliographie|Sources|Manuscrits conserv)")


def is_heading(ls, i):
    s = ls[i][1]
    if RE_NOT_HEAD.match(s) or RE_FOND.match(s) or not capsy(s):
        return False
    if i > 0 and not re.search(r"[.)}\]]\s*$", ls[i - 1][1]) and capsy(ls[i - 1][1]):
        return False                              # continuation of a wrapped heading
    for j in range(i + 1, min(i + 3, len(ls))):
        if RE_FOND.match(ls[j][1]):
            return True
        if capsy(ls[j][1]):
            break
    # regions, dioceses and towns have no "Fond." line: "NAPLES, région." + a section heading
    return (re.match(r"^[^,]{3,40}, (région|diocèse|ville|province)\b", s) is not None
            and i + 1 < len(ls) and RE_SEC_LINE.match(ls[i + 1][1]) is not None)


def segment(ls):
    starts = [i for i in range(len(ls)) if is_heading(ls, i)]
    ents = []
    for a, b in zip(starts, starts[1:] + [len(ls)]):
        ents.append(ls[a:b])
    return ents


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")



# Headwords the OCR garbled, read against the printed page (Tome III.1, ch. III).
PLACE_FIX = {
    "B0BB10": "BOBBIO", "CANTO RB ËRY": "CANTORBÉRY", "C AXT O I1B É R Y": "CANTORBÉRY",
    "AVELLAXA": "AVELLANA", "AVRAXCHES": "AVRANCHES", "CORDOTJE": "CORDOUE", "MIND EN": "MINDEN",
    "BONNE VAL": "BONNEVAL", "EYESHAM": "EVESHAM", "G AND": "GAND", "WEEVGARTEN": "WEINGARTEN",
    "WALD HAUSEN IM STRUDENGAU": "WALDHAUSEN IM STRUDENGAU", "SAXT’AXGELO-IN-FORMIS": "SANT’ANGELO-IN-FORMIS",
    "SAINT-MJHIEL": "SAINT-MIHIEL", "SAINT-MA CAIRE": "SAINT-MACAIRE", "PKÜMj": "PRÜM",
    "MODÈNEj diocèse": "MODÈNE", "LANGUES": "LANGRES", "LANGEES": "LANGRES", "PADERBOIiN": "PADERBORN",
    "PF AVERS": "PFÄFERS", "STAFF AIM) A": "STAFFARDA", "TORTO SA": "TORTOSA", "READINO": "READING",
    "NEYERS": "NEVERS", "NOYALESA": "NOVALESA", "YOULTE": "VOULTE", "NOYARE": "NOVARE", "KREMSMtÎNSTER": "KREMSMÜNSTER", "MÔNCHROTH": "MÖNCHROTH",
    "SAINT-ANDRÉj-DE-ROSANS": "SAINT-ANDRÉ-DE-ROSANS", "SA1NT-AUBIN-DES-B0IS": "SAINT-AUBIN-DES-BOIS",
    "S AIN’T -BL Al S E - EN -E0 RÊT -NOIRE": "SAINT-BLAISE-EN-FORÊT-NOIRE",
    "SAEÏT-DENIS-EN-FRANCE": "SAINT-DENIS-EN-FRANCE", "SAEVT-GERMAIN-DES-PRÉS": "SAINT-GERMAIN-DES-PRÉS",
    "S AINT-LAMBRE CHT": "SAINT-LAMBRECHT", "SAINT -MA RTIN -DES-CHAMP S": "SAINT-MARTIN-DES-CHAMPS",
    "SAINT -VEIT-AN-DER-ROTT": "SAINT-VEIT-AN-DER-ROTT", "SAINT -VICTOR": "SAINT-VICTOR",
    "SOR0": "SORØ", "GOTTWEIG": "GÖTTWEIG", "EICHSTÀTT": "EICHSTÄTT", "SCHÂFTLARN": "SCHÄFTLARN",
    "SCHÔNTAL": "SCHÖNTAL", "BALE": "BÂLE", "GYOR": "GYŐR", "FERRIÈRES-EN-GATINAIS": "FERRIÈRES-EN-GÂTINAIS",
}
SMALL = {"en", "de", "des", "du", "sur", "sous", "le", "la", "les", "lès", "am", "an", "im", "in",
         "upon", "di", "près", "et", "d’", "l’"}


def clean_place(head):
    """-> (headword, dedication swallowed by the OCR, e.g. 'PKÜMj Saint-Sauveur')"""
    head = re.sub(r"\s+", " ", head).strip(" .,")
    if head in PLACE_FIX:
        return PLACE_FIX[head], ""
    m = re.match(r"^(\S+)\s+((?:Saint|Sainte|Notre)[- ].*)$", head)
    if m:
        p, extra = clean_place(m.group(1))
        return p, m.group(2)
    art = re.match(r"^(Le|La|Les|L['’])\s*(.*)$", head)
    if art:
        p, extra = clean_place(art.group(2))
        return f"{art.group(1)} {p}", extra
    return head.replace("Ë", "É"), ""


def place_title(p):
    out = []
    for w in re.split(r"([ -])", p):
        lw = w.lower()
        out.append(lw if lw in SMALL and out else w[:1] + w[1:].lower())
    s = "".join(out)
    return re.sub(r"(['’])(\w)", lambda m: m.group(1) + m.group(2).upper(), s)


# ---------------------------------------------------------------- parse one library

RE_SECTION = re.compile(r"^(Bibliographie|Sources|Sourcer|Manuscrits conserv[ée]s)\s*\d?\s*\.?\s*$")
RE_INV_START = re.compile(r"^(?:(\d{1,2})\)\s*)?((?:S\.|A\.|Vers|Av\.|Ap\.)\s?[^.]{0,30}?(?:\.|$))\s*(.*)$")
RE_FIELD = re.compile(r"^(DESCR|ÉD|ED|ËD|INV|INY|LOC|CLASS|GLASS|CLAS S)[.,]\s*(.*)$")
# Kinds of evidence that tie a surviving manuscript to the library. Munk Olsen puts in square
# brackets the evidence later than the XIIth century ("[Ex-libris, s. xv]", "[Prov.]"); bracketed
# ex-libris are dated s. xiii-xvi, unbracketed ones s. ix-xii. Hedged statements ("probablement
# copié") are kept as such.
HEDGE = r"(?:probablement|peut-être|sans doute|semble|apparemment|pourrait|serait|aurait)"


def evidence(text):
    t = re.sub(r"\s+", " ", text.lower())
    later = " ".join(re.findall(r"\[([^\]]*)\]?", t))
    early = re.sub(r"\[[^\]]*\]?", " ", t)
    ev = []
    for clause in re.split(r"[;.]\s", early):
        if re.search(r"ex-?\s?libris|ex libris|ex-dono", clause):
            ev.append("ex-libris")
        if re.search(r"copi[ée]e? (?:à|au|dans|par)|écrit (?:à|au)|origine", clause):
            ev.append("probably copied there" if re.search(HEDGE + r"|\?", clause) else "copied there")
        if re.search(r"relev[ée]e?s? dans .{0,8}inv|= inv\.|correspond(?:rait)? (?:à|au|aux) ", clause):
            ev.append("matches a medieval inventory or document")
        if re.search(r"\bp\. ?p\.|possession|anathema|don |donn[ée]|légu[ée]", clause):
            ev.append("note in the manuscript")
    if later.strip():
        ev.append("later ex-libris (after s. xii)" if re.search(r"ex-?\s?libris|ex libris", later)
                  else "later provenance (after s. xii)")
    return list(dict.fromkeys(ev)) or ["see the printed page"]


def clean_quote(s):
    s = re.sub(r"\s+", " ", s.replace("¬", "")).strip()
    s = re.sub(r"-\s+(?=[a-z])", "", s)
    return s if len(s) <= QUOTE_MAX else s[:QUOTE_MAX].rsplit(" ", 1)[0] + " …"


def parse_library(ent):
    pdf0 = ent[0][0]
    first = ent[0][1]
    cut = re.search(r",|\s[({\[]", first)
    head = (first[:cut.start()] if cut else first).strip(" .")
    rest = (first[cut.start():] if cut else "").strip(" ,.")
    # heading may wrap before "Fond."
    k = 1
    while k < len(ent) and not RE_FOND.match(ent[k][1]) and not RE_SECTION.match(ent[k][1]) and k < 3:
        rest += " " + ent[k][1].rstrip(".")
        k += 1
    rest = rest.replace("{", "(").replace("[", "(").replace("j.", ").")
    order = re.search(r"\(([^)]*)\)?\s*$", rest)
    dedication = re.sub(r"\s*\([^)]*\)?\s*$", "", rest).strip(" ,.")
    place, extra = clean_place(head)
    dedication = dedication or extra
    lib = {"name": place_title(place) + (f", {dedication}" if dedication else ""), "place": place,
           "dedication": dedication, "order": order.group(1).strip() if order else "",
           "founded": "", "diocese": "", "region": "", "see": "",
           "printed_page": pdf0 - PAGE_OFFSET, "pdf_index": pdf0,
           "inventories": [], "holdings": []}
    body = ent[k:]
    # header fields until the first section
    sec, i = None, 0
    while i < len(body) and not RE_SECTION.match(body[i][1]):
        s = body[i][1]
        if s.startswith("Fond."):
            lib["founded"] = re.sub(r"^Fond\.\s*:\s*", "", s.split("Dioc.")[0]).strip(" .")
        if "Dioc" in s:
            lib["diocese"] = re.sub(r".*Dioc\.\s*(?::\s*)?", "", s).split("[")[0].strip(" .")
        r = re.search(r"\[([^\]]*)\]?", s)
        if r:
            lib["region"] = r.group(1).strip(" ]")
        if s.startswith("Voir"):
            lib["see"] = s[4:].strip(" .")
        i += 1
    for k, v in (("founded", 60), ("diocese", 60), ("region", 80)):
        lib[k] = lib[k][:v]
    # sections
    cur_inv, cur_field, buf = None, None, []
    hold_buf = []

    def flush_field():
        nonlocal buf
        if cur_inv is not None and cur_field == "CLASS" and buf:
            cur_inv["_class"].extend(buf)
        if cur_inv is not None and cur_field == "SRC" and buf:
            cur_inv["_src"].extend(buf)
        buf = []

    for pdf, s in body[i:]:
        ms = RE_SECTION.match(s)
        if ms:
            flush_field()
            sec = ms.group(1)[:5]
            cur_field = None
            continue
        if sec in ("Sourc",):
            mi = RE_INV_START.match(s)
            if mi and (mi.group(1) or cur_inv is None or cur_field in ("CLASS", None)) \
                    and re.match(r"^(S\.\s?[xvi]|A\.\s?\d|Vers|Av\.|Ap\.)", mi.group(2)):
                flush_field()
                cur_inv = {"n": int(mi.group(1)) if mi.group(1) else len(lib["inventories"]) + 1,
                           "date": mi.group(2).strip(" ."), "pdf_index": pdf,
                           "_src": [mi.group(3)] if mi.group(3) else [], "_class": []}
                lib["inventories"].append(cur_inv)
                cur_field = "SRC"
                continue
            mf = RE_FIELD.match(s)
            if mf and cur_inv is not None:
                flush_field()
                f = mf.group(1)
                cur_field = "CLASS" if f in ("CLASS", "GLASS", "CLAS S") else f
                if mf.group(2):
                    buf.append(mf.group(2))
                continue
            if cur_field in ("CLASS", "SRC"):
                buf.append(s)
        elif sec == "Manus":
            hold_buf.append((pdf, s))
    flush_field()
    for inv in lib["inventories"]:
        finish_inventory(inv)
    lib["holdings"] = parse_holdings(hold_buf)
    return lib


# What kind of document the source is, as a controlled label (Munk Olsen's description is not kept).
KINDS = [("will", r"^Testament"), ("letter", r"^(Lettre|Livres? .{0,40}lettres|Mentions? de livres)"),
         ("loan", r"^(Pr[êe]t|Liste de livres pr[êe]t|.{0,30}emprunt)"),
         ("donation", r"^(Don|Liste (des|de) livres (donn|offert|légu)|Inventaire des livres (donn|légu))"),
         ("inventory", r"^Inventaire"), ("catalogue", r"^Catalogue"), ("book list", r"^Listes? "),
         ("charter", r"^(Charte|Acte|Notice)"), ("obituary", r"^(Obit|Nécrolog)"),
         ("chronicle", r"^(Chronique|Extrait|Passage|Récit|Vie )")]


def finish_inventory(inv):
    src = [s for s in inv.pop("_src") if s]
    # the shelfmark of the manuscript that holds the list: first line that looks like "City, Library, shelf"
    inv["kind"] = ""
    inv["source"] = ""
    for s in src:
        if not inv["kind"]:
            inv["kind"] = next((k for k, p in KINDS if re.match(p, s, re.I)), "")
        if not inv["source"] and re.match(r"^[A-ZÀ-Ý][^,]{2,30}, [A-ZÀ-Ý]", s) and not s.startswith(("Liste", "Inventaire")):
            inv["source"] = s.strip(" .")[:120]
    cls = inv.pop("_class")
    inv["kind"] = inv["kind"] or "other source"
    inv["no_classics"] = bool(cls) and bool(re.search(r"pas de classiques", " ".join(cls[:2]), re.I))
    inv["mentions"] = parse_mentions(cls)


def parse_mentions(cls):
    items, cur = [], None
    # letters and narrative sources: a quotation followed by the authors it names, « ... » (Cic., Ivv. et Sall.)
    if cls and not RE_MENTION_START.match(cls[0]):
        blob = re.sub(r"\s+", " ", " ".join(cls))
        for q in re.finditer(r"«(.*?)»\s*\(([^()]*)\)", blob):
            abbrs = [ALIAS[a] for a in re.findall(_ab, q.group(2)) if a in ALIAS]
            for a in dict.fromkeys(abbrs):
                items.append({"abbr": a, "_t": "", "narrative": True})
        if items:
            cls = []
    for s in cls:
        m = RE_MENTION_START.match(s)
        if m:
            cur = {"abbr": ALIAS[m.group(1)], "_t": s[m.end():]}
            items.append(cur)
        elif cur is not None:
            cur["_t"] += " " + s
    out = []
    for it in items:
        t = re.sub(r"\s+", " ", it.pop("_t")).replace("¬ ", "").strip()
        # one author line may list several items: « a » (f. 30 r°5). - comm. « b » (f. 31 r°14 ; = ...)
        pieces = [m for m in re.finditer(r"((?:comm|gl)\.\s*)?«\s*(.*?)\s*»\s*(?:\?\s*)?(\(((?:[^()]|\([^()]*\))*)\))?", t)]
        if not pieces:
            pieces = [None]
        for pc in pieces:
            x = dict(it)
            x["quote"] = clean_quote(pc.group(2)) if pc else ""
            x["commentary"] = bool(pc and pc.group(1)) or bool(re.match(r"^\s*(comm|gl)\.", t))
            x["locus"], x["identified_as"] = "", ""
            par = pc.group(4) if pc else None
            if par is None and not pc:
                mp = re.search(r"\(((?:[^()]|\([^()]*\))*)\)", t)
                par = mp.group(1) if mp else None
            if par:
                bits = [b.strip() for b in par.split(";")]
                lm = re.match(r"^((?:f|p|l|1|n°|col)\.?\s?[^,;]{0,25})", bits[0]) if bits else None
                x["locus"] = lm.group(1).strip() if lm else ""
                for b in bits:
                    if b.startswith("="):
                        y = re.sub(r",?\s*cf\..*$", "", b[1:]).strip(" ,?")
                        if re.match(r"^[A-ZÀ-Ý][\wÀ-ÿ' -]+, .*\d", y) or re.match(r"^inv\. [IVX\dA-Z]", y):
                            x["identified_as"] = y[:120]
            x["sigla"] = sigla_in(pc.group(0) if pc else t)
            out.append(x)
    return out


RE_HOLD_SPLIT = re.compile(r"(?:^|\s[-–—]\s*$)")


def parse_holdings(buf):
    # join lines, then cut at each "(Siglum, s. date)" -- the shelfmark is the text before it
    text = " ".join(s for _, s in buf)
    text = re.sub(r"\s+", " ", text.replace("¬ ", ""))
    out = []
    pos = 0
    spans = list(re.finditer(r"\(((?:Cf\.\s*)?(?:" + _ab + r")\s+(?:Ac|Ae|Bc|Be|Cc|Ce|A|B|C|G)\.\s?\d[^)]*)\)", text))
    shelf_at = []                     # where each holding's shelfmark starts
    for k, m in enumerate(spans):
        pos = spans[k - 1].end() if k else 0
        pre = text[pos:m.start()]
        # shelfmark = after the last sentence end / dash separator before the paren
        cut = max(pre.rfind(". "), pre.rfind("] "), pre.rfind(" - "), pre.rfind(" — "), pre.rfind("). "))
        shelf_at.append(pos + cut + 1 if cut >= 0 else pos)
    for k, m in enumerate(spans):
        shelf = text[shelf_at[k]:m.start()].strip(" -—.]")
        nxt = shelf_at[k + 1] if k + 1 < len(spans) else len(text)
        refs = sigla_in(m.group(1))
        date = re.search(r",\s*(s\.\s?[^,;)]+)", m.group(1))
        out.append({"shelfmark": shelf[-120:], "sigla": refs,
                    "date": date.group(1).strip() if date else "",
                    "evidence": evidence(text[m.end():nxt][:600]),
                    "cf": m.group(1).startswith("Cf")})
    return out


# ---------------------------------------------------------------- main

def main():
    ls = lines()
    ents = segment(ls)
    notices = json.load(open(os.path.join(DATA, "notices.json"), encoding="utf-8"))
    ref2ms = {n["ref"]: n["ms_id"] for n in notices}
    mss = {m["id"]: m for m in json.load(open(os.path.join(DATA, "manuscripts.json"), encoding="utf-8"))}
    libs, seen = [], Counter()
    for e in ents:
        lib = parse_library(e)
        base = slug(lib["name"])[:60] or "library"
        seen[base] += 1
        lib["id"] = base if seen[base] == 1 else f"{base}-{seen[base]}"
        libs.append(lib)
    # index of Serendip manuscripts by (city, normalised shelfmark) for "= City, Library, shelfmark"
    def nshelf(s):
        s = re.sub(r"-(?:[IVX1l]+|REL\.?|FDG)\b.*$", "", s.strip(" ?."))
        s = re.sub(r"\s*\([^)]*\)\s*$", "", s)
        return re.sub(r"[^a-z0-9]", "", s.lower().replace("palat,", "palat."))
    by_city = defaultdict(dict)
    for m in mss.values():
        city = slug(m["city"])
        for sh in {m["shelfmark"], m.get("shelfmark_full") or ""} - {""}:
            by_city[city].setdefault(nshelf(sh), m["id"])
    # III.1 (1987) writes some cities as the catalogue did not: 'Vich' is the catalogue's 'Vic'
    CITY_FIX = {"vatican": "vatican", "munchen": "munchen", "leningrad": "leningrad", "vich": "vic"}

    def inst_toks(x):
        x = unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode().lower()
        return {t for t in re.findall(r"[a-z]{5,}", x)} - {"biblioteca", "bibliotheque", "library", "bibliothek",
                                                           "nationale", "national", "municipale", "staatsbibliothek"}

    def identify(txt, own):
        """'= Paris, Bibliothèque nationale, lat. 7903 ou lat. 7901' -> (ms ids, all among own holdings?)
        Same rule as the identifier tables: city, then institution, then exact shelfmark. The library's
        own surviving manuscripts are tried first ("cf. infra" points to them)."""
        out, outside = set(), False
        for alt in re.split(r"\s+ou\s+|\s\+\s", txt):
            parts = [p.strip() for p in alt.split(",")]
            if len(parts) < 2:
                continue
            city = slug(parts[0])
            cands = by_city.get(CITY_FIX.get(city, city), {})
            for k in range(1, len(parts)):            # shelfmark may contain commas
                mid = cands.get(nshelf(", ".join(parts[k:])))
                if not mid:
                    continue
                if mid in own:
                    out.add(mid)
                elif k >= 2 and inst_toks(" ".join(parts[1:k])) & inst_toks(mss[mid]["library"]):
                    out.add(mid); outside = True
                break
        return sorted(out), outside

    # resolve sigla
    stats = Counter()
    unresolved = []
    for lib in libs:
        for h in lib["holdings"]:
            h["ms_ids"] = sorted({ref2ms[r] for r in h["sigla"] if r in ref2ms})
            if h["ms_ids"]:                      # the printed shelfmark is abbreviated after the first of a city
                m0 = mss[h["ms_ids"][0]]
                h["shelfmark"] = f'{m0["city"].title()}, {m0["library"]}, {m0["shelfmark"]}'
            for r in h["sigla"]:
                stats["holding_sigla"] += 1
                if r in ref2ms:
                    stats["holding_sigla_resolved"] += 1
                else:
                    unresolved.append((lib["id"], r, h["shelfmark"]))
        for inv in lib["inventories"]:
            for mt in inv["mentions"]:
                stats["mentions"] += 1
                mt["ms_ids"] = sorted({ref2ms[r] for r in mt["sigla"] if r in ref2ms})
                if mt["identified_as"]:
                    stats["mentions_identified"] += 1
                    own = {x for h in lib["holdings"] for x in h["ms_ids"]}
                    found, outside = identify(mt["identified_as"], own)
                    mt["ms_ids"] = sorted(set(mt["ms_ids"]) | set(found))
                    if outside:
                        stats["mentions_identified_outside_holdings"] += 1
                        unresolved.append((lib["id"], "identified outside holdings", mt["identified_as"]))
                    if mt["ms_ids"]:
                        stats["mentions_identified_linked"] += 1
    stats["libraries"] = len(libs)
    stats["redirects"] = sum(1 for l in libs if l["see"] and not l["inventories"] and not l["holdings"])
    stats["inventories"] = sum(len(l["inventories"]) for l in libs)
    stats["inventories_no_classics"] = sum(i["no_classics"] for l in libs for i in l["inventories"])
    stats["holdings"] = sum(len(l["holdings"]) for l in libs)
    stats["holdings_linked"] = sum(1 for l in libs for h in l["holdings"] if h["ms_ids"])
    json.dump({"source": {"volume": "III.1", "year": 1987, "persee": PERSEE,
                          "page_offset": PAGE_OFFSET},
               "libraries": libs}, open(os.path.join(DATA, "libraries.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=0)
    with open(AUDIT, "w", encoding="utf-8") as f:
        f.write(json.dumps(stats, indent=1) + "\n\nUNRESOLVED SIGLA\n")
        for u in unresolved:
            f.write("\t".join(u) + "\n")
    print(dict(stats))
    rate = stats["holding_sigla_resolved"] / max(1, stats["holding_sigla"])
    print(f"holding sigla resolved: {rate:.1%}; audit -> {os.path.relpath(AUDIT, HERE)}")


if __name__ == "__main__":
    main()
