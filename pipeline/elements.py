#!/usr/bin/env python3
"""Shared element-suffix handling for Munk Olsen shelfmarks.

The element (part) number of a recueil factice is printed in roman after the
shelfmark: 'lat. 8318-III'. The OCR mangles these into -1/-11/-m/-H/-HI/-in …
We must (a) normalise them to a canonical roman for display and (b) strip them
for the manuscript grouping key — while NOT stripping multi-digit shelfmark
ranges such as Bruxelles 10470-10473 or membra like 'lat. 7906 + lat. 5018'.
"""
import re

CLEAN_ROMAN = {"I","II","III","IV","V","VI","VII","VIII","IX","X","XI","XII",
               "XIII","XIV","XV","XVI","XVII","XVIII","XIX","XX","XXI","XXII",
               "XXIII","XXIV","XXV","XXVI","XXVII","XXVIII","XXIX"}

# explicit OCR variants -> canonical roman (keys upper-cased)
ELEM_OCR = {
    "H":"II","HI":"III","IH":"III","IIL":"III","HL":"III","IL":"II","XHI":"XIII",
    "M":"III","IN":"III","N":"II","DI":"III","IImT":"III",
    "Y":"V","YI":"VI","YII":"VII","IY":"IV","YDI":"VIII","VIIL":"VIII","VIIL.":"VIII",
    "YIII":"VIII","YI II":"VIII",
    # T, J, L, Ï and 1 read for I; Y for V (Paris, checked against Biblissima 2026-12-04)
    "VT":"VI","VTI":"VII","VTL":"VII","IIJ":"III","II1":"III","VIÏÏ":"VIII","XXY":"XXV",
    # read again with olmOCR, each checked against the page image (2026-12-05);
    # only forms that cannot be another numeral or a shelfmark tail
    "VIH":"VIII","VHI":"VIII","YHI":"VIII","VFFL":"VIII","YÏII":"VIII","VM":"VIII",
    "XIH":"XIII","XM":"XIII","XNI":"XIII","NI":"III","NJ":"III","FFL":"III","I1I":"III",
    "V1I":"VII","TV":"IV","Y1":"VI",
}
# part markers (flyleaf / binding fragment) — not element numbers, but still
# stripped from the grouping key.
PART_RE = re.compile(r"^(FDG(?:\([df]\))?|REL(?:\([is]\))?)$", re.I)


def canon_element(tok):
    """Return canonical roman for an element token, or None if it isn't one."""
    if tok is None:
        return None
    t = tok.strip().strip(".")
    if not t:
        return None
    tu = t.upper()
    if tu in CLEAN_ROMAN:
        return tu
    if re.fullmatch(r"1{1,3}", t):               # 1 / 11 / 111
        return {"1":"I","11":"II","111":"III"}[t]
    if t in ("2","3"):
        return {"2":"II","3":"III"}[t]
    if tu in ELEM_OCR:
        return ELEM_OCR[tu]
    return None


# a trailing "-<token>" where <token> is 1–5 chars (letters/digits) or a part marker
_TAIL = re.compile(r"-\s*([A-Za-z0-9Ï]{1,5}|FDG(?:\([df]\))?|REL(?:\([is]\))?)\s*$")


def split_element(shelfmark):
    """-> (bare_shelfmark, element_raw, element_canon, part_marker).
    Only strips a tail that is a recognisable element roman or a part marker;
    leaves multi-digit shelfmark ranges intact."""
    if not shelfmark:
        return shelfmark, None, None, None
    m = _TAIL.search(shelfmark)
    if not m:
        return shelfmark, None, None, None
    tok = m.group(1)
    if PART_RE.match(tok):
        return shelfmark[:m.start()].strip(), tok, None, tok
    ce = canon_element(tok)
    if ce is None:
        return shelfmark, None, None, None       # not an element (e.g. 10473)
    return shelfmark[:m.start()].strip(), tok, ce, None


def strip_for_key(shelfmark):
    """Remove the element/part tail for the grouping key (ignoring exact value)."""
    bare, _, _, _ = split_element(shelfmark)
    # membra joined with '+' : key on the first (primary) shelfmark
    bare = re.split(r"\s*\+\s*", bare)[0]
    # strip a membrum greek letter like '(a)'/'(α)'
    bare = re.sub(r"\s*\([α-ωa-z]\)\s*", "", bare)
    return bare
