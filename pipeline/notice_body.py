#!/usr/bin/env python3
"""
Parse the body of a Munk Olsen notice into structured parts, WITHOUT discarding
anything internally; only public_facts() (below) is published. The printed
page stays the authority, this is a reading aid.

A notice body, after the shelfmark header line, follows a fixed order:

    (source symbol) - DESCR./CAT. ...        catalogue description reference
    S. <date> <N> f. : <foliation>.          date + extent (parsed elsewhere)
    <H,H x W,W>, <layout>, <N-N l.>          codicology (dimensions/layout/lines)
    OR. <origin>.                            place of production
    F. <range> : <work> (<ref>). «incipit»   contents, folio by folio
    Sigle(s) ...                             editorial sigla
    GL./ACC./CONT./BIBL./CAT./LOC. ...        apparatus sections (fixed sigla)

We return {codicology, contents, sections} and leave the raw text alone.
Everything is best-effort over dense 1982 OCR, so each parser is defensive and
falls back to leaving material unparsed (the printed page has it).
"""
import re

# Apparatus section sigla (canonical -> human label). Source: Munk Olsen, Tome I,
# "Abréviations par lettres" (pp. xxvii–xxix).
APPARATUS = {
    "OR": "Origin (place of production)",
    "DESCR": "Scholarly description",
    "CAT": "Library catalogue(s)",
    "BIBL": "Bibliography",
    "CONT": "Other contents of the codex",
    "COMP": "Quire structure",
    "GL": "Glosses",
    "ILL": "Illustration",
    "ACC": "Accompanying texts (parerga)",
    "CLASS": "Other classical texts (cross-refs)",
    "FACS": "Facsimile",
    "INDIC": "Bare mention",
    "LOC": "Medieval owner / provenance",
    "NOT": "Notabilia",
    "RENS": "Further information",
    "FDG": "Flyleaf (feuille de garde)",
    "REL": "Fragment in a binding",
    "DECOR": "Decoration",
}
# Frequent OCR corruptions of those sigla seen in the text layer.
OCR_FIX = {"ACG": "ACC", "AGC": "ACC", "GONT": "CONT", "DESGR": "DESCR",
           "GL": "GL", "OB": "OR", "OE": "OR"}

_CODE_ALT = "|".join(sorted(set(APPARATUS) | set(OCR_FIX), key=len, reverse=True))
# line beginning an apparatus section: optional source symbol "(∞) -", then CODE.
RE_APP = re.compile(r"^\s*(?:\([^)]{0,4}\)\s*[-–]\s*)?(" + _CODE_ALT + r")\s*\.\s*(.*)$")
RE_CONTENTS = re.compile(r"^\s*F{1,2}\s*\.\s*(.+?)\s*:\s*(.+)$")
RE_SIGLE = re.compile(r"^\s*Sigle", re.I)
RE_VID = re.compile(r"^\s*Vid\s*\.", re.I)
RE_HEADER = re.compile(r"^\s*\[")           # [C. 6] ... shelfmark line
# Start of the next author chapter's matter, mis-joined to the last notice of a
# chapter: its 'BIBLIOGRAPHIE SOMMAIRE' header, or an all-caps author line
# '<ABBR>. : <INITIAL?> <ALLCAPS NAME>' (the uppercase name after the colon keeps
# a lowercase apparatus line like 'OR. : France' from matching).
RE_CHAPTER_END = re.compile(
    r"BIBLIOGRAPHIE\s+SOMMAIRE"
    r"|^[A-ZÀ-Þ][A-ZÀ-Þ.\s]*\.\s*:\s*(?:[A-ZÀ-Þ]\.\s*)?[A-ZÀ-Þ]{2,}")
# A physical-description line: a date ("S. xi…"), a dimensions line ("25,6 x 15,7…")
# or an extent line ("186 f. : …"). These fall between an opening DESCR./CAT.
# reference and OR., so they must be routed to codicology, not swallowed by the
# open section. "S. t." / "S. s." (sans titre / souscription) do NOT match,
# because the char after "S." must be a roman numeral or digit.
RE_PHYS = re.compile(
    r"^\s*(?:S\s*\.\s*[ivxlcm\d]|\d+(?:,\d+)?\s*[xX×]\s*\d|\d+\s*ff?\s*\.)", re.I)

RE_DIM = re.compile(r"(\d+(?:,\d+)?)\s*[xX×]\s*(\d+(?:,\d+)?)")
RE_FOLIOS = re.compile(r"(\d+)\s*ff?\s*\.")
# lines-per-page: the 'l.' is almost always OCR'd as the digit '1'
RE_LINES = re.compile(r"(\d+(?:\s*[-–]\s*\d+)?)\s*[l1]\s*\.(?!\w)")
RE_COL = re.compile(r"(\d+)\s*col\s*\.")
RE_PLP = re.compile(r"pl\s*\.\s*p\s*\.")
# contents payload: work-abbr, then (ref) in parens, then the rest (quotes)
RE_CONTENT_WORK = re.compile(r"^\s*(.*?)\s*\(\s*(#?\s*[^)]*?)\s*\)\.?\s*(.*)$")

NDASH = "–"


def _clean(s):
    s = re.sub(r"\s+", " ", s).strip()
    return s.strip(" .,;")


def _cap(s, n):
    """Trim to n chars, marking the cut so the reader knows the verbatim block
    (always shown) holds the rest rather than silently losing text."""
    return s if len(s) <= n else s[:n].rstrip(" .,;") + "…"


_ROMAN_CENT = {"viii": 8, "ix": 9, "x": 10, "xi": 11, "xii": 12, "xiii": 13, "xiv": 14}
_RE_CENT = re.compile(r"\b(viii|xiii|xiv|xii|xi|ix|x)\b")
_QUAL = {"in": "early", "ex": "late", "m": "mid"}
_QUARTER = {"1": "1st", "2": "2nd", "3": "3rd", "4": "4th"}


def humanize_date(raw):
    """Expand Munk Olsen's Latin century shorthand ('S. xii²', 'S. xi/xii',
    'S. ix ex', 's. XII–s. XIII') into a plain-English date label. The raw form
    is kept alongside (tooltip / verbatim), so this is a faithful reading aid."""
    if not raw:
        return ""
    body = re.sub(r"^s\s*\.\s*", "", re.sub(r"\s+", " ", raw.strip()).lower())
    body = body.replace("¹", "1").replace("²", "2")
    # a half-digit is often glued to the numeral ('xii2'); detach it so the
    # numeral stays a recognisable token and the digit reads as the half.
    body = re.sub(r"([ivx])([12])(?![0-9/])", r"\1 \2", body)
    # Read the qualifiers first: their letters ('ex' -> x, 'ix' lookalikes) must
    # not be mistaken for centuries, and the '/4' of a quarter is not a transition.
    quar = re.search(r"([1-4])\s*/\s*4", body)
    qual = None
    mq = re.search(r"\b(in|ex|m)\b", body)
    if mq:
        qual = _QUAL[mq.group(1)]
    # strip qualifier / connector words so only true century tokens remain
    clean = re.sub(r"\b(in|ex|m|ou)\b", " ", body)
    clean = re.sub(r"[1-4]\s*/\s*4", " ", clean)      # drop quarter fractions
    cents = [_ROMAN_CENT[t] for t in _RE_CENT.findall(clean)]
    if not cents:
        return raw
    half = None
    if not quar:
        mh = re.search(r"(?:^|[^0-9/])([12²¹])\s*$", body)
        if mh:
            half = "1st half" if mh.group(1) in ("1", "¹") else "2nd half"
    if len(cents) >= 2 and cents[0] != cents[-1]:
        a, b = sorted((cents[0], cents[-1]))   # tidy reversed OCR (xi/x -> x/xi)
        if re.search(r"[-–]", body):
            return f"{a}th–{b}th c."           # true range, e.g. 11th–14th c.
        if re.search(r"\bou\b", body):
            return f"{a}th or {b}th c."         # explicit "ou" (or)
        return f"{a}th/{b}th c."                # '/' = turn of the century
    n = cents[0]
    if quar:
        return f"{n}th c., {_QUARTER[quar.group(1)]} quarter"
    if qual == "mid":
        return f"mid-{n}th c."
    if qual:
        return f"{qual} {n}th c."
    if half:
        return f"{n}th c., {half}"
    return f"{n}th c."


def _norm_range(s):
    """Tidy a folio range: unify dashes, keep r°/v° markers."""
    s = re.sub(r"\s+", " ", s).strip()
    s = s.replace("-", NDASH)
    return s


def parse_codicology(preamble):
    """From the lines between the date and the first contents/apparatus marker,
    pull dimensions, layout, lines-per-page and folio count."""
    text = " ".join(preamble)
    cod = {}
    dim = RE_DIM.search(text)
    if dim:
        cod["dimensions"] = f"{dim.group(1)} × {dim.group(2)} cm"
    fol = RE_FOLIOS.search(text)
    if fol:
        cod["folios"] = f"{fol.group(1)} f."
    # layout
    layouts = []
    if RE_PLP.search(text):
        layouts.append("long lines")
    cols = RE_COL.findall(text)
    if cols:
        uniq = sorted(set(int(c) for c in cols))
        layouts.append(" or ".join(f"{c} column" + ("s" if c > 1 else "") for c in uniq))
    if layouts:
        cod["layout"] = ", ".join(layouts)
    # lines per page: search only after the dimensions, so a folio "1." can't win
    tail = text[dim.end():] if dim else text
    lm = RE_LINES.search(tail)
    if lm:
        cod["lines"] = _norm_range(lm.group(1)) + " lines"
    return cod


def parse_contents_line(folios, rest):
    entry = {"folios": _norm_range(folios)}
    m = RE_CONTENT_WORK.match(rest)
    if m:
        work = _clean(m.group(1))
        ref = _clean(m.group(2))
        detail = m.group(3).strip()
        if work:
            entry["work"] = work
        if ref:
            entry["ref"] = ref            # e.g. "44 1 a" or "# 1 d"
        if detail:
            entry["detail"] = _cap(_clean(detail), 400)
    else:
        entry["detail"] = _cap(_clean(rest), 400)
    return entry


def parse_body(text):
    """Return {codicology, contents, sections} for one notice body."""
    lines = [l.rstrip() for l in text.split("\n")]
    # drop the shelfmark header line(s) up to and including the one with '['
    start = 0
    for i, l in enumerate(lines[:3]):
        if RE_HEADER.match(l):
            start = i + 1
            break
    lines = [l for l in lines[start:] if l.strip()]
    # Drop trailing chapter matter the OCR segmentation pulled in from the NEXT
    # author chapter — its all-caps header ('CALP. SIC. : T. CALPVRNIVS SICVLVS')
    # or the 'BIBLIOGRAPHIE SOMMAIRE' block — which is not part of this notice.
    # The verbatim block still shows it, so nothing is hidden, only tidied.
    for i, l in enumerate(lines):
        if RE_CHAPTER_END.search(l):
            lines = lines[:i]
            break

    phys, contents, sections = [], [], []
    cur = None          # current open apparatus section (code, buffer)
    seen_marker = False

    def flush():
        nonlocal cur
        if cur:
            code, buf = cur
            txt = _clean(" ".join(buf))
            if txt:
                sections.append({"code": code, "label": APPARATUS.get(code, code),
                                 "text": _cap(txt, 600)})
        cur = None

    for l in lines:
        ls = l.strip()
        mcont = RE_CONTENTS.match(ls)
        # physical-description lines go to codicology, not to any open section —
        # but a contents line ("F. … :") takes precedence over the extent rule.
        if RE_PHYS.match(ls) and not mcont:
            flush()
            phys.append(ls)
            continue
        mapp = RE_APP.match(ls)
        if mapp:
            seen_marker = True
            flush()
            code = OCR_FIX.get(mapp.group(1), mapp.group(1))
            cur = (code, [mapp.group(2)])
        elif mcont and not RE_VID.match(ls):
            seen_marker = True
            flush()
            contents.append(parse_contents_line(mcont.group(1), mcont.group(2)))
        elif RE_SIGLE.match(ls):
            seen_marker = True
            flush()
            cur = ("SIGLE", [re.sub(r"^\s*Sigles?\s*", "", ls)])
        elif RE_VID.match(ls):
            seen_marker = True          # cross-ref, already captured elsewhere
            flush()
        else:
            # continuation of an open section, a wrapped contents detail, or preamble
            if cur is not None:
                cur[1].append(ls)
            elif contents:
                prev = contents[-1].get("detail", "")
                contents[-1]["detail"] = _cap(_clean(prev + " " + ls), 400)
            elif not seen_marker:
                phys.append(ls)
            # else: stray line after a Vid./marker with nothing open; verbatim keeps it
    flush()

    # SIGLE pseudo-section -> move to its own key for nicer rendering
    sigla = None
    kept = []
    for s in sections:
        if s["code"] == "SIGLE":
            sigla = s["text"]
        else:
            kept.append(s)

    out = {}
    cod = parse_codicology(phys)
    if cod:
        out["codicology"] = cod
    if contents:
        out["contents"] = contents
    if kept:
        out["sections"] = kept
    if sigla:
        out["sigla"] = sigla
    return out


# ---------------------------------------------------------------------------
# CLA references (Lowe, Codices Latini Antiquiores). CLA numbers run on across
# the volumes, so the number alone identifies the book (or the pre-800 leaves
# within a later one). Three citation forms occur in the OCR:
#   'CLA 5 (1950), n° 593'   'CLA 5.570'   'CLA II, nos 90 et 138'
_ROM = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII",
        9: "IX", 10: "X", 11: "XI", 12: "Suppl."}
_ROM_INV = {v: k for k, v in _ROM.items()}
RE_CLA_1 = re.compile(r"\bCLA\s*,?\s*(Suppl(?:ement|\.)?|[IVXL]+|\d{1,2})\s*(?:\(\d{4}\))?\s*,"
                      r"\s*n\s*[°o]\s*(\d{1,4})(?:\s*([a-e])(\s*-\s*[a-e])?\b)?")
RE_CLA_2 = re.compile(r"\bCLA\s*(\d{1,2})\.(\d{1,4})(?:\s*-\s*(\d{1,4}))?")
RE_CLA_3 = re.compile(r"\bCLA\s*([IVXL]+|\d{1,2})\s*,\s*nos?\s*(\d{1,4})(?:\s*et\s*(\d{1,4}))?")


def _vol(v):
    if v.lower().startswith("suppl"):
        return "Suppl."
    if v.isdigit():
        return _ROM.get(int(v), v)
    return v


def cla_refs(text):
    """['CLA V 593', 'CLA X 1580', …] in order of first mention."""
    out = []
    def add(vol, no, part=""):
        ref = f"CLA {_vol(vol)} {int(no)}{part}"
        if ref not in out:
            out.append(ref)
    for m in RE_CLA_1.finditer(text or ""):
        # a single part letter is its own CLA item ('303e'); a range 'a-b' is the whole
        add(m.group(1), m.group(2), m.group(3) if m.group(3) and not m.group(4) else "")
    for m in RE_CLA_2.finditer(text or ""):
        lo, hi = int(m.group(2)), int(m.group(3) or m.group(2))
        for no in range(lo, min(hi, lo + 5) + 1):
            add(m.group(1), no)
    for m in RE_CLA_3.finditer(text or ""):
        add(m.group(1), m.group(2))
        if m.group(3):
            add(m.group(1), m.group(3))
    return out


def cla_number(ref):
    """'CLA III 303e' -> '303e' (the volume-independent key)."""
    return ref.rsplit(" ", 1)[1]


# ---------------------------------------------------------------------------
# Publishing: facts only. Munk Olsen's catalogue is in copyright, so the site
# publishes the facts a notice records, not his prose: codicology, the contents
# rows (folios, work, catalogue number, a short incipit of the medieval text),
# editorial sigla, a short origin, and WHICH apparatus sections the printed
# notice carries (not their text). The full parse stays internal.
INCIPIT_MAX = 90
SIGLA_MAX = 160
ORIGIN_MAX = 90
RE_ORIGIN_CUT = re.compile(r"[,;.]?\s*(?:\bcf\b\.?|\b[Cc]opistes?\b|\bvoir\b|\bvid\b\.)")


def _trim(s, n):
    s = (s or "").strip()
    if len(s) <= n:
        return s
    cut = s[:n].rsplit(" ", 1)[0].rstrip(" ,;:(")
    return cut + "…"


def origin_fact(s):
    """The localisation (with its attribution), not the discussion around it."""
    if not s:
        return s
    m = RE_ORIGIN_CUT.search(s)
    if m and m.start() > 3:
        s = s[:m.start()]
    s = s.strip().rstrip(" ,;:")
    s = re.sub(r"\s*[({\[][\s,;:]*$", "", s)          # a cut left a bare '(' ('{' is OCR)
    s = _trim(s, ORIGIN_MAX)
    if s.count("(") + s.count("{") > s.count(")") + s.count("}"):
        s = s.rstrip("…").rstrip(" ,;:") + "…)"      # close a bracket the cut left open
    return s or None


# a sigla segment that has run on into bibliography or commentary
RE_SIGLA_STOP = re.compile(r"\(\d{4}\)|\bp\.\s*\d|n°|['‘’«]|\bsouscription|\bcf\b|\bid\.")


def sigla_fact(s):
    """Editorial sigla ('P (Hosius, Bourgery) ; classe p (Hering)'), stopping
    at the first segment that is bibliography or commentary."""
    keep = []
    for seg in (s or "").split(";"):
        seg = seg.strip()
        if not seg or RE_SIGLA_STOP.search(seg):
            break
        keep.append(seg)
    return _trim(" ; ".join(keep), SIGLA_MAX) or None


def public_facts(p):
    if not p:
        return {}
    out = {}
    if p.get("codicology"):
        out["codicology"] = p["codicology"]
    rows = []
    for c in p.get("contents", []):
        r = {k: c[k] for k in ("folios", "work", "ref", "wk") if c.get(k)}
        m = re.search(r"«\s*(.+?)\s*»", c.get("detail", ""))
        if m:
            r["incipit"] = _trim(m.group(1), INCIPIT_MAX)
        rows.append(r)
    if rows:
        out["contents"] = rows
    codes = list(dict.fromkeys(s["code"] for s in p.get("sections", []) if s["code"] != "OR"))
    if codes:
        out["apparatus"] = codes
    sig = sigla_fact(p.get("sigla"))
    if sig:
        out["sigla"] = sig
    return out


if __name__ == "__main__":
    import sys, json
    data = json.load(open(sys.argv[1], encoding="utf-8"))
    sample = data[0] if isinstance(data, list) else data
    print(json.dumps(parse_body(sample["text"]), ensure_ascii=False, indent=2))
