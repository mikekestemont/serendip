#!/usr/bin/env python3
"""
Stage 3b — Parse structured fields out of each notice's OCR text.

High-confidence fields only; everything derived is kept ALONGSIDE the verbatim
text and the printed page, never replacing it. Fields that fail validation are
recorded as null and flagged (so the audit can measure them), never guessed.

Fields added to each notice:
  shelf_city_raw, shelf_library_raw, shelf_shelfmark_raw, shelf_element,
  shelfmark_full                      (reassembled display string)
  date_raw, century_low, century_high, date_label
  origin_raw
  folios_raw
  source_symbol   (seen / seen-quickly / microfilm ...)
  state           (destroyed / lost / None)
  is_secondary    (a 'Vid.' cross-reference to a principal notice)
  xrefs           [{author_abbr, siglum, kind, raw}]  references to other notices
  workgroup       {label, title} | None   (from subsection number-range)
  work_tags       [abbr,...]   content work-abbreviations detected (best-effort)

Writes pipeline/_raw/notices_parsed.json
"""
import os, re, json
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "_raw")
elements = SourceFileLoader("elements", os.path.join(HERE, "elements.py")).load_module()

ROMAN_CENT = {  # catalogue covers ix-xii; allow viii-xv for spans/mentions
    "viii": 8, "ix": 9, "x": 10, "xi": 11, "xii": 12, "xiii": 13,
    "xiv": 14, "xv": 15,
}

# OCR normalisation applied ONLY to a date substring.
def _norm_date_str(s):
    s = s.lower()
    s = s.replace("­", "").replace("’", "'")
    # common Persee OCR garblings of lowercase roman centuries
    repl = {
        "xiiie": "xiii", "xme": "xiii", "xm": "xiii",
        "xiie": "xii", "xne": "xii", "xiic": "xii", "xiit": "xii",
        "xie": "xi", "xic": "xi",
        "xe": "x", "ixe": "ix", "viiie": "viii", "xive": "xiv", "xve": "xv",
    }
    for a, b in repl.items():
        s = re.sub(rf"\b{a}\b", b, s)
    # The 'ii'/'iii' ligature of a roman century frequently scans as n/u/m/h/l:
    # 'xn'/'xu'/'xh'/'xil' -> xii, 'xiil' -> xiii, 'vm' -> viii. Match only a
    # century in token position (not glued to a letter) that is followed by a
    # half-digit, a qualifier/separator or the window end, so a real word is safe.
    _tail = r"(?=[12]|[\s./–-]|$)"
    for a, b in (("xiil", "xiii"), ("xn", "xii"), ("xu", "xii"),
                 ("xh", "xii"), ("xil", "xii"), ("vm", "viii")):
        s = re.sub(rf"(?<![a-z]){a}{_tail}", b, s)
    # A transition's trailing 'i' is often split off by a stray space, so the
    # second numeral of 'x/xi' scans as 'x/x i' (saec. X/XI). Rejoin it.
    s = re.sub(r"\bx/x i(?![ivx])", "x/xi", s)
    return s

# A century token, longest-first so 'xiii' wins over 'xii'/'xi'/'x'.
_CENT = r"(?:xiii|viii|xiv|xv|xii|xi|ix|x)"
# optional qualifier: quarter (2/4, 3/4), half (1, 2) or in./med./ex./m.
_QUAL = r"(?:\s*(?:[1-4]/[24]|1|2|in|med|ex|m)\b\.?)?"
_EXPR = _CENT + _QUAL
# a full date: one or more century-expressions joined by / - et ou
_DATE = _EXPR + r"(?:\s*(?:/|-|–|et|ou)\s*" + _EXPR + r")*"
RE_DATEFULL = re.compile(_DATE)
# extraction guard: a century token not glued to surrounding letters, so the
# 'x' in a qualifier like 'ex' is never mistaken for century X.
RE_CENT = re.compile(r"(?<![a-z])(?:" + _CENT + r")(?![a-z])")


def parse_date(text):
    """Find the first 'S. <date>' token and return (raw, low, high, label).
    The date substring is bounded by a structured grammar so it cannot bleed
    into the following dimensions/folio count."""
    for m in re.finditer(r"\bS\.\s*", text):
        window = _norm_date_str(text[m.end():m.end() + 32])
        dm = RE_DATEFULL.match(window)
        if not dm or not dm.group(0).strip():
            continue
        span = dm.group(0)
        cents = [ROMAN_CENT[c] for c in RE_CENT.findall(span) if c in ROMAN_CENT]
        if not cents:
            continue
        # store the normalised (OCR-corrected) reading, not the raw text slice:
        # the literal reading is on the printed page each notice links to.
        raw = ("S. " + span.strip()).rstrip(".")
        return raw, min(cents), max(cents), ("s. " + span.strip())
    return None, None, None, None


# ---- author abbreviations for ALL 57 authors (tome I + tome II) + Floril. ----
# Canonical abbr -> set of OCR/spelling variants (normalised keys computed below)
ALL_AUTHORS = [
    "Apic.", "Apul.", "Caes.", "Calp. Flacc.", "Calp. Sic.", "Cato", "Cato Min.",
    "Catull.", "Cels.", "Cens.", "Cic.", "Colum.", "Curt.", "Dares", "Dict.",
    "Flor.", "Frontin.", "Gell.", "Germ.", "Gratt.", "Homer.", "Hor.", "Hyg.",
    "Iustin.", "Iuv.",  # --- tome I ends here (ch. i-xxv) ---
    "Liv.", "Lucan.", "Lucr.", "Manil.", "Mart.", "Mela", "Nemes.", "Nep.",
    "Ov.", "Pers.", "Petron.", "Phaedr.", "Plaut.", "Plin.", "Plin. Min.",
    "Prop.", "Publil.", "Quint.", "Sall.", "Sen.", "Ser. Samm.", "Sol.", "Stat.",
    "Suet.", "Tac.", "Ter.", "Tib.", "Val. Fl.", "Val. Max.", "Varro", "Verg.",
    "Vitr.", "Floril.",  # florilegia section (tome II)
]
# authors whose chapters are ingested (volumes.ORDER); an xref to any other
# author points outside the published data.
from importlib.machinery import SourceFileLoader as _SFL
vols = _SFL("volumes", os.path.join(HERE, "volumes.py")).load_module()
INGESTED_ABBRS = {a for a, _n, _v, _i in vols.all_chapters()}

def _norm_abbr_key(s):
    s = s.lower().replace(" ", "").rstrip(".")
    for a, b in [("ê", "e"), ("é", "e"), ("è", "e"), ("î", "i"), ("ô", "o")]:
        s = s.replace(a, b)
    s = s.replace("v", "u").replace("j", "i")
    s = s.replace("ie", "ic")  # 'Cie.' OCR of 'Cic.'
    return s

ABBR_LOOKUP = {}
for a in ALL_AUTHORS:
    ABBR_LOOKUP[_norm_abbr_key(a)] = a
# a few explicit OCR variants seen in the data
for variant, canon in [("cie", "Cic."), ("cvrt", "Curt."), ("apvl", "Apul."),
                       ("ivv", "Iuv."), ("ivst", "Iustin."), ("ivstin", "Iustin."),
                       ("colvm", "Colum."), ("catvll", "Catull."),
                       ("pvblil", "Publil."), ("qvint", "Quint."),
                       ("iw", "Iuv."), ("ivy", "Iuv.")]:
    ABBR_LOOKUP[_norm_abbr_key(variant)] = canon

def canon_author(raw):
    if not raw:
        return None, False
    key = _norm_abbr_key(raw)
    canon = ABBR_LOOKUP.get(key)
    if not canon:
        return raw, None  # unknown
    return canon, (canon in INGESTED_ABBRS)


RE_SIGTOKEN = re.compile(r"^\s*\[\s*[ABC]c?\s*\.\s*\d+(?:\.\d+)?\s*\]\s*")
RE_SOURCE = re.compile(r"(\(oo\)|\boo\b|\(9\)|\(<p\)|<p|\(φ\)|φ|\(∞\)|∞)")
RE_STATE = re.compile(r"\[\s*t\s*\?\s*\]|\[\s*†\??\s*\]|\[\s*f\?\s*\]|\[\s*f\s*\]")

# cross references to other notices, e.g. "Vid. Floril. C. 58", "cf. Hor. C. 22",
# "Vid. C. 137" (same chapter).  Author abbreviations incl. ones outside tome I.
RE_XREF = re.compile(
    r"\b(Vid\.|vid\.|cf\.|Cf\.)\s*"
    r"([A-Z][A-Za-zà-ÿ.]{0,10}(?:\s+[A-Z][A-Za-zà-ÿ.]{0,8})?\.?)?\s*"  # 1–2 word author
    r"([ABC]c?)\s*\.\s*(\d+(?:\.\d+)?)")


def parse_shelfmark(first_line):
    s = RE_SIGTOKEN.sub("", first_line).strip()
    # cut trailing source markers / dagger that sometimes sit on the same line
    s = re.split(r"\s+(?:\(oo\)|oo|\(<p\)|<p|-\s*CAT\.|∞)", s)[0].strip()
    s = s.rstrip(". ").strip()
    # element suffix: trailing -<roman/kw> possibly repeated, incl -FDG(d), -REL
    element = None
    me = re.search(r"-\s*((?:I{1,3}|IV|V?I{0,3}|X)[IVXL]*|FDG(?:\([df]\))?|REL(?:\([is]\))?|[A-Z]{2,4})\s*$", s)
    # membra greek letter in parentheses
    s = s.rstrip(",. ").strip()      # line wrapped after a comma
    # membra disiecta 'ORLÉANS, BM, 295 (a) + LEIDEN, …' : the book is keyed and
    # filed under its first fragment; the full line stays in shelfmark_full
    head = re.split(r"\s*\(\s*a\s*\)\s*(?:\+|-\s*f\s*-?)", s)[0].strip()
    parts = [p.strip() for p in head.split(",")]
    city = parts[0] if parts else ""
    mcity = re.match(r"^([A-ZÀ-ÝØ][A-ZÀ-ÝØ\- ]*?)\.\s+([A-ZÀ-Ý][a-zà-ÿ].*)$", city)
    if mcity and len(parts) >= 3:     # 'LEIPZIG. Universitätsbibliothek, Rep. I, 12 a'
        parts = [mcity.group(1), mcity.group(2)] + parts[1:]
        city = parts[0]
    if len(parts) == 2:
        # a full stop or a missing comma in place of one comma:
        # 'FIRENZE. Biblioteca Riccardiana, 585' / 'CAMBRIDGE University Library, Kk.3.23'
        # 'LONDON, British Library. Harley 989' / 'EINSIEDELN, Stiftsbibliothek. 266-IV'
        mc = re.match(r"^((?:[’'][sS]-)?[A-ZÀ-ÝØ0-9][A-ZÀ-ÝØ0-9'’\- ]*?[A-ZÀ-ÝØ])(?:\.\s+|\s+)"
                      r"([A-ZÀ-Ý][a-zà-ÿ].*)$", city)
        ml = re.match(r"^(.*?[a-zà-ÿ])\.\s+((?=[^.]*\d)[A-Z0-9].*)$", parts[1])
        if mc:
            parts = [mc.group(1), mc.group(2), parts[1]]
            city = parts[0]
        elif ml:
            parts = [city, ml.group(1), ml.group(2)]
    if len(parts) >= 3:
        library = ", ".join(parts[1:-1]).strip()
        shelfmark = parts[-1].strip()
        # a comma inside the cote: 'Universitätsbibliothek, 76, 1' /
        # 'Biblioteca Comunale, Cod. A, 4, 45' — a bare 1-2 digit tail is the
        # end of the cote, not the whole of it
        if len(parts) >= 4 and re.fullmatch(r"\d{1,2}", shelfmark) \
                and any(ch.isdigit() for ch in ", ".join(parts[2:-1])):
            library = parts[1]
            shelfmark = ", ".join(parts[2:])
    elif len(parts) == 2:
        library, shelfmark = parts[1].strip(), ""
    else:
        library, shelfmark = "", ""
    # pull element off the shelfmark tail (OCR-tolerant, see elements.py)
    bare, elem_raw, elem_canon, part_marker = elements.split_element(shelfmark)
    if elem_canon or part_marker:
        shelfmark = bare
        element = elem_canon or part_marker
    # destroyed/lost dagger OCR'd as (t)/(f)/(†), optionally with '?'
    state = None
    full = s
    mdag = re.search(r"\(\s*[tf†]\s*(\?)?\s*\)", shelfmark)
    if mdag:
        state = "lost" if mdag.group(1) else "destroyed"
        shelfmark = (shelfmark[:mdag.start()] + shelfmark[mdag.end():]).strip()
        full = re.sub(r"\s*\(\s*[tf†]\s*\??\s*\)", "", full).strip()
    return city, library, shelfmark, element, full, state


def assign_workgroup(meta_chapter, letter, number):
    """Place the notice in a subsection by its siglum letter+number range."""
    try:
        num = float(number)
    except ValueError:
        return None
    best = None
    for sub in meta_chapter.get("subsections", []):
        rng = sub.get("ranges", [])
        lows = [float(n) for (l, n) in rng]
        if not lows:
            continue
        lo, hi = min(lows), max(lows)
        if lo <= num <= hi:
            best = {"label": sub["label"],
                    "title": sub["title"].strip("«». ")}
            break
    return best


RE_SUPP_REF = re.compile(
    r"\b([A-Z][A-Za-z]{1,9}\.?(?:\s(?:Min|Max|Fl|Samm|Sic|Flacc)\.)?)\s*"
    r"([ABC]c?)\s*\.\s*(\d+(?:\.\d+)?)")


def parse_supplement(s, author=None):
    """Structured reading of one III.2 supplement to an existing notice:
    a revised date ('S. xii ex.' at line start — element-prefixed lines such
    as 'III. S. xii ex.' are left alone), a revised origin ('OR. …'), the
    field labels it adds to (DESCR., FACS., BIBL. …), and — for 'Voir …'
    entries — the notice that now describes the book (a new location)."""
    lines = s["text"].splitlines()[1:]
    out = {"source_volume": s["source_volume"], "section": s["section"],
           "printed_page": s["printed_page"], "pdf_index": s["pdf_index"]}
    for ln in lines:
        t = re.sub(r"^\(\s*[^)]{1,3}\)\s*[-—–]\s*", "", ln.strip())
        if "date_raw" not in out and re.match(r"S\.\s*[ivxlcmyIVXL]", t):
            raw, lo, hi, lab = parse_date(t)
            if lo:
                out.update(date_raw=raw, date_label=lab,
                           century_low=lo, century_high=hi)
        mo = re.match(r"O\s?R\.\s*(.+)", t)
        if mo and "origin" not in out:
            org = re.split(r"\s+(?:LOC|GL|ACC|CLASS|CONT|BIBL|NOT|ILL|COMP)\.",
                           mo.group(1))[0].strip().rstrip(".")
            # only a plain statement ('Allemagne', 'St-Albans (Thomson)')
            # revises the origin facet; a discussion of opinions (quotations,
            # 'cf.', whole sentences) is flagged on the notice instead
            if 4 <= len(org) <= 50 and org[:1].isupper() and not re.search(
                    r"['‘’«\"]|\bcf\.|^(?:Le|La|Les|L’|Il|On)\b|\d{3}", org):
                out["origin"] = org
            else:
                out["origin_discussed"] = True
    out["fields"] = sorted(set(re.findall(
        r"\b(CAT|DESCR|FACS|BIBL|RENS|INDIC|OR|LOC|GL|ACC|CLASS|CONT|COMP|ILL|NOT)\.",
        "\n".join(lines))))
    first = lines[0].strip() if lines else ""
    if first.startswith("Voir"):
        for m in RE_SUPP_REF.finditer(first):
            canon, _in = canon_author(m.group(1).rstrip("."))
            if _in:
                out["relocated_to"] = f"{canon} {m.group(2)}. {m.group(3)}"
                break
        else:
            # 'Voir maintenant Roma, …, Vitt. Em. 1630 [C. 459.5].' / 'Voir maintenant Bc. 10.' -- same author
            m = re.search(r"(?:\[|\s)([ABC]c?)\s*\.\s*(\d+(?:\.\d+)?)\s*\]?\.?\s*$", " ".join(lines[:2]).strip())
            if m and author:
                out["relocated_to"] = f"{author} {m.group(1)}. {m.group(2)}"
    # structured fields set by the stage itself: a move, a re-numbering, and from
    # Tome V a plate (Table des planches) or a Part 3 statement (lost, found,
    # moved, on loan …) read from the curated, page-validated table
    for k in ("now_at", "resiglum", "relocated_to", "plate", "plate_folio", "p3_kind", "p3_label"):
        if s.get(k):
            out[k] = s[k]
    return out


def main():
    # concatenate the per-volume streams (stages 01-03 ran per volume)
    notices, meta = [], {}
    for v in vols.ORDER:
        d = vols.raw_dir(v)
        notices += json.load(open(os.path.join(d, "notices.json"), encoding="utf-8"))
        meta.update(json.load(open(os.path.join(d, "chapter_meta.json"), encoding="utf-8")))
    json.dump(meta, open(os.path.join(RAW, "chapter_meta.json"), "w",
              encoding="utf-8"), ensure_ascii=False, indent=1)
    for n in notices:
        n["source_volume"] = n["volume"]
    # Tome III.2 Addenda et corrigenda (stage 3b): new notices join the stream
    # under their Tome I/II chapter; supplements attach to existing notices.
    add_dir = os.path.join(RAW, "addenda")
    supplements = {}
    if os.path.exists(os.path.join(add_dir, "notices.json")):
        notices += json.load(open(os.path.join(add_dir, "notices.json"), encoding="utf-8"))
        supplements = json.load(open(os.path.join(add_dir, "supplements.json"),
                                     encoding="utf-8"))
    # Munk Olsen's five Chroniques (RHT 1991-2002, stage 3c): the same model
    chr_dir = os.path.join(RAW, "chroniques")
    if os.path.exists(os.path.join(chr_dir, "notices.json")):
        notices += json.load(open(os.path.join(chr_dir, "notices.json"), encoding="utf-8"))
        for ref, sl in json.load(open(os.path.join(chr_dir, "supplements.json"), encoding="utf-8")).items():
            supplements.setdefault(ref, []).extend(sl)
    # Tome V (2020, stage 3d): the catalogue of "Études et découvertes 1987-2017".
    # Loaded after those so its corrected datings/origins win over the earlier sources
    # (supplements apply in list order; the last valid one is the current fact).
    t5_dir = os.path.join(RAW, "tome5")
    if os.path.exists(os.path.join(t5_dir, "notices.json")):
        notices += json.load(open(os.path.join(t5_dir, "notices.json"), encoding="utf-8"))
        for ref, sl in json.load(open(os.path.join(t5_dir, "supplements.json"), encoding="utf-8")).items():
            supplements.setdefault(ref, []).extend(sl)
    # Chronique VII (RHT 2024, stage 3e) supplements Tome V: loaded last
    c7_dir = os.path.join(RAW, "chronique7")
    if os.path.exists(os.path.join(c7_dir, "notices.json")):
        notices += json.load(open(os.path.join(c7_dir, "notices.json"), encoding="utf-8"))
        for ref, sl in json.load(open(os.path.join(c7_dir, "supplements.json"), encoding="utf-8")).items():
            supplements.setdefault(ref, []).extend(sl)

    for n in notices:
        text = n["text"]
        first_line = text.splitlines()[0] if text else ""
        if n["source_volume"] in ("V", vols.CHRONIQUE7["id"]):
            # Tome V's back-reference '(I, p. 14, 67)' / '(I, p. 208-209, III2, p. 31)'
            # holds commas, which the shelfmark parser would split on (giving the
            # shelfmark '67)'): cut it from the heading BEFORE parsing
            first_line = re.sub(r"\s*\(\s*(?:I{1,2}|III2|1{1,2})\s*,\s*p\..*$", ".", first_line)
            # an old signature in parentheses may hold a comma too: 'S 186 (S 476, mm)'
            first_line = re.sub(r"\([^()]*\)", lambda m: m.group(0).replace(",", ";"), first_line)
        city, lib, shelf, elem, full, shelf_state = parse_shelfmark(first_line)
        if (n["source_volume"].startswith("Chron.") or n["source_volume"] == "V") and shelf:
            # a chronicle / Tome V heading ends in its back-references, which are
            # not part of the shelfmark: '(I 172-173,' (Chronique) or
            # '(I, p. 83)' / '(I, p. 91, III2, p. 12)' (Tome V), possibly wrapped
            cut = lambda x: re.sub(r"\s*[({]\s?(?:[IVX1l]{1,3}\s*,?\s*p|[IVX1l]{1,3}P?\s?\d|III2|IIP|Chron).*$", "", x).rstrip(" ,")
            shelf, full = cut(shelf), cut(full)
            # Munich's 'Clm' read as 'Chn' / 'CIm'
            if city and city.upper().startswith(("MÜNCHEN", "MUNCHEN")):
                fx = lambda x: re.sub(r"\b(?:Chn|CIm|Clin)\b", "Clm", x)
                shelf, full = fx(shelf), fx(full)
        n["shelf_city_raw"] = city
        n["shelf_library_raw"] = lib
        n["shelf_shelfmark_raw"] = shelf
        n["shelf_element"] = elem
        n["shelfmark_full"] = full

        body = "\n".join(text.splitlines()[1:])
        d_raw, lo, hi, d_lab = parse_date(text)
        n["date_raw"] = d_raw
        n["century_low"] = lo
        n["century_high"] = hi
        n["date_label"] = d_lab

        # OR. is occasionally OCR'd "O R." with a stray space
        mor = re.search(r"\bO\s?R\.\s*([^\n]+)", body)
        if mor:
            org = mor.group(1)
            # stop at the next field marker on the same line
            org = re.split(r"\s+(?:LOC|GL|ACC|CLASS|CONT|BIBL|NOT|ILL|F|P|COMP)\.",
                           org)[0]
            n["origin_raw"] = re.sub(r"\.\s*[–—-]$", "", org.strip()).rstrip(".") or None
        else:
            n["origin_raw"] = None

        # Chronique VII describes a composite as 'Recueil : 102 f. … ¶II. S. xii1. 50 f.':
        # the folios are those of the part holding the text
        part = re.sub(r"\A.*?(?=^¶)", "", body, flags=re.S | re.M) \
            if n["source_volume"] == vols.CHRONIQUE7["id"] else body
        mf = re.search(r"\b(\d{1,4})\s*f\.", part)
        n["folios_raw"] = mf.group(1) if mf else None

        ms = RE_SOURCE.search(first_line + "\n" + body[:200])
        n["source_symbol"] = ms.group(1) if ms else None

        bracket_state = None
        if RE_STATE.search(first_line + body[:80]):
            bracket_state = "lost" if re.search(r"\?", first_line) else "destroyed"
        n["state"] = shelf_state or bracket_state

        # secondary notice? starts with 'Vid.' pointing to a principal notice
        n["is_secondary"] = bool(re.search(r"\bVid\.", body[:120]))

        xrefs = []
        for mx in RE_XREF.finditer(text):
            raw_author = (mx.group(2) or "").rstrip(".") or None
            canon, in_tome = canon_author(raw_author) if raw_author else (n["author_abbr"], True)
            xrefs.append({
                "kind": mx.group(1).rstrip("."),
                "author_raw": raw_author,
                "author_abbr": canon,
                "in_tome": in_tome,
                "siglum": f"{mx.group(3)}. {mx.group(4)}",
                "target_ref": f"{canon} {mx.group(3)}. {mx.group(4)}" if canon else None,
                "raw": mx.group(0).strip(),
            })
        n["xrefs"] = xrefs

        n["workgroup"] = assign_workgroup(meta.get(n["author_abbr"], {}),
                                          n["letter"], n["number"])

        # best-effort content work-abbreviation tags
        tags = []
        works = meta.get(n["author_abbr"], {}).get("works", {})
        for ab in works:
            # token boundary match of the abbreviation in the body
            pat = r"(?<![A-Za-zà-ÿ])" + re.escape(ab) + r"(?![A-Za-zà-ÿ])"
            if re.search(pat, body):
                tags.append(ab)
        n["work_tags"] = tags

    by_ref = {n["ref"]: n for n in notices}
    for ref, sl in supplements.items():
        if ref in by_ref:
            n = by_ref[ref]
            n["addenda"] = [parse_supplement(s, n["author_abbr"]) for s in sl]
            for a in n["addenda"]:
                if a.get("relocated_to") and a["relocated_to"] in by_ref:
                    n["relocated_to"] = a["relocated_to"]
                if a.get("now_at"):
                    # the book has a new shelfmark (sold, deposited, renumbered): Munk Olsen's
                    # latest statement wins; the old one stays searchable as a former shelfmark
                    sig = f"[{n['siglum']}] "
                    city, lib, shelf, elem, full, st = parse_shelfmark(sig + a["now_at"] + ".")
                    if city and shelf:
                        n.setdefault("shelfmark_former_full", n["shelfmark_full"])
                        n.update(shelf_city_raw=city, shelf_library_raw=lib, shelf_shelfmark_raw=shelf,
                                 shelf_element=elem, shelfmark_full=full)
                        a["applied_now_at"] = True
                # Munk Olsen's revised dating / origin supersedes the original
                # in the facets; the original is kept beside it. A reading
                # spanning more than two centuries is an OCR slip: ignored.
                if a.get("century_low") and a["century_high"] - a["century_low"] <= 1 \
                        and (a["century_low"], a["century_high"], a["date_raw"]) != \
                        (n["century_low"], n["century_high"], n["date_raw"]):
                    n.setdefault("date_original", n["date_raw"])
                    n.update(date_raw=a["date_raw"], date_label=a["date_label"],
                             century_low=a["century_low"],
                             century_high=a["century_high"])
                    a["applied_date"] = True
                if a.get("origin"):
                    n.setdefault("origin_original", n["origin_raw"])
                    n["origin_raw"] = a["origin"]

    json.dump(notices, open(os.path.join(RAW, "notices_parsed.json"), "w",
              encoding="utf-8"), ensure_ascii=False, indent=1)

    # report
    n_city = sum(1 for n in notices if n["shelf_city_raw"])
    n_date = sum(1 for n in notices if n["century_low"])
    n_or = sum(1 for n in notices if n["origin_raw"])
    n_sec = sum(1 for n in notices if n["is_secondary"])
    n_xref = sum(1 for n in notices if n["xrefs"])
    n_wg = sum(1 for n in notices if n["workgroup"])
    N = len(notices)
    print(f"parsed {N} notices")
    print(f"  city present     {n_city:4d} ({100*n_city//N}%)")
    print(f"  date parsed      {n_date:4d} ({100*n_date//N}%)")
    print(f"  origin present   {n_or:4d} ({100*n_or//N}%)")
    print(f"  secondary notice {n_sec:4d}")
    print(f"  with xrefs       {n_xref:4d}")
    print(f"  workgroup placed {n_wg:4d}")
    from collections import Counter
    print("\n  date-parse failures by chapter (top):")
    fails = Counter(n["author_abbr"] for n in notices if not n["century_low"])
    for ab, c in fails.most_common(8):
        print(f"    {ab:12s} {c}")
    print("\n  sample parsed records:")
    for n in notices[90:94] + notices[300:302]:
        print(f"   {n['ref']:12s} city={n['shelf_city_raw']!r} lib={n['shelf_library_raw']!r} "
              f"cote={n['shelf_shelfmark_raw']!r} elem={n['shelf_element']} "
              f"date={n['date_raw']!r}->[{n['century_low']},{n['century_high']}] or={n['origin_raw']!r}")


if __name__ == "__main__":
    main()
