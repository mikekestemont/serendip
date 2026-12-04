#!/usr/bin/env python3
"""
Stage 6c — Tome V (2020), Part 2, chapter II: "Bibliothèques de personnes
morales" (printed pp. 369-486), Munk Olsen's update of Tome III.1 chapter iii
(the medieval libraries of churches and religious houses, read in stage 6b).

Each entry is built like III.1's:

    ABINGDON, Notre-Dame (O.S.B.) (III1, p. 23-24).   <- back-reference to III.1
    Bibliographie                                      <- NOT read
    Sources                                            <- medieval book lists
      •S. xii m. Inventaire des livres.                <- bullet = NEW to III.1
      Arras, Bibliothèque municipale, 434 (1014).      <- the document holding it
      DESCR. … – ÉD. …   INV. …                        <- NOT read (Munk Olsen's account)
      Classiques
      Verg. « Virgilio I ».                            <- the list's own Latin
    Manuscrits conservés                               <- surviving books
      London, British Library, Harley 3826 (s. x ex. [Ivv. Bc. 5.5]). Ms. probablement
      copié à Abingdon, cf. …                          <- only the KIND of evidence is kept

What is kept: facts only. A library (place, dedication, order); a NEW inventory
(date, kind of document, the document's shelfmark, the classical entries quoted
in the list's own Latin, cut to 90 characters); a surviving manuscript (its
shelfmark, date, sigla resolved to Serendip's manuscripts, and the kind of
evidence as a controlled label). Munk Olsen's sentences are never kept.

Joining: an entry with a back-reference into III.1 chapter iii (printed pp.
23-281) joins the III.1 library on that page and place. An entry with no
back-reference is a library new to Serendip. A back-reference outside chapter
iii points to III.1 chapters iv-v, which Serendip has not ingested: such an
entry becomes a library record of its own, marked as such. An entry whose
back-reference is inside chapter iii but finds no library is held for review,
never added (it would duplicate a library).

Reads site/data/libraries.json (stage 6b) and writes it back with the Tome V
records merged; every Tome V record carries source "V" and its printed page.
Idempotent: Tome V records already in the file are stripped first.
"""
import json, os, re, sys, unicodedata, difflib
from collections import Counter, defaultdict
from importlib.machinery import SourceFileLoader
import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
vols = SourceFileLoader("volumes", os.path.join(HERE, "volumes.py")).load_module()
# 6b's pure helpers, imported unchanged (evidence labels, mention parsing, kinds)
lb = SourceFileLoader("lb", os.path.join(HERE, "06b_libraries.py")).load_module()
# 3d's siglum reading (Munk Olsen's spellings, letterless sigla, B/C re-classing)
t5 = SourceFileLoader("t5", os.path.join(HERE, "03d_tome5.py")).load_module()

CFG = vols.TOME5
DATA = os.path.join(HERE, "..", "site", "data")
OUT_QA = os.path.join(vols.RAW, "tome5", "libraries_qa.json")
CH2_PDF = (367, 484)                  # printed 369-486 (printed = pdf + 2)
III1_CH3 = (23, 281)                  # printed pages of III.1 chapter iii

SECTIONS = {"Bibliographie": "biblio", "Biliographie": "biblio", "Sources": "sources",
            "Manuscrits conservés": "holdings", "Classiques": "classiques"}
RE_RUNHEAD = re.compile(r"^(\d{1,3}|L[’']étude des auteurs classiques.*|Les classiques dans les biblioth.*|"
                        r"Chapitre II|Bibliothèques de personnes morales)$")
# '(III1, p. 23-24)', OCR'd '(III, p. 159)', and '(III2, p. 176)' / '[III2, p. 178)':
# the last points to the III.2 Addenda, which amend III.1's libraries too
RE_BACK = re.compile(r"[(\[]\s*(III2|III1|IIIl|III)\s*,\s*p\.\s*(\d+)(?:\s*-\s*(\d+))?")
# a heading opens with the place in capitals, then a comma or a parenthesis
RE_CAPS_HEAD = re.compile(r"^((?:(?:LE|LA|LES|Le|La|Les|L['’])\s*)?[A-ZÀ-ÝŒ][A-ZÀ-ÝŒ'’\- ]{2,}?)\s*(?:,|\()")
# a place-level heading has no comma: 'TRÈVES', 'CHAMPAGNE', 'PARIS et région
# parisienne.', 'POLIRONE St-Benoît (O.S.B.).' -- accepted only when a section
# or 'Fond.' follows at once
RE_CAPS_BARE = re.compile(r"^((?:(?:LE|LA|LES|Le|La|Les|L['’])\s*)?[A-ZÀ-ÝŒ][A-ZÀ-ÝŒ'’\-]{2,}(?: [A-ZÀ-ÝŒ'’\-]{2,})*)(?=[ .]|$)")


def clean(s):
    s = s.replace("‑", "-").replace("\xad", "").replace("\xa0", " ").replace(" ", " ")
    return re.sub(r"[ \t]+", " ", s).strip()


def lines():
    out = []
    doc = pymupdf.open(CFG["pdf"])
    for p in range(CH2_PDF[0], CH2_PDF[1] + 1):
        for raw in doc[p].get_text().splitlines():
            s = clean(raw)
            if not s or RE_RUNHEAD.match(s):
                continue
            out.append((p, s))
    return out


# bibliographic abbreviations set in capitals, which open bibliography lines
# ('RICABIM I (2009), p. 3', 'EBL, n° B2', 'LAC, n° A27') and are not places
NOT_PLACES = {"RICABIM", "EBL", "CLA", "LAC", "MBK", "MBKO", "MBKS", "CBMLC", "ASM", "SC", "BL", "BNF",
              "DESCR", "DESGR", "DESC", "DAT", "ED", "FACS", "INV", "LOC", "CAT", "BIBL"}


def is_head(ls, i):
    s = ls[i][1]
    m = RE_CAPS_HEAD.match(s)
    if not m:
        mb = RE_CAPS_BARE.match(s)
        if not mb or norm(mb.group(1).split()[0]) in NOT_PLACES or re.fullmatch(r"[IVXLC]+", mb.group(1)) \
                or re.search(r"\d", s):
            return False
        n = ls[i + 1][1] if i + 1 < len(ls) else ""
        return n in SECTIONS or bool(re.match(r"^(Fond\.|Dioc\.)", n))
    if sum(c.isalpha() for c in m.group(1)) < 3:
        return False
    caps = m.group(1).strip()
    if norm(caps.split()[0]) in NOT_PLACES or re.search(r"\(\d{4}\)", s):
        return False
    # after 'PLACE,' a heading names the house: not a number, 'n°' or a volume
    rest = s[m.end(1):].lstrip(" ,")
    if re.match(r"^(?:\d|n°|[IVX]+\b\s*[,(\d])", rest):
        return False
    if RE_BACK.search(s):
        return True
    # a heading without a back-reference is followed by a section, 'Fond.' or 'Voir';
    # it may wrap onto one more line first
    for j in (i + 1, i + 2):
        if j < len(ls):
            n = ls[j][1]
            if n in SECTIONS or re.match(r"^(Fond\.|Dioc\.|Voir également)", n):
                return True
            if j == i + 1 and RE_BACK.search(n):
                return True
    return False


def segment(ls):
    ents, cur = [], None
    for i, (p, s) in enumerate(ls):
        if is_head(ls, i):
            cur = [(p, s)]
            ents.append(cur)
        elif cur is not None:
            cur.append((p, s))
    return ents


def parse_head(ent):
    """The heading (possibly wrapped) -> place, dedication, order, III.1 back-ref page."""
    head, k = ent[0][1], 1
    if not RE_BACK.search(head) and k < len(ent) and RE_BACK.search(ent[k][1]) \
            and ent[k][1] not in SECTIONS:
        head += " " + ent[k][1]
        k += 1
    mb = RE_BACK.search(head)
    back = int(mb.group(2)) if mb else None
    back_vol = ("III.2" if mb.group(1) == "III2" else "III.1") if mb else None
    h = head[:mb.start()] if mb else head
    h = h.strip(" .,")
    m = RE_CAPS_HEAD.match(h) or RE_CAPS_BARE.match(h)
    place_raw = m.group(1).strip()
    rest = h[m.end(1):].strip(" ,")
    if rest.startswith("et "):          # 'PARIS et région parisienne': the city and its region
        rest = rest[3:]
    order = re.search(r"\(([^()]*)\)\s*$", rest)
    dedication = re.sub(r"\s*\([^()]*\)\s*$", "", rest).strip(" ,.")
    place, extra = lb.clean_place(place_raw)
    return {"place": place, "dedication": dedication or extra,
            "order": order.group(1).strip() if order else "",
            "back": back, "back_vol": back_vol,
            "printed_page": ent[0][0] + 2, "pdf_index": ent[0][0]}, k


# ---------------------------------------------------------------- body

# an inventory opens with an optional bullet (NEW to III.1), an optional number
# '1)' / '1.5)', and a date: 'S. xii m.', 'S. xii2 (env. 1164).', 'A. 1212.', 'Vers 1192.'
RE_INV = re.compile(r"^(•\s*)?(?:(\d{1,2}(?:\.\d)?)\)\s*)?"
                    r"((?:S\.|A\.|Vers\.?|Av\.|Ap\.)\s?.*?)\.\s+(?=[A-ZÉÀ])(.*)$")
RE_FIELD = re.compile(r"^(DESCR|ÉD|ED|INV|FACS|LOC|CAT|BIBL)\.")
# a holding: 'London, British Library, Harley 3826 (s. x ex. [Ivv. Bc. 5.5])'; the
# date may be 'vers 1160', 'a. 1139' or a bare 'xii2'; Munk Olsen sometimes
# drops the closing bracket: '(s. xi1 [Verg. Cc. 51.5)'
RE_HOLD = re.compile(r"\(([^()\[\]]{1,40}?)\s*\[([^\[\]()]{3,120})\]?\s*\)")
RE_HOLD_START = re.compile(r"^(?:Cf\.\s*)?[A-ZÀ-ÝŒ’'][\w’'\-. ]{1,40},\s")
# 'Retractatio(nes).' opens the books Munk Olsen WITHDRAWS from this library
RE_RETRACT = re.compile(r"^Retractatio(?:nes)?\.\s*(?:Supprimer\s+)?")


def sig_list(sigtext):
    """'Ivst. C. 34, Sol. C. 87' / 'Sen. C. 199.5-199.7' / 'Verg. 255.5' ->
    [(author, class or None, number)], the range's second half included."""
    out = []
    for m in t5.RE_SIG_IN.finditer(sigtext):
        a = m.group(1) + (f". {m.group(2)}." if m.group(2) else ".")
        ab = t5.canon_abbr(a)
        if not ab:
            continue
        cls = (m.group(3) + ("c" if m.group(4) else "")) if m.group(3) else None
        out.append((ab, cls, m.group(5)))
        tail = re.match(r"\s*[-–]\s*(?:([ABC])\s*(c)?\s*\.\s*)?(\d+(?:\.\d+)?)", sigtext[m.end():])
        if tail:
            c2 = (tail.group(1) + ("c" if tail.group(2) else "")) if tail.group(1) else cls
            out.append((ab, c2, tail.group(3)))
    return out


def parse_body(ent, k, head):
    lib = {**head, "founded": "", "diocese": "", "region": "", "inventories": [], "holdings": [],
           "_hold_lines": [], "_n_holding_blocks": 0}
    sec, inv, field = None, None, None
    for pdf, s in ent[k:]:
        if s in SECTIONS:
            sec, field = SECTIONS[s], None
            if sec == "holdings":
                lib["_n_holding_blocks"] += 1
            if sec == "classiques" and inv is not None:
                field = "CLASS"
            continue
        if sec is None:
            # header facts, as in III.1: 'Fond. : 1083. Dioc. : Cambrai [Belgique : Brabant].'
            if s.startswith("Fond."):
                lib["founded"] = re.sub(r"^Fond\.\s*:?\s*", "", s.split("Dioc")[0]).strip(" .–-")[:60]
            if "Dioc" in s:
                d = re.sub(r".*Dioc(?:\.|èse)\s*(?::\s*|de\s+)?", "", s).split("[")[0].strip(" .–-")
                lib["diocese"] = re.sub(r"^d[’']\s*", "", d)[:60]
            r = re.search(r"\[([^\]]*)\]?", s)
            if r and ("Fond" in s or "Dioc" in s):
                lib["region"] = r.group(1).strip(" ]")[:80]
            continue
        if sec in ("sources", "classiques"):
            mi = RE_INV.match(s)
            if mi and (sec == "sources" or mi.group(1)):
                inv = {"bullet": bool(mi.group(1)), "n": mi.group(2) or "",
                       "date": mi.group(3).strip(" ."), "pdf_index": pdf, "printed_page": pdf + 2,
                       "_src": [mi.group(4)] if mi.group(4) else [], "_class": []}
                lib["inventories"].append(inv)
                sec, field = "sources", "SRC"
                continue
            if inv is None:
                continue
            if RE_FIELD.match(s):
                field = "FIELD"            # Munk Olsen's account of the source: not read
                continue
            if field == "SRC":
                inv["_src"].append(s)
            elif field == "CLASS":
                inv["_class"].append(s)
        elif sec == "holdings":
            if s.startswith("Voir également"):
                continue
            lib["_hold_lines"].append(s)
    return lib


def finish_inv(inv):
    """Kind (a controlled label), the document's shelfmark, the classical entries.
    The source is the first line shaped 'City, Library, shelfmark' that holds a
    number -- never the description of the list (which is Munk Olsen's)."""
    src = [x for x in inv.pop("_src") if x]
    inv["kind"] = next((kd for kd, p in lb.KINDS for x in src[:1] if re.match(p, x, re.I)), "") or "other source"
    inv["source"] = ""
    for x in src[1:]:
        if re.match(r"^[A-ZÀ-Ý][\w’'\- .]{1,35}, [A-ZÀ-Ý]", x) and re.search(r"\d", x):
            # the document's shelfmark only: cut at the first parenthesis that
            # describes it ('(¶II : f. 35-51, 19,9 × 13,6 ; cf …', '(en dépôt : …');
            # a short former number stays ('D.I.11 (392)', 'James 23 (SC 3860)')
            x = re.sub(r"\s*\(cf\.[^()]*\)", "", x)
            cut = next((p.start() for p in re.finditer(r"\s\((?![^()]{1,12}\))", x)), None)
            inv["source"] = (x[:cut] if cut is not None else x).strip(" .")[:120]
            break
    cls = inv.pop("_class")
    inv["no_classics"] = bool(cls) and bool(re.search(r"pas de classiques", " ".join(cls[:2]), re.I))
    inv["mentions"] = lb.parse_mentions(cls) if cls and not inv["no_classics"] else []


def parse_holdings(hold_lines):
    """Each holding starts at a line start ('City, Library, shelfmark (s. date
    [Sigla]) [later evidence]. Munk Olsen's sentence, cf. …'). Only the kind of
    evidence is kept, read from the text before any 'cf.' (cited titles would
    trip the evidence patterns). Holdings after 'Retractatio(nes).' are books
    withdrawn from the library: returned with retracted=True."""
    text, starts, retract_at = "", [], None
    for s in hold_lines:
        mr = RE_RETRACT.match(s)
        if mr:
            s = s[mr.end():]
            if retract_at is None:
                retract_at = len(text) + (1 if text else 0)
        if text and text.endswith("-") and not text.endswith(" -"):
            text = text[:-1]                 # a word hyphenated across lines
        else:
            text += " " if text else ""
        starts.append(len(text))
        text += s
    def sentence_start(p):
        """Does position p open a sentence? Not after a wrapped 'Wien,
        Österreichische ⏎ Nationalbibliothek', nor after an abbreviation's
        period ('Voss. lat. ⏎ F. 111')."""
        before = text[:p].rstrip()
        if not before:
            return True
        if before[-1] in "])":
            return True
        return bool(re.search(r"(?:\d|[a-zà-ÿ]{4,}|\bcit|\bibid|\betc|[)\]’'»])\.$", before)) and not re.search(
            r"\b(?:lat|Voss|Reg|Pal|Vat|Clm|nouv|acq|Addit|Cod|cod|Gud|Aug|Extrav|Helmst|Class|Patr|Barb|Ottob|Urb)\.$",
            before)

    # anchors: '(date [sigla])'; III.1's older form '(Dares C. 3, 1160/1170)',
    # which the Retractationes also use; failing both on a line, a bare
    # '[sigla]' right after a shelfmark that opens a sentence
    # ('Escorial, …, Q.I.11-I [Sol. C. 16] et -II [Sen. 57.5]')
    anchors = [(m.start(), m.end(), m.group(1).strip(), m.group(2))
               for m in RE_HOLD.finditer(text) if sig_list(m.group(2))]
    for m in re.finditer(r"\(((?:" + lb._ab + r")\s+(?:Ac|Bc|Cc|A|B|C)\.\s?\d[^()]*)\)", text):
        if not any(a[0] <= m.start() < a[1] for a in anchors):
            d = re.search(r",\s*((?:s\.\s?)?[^,;]*\d[^,;]*)$", m.group(1))
            date = d.group(1).strip() if d and not re.search(r"[ABC]c?\.\s?\d", d.group(1)) else ""
            anchors.append((m.start(), m.end(), date, m.group(1)))
    for i, p in enumerate(starts):
        q = starts[i + 1] if i + 1 < len(starts) else len(text)
        if any(p <= a[0] < q for a in anchors) or not RE_HOLD_START.match(text[p:q]) \
                or not sentence_start(p):
            continue
        brs = [b for b in re.finditer(r"\[([^\[\]]{3,60})\]", text[p:q]) if sig_list(b.group(1))]
        if brs and "cf." not in text[p:p + brs[0].start()]:
            sig = ", ".join(b.group(1) for b in brs)
            anchors.append((p + brs[0].start(), p + brs[-1].end(), "", sig))
    anchors.sort()

    def opens(p, lo, a0):
        """Can a holding start at line start p? 'City, …', opening a sentence."""
        return lo <= p <= a0 and RE_HOLD_START.match(text[p:a0] + ", ") and (p == lo or sentence_start(p))

    out = []
    for i, (a0, a1, date, sig) in enumerate(anchors):
        lo = anchors[i - 1][1] if i else 0
        st = max([p for p in starts if opens(p, lo, a0)] or [lo])
        # Munk Olsen runs holdings on in one paragraph, separated by ' – '
        dash = max(text.rfind(" – ", lo, a0), text.rfind(" — ", lo, a0))
        if dash >= st:
            st = dash + 3
        # '… les manuscrits classiques suivants : Bruxelles, Bibliothèque royale, …'
        # (two commas after the colon, so Düsseldorf's 'K2 : F 49' is not cut)
        for c in re.finditer(r"\s:\s", text[st:a0]):
            rest = text[st + c.end():a0]
            if RE_HOLD_START.match(rest) and rest.count(",") >= 2:
                st = st + c.end()
        # a sentence of the previous holding still in front: '… au f. 1v°. Cambridge, …'
        for c in re.finditer(r"[.°]\s+(?=[A-ZÀ-ÝŒ][\w’'\-. ()]{1,40},\s)", text[st:a0]):
            if text[st + c.end():a0].count(",") >= 2:
                st = st + c.end()
                break
        shelf = text[st:a0].strip(" .;")
        dang = re.search(r"\s*\(([^()]*)$", shelf)       # '… 2028 4° (s. xi [Pers. C. 30].'
        if dang and not date:
            date, shelf = dang.group(1).strip(), shelf[:dang.start()]
        if "s." in date:
            date = date[date.index("s."):]                # 'f. IIv°-15r° : s. x2' -> 's. x2'
        out.append({"shelfmark": shelf[:160], "_sig": sig_list(sig), "date": date, "_st": st,
                    "_a1": a1, "cf": shelf.startswith("Cf."),
                    "retracted": retract_at is not None and a0 >= retract_at})
    # the evidence: from the end of the '(date [sigla])' to where the next holding
    # (or the Retractationes) starts, and before any 'cf.'
    for i, h in enumerate(out):
        hi = out[i + 1]["_st"] if i + 1 < len(out) else len(text)
        if retract_at is not None and h["_a1"] < retract_at <= hi:
            hi = retract_at
        tail = re.split(r"\bcf\.|\bvoir\b", text[h.pop("_a1"):hi], flags=re.I)[0]
        h["evidence"] = lb.evidence(tail[:600])
    for h in out:
        h.pop("_st")
    return out, len(anchors)


def norm(s):
    return t5.norm(s)


def nplace(s):
    """A place for comparison: no leading article ('LA MAIELLA' = 'Maiella')."""
    return norm(re.sub(r"^(?:LE|LA|LES|L['’])\s*", "", (s or "").strip(), flags=re.I))


def nded(s):
    """A dedication for comparison: III.1 spells out 'Saint-', Tome V writes 'St-';
    III.1's OCR reads some v as y ('région et yille')."""
    s = re.sub(r"\bSte?s?\.?-", lambda m: {"St-": "Saint-", "Ste-": "Sainte-", "Sts-": "Saints-"}.get(
        m.group(0).replace(".", ""), "Saint-"), s or "")
    s = re.sub(r"\bSS-", "Saints-", s)
    return norm(s).replace("Y", "V")


CITY_WORDS = {"ville", "région", "diocèse", "et", "parisienne"}


def city_level(ded):
    """A collective entry for a city, not one house: '', 'ville', 'ville et région'."""
    return all(w in CITY_WORDS for w in (ded or "").lower().replace(",", " ").split())


def place_ok(a, b):
    a, b = nplace(a), nplace(b)
    if not a or not b:
        return False
    return (a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.8
            or (min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a))))


def ded_score(l, h):
    x, y = nded(l["dedication"]), nded(h["dedication"])
    if x and y and min(len(x), len(y)) >= 4 and (x in y or y in x):
        return 1.0
    return difflib.SequenceMatcher(None, x, y).ratio() if x and y else 0.0


def pick(cands, h):
    """The one best candidate, or a review reason."""
    if not cands:
        return None, "no III.1 library of that place"
    cands = sorted(cands, key=lambda l: ded_score(l, h), reverse=True)
    s0 = ded_score(cands[0], h)
    if len(cands) > 1 and s0 - ded_score(cands[1], h) < 0.15:
        return None, "ambiguous: " + " | ".join(c["name"] for c in cands[:3])
    if len(cands) > 1 and s0 < 0.5:
        return None, "weak dedication match: " + cands[0]["name"]
    return cands[0], None


def join(heads, libs3):
    """Each Tome V entry -> ('joined', III.1 lib id) | ('outside', None) |
    ('new', None) | ('review', reason).

    First within the page window of the back-reference (a place spelled
    differently across the volumes, 'Pfävers'/'Pfäfers', is accepted there; a
    house that III.1 files under its own name, 'Bamberg, Michelsberg' = III.1
    'Michelsberg', too). Failing that -- Tome V's page is sometimes wrong
    (Werden 'p. 171' for 271) -- anywhere in III.1 chapter iii, but only on an
    exact place and a strong, unique dedication match."""
    by_page = defaultdict(list)
    for l in libs3:
        by_page[l["printed_page"]].append(l)
    out = []
    for h in heads:
        b = h["back"]
        same = [l for l in libs3 if nplace(l["place"]) == nplace(h["place"])]
        if b is None:
            # no back-reference: new, unless III.1 has a library of exactly that
            # name (Munk Olsen sometimes omits the reference: 'HILDESHEIM, ville.').
            # A looser likeness is held for review: 'Arras, cathédrale St-Vaast'
            # is not III.1's abbey 'Arras, Saint-Vaast'.
            exact = [l for l in same if nded(l["dedication"]) == nded(h["dedication"])]
            # a city-level entry ('TRÈVES', 'LYON, ville', 'PLAISANCE, ville et diocèse')
            # is III.1's city-level entry naming the town ('Trèves, ville' rather than
            # 'Trèves, diocèse'), if there is exactly one
            civ = [l for l in same if city_level(l["dedication"]) and "ville" in l["dedication"].lower()]
            if not exact and city_level(h["dedication"]) and len(civ) == 1:
                exact = civ
            if len(exact) == 1:
                out.append(("joined", exact[0]["id"]))
            elif any(ded_score(l, h) >= 0.8 for l in same):
                out.append(("review", "no back-reference, but like " +
                            " | ".join(l["name"] for l in same if ded_score(l, h) >= 0.8)))
            else:
                out.append(("new", None))
            continue
        if h["back_vol"] == "III.2":
            # amended in the III.2 Addenda: a III.1 library if place and dedication
            # agree, else a library first described there (new to Serendip)
            g, _why = pick(same, h)
            out.append(("joined", g["id"]) if g is not None and ded_score(g, h) >= 0.6 else ("new", None))
            continue
        if not (III1_CH3[0] <= b <= III1_CH3[1]):
            # III.1 chapters iv-v (not read by Serendip) -- unless the page is an
            # OCR slip for a chapter iii one ('GAND, St-Pierre (III1, p. 16)'):
            # then the same exact-place, strong-dedication rule as above
            g, _why = pick(same, h)
            out.append(("joined", g["id"]) if g is not None and ded_score(g, h) >= 0.6 else ("outside", None))
            continue
        win = [l for pg in (b - 1, b, b + 1) for l in by_page.get(pg, [])]
        cands = [l for l in win if place_ok(l["place"], h["place"])]
        # the house filed under its own name in III.1
        cands += [l for l in win if l not in cands and h["dedication"] and place_ok(l["place"], h["dedication"])]
        lib, why = pick(cands, h)
        if lib is None:
            glob = [l for l in libs3 if nplace(l["place"]) == nplace(h["place"])]
            g, why2 = pick(glob, h)
            if g is not None and ded_score(g, h) >= 0.6:
                lib, why = g, None
            else:
                why = f"{why}; elsewhere in ch. iii: {why2 or 'dedication too weak: ' + g['name']}"
        out.append(("joined", lib["id"]) if lib else ("review", why))
    return out


def report():
    ls = lines()
    ents = segment(ls)
    libs3 = [l for l in json.load(open(os.path.join(DATA, "libraries.json"), encoding="utf-8"))["libraries"]
             if l.get("volume", "III.1") == "III.1"]
    heads = [parse_head(e)[0] for e in ents]
    js = join(heads, libs3)
    c = Counter(k for k, _ in js)
    print("entries:", len(ents), dict(c))
    for h, (k, x) in zip(heads, js):
        if k == "review":
            print("  REVIEW", h["place"], "|", h["dedication"], "| III1 p.", h["back"], "|", x)
    # bodies: the bullet rule, and acceptance counts
    tab = Counter()
    n_hold, n_pat, empty_blocks = 0, 0, []
    for e, (k, x) in zip(ents, js):
        h, kk = parse_head(e)
        lib = parse_body(e, kk, h)
        for inv in lib["inventories"]:
            tab[(k, "bullet" if inv["bullet"] else "no bullet")] += 1
        hs, npat = parse_holdings(lib["_hold_lines"])
        n_hold += len(hs); n_pat += npat
        if lib["_n_holding_blocks"] and not hs:
            empty_blocks.append((h["place"], h["dedication"], lib["_hold_lines"][:2]))
    print("inventories by bucket x bullet:", dict(tab))
    raw = "\n".join(s for _, s in ls)
    print("holdings parsed:", n_hold, "| (s. … [ patterns in the section lines:", n_pat,
          "| in the whole chapter:", len(RE_HOLD.findall(re.sub(r"\s*\n\s*", " ", raw))))
    print("holding blocks with no holding:", len(empty_blocks))
    for x in empty_blocks[:10]:
        print("   ", x)
    return ents, heads, js


def strip_tome5(data):
    """Remove what an earlier run of this stage merged (idempotent re-runs)."""
    libs = [l for l in data["libraries"] if l.get("volume", "III.1") != "V"]
    for l in libs:
        l["holdings"] = [h for h in l["holdings"] if h.get("volume", "III.1") != "V"]
        l["inventories"] = [i for i in l["inventories"] if i.get("volume", "III.1") != "V"]
        for h in l["holdings"]:
            h.pop("tome5", None)
            h.pop("retracted", None)
        l.pop("tome5_pages", None)
    data["libraries"] = libs
    return data


def main():
    if not os.path.exists(CFG["pdf"]):
        print(f"[{CFG['label']}] PDF not found, skipping Part 2")
        return
    path = os.path.join(DATA, "libraries.json")
    data = strip_tome5(json.load(open(path, encoding="utf-8")))
    libs3 = data["libraries"]
    byid = {l["id"]: l for l in libs3}
    notices = json.load(open(os.path.join(DATA, "notices.json"), encoding="utf-8"))
    ref2ms = {n["ref"]: n["ms_id"] for n in notices}
    mss = {m["id"]: m for m in json.load(open(os.path.join(DATA, "manuscripts.json"), encoding="utf-8"))}
    # Tome V prints some books under a siglum Serendip files elsewhere: Part 1's
    # own reading of those (re-numberings, B/C swaps, the Part 3 alias) first
    qa5 = json.load(open(os.path.join(vols.RAW, "tome5", "qa.json"), encoding="utf-8"))
    tmap = {a: b for a, b in qa5.get("resiglum", [])}
    tmap.update({a: b for a, b in qa5.get("letter_swaps", [])})
    tmap.update({a: b for a, b, _ in qa5.get("part3_alias", [])})

    def to_ref(ab, cls, num):
        if cls:
            r = f"{ab} {cls}. {num}"
            if r in tmap:
                return tmap[r]
        return t5.resolve(ab, cls, num, ref2ms)

    ls = lines()
    ents = segment(ls)
    heads = [parse_head(e) for e in ents]
    js = join([h for h, _ in heads], libs3)

    st = Counter()
    qa = {"review": [], "unresolved": [], "retract_unmatched": [], "sources": []}
    taken = {l["id"] for l in libs3}
    PROSE = re.compile(r"cf\.|op\. cit|art\. cit|\bn°|\bp\. \d|copi[ée]|douteux|suivants|abbé|Ex-libris|serait|\bMs\.")

    def holding_out(h, pg):
        refs, printed = [], []
        for ab, cls, num in h["_sig"]:
            printed.append(f"{ab} {cls}. {num}" if cls else f"{ab} {num}")
            r = to_ref(ab, cls, num)
            st["holding_sigla"] += 1
            if r and r in ref2ms:
                refs.append(r)
                st["holding_sigla_resolved"] += 1
            else:
                qa["unresolved"].append((pg, printed[-1], h["shelfmark"][:70]))
        ms_ids = sorted({ref2ms[r] for r in refs})
        if ms_ids:
            m0 = mss[ms_ids[0]]
            shelf = f'{m0["city"].title()}, {m0["library"]}, {m0["shelfmark"]}'
        else:
            # unresolved: keep the printed shelfmark only if it is plainly one
            shelf = h["shelfmark"] if RE_HOLD_START.match(h["shelfmark"] + ", ") \
                and not PROSE.search(h["shelfmark"]) else ""
        return {"shelfmark": shelf, "sigla": refs or printed, "date": re.split(r"\s;\s", h["date"])[0].strip(),
                "evidence": h["evidence"], "cf": h["cf"], "ms_ids": ms_ids,
                "volume": "V", "printed_page": pg}

    def inv_out(inv):
        finish_inv(inv)
        for mt in inv["mentions"]:
            mt["ms_ids"] = sorted({ref2ms[tmap.get(r, r)] for r in mt["sigla"] if tmap.get(r, r) in ref2ms})
            st["mentions"] += 1
        inv["source"] = inv.get("source") or ""
        st["inventories"] += 1
        qa["sources"].append((inv["printed_page"], inv["kind"], inv["date"], inv["source"]))
        return {"n": inv["n"], "date": inv["date"], "pdf_index": inv["pdf_index"],
                "printed_page": inv["printed_page"], "kind": inv["kind"],
                "source": inv["source"], "no_classics": inv["no_classics"],
                "mentions": inv["mentions"], "volume": "V", "new": inv["bullet"]}

    for e, (h, k), (bucket, x) in zip(ents, heads, js):
        st["entries_" + bucket] += 1
        lib5 = parse_body(e, k, h)
        hs, _n = parse_holdings(lib5["_hold_lines"])
        pg = h["printed_page"]
        if bucket == "review":
            qa["review"].append((pg, h["place"], h["dedication"], x))
            continue
        if bucket == "joined":
            lib = byid[x]
            lib.setdefault("tome5_pages", []).append(pg)
            for hh in hs:
                ho = holding_out(hh, pg)
                ms_set = set(ho["ms_ids"])
                same = [old for old in lib["holdings"] if ms_set and ms_set & set(old.get("ms_ids", []))]
                if hh["retracted"]:
                    # Munk Olsen withdraws this book from the library
                    if same:
                        for old in same:
                            old["retracted"] = {"volume": "V", "printed_page": pg}
                        st["retracted_applied"] += 1
                    else:
                        qa["retract_unmatched"].append((pg, lib["name"], ho["sigla"]))
                    continue
                if same:
                    # already a III.1 holding: Tome V's page and evidence beside it
                    for old in same:
                        old["tome5"] = {"printed_page": pg, "evidence": ho["evidence"]}
                    st["holdings_confirmed"] += 1
                else:
                    lib["holdings"].append(ho)
                    st["holdings_new"] += 1
            for inv in lib5["inventories"]:
                if inv["bullet"]:
                    lib["inventories"].append(inv_out(inv))
                else:
                    st["inventories_redescribed"] += 1     # III.1's own, described afresh
            continue
        # a library new to Serendip (no back-reference, a III.2 one, or one of
        # III.1 chapters iv-v, which Serendip has not read)
        base = lb.slug(lb.place_title(h["place"]) + (f", {h['dedication']}" if h["dedication"] else ""))[:60] or "library"
        lid, n = base, 1
        while lid in taken:
            n += 1
            lid = f"{base}-{n}"
        taken.add(lid)
        lib = {"name": lb.place_title(h["place"]) + (f", {h['dedication']}" if h["dedication"] else ""),
               "place": h["place"], "dedication": h["dedication"], "order": h["order"],
               "founded": lib5["founded"], "diocese": lib5["diocese"], "region": lib5["region"], "see": "",
               "printed_page": pg, "pdf_index": h["pdf_index"], "volume": "V", "id": lid,
               "back_ref": ({"volume": h["back_vol"], "page": h["back"]} if h["back"] else None),
               "holdings": [], "inventories": []}
        for hh in hs:
            if not hh["retracted"]:
                lib["holdings"].append(holding_out(hh, pg))
                st["holdings_new"] += 1
        lib["inventories"] = [inv_out(inv) for inv in lib5["inventories"]]
        libs3.append(lib)
        st["libraries_new"] += 1

    data["sources"] = {"V": {"volume": "V", "year": CFG["year"], "persee": CFG["persee"],
                             "anchor": CFG["anchor"], "pages": "369-486"}}
    json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    rate = st["holding_sigla_resolved"] / max(1, st["holding_sigla"])
    qa["stats"] = dict(st, holding_sigla_rate=round(rate, 4))
    json.dump(qa, open(OUT_QA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[{CFG['label']}] Part 2 ch. II: {len(ents)} entries -> {st['entries_joined']} joined to III.1, "
          f"{st['libraries_new']} new libraries ({st['entries_outside']} from III.1 ch. iv-v), "
          f"{st['entries_review']} held for review")
    print(f"[{CFG['label']}]   holdings: {st['holdings_new']} new, {st['holdings_confirmed']} confirming III.1, "
          f"{st['retracted_applied']} III.1 holdings withdrawn ({len(qa['retract_unmatched'])} unmatched); "
          f"sigla resolved {rate:.1%}; inventories: {st['inventories']} kept "
          f"({st['inventories_redescribed']} III.1 ones re-described, not repeated), {st['mentions']} classical entries")


if __name__ == "__main__":
    if "--report" in sys.argv:
        report()
    else:
        main()
