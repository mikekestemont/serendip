"""Resolve a notice's contents rows to curated works (data/authorities/works.csv).

Munk Olsen lists each text in a notice's contents as a work siglum, e.g.
    'off. I-III'   'comm. Gall., ciu. et Alex'   'sat., extraits dans un florilège'
A row is split into pieces (on , ; : [ « ( and the words 'et' / 'avec'); each
piece loses a leading 'comm.' / 'access.' and then trailing qualifiers (book
numbers, 'praef', 'extraits'), and is looked up EXACTLY — after case, accent and
punctuation folding — among the author's own work keys and aliases. Exact
lookup means a short siglum never fires inside a longer one ('orat.' inside
'de orat.'), and anything that is not a known siglum (prose, other authors'
works, apparatus) simply does not resolve.
"""
import re
import unicodedata

_PREFIX = re.compile(r"^(?:comm|access|accessus)\.?\s+", re.I)
_SPLIT = re.compile(r"\s*(?:[,;:\[«()#]|\bet\b|\bavec\b)\s*")
# trailing tokens that qualify rather than name a work: book/part numbers
# (incl. OCR'd roman numerals: 'VU' = VII), 'S. t.' (sans titre), 'praef',
# 'extraits'…
_QUALIFIER = re.compile(
    r"^(?:[ivxlcdmyhftu0-9./|\-–\[\]]+|s\.?|praef\.?|prol\.?"
    r"|extraits?|extr\.?|liber|livres?|lib\.?)$", re.I)


def norm(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _pieces(row):
    row = row.replace("’", "'").replace("‘", "'")
    for p in _SPLIT.split(row):
        p = p.strip(" '\"")
        if p:
            yield p


# French connectives Munk Olsen puts before a siglum inside a row:
# 'dist., précédés du prol. et des breu. sent.' / 'suivi de la praef.'
_LEAD = {"du", "de", "des", "la", "le", "les", "l'", "d'", "puis", "aussi",
         "précédé", "précédée", "précédés", "précédées",
         "suivi", "suivie", "suivis", "suivies"}


def _try(toks, table):
    while toks:
        k = norm(" ".join(toks))
        if k in table:
            return table[k]
        if len(toks) > 1 and _QUALIFIER.match(toks[-1]):
            toks = toks[:-1]
            continue
        return None
    return None


def _lookup(piece, table):
    toks = _PREFIX.sub("", piece).split()
    # the siglum as written first ('de orat.', 'de re rust.' start with 'de'),
    # then with leading French connectives removed ('précédés du prol.')
    hit = _try(toks, table)
    while hit is None and len(toks) > 1 and toks[0].lower() in _LEAD:
        toks = toks[1:]
        hit = _try(toks, table)
    return hit


def resolve_row(row, table):
    """All canonical work keys named in one contents row (in order)."""
    out = []
    for p in _pieces(row or ""):
        c = _lookup(p, table)
        if c and c not in out:
            out.append(c)
    return out


# A contents-style row anywhere in the notice: an upper-case folio/page locator
# ('F. 61 v°-98 v° :', 'P. 1-16 :', also inside ACC.) followed by its text.
# Lower-case 'f.' (bibliography plate refs, extent lines) is deliberately excluded.
_ROW = re.compile(r"(?<![A-Za-z])[FP]\.\s*[^:\n]{0,80}?(?:\s:|[°o]\.(?=\s))\s*([^\n]+)")


def rows_from_text(text):
    """Contents-style rows found directly in a notice's text (complements the
    structured parser, which misses rows with page locators, stray marks or
    texts listed under ACC.)."""
    return [m.group(1) for m in _ROW.finditer(text or "")]


def resolve_notice(text, parsed_contents, table):
    """Canonical work keys for a notice: union of what its parsed contents rows
    and its raw locator rows name, resolved by exact siglum lookup."""
    out = []
    rows = [c.get("work", "") for c in (parsed_contents or [])]
    rows += rows_from_text(text)
    for r in rows:
        for k in resolve_row(r, table):
            if k not in out:
                out.append(k)
    return out


def build_tables(rows):
    """rows: works.csv dicts -> {author_abbr: {normalised siglum: canonical key}}"""
    tables = {}
    for r in rows:
        t = tables.setdefault(r["author_abbr"].strip(), {})
        key = r["key"].strip()
        for s in [key] + [a for a in (r.get("aliases") or "").split("|") if a]:
            t[norm(s)] = key
    return tables
