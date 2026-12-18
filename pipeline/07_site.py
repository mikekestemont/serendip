#!/usr/bin/env python3
"""
Stage 6 — Generate the static Serendip site into site/ .

Pre-renders citable pages: index, search, browse (authors/places/dates/
composite), one page per author, per place, per manuscript, plus about /
methodology / glossary. Pure static HTML + shared CSS/JS; relative paths so it
works at any base path (e.g. GitHub Pages /serendip/). Needs .nojekyll (present).
"""
import os, re, json, csv, html, unicodedata, datetime, shutil
from collections import defaultdict
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
notice_body = SourceFileLoader("notice_body",
                               os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                            "notice_body.py")).load_module()
humanize_date = notice_body.humanize_date
SITE = os.path.join(HERE, "..", "site")
DATA = os.path.join(SITE, "data")
BUILD_DATE = datetime.date.today().isoformat()
# Licence of Serendip's own data (records, authority tables, exports). The source
# volumes carry CC BY-NC-ND on their Persée cover sheets; that text is not republished.
DATA_LICENCE = "CC BY 4.0"
DATA_LICENCE_URL = "https://creativecommons.org/licenses/by/4.0/"

def L(x): return json.load(open(os.path.join(DATA, x), encoding="utf-8"))
MSS = L("manuscripts.json")
NOTICES = {n["ref"]: n for n in L("notices.json")}
AUTHORS = L("authors.json")
PLACES = L("places.json")
STATS = L("stats.json")
WORKS = L("works.json")
AUTH_BY_ABBR = {a["abbr"]: a for a in AUTHORS}
MS_BY_ID = {m["id"]: m for m in MSS}
WORK_BY_ID = {w["id"]: w for w in WORKS}

# ---- volumes (Tome I 1982, Tome II 1985 …): citations & Persée links ----
VOLS = {v["id"]: v for v in STATS["volumes"]}
VOL_IDS = [v["id"] for v in STATS["volumes"]]
PERSEE = VOLS[VOL_IDS[0]]["persee"]
SCOPE = ("Tome&nbsp;I" if len(VOL_IDS) == 1 else
         f"Tomes&nbsp;{VOL_IDS[0]}–{VOL_IDS[-1]}")
SCOPE_TXT = SCOPE.replace("&nbsp;", " ")
YEARS = "–".join(str(VOLS[v]["year"]) for v in (VOL_IDS[0], VOL_IDS[-1])) \
    if len(VOL_IDS) > 1 else str(VOLS[VOL_IDS[0]]["year"])
# the florilegia are catalogued as a chapter but are not an author
CLASSICAL = [a for a in AUTHORS if a["abbr"] != "Floril."]
AUTHOR_SPAN = f'{CLASSICAL[0]["common"]} to {CLASSICAL[-1]["common"]}'
HAS_FLORIL = len(CLASSICAL) < len(AUTHORS)
# Tome III.2 (1989), Addenda et corrigenda: the SOURCE volume of the notices
# it adds (they belong to Tome I/II chapters) and of its supplements
ADD = STATS.get("addenda")
SRC = dict(VOLS)
if ADD:
    SRC["III.2"] = {"id": "III.2", "label": ADD["label"], "year": ADD["year"],
                    "persee": ADD["persee"], "title": ADD["title"]}
# Munk Olsen's five Chroniques in the Revue d'histoire des textes (1991-2002):
# like III.2, the SOURCE of the notices they add and of their updates
CHRON = STATS.get("chroniques") or []
for _c in CHRON:
    SRC[_c["id"]] = {"id": _c["id"], "label": _c["label"], "year": _c["year"],
                     "persee": _c["persee"], "title": _c["title"],
                     "anchor": _c["anchor"], "journal": _c["journal"]}
# Tome V (2020): the SOURCE of its catalogue's new notices and of its updates
T5 = STATS.get("tome5")
if T5:
    SRC["V"] = {"id": "V", "label": T5["label"], "year": T5["year"],
                "persee": T5["persee"], "title": T5["title"], "anchor": T5["anchor"],
                "planches": T5.get("planches")}
# Chronique VII (2024), the supplement to Tome V: not on Persée, cited by its DOI
C7 = STATS.get("chronique7")
if C7:
    SRC[C7["id"]] = {"id": C7["id"], "label": C7["label"], "year": C7["year"], "persee": C7["url"],
                     "title": C7["title"], "journal": C7["journal"], "host": C7["host"]}
# Tome III.1 (1987): medieval libraries -- surviving manuscripts traced to them (holdings) and the
# classical items in their medieval inventories (mentions). Kept apart from the notices.
_LP = os.path.join(DATA, "libraries.json")
LIBDATA = L("libraries.json") if os.path.exists(_LP) else {"libraries": []}
if LIBDATA.get("source"):
    SRC["III.1"] = {"id": "III.1", "label": "Tome III.1", "year": LIBDATA["source"]["year"],
                    "persee": LIBDATA["source"]["persee"],
                    "title": "Les classiques dans les bibliothèques médiévales"}
# Tome V (2020), Part 2 ch. II, extends it: libraries new to Serendip, holdings it adds or
# confirms, books it withdraws, and inventories first described there. Each record carries
# its own volume ('volume': 'V'; absent = III.1) and is cited to that volume's page.
LIBS = [l for l in LIBDATA["libraries"] if l["inventories"] or l["holdings"]]

# Additions reported outside Munk Olsen (reviews, later scholarship): a curated
# table, shown apart from his own data and always with its source.
_LA = os.path.join(HERE, "..", "data", "authorities", "library_additions.csv")
LIB_ADD = list(csv.DictReader(open(_LA, encoding="utf-8"))) if os.path.exists(_LA) else []


def addition_src(a):
    return (f'<a href="{e(a["source_url"])}" target="_blank" rel="noopener">{e(a["source"])}&nbsp;↗</a>'
            if a.get("source_url") else e(a["source"]))
LIB_PG_OFFSET = (LIBDATA.get("source") or {}).get("page_offset", 0)
PROV_BY_MS = defaultdict(list)      # ms_id -> [(lib, holding)]
INV_BY_MS = defaultdict(list)       # ms_id -> [(lib, inventory, mention)]
MENTIONS_BY_AUTHOR = defaultdict(list)
for _l in LIBS:
    for _h in _l["holdings"]:
        if _h.get("retracted"):
            continue                # withdrawn by Munk Olsen in Tome V
        for _m in _h["ms_ids"]:
            PROV_BY_MS[_m].append((_l, _h))
    for _i in _l["inventories"]:
        for _mt in _i["mentions"]:
            MENTIONS_BY_AUTHOR[_mt["abbr"]].append((_l, _i, _mt))
            for _m in _mt["ms_ids"]:
                INV_BY_MS[_m].append((_l, _i, _mt))
N_MENTIONS = sum(len(v) for v in MENTIONS_BY_AUTHOR.values())
PERSEE_LINKS = " · ".join(f'<a href="{SRC[v]["persee"]}">{SRC[v]["label"].replace(" ", "&nbsp;")}</a>'
                          for v in SRC if not SRC[v].get("host"))


def host(v):
    """Where the printed page is read: Persée, or the publisher's site (Chronique VII)."""
    return SRC.get(v, {}).get("host") or "Persée"


def persee(v, page=None):
    """Persée URL of a volume; with a printed page, deep-link to that page
    (Persée anchors each page as <doc>_T1_<page:04d>_0000)."""
    sv = SRC.get(v, VOLS[VOL_IDS[0]])
    url = sv["persee"]
    if sv.get("host"):
        return url                  # an article cited by DOI has no page anchors
    if page is not None and str(page).isdigit():
        url += f"#{sv.get('anchor') or url.rsplit('/', 1)[1] + '_T1'}_{int(page):04d}_0000"
    return url


def cite_src(v):
    """'Tome II, CNRS 1985' or 'Chronique I, Revue d'histoire des textes 21 (1991)'."""
    sv = SRC[v]
    return e(f'{sv["label"]}, {sv["journal"]}' if sv.get("journal") else f'{sv["label"]}, CNRS {sv["year"]}')


def src(n):
    """The volume a notice is printed in (III.2 for an addenda notice)."""
    return n.get("source_volume") or n["volume"]


ADD_FIELDS = {"CAT": "catalogues", "DESCR": "descriptions", "FACS": "facsimiles",
              "BIBL": "bibliography", "RENS": "information", "INDIC": "indication",
              "OR": "origin", "LOC": "provenance", "GL": "glosses",
              "ACC": "accessories", "CLASS": "classical texts", "CONT": "context",
              "COMP": "quire structure", "ILL": "illustrations", "NOT": "notabilia"}


if ADD:
    _q = ADD["qa"]
    ADD_HOME = (f'The <a href="{ADD["persee"]}">Addenda et corrigenda</a> of Tome&nbsp;III.2 (1989) are '
                f'included: {ADD["n_new_notices"]} notices Munk&nbsp;Olsen added later '
                f'({ADD["n_new_manuscripts"]} manuscripts or fragments new to the catalogue) and his '
                f'supplements to {ADD["n_supplemented"]} earlier notices. ')
    ADD_ABOUT = (f'<b>The Addenda et corrigenda</b> of Tome&nbsp;III.2 (1989) are folded in. They add '
                 f'{ADD["n_new_notices"]} notices to the chapters of Tomes&nbsp;I–II — '
                 f'{ADD["n_new_manuscripts"]} manuscripts or fragments new to the catalogue (Munk&nbsp;Olsen '
                 f'speaks of “près de deux cents”), the rest further texts in books already known — and '
                 f'supplement {ADD["n_supplemented"]} earlier notices with new descriptions, facsimiles '
                 f'and bibliography. Each such notice names the kinds of information III.2 adds and links to its page '
                 f'(contents rows it adds are not yet parsed into the work tags). Where '
                 f'Munk&nbsp;Olsen revises a date ({ADD["n_redated"]} notices) or states a new origin plainly, '
                 f'the revision replaces the original in the facets and the original is shown beside it; '
                 f'where he only discusses the origin, the notice says so and the facet is unchanged. '
                 f'{ADD["n_relocated"]} books moved or were re-united (Berlin manuscripts now in Kraków; '
                 f'a London part described with its Munich codex) and are filed under the later '
                 f'description, the earlier shelfmark kept, and searchable, as an “earlier entry”. The provisional '
                 f'list of new manuscripts at the front of Tome&nbsp;II (1985) is superseded by III.2 and '
                 f'not ingested separately. ')
    ADD_METHOD = (f'<li><b>Addenda.</b> Tome&nbsp;III.2 repeats the chapter heads of Tomes&nbsp;I–II '
                  f'(“Chapitre vii (t.&nbsp;I, p.&nbsp;61-86)”); each is bound to its chapter by that '
                  f'printed page range, which survives OCR damage to the roman numeral. Only the '
                  f'<i>Catalogue</i> blocks are read (bibliography and incipit blocks carry look-alike '
                  f'tokens). Of {_q["n_entries"]} entries, a siglum absent from Tomes&nbsp;I–II is a '
                  f'new notice and a known one a supplement; {len(_q["letter_swaps"])} whose B/C letter '
                  f'differs from the earlier volume but whose number and city agree are bound to the '
                  f'existing notice (B and C share one number series). Every supplement\'s heading '
                  f'names the same city as the notice it attaches to, up to OCR spelling. Checked '
                  f'against Munk&nbsp;Olsen\'s own <i>Index des manuscrits</i>, which stars every '
                  f'addenda notice (two stars) and every supplemented one (one star); joint headings such as <span class="sig">[C. 114-C. 115]</span> are expanded to each notice. The remaining differences are misreadings of the index itself (a B read as C), 27 single-starred notices for which the catalogue part of III.2 prints no heading under their shelfmark (655 of the 685 single stars are matched; what the other stars refer to is not ingested), and a handful of starred numbers for which III.2 prints no notice — <span class="sig">Cic. C. 265.5</span> (a 1976 Sotheby\'s sale) appears only in its incipit and library lists. Fragments without a shelfmark number (<i>Fragm. s.&nbsp;c.</i>) are taken as one book only where Munk&nbsp;Olsen links them by <i>Vid.</i> or <i>cf.</i>; sharing an unnumbered shelfmark in one library is not evidence enough, and this also separates a few such groupings made earlier in Tomes&nbsp;I–II.</li>')
else:
    ADD_HOME = ADD_ABOUT = ADD_METHOD = ""


if CHRON:
    _cn = sum(c["n_new_manuscripts"] for c in CHRON)
    _cu = sum(c["n_updates"] for c in CHRON)
    _cm = STATS.get("chroniques_moved", 0)
    _cl = " · ".join(f'<a href="{c["persee"]}">{html.escape(c["label"])}</a> ({c["year"]})' for c in CHRON)
    CHRON_HOME = (f'So are Munk&nbsp;Olsen\'s five <i>Chroniques des manuscrits classiques latins</i> in the '
                  f'<i>Revue d\'histoire des textes</i> (1991–2002): {_cn} manuscripts he reported later and '
                  f'{_cu:,} updates to known notices. ')
    CHRON_ABOUT = (f'<b>The five Chroniques</b> ({_cl}), Munk&nbsp;Olsen\'s reports in the <i>Revue '
                   f'd\'histoire des textes</i>, are folded in the same way as Tome&nbsp;III.2: '
                   f'{sum(c["n_new_notices"] for c in CHRON)} new notices ({_cn} manuscripts new to the catalogue, the rest '
                   f'further texts in books already known) and {_cu:,} updates to known notices, each citing its chronicle and page. Where a chronicle '
                   f'reports that a book has moved or been renumbered ({_cm} books, e.g. from the Kraus trade to the Beinecke Library), '
                   f'the book is filed under its new shelfmark and the old one is kept, and searchable, as an '
                   f'“earlier entry”. Other kinds of information the chronicles add (descriptions, facsimiles, '
                   f'bibliography) are named, not parsed. ')
    _cq = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "_raw", "chroniques", "qa.json"),
                         encoding="utf-8")) if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                            "_raw", "chroniques", "qa.json")) else {}
    CHRON_METHOD = (f'<li><b>Chroniques.</b> Each chronicle is ordered by author; an entry gives a siglum, the '
                    f'shelfmark and its references back to the catalogue (“I&nbsp;16, III2&nbsp;5, Chron.&nbsp;I&nbsp;43”). '
                    f'An entry whose siglum is already known, in the same city with the same shelfmark numbers '
                    f'(up to one misread digit), updates that notice; with another place, the book has moved. '
                    f'A siglum not yet known is a new notice, added to the catalogue so that later chronicles can update it. '
                    f'Where the author heading was misread, the entry\'s own back-reference decides '
                    f'({len(_cq.get("author_fixed", []))} cases); {len(_cq.get("letter_swaps", [])) + len(_cq.get("number_swaps", []))} misread '
                    f'sigla (a B read as C, as for III.2, or A.&nbsp;3 printed for A.&nbsp;4) are bound to the known notice '
                    f'by its place and by the page the entry refers back to; {len(_cq.get("unplaced", []))} entry is left unplaced.</li>')
else:
    CHRON_HOME = CHRON_ABOUT = CHRON_METHOD = ""


if T5:
    _tq = T5["qa"]
    _t5n = _tq.get("new_bulleted", 0) + _tq.get("new_unbulleted", 0)
    T5_HOME = (f'And so is the catalogue of <a href="{T5["persee"]}">Tome&nbsp;V</a> (2020), '
               f'<i>Études et découvertes de 1987 à 2017</i>, Munk&nbsp;Olsen\'s thirty-year update: '
               f'{T5["n_new_notices"]} notices new to Serendip and {T5["n_supplemented"]:,} earlier notices it revises, '
               f'with its record of books lost, found again or moved since the catalogue, and its plates. ')
    T5_ABOUT = (f'<b>Tome&nbsp;V</b> (2020, <i>Études et découvertes de 1987 à 2017</i>), Munk&nbsp;Olsen\'s '
                f'thirty-year update, which itself incorporates and corrects the Chroniques, is folded in the '
                f'same way. Its first part is a catalogue built exactly like Tomes&nbsp;I–II; from it Serendip takes '
                f'{T5["n_new_notices"]} new notices ({T5["n_new_manuscripts"]} manuscripts new to the catalogue; '
                f'most of the “250+ new manuscripts” Munk&nbsp;Olsen reports there were already in Serendip through the '
                f'Chroniques, and are matched to them, not doubled) and {T5["n_supplemented"]:,} updates to known '
                f'notices, each citing Tome&nbsp;V and its page. Where Tome&nbsp;V revises a date ({T5["n_redated"]} '
                f'notices) or states a new origin plainly, the latest reading replaces the earlier one in the facets, '
                f'the originals kept beside it; {len(_tq.get("resiglum", []))} notices it re-numbers are matched to '
                f'their earlier siglum by city and shelfmark. The catalogue itself never moves a book to a new '
                f'shelfmark: its headings carry too much OCR noise for that. Moves come from Tome&nbsp;V\'s third '
                f'part (pp.&nbsp;503–505, books lost, found again or moved since the catalogue), from which Serendip '
                f'records {T5.get("n_part3", 0)} statements on the notices they concern, read from a hand-checked table '
                f'that every build verifies against the page. A move is applied only where Munk&nbsp;Olsen gives both '
                f'the old and the new siglum; a loan, a deposit, a loss or a recovery is shown as a note and changes no '
                f'shelfmark or state. The ten plates are noted on the {T5.get("n_plates", 0)} notices they reproduce, '
                f'with a link to Persée\'s <i>Planches hors-texte</i>; the images are not copied. Of Tome&nbsp;V\'s second '
                f'part (medieval libraries), chapter&nbsp;II, on the libraries of religious houses and churches, is '
                f'read with Tome&nbsp;III.1 (below); its chapters&nbsp;III–IV, which extend parts of III.1 Serendip '
                f'has not ingested, and its fourth part (addenda to Tome&nbsp;IV, which Serendip does not cover) are '
                f'not. ')
    T5_METHOD = (f'<li><b>Tome&nbsp;V.</b> Its catalogue repeats the author order of Tomes&nbsp;I–II; the author is '
                 f'tracked through that fixed order (never jumping back, so a work sub-head inside Cicero such as '
                 f'“Cato&nbsp;Maior” cannot reset it) and each section opens with a <i>Bibliographie</i> line. Only the '
                 f'<i>Catalogue</i> blocks are read, not the bibliography or <i>Incipit et explicit</i> lists, which '
                 f'carry look-alike tokens. A siglum already known, in the same city with the same shelfmark, updates '
                 f'that notice — including the {_tq.get("chronique_overlap", 0)} books first reported in a Chronique, '
                 f'which Tome&nbsp;V re-catalogues and which are matched to the Chronique notice rather than added '
                 f'again; a bulleted siglum not yet known is a new notice. '
                 f'{_tq.get("n_supplements_catalogue", _tq.get("n_supplements", 0)):,} supplements '
                 f'were read from {_tq.get("n_entries", 0):,} catalogue entries; {len(_tq.get("unplaced", [])) + len(_tq.get("collision", []))} '
                 f'are left unplaced for review.</li>'
                 f'<li><b>Tome&nbsp;V, lost, found and moved books (pp.&nbsp;503–505).</b> About thirty statements, each '
                 f'worded differently, are read from a curated table (<code>pipeline/tome5_part3.csv</code>), not parsed '
                 f'from the prose. Every build checks the table against the page: each siglum printed on those pages must '
                 f'be in the table and each table siglum on its page, or the build stops. A statement is applied only if '
                 f'the notice the siglum names has the expected city or shelfmark in its heading; '
                 f'{len(_tq.get("part3_review", []))} that fail this check are held for review. Sigla are resolved with '
                 f'Munk&nbsp;Olsen\'s spellings (<i>Lvcan.</i>, <i>Ivst.</i>), a missing class letter, and B/C '
                 f're-classing taken into account. The same reading, with a city check, links the '
                 f'{len(_tq.get("plates", []))} sigla of the Table des planches.</li>')
else:
    T5_HOME = T5_ABOUT = T5_METHOD = ""


if C7:
    C7_HOME = (f'His latest supplement, <a href="{C7["url"]}">Chronique&nbsp;VII</a> ({C7["year"]}), adds '
               f'{C7["n_new_manuscripts"]} manuscripts and {C7["n_updates"]} updates. ')
    C7_ABOUT = (f'<b>Chronique&nbsp;VII</b> ({C7["year"]}, <a href="{C7["url"]}"><i>Revue d\'histoire des textes</i> '
                f'n.s.&nbsp;19, 123–186</a>), Munk&nbsp;Olsen\'s supplement to Tome&nbsp;V, is folded in last: '
                f'{C7["n_new_notices"]} new notices ({C7["n_new_manuscripts"]} manuscripts new to the catalogue, the '
                f'rest further texts in books already known) and {C7["n_updates"]} updates to known notices. It is not on '
                f'Persée, so its notices link to the article by DOI, not to the page. Its lists of incipits, '
                f'its bibliographies and its notes on medieval libraries (literature and new descriptions of inventories '
                f'already recorded) are not ingested. (Chronique&nbsp;VI is contained in Tome&nbsp;V.) ')
    C7_METHOD = (f'<li><b>Chronique&nbsp;VII.</b> Born digital, so read without OCR. A starred siglum is a new notice; '
                 f'every other entry updates the notice of that siglum, and must refer back to an earlier volume. '
                 f'One siglum, <span class="sig">Liv. C. 27.5</span>, is printed for a Naples manuscript although '
                 f'Tome&nbsp;III.2 had given it to one in Nancy; the later one is shown here as '
                 f'<span class="sig">Liv. C. 27.5 bis</span>.</li>')
else:
    C7_HOME = C7_ABOUT = C7_METHOD = ""


# years of every printed source in the build (Tomes, III.1, III.2), for the rights note
SRC_YEARS = "–".join(str(y) for y in (min(v["year"] for k, v in SRC.items() if not k.startswith("Chron.")),
                                      max(v["year"] for k, v in SRC.items() if not k.startswith("Chron."))))


LIB_V = {
    "new": sum(1 for l in LIBS if l.get("volume") == "V"),
    "updated": sum(1 for l in LIBS if l.get("tome5_pages")),
    "holdings": sum(1 for l in LIBS for h in l["holdings"] if h.get("volume") == "V"),
    "confirmed": sum(1 for l in LIBS for h in l["holdings"] if h.get("tome5")),
    "withdrawn": sum(1 for l in LIBS for h in l["holdings"] if h.get("retracted")),
    "inventories": sum(1 for l in LIBS for i in l["inventories"] if i.get("volume") == "V"),
}
if LIBS:
    _lv = (f' and Tome&nbsp;V (2020), Part&nbsp;2 ch.&nbsp;II' if LIB_V["new"] or LIB_V["updated"] else "")
    LIB_HOME = (f'From Tome&nbsp;III.1 (1987), chapter iii{_lv}: <a href="browse/libraries.html">{len(LIBS)} medieval '
                f'libraries</a>, with the surviving manuscripts traced to them and, kept apart, the classical '
                f'items in their medieval inventories ({N_MENTIONS:,} inventory entries, which are not manuscripts). ')
    LIB_ABOUT = (f'<b>Tome&nbsp;III.1</b> (1987), chapter iii, is included as a separate layer: '
                 f'medieval libraries, the surviving manuscripts Munk&nbsp;Olsen traces to each '
                 f'(with the kind of evidence), and the classical items in their medieval inventories. '
                 f'An inventory entry records a book a library once owned; it is never counted as a '
                 f'manuscript, and is shown in a different style. ')
    if LIB_V["new"] or LIB_V["updated"]:
        LIB_ABOUT += (f'<b>Tome&nbsp;V</b>, Part&nbsp;2 ch.&nbsp;II (pp.&nbsp;369–486), revisits these libraries thirty '
                      f'years on. Serendip joins each of its entries to the III.1 library it refers back to (by the '
                      f'printed back-reference, then place and dedication) and adds {LIB_V["new"]} libraries III.1 did '
                      f'not describe, {LIB_V["holdings"]} surviving manuscripts newly traced, and {LIB_V["inventories"]} '
                      f'inventories first described there (Munk&nbsp;Olsen\'s bullet); III.1 inventories that Tome&nbsp;V '
                      f'describes afresh are not repeated. {LIB_V["confirmed"]} III.1 holdings that Tome&nbsp;V restates '
                      f'show its page beside III.1\'s, and the {LIB_V["withdrawn"]} it withdraws '
                      f'(<i>Retractationes</i>) are shown as withdrawn, not as provenance. ')
    LIB_ABOUT += f'In all: {len(LIBS)} libraries. '
else:
    LIB_HOME = LIB_ABOUT = ""


def addenda_html(n, depth=1):
    """What Munk Olsen's III.2 and his RHT chronicles add to a notice — structured, with the page."""
    out = []
    sv = n.get("source_volume")
    if sv == "III.2":
        out.append(f'<span class="badge ghost">new in {e(SRC["III.2"]["label"])} ({SRC["III.2"]["year"]})</span> '
                   f'Not in the {e(SRC[n["volume"]]["label"])} catalogue: Munk&nbsp;Olsen added this notice '
                   f'to chapter {roman_num(n["roman"])} in the Addenda et corrigenda.')
    elif sv in SRC and sv.startswith("Chron."):
        out.append(f'<span class="badge ghost">new in {e(SRC[sv]["label"])} ({SRC[sv]["year"]})</span> '
                   f'Not in the {e(SRC[n["volume"]]["label"])} catalogue: Munk&nbsp;Olsen reported this '
                   f'manuscript for chapter {roman_num(n["roman"])} in his <i>Chronique des manuscrits '
                   f'classiques latins</i> (Revue d\'histoire des textes).'
                   # he gave Liv. C. 27.5 to two books: Nancy (III.2) and Napoli (VII)
                   + (f' The siglum printed there, <span class="sig">{e(n["siglum"])}</span>, already belongs to '
                      f'another manuscript; “bis” is Serendip\'s addition.' if n["ref"].endswith(" bis") else ""))
    elif sv == "V" and sv in SRC:
        out.append(f'<span class="badge ghost">new in {e(SRC["V"]["label"])} ({SRC["V"]["year"]})</span> '
                   f'Not in the {e(SRC[n["volume"]]["label"])} catalogue: Munk&nbsp;Olsen added this '
                   f'manuscript to chapter {roman_num(n["roman"])} in the catalogue of Tome&nbsp;V '
                   f'(<i>Études et découvertes de 1987 à 2017</i>).')
    for a in n.get("addenda") or []:
        bits = []
        asv = a.get("source_volume") or "III.2"
        chron = asv.startswith("Chron.")
        if a.get("now_at"):
            bits.append(("now at" if a.get("applied_now_at") else "reported now at")
                        + f' <b>{e(a["now_at"])}</b>'
                        + (f' (was {e(n["shelfmark_former_full"])})' if a.get("applied_now_at")
                           and n.get("shelfmark_former_full") else ""))
        if a.get("resiglum"):
            bits.append(f'renumbered <span class="sig">{e(a["resiglum"])}</span>')
        if a.get("relocated_to"):
            t = NOTICES.get(a["relocated_to"])
            lk = (f'<a href="{"../" * depth}manuscript/{e(t["ms_id"])}.html">{e(a["relocated_to"])}</a>'
                  if t else e(a["relocated_to"]))
            who = e(SRC[asv]["label"]) if asv == "Chron. VII" else "the chronicle" if chron else ("Tome&nbsp;V" if asv == "V" else "III.2")
            if a.get("p3_kind") == "moved":
                bits.append(f'moved; {who} records it as the book now described under {lk}')
            else:
                bits.append(f'{who} describes it as part of the book under {lk}')
        if a.get("p3_label"):
            # Tome V, Part 3 (books lost, found again, moved, lent): a short note
            # in Serendip's own words, from a table checked against the page
            bits.append(e(a["p3_label"]))
        if a.get("plate"):
            pl = SRC.get("V", {}).get("planches")
            bits.append(f'reproduced as <b>Planche&nbsp;{e(a["plate"])}</b> ({e(a.get("plate_folio", ""))}), in the '
                        + (f'<a href="{pl}" target="_blank" rel="noopener">Planches hors-texte</a>' if pl
                           else "Planches hors-texte"))
        if a.get("applied_date"):
            was = f' (was {e(humanize_date(n["date_original"]))})' if n.get("date_original") else ""
            bits.append(f'revised date <b>{e(humanize_date(a["date_label"]))}</b>{was}')
        if a.get("origin"):
            was = f' (was {e(n["origin_original"])})' if n.get("origin_original") else ""
            bits.append(f'origin <b>{e(a["origin"])}</b>{was}')
        elif a.get("origin_discussed"):
            bits.append("the origin is discussed afresh")
        rest = [ADD_FIELDS[f] for f in a.get("fields", []) if f not in ("OR",) and f in ADD_FIELDS]
        if rest:
            bits.append("adds " + ", ".join(rest))
        if asv in SRC and asv != "III.2":
            # a Chronique or Tome V supplement: its own label, year and Persée doc
            head = f'<b>{e(SRC[asv]["label"])}</b> ({SRC[asv]["year"]})'
        else:
            asv = "III.2"
            where = ("Addenda novissima" if a.get("section") == "novissima" else "Addenda et corrigenda")
            head = f'<b>{where}</b>, {e(SRC["III.2"]["label"])}'
        out.append(f'{head}, '
                   f'<a href="{persee(asv, a["printed_page"])}" target="_blank" rel="noopener">p.&nbsp;{a["printed_page"]}</a>'
                   + (": " + "; ".join(bits) if bits else "") + ".")
    if not out:
        return ""
    return ('<div class="addenda small">' + "".join(f"<div>{x}</div>" for x in out) + "</div>")


def roman_num(n):
    """Chapter number in Munk Olsen's lower-case roman style (26 -> 'xxvi')."""
    out = ""
    for v, r in ((50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= v:
            out, n = out + r, n - v
    return out


QA = [v["qa"] for v in STATS["volumes"]]
QA_HEAD_OK = sum(q["head_ranges_ok"] for q in QA)
QA_HEAD_N = sum(q["head_ranges_checked"] for q in QA)
QA_SERIES = sum(q["n_series"] for q in QA)
QA_NONASC = sum(q["n_non_ascending"] for q in QA)
QA_CHAPTERS = sum(q["n_chapters"] for q in QA)
_XR = [x for n in NOTICES.values() for x in n["xrefs"] if x.get("target_ref")]
XR_N = len(_XR)
XR_OK = sum(1 for x in _XR if x.get("target_ms"))
XR_LETTER = sum(1 for x in _XR if x.get("matched_ref"))
XR_ADD = sum(1 for x in _XR if not x.get("target_ms") and re.search(r"\.5$", x["target_ref"]))


def mo_page(v, p):
    """Compact page citation: 'Munk Olsen II, p. 406'."""
    return f'Munk&nbsp;Olsen {e(v)}, p.&nbsp;{e(p)}' if p else f'Munk&nbsp;Olsen {e(v)}'


def tm_work_url(w):
    """Trismegistos' own stable URI for the authorwork, where a confident match
    exists (the record names its author, which for pseudepigrapha and
    commentaries is not the chapter's author)."""
    if w.get("tm_work_id"):
        return f'https://www.trismegistos.org/authorwork/{w["tm_work_id"]}'
    return None


# Wikidata and the reference works it links (enrich_wikidata.py); URL patterns
# are the properties' own formatter URLs (P1630).
WD_AUTHOR_LINKS = [
    ("qid", "Wikidata", "https://www.wikidata.org/wiki/{}"),
    ("viaf_url", "VIAF", "{}"),
    ("phi", "PHI Latin Texts", "https://latin.packhum.org/author/{}"),
    ("perseus", "Perseus", "https://catalog.perseus.org/catalog/urn:cite:perseus:author.{}"),
    ("dll", "DLL", "https://catalog.digitallatin.org/dll-author/{}"),
    ("ciris", "CIRIS", "https://ciris.huma-num.fr/noticeauteur.php?id={}"),
    ("gnd", "GND", "https://d-nb.info/gnd/{}"),
    ("bnf", "BnF", "https://catalogue.bnf.fr/ark:/12148/cb{}"),
    ("enwiki", "Wikipedia", "{}"),
]
WD_WORK_LINKS = [
    ("qid", "Wikidata", "https://www.wikidata.org/wiki/{}"),
    ("phi_work", "PHI", "https://latin.packhum.org/loc/{}/0"),
    ("dll_work", "DLL", "https://catalog.digitallatin.org/dll-work/{}"),
    ("enwiki", "Wikipedia", "{}"),
]


def wd_links(d, spec, cls=""):
    """Outbound links from a Wikidata row, in a fixed order (empty list when none)."""
    if not d:
        return []
    c = f' class="{cls}"' if cls else ""
    return [f'<a{c} href="{e(url.format(d[k]))}" target="_blank" rel="noopener" '
            f'title="{e(name)}{": " + e(d[k]) if not d[k].startswith("http") else ""}">{e(name)}</a>'
            for k, name, url in spec if d.get(k)]


def _yr(y):
    return f"{-y} BC" if y < 0 else (f"AD {y}" if y > 0 else "0")


def work_date(w):
    """Human date-range for a work from its TM composition years (earliest
    first; spans BC/AD cleanly). A reversed range in the source (y1 > y2) is
    a data error, not a range to reorder, so it is suppressed."""
    try:
        y1, y2 = int(w["work_y1"]), int(w["work_y2"])
    except (ValueError, KeyError, TypeError):
        return ""
    if y1 > y2:
        return ""
    lo, hi = y1, y2
    if lo == hi:
        return _yr(lo)
    if hi < 0:
        return f"{-lo}–{-hi} BC"
    if lo >= 0:
        return f"AD {lo}–{hi}"
    return f"{-lo} BC – AD {hi}"

def slug(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower() or "x"

AUTHOR_SLUG = {a["abbr"]: slug(a["abbr"]) for a in AUTHORS}
e = lambda s: html.escape(str(s if s is not None else ""))
ROM = {8:"VIII",9:"IX",10:"X",11:"XI",12:"XII",13:"XIII",14:"XIV",15:"XV"}

def badge(letter):
    cls = letter.rstrip("c") or "A"
    lab = {"A":"A · before 9th c.","B":"B · 9th–10th c.","C":"C · 11th–12th c."}.get(letter.rstrip("c"), letter)
    if letter.endswith("c"): lab = "comm."
    k = "c" if letter.endswith("c") else letter
    return f'<span class="badge {k}" title="Munk Olsen siglum class">{e(lab)}</span>'

def author_name_short(abbr):
    a = AUTH_BY_ABBR.get(abbr, {})
    return a.get("common") or a.get("name") or abbr

# ---------------------------------------------------------------- layout ----
NAV = [("", "Home", "index.html"), ("search", "Search", "search.html"),
       ("authors", "Authors", "browse/authors.html"),
       ("works", "Works", "browse/works.html"),
       ("places", "Places", "browse/places.html"),
       ("dates", "Dates", "browse/dates.html"),
       ("composite", "Composite codices", "browse/composite.html"),
       ("libraries", "Medieval libraries", "browse/libraries.html"),
       ("about", "About", "about.html"),
       ("glossary", "Glossary", "glossary.html")]

# Keep the site out of search engines until the IRHT has answered about reuse.
# A robots.txt would not help: GitHub Pages serves this project under /serendip/,
# and crawlers read robots.txt only at the domain root. Set SERENDIP_INDEX=1 to allow.
NOINDEX = os.environ.get("SERENDIP_INDEX") != "1"
ROBOTS = '<meta name="robots" content="noindex, nofollow">\n' if NOINDEX else ""


def page(title, body, depth=0, active="", desc="", narrow=False):
    pre = "../" * depth
    def navlink(key, lab, href):
        cur = ' aria-current="page"' if active == key else ''
        return f'<a href="{pre}{href}"{cur}>{e(lab)}</a>'
    nav = "".join(navlink(*item) for item in NAV)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} · Serendip</title>
<meta name="description" content="{e(desc)}">
{ROBOTS}<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'><text y='13' font-size='13'>&#128220;</text></svg>">
<link rel="stylesheet" href="{pre}assets/styles.css">
</head>
<body>
<header class="top"><div class="bar">
<a class="brand" href="{pre}index.html"><span class="mark">&#10070;</span> Serendip <small>Classical Latin Manuscripts</small></a>
<nav class="main">{nav}</nav>
</div></header>
<main class="{'narrow' if narrow else ''}">
{body}
</main>
<footer class="foot"><div class="in">
<p class="caveat"><b>Experimental.</b> Serendip was extracted from the printed catalogue automatically and has <b>not been manually validated by human experts</b>. Records may be incomplete or wrong: use at your own risk, and check every record against Munk&nbsp;Olsen's printed page. Serendip's identifiers and page addresses are <b>not yet frozen</b> and may still change.</p>
<span>Data derived from B. Munk&nbsp;Olsen, <i>L'étude des auteurs classiques latins aux XI<sup>e</sup> et XII<sup>e</sup> siècles</i>, {SCOPE} (CNRS, {YEARS}), digitised by Persée ({PERSEE_LINKS}).</span>
<span>Serendip · research tool · built {BUILD_DATE} · data <a href="{DATA_LICENCE_URL}">{DATA_LICENCE}</a>, code MIT · <a href="{pre}about.html#rights">rights</a> · <a href="{pre}methodology.html">methodology</a></span>
</div></footer>
</body></html>"""

def write(relpath, content):
    fp = os.path.join(SITE, relpath)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    open(fp, "w", encoding="utf-8").write(content)

# ---------------------------------------------------------- components ----
def ms_shelf_display(m):
    tail = m["shelfmark"]
    return f'{e(m["city"])}, {e(m["library"])}, <span class="sig">{e(tail)}</span>'

def ms_row(m, depth):
    pre = "../" * depth
    au = " · ".join(author_name_short(a) for a in m["authors"])
    comp = ""
    if m.get("composite_kind") == "together":
        comp = ' <b>composite</b>'
    elif m.get("composite_kind") == "factice":
        comp = ' <b>factice</b>'
    dead = ' <span class="badge dead">destroyed</span>' if m["state"]=="destroyed" else (
           ' <span class="badge ghost">lost</span>' if m["state"]=="lost" else "")
    return (f'<li><a class="rec" href="{pre}manuscript/{m["id"]}.html">'
            f'<span class="sm">{e(m["city"])}, {e(m["library"])}, {e(m["shelfmark"])}{dead}</span>'
            f'<span class="right" title="Munk Olsen: {e(m["date_label"] or "")}">{e(humanize_date(m["date_label"]) or "—")}{comp}</span>'
            f'<span class="meta">{e(au)}</span></a></li>')

# --------------------------------------------------------------- INDEX ----
def build_index():
    s = STATS
    # Feature a codex with POSITIVE evidence of a single unit: all notices share
    # one explicit element (e.g. Bruxelles 10066-10077, all in element VI),
    # preferred over those merely lacking element markers; then by author count.
    # feature a book of several authors, not an anthology of excerpts
    tog = [m for m in MSS if m.get("composite_kind") == "together"
           and "Floril." not in m["authors"]]
    def feat_key(m):
        return (1 if len(m.get("elements") or []) == 1 else 0,
                m["n_authors"], m["n_notices"])
    feat = max(tog, key=feat_key, default=MSS[0])
    feat_au = ", ".join(author_name_short(a) for a in feat["authors"])
    feat_el = (feat.get("elements") or [None])[0]
    feat_unit = (f'all {feat["n_authors"]} sit in the same part of the codex (element {e(feat_el)})'
                 if feat_el else
                 'Munk Olsen records them under one shelfmark with no separate parts')
    tiles = [
        ("browse/authors.html", "Browse by author", f'{len(CLASSICAL)} classical authors, {e(AUTHOR_SPAN)}' + (' — and the florilegia' if HAS_FLORIL else '')),
        ("browse/works.html", "Browse by work", f'{len(WORKS)} texts, dated and linked to Trismegistos'),
        ("browse/places.html", "Browse by place", f'{s["n_cities"]} cities and their libraries'),
        ("browse/dates.html", "Browse by date", 'manuscripts across the IX<sup>th</sup>–XIII<sup>th</sup> centuries'),
        ("browse/composite.html", "Composite codices", f'{s["n_composite_together"]} copied together, {s["n_composite_factice"]} bound later (factices)'),
    ]
    tilehtml = "".join(f'<a class="tile" href="{h}"><h3>{t}</h3><div class="k">{d}</div></a>' for h,t,d in tiles)
    stat = lambda n,l: f'<div class="stat"><div class="n">{n:,}</div><div class="l">{l}</div></div>'
    body = f"""
<section class="hero">
  <div class="tag">A Pinakes-style finding aid · after Munk Olsen, {SCOPE}</div>
  <h1>Serendip</h1>
  <p class="sub lead">A searchable, navigable catalogue of the <b>classical Latin manuscripts</b> copied from the IX<sup>th</sup> to the XII<sup>th</sup> century — reconstructed from Birger Munk&nbsp;Olsen's standard repertory. Built to reward <i>serendipity</i>: follow an author into the very codices that preserve it, and discover what travelled alongside.</p>
</section>
<div class="searchwrap"><form action="search.html" method="get">
  <div class="searchbox">
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg>
    <input name="q" type="search" placeholder="Search shelfmarks, libraries, authors, origins — e.g. &ldquo;Reg. lat&rdquo;, &ldquo;Chartres&rdquo;, &ldquo;Cicero&rdquo;&hellip;" autofocus>
    <kbd>Enter</kbd>
  </div>
</form></div>
<div class="stats">
  {stat(s["n_manuscripts"], "manuscripts")}
  {stat(s["n_notices"], "catalogue notices")}
  {stat(s["n_composite"], "composite codices")}
  {stat(len(CLASSICAL), "classical authors")}
  {stat(s["n_cities"], "cities")}
  {stat(s["n_destroyed"], "destroyed / lost")}
</div>
<h2>Explore</h2>
<div class="grid cols-2">{tilehtml}</div>

<h2>A serendipitous codex</h2>
<div class="callout">
  <a href="manuscript/{feat['id']}.html"><b>{e(feat['city'])}, {e(feat['library'])}, {e(feat['shelfmark'])}</b></a>
  ({e(humanize_date(feat['date_label']) or '')}) carries <b>{feat['n_authors']}</b> classical authors — {e(feat_au)} — and
  {feat_unit}: a genuine medieval gathering, not a later binding of separate parts. This is what Serendip is
  for: a reader looking up one text meets its companions in the very same book.
</div>

<h2>What this is</h2>
<p class="muted">Serendip is a <b>research finding aid</b>, not a replacement for the printed catalogue. Every notice cites Munk&nbsp;Olsen's volume and printed page and links to the Persée digitisation ({PERSEE_LINKS}), where his full text can be read. The structured data was extracted from the OCR text layer by an open, reproducible <a href="methodology.html">pipeline</a>; it carries OCR noise, measured and disclosed on the <a href="about.html">About</a> page. Scope: <b>{SCOPE}</b>, the complete catalogue of manuscripts — {len(CLASSICAL)} classical authors ({e(AUTHOR_SPAN)}){' and the florilegia' if HAS_FLORIL else ''}. {ADD_HOME}{CHRON_HOME}{T5_HOME}{C7_HOME}{LIB_HOME}Not yet included: the <i>Essais de plume</i> (pen trials, ch. lix), the rest of Tome&nbsp;III.1, and Part&nbsp;2 ch.&nbsp;III–IV and Part&nbsp;4 of Tome&nbsp;V (2020).</p>
"""
    write("index.html", page("Home", body, 0, "", f"A searchable catalogue of classical Latin manuscripts (IX–XII c.) after Munk Olsen, {SCOPE_TXT}."))

# -------------------------------------------------------------- SEARCH ----
def build_search():
    body = """
<h1>Search the catalogue</h1>
<div class="searchwrap"><div class="searchbox">
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg>
  <input id="q" type="search" placeholder="shelfmark, library, author, origin…">
</div></div>
<div class="layout">
  <aside class="facets" id="facets">
    <div class="resulthead" style="justify-content:space-between">
      <span><span id="hits">0</span> manuscripts</span>
      <a href="#" id="clear" class="chip">clear all</a>
    </div>
    <div class="grp"><label><input type="checkbox" id="composite" data-kind="composite"> <span>Composite codices only</span></label></div>
    <div class="grp"><h4>Author</h4><div id="f-author"></div></div>
    <div class="grp" id="grp-work"><h4>Work</h4><div id="f-work"><p class="muted small">Select an author to filter by work.</p></div></div>
    <div class="grp"><h4>Century</h4><div id="f-century"></div></div>
    <div class="grp"><h4>Date class (Munk Olsen)</h4>
      <label><input type="checkbox" data-kind="cls" value="B"><span>B — s. IX–X</span></label>
      <label><input type="checkbox" data-kind="cls" value="C"><span>C — s. XI–XII</span></label>
      <label><input type="checkbox" data-kind="cls" value="A"><span>A — before IX (memory)</span></label>
    </div>
    <div class="grp"><h4>Place</h4><div id="f-place"></div></div>
  </aside>
  <section><div id="results"><p class="spin">Loading the catalogue…</p></div></section>
</div>
<script src="assets/search.js"></script>
"""
    write("search.html", page("Search", body, 0, "search",
          f"Faceted search across the classical Latin manuscripts of Munk Olsen, {SCOPE_TXT}."))

# ------------------------------------------------------- BROWSE: authors ---
def build_browse_authors():
    rows = ""
    for a in AUTHORS:
        tm = f' · <span class="tmtag">TM {e(a["tm_id"])}</span>' if a.get("tm_id") else ""
        rows += (f'<li><a class="rec" href="../author/{AUTHOR_SLUG[a["abbr"]]}.html">'
                 f'<span class="sm">{e(a["name"])}</span>'
                 f'<span class="right">{a["n_manuscripts"]} mss · {a["n_notices"]} notices</span>'
                 f'<span class="meta"><span class="sig">{e(a["abbr"])}</span> · ch. {roman_num(a["roman"])} · {mo_page(a["volume"], a.get("printed_start"))}{tm}</span></a></li>')
    body = f"""<div class="breadcrumb"><a href="../index.html">Home</a> › Authors</div>
<h1>Classical authors</h1>
<p class="lead muted">The {len(AUTHORS)} chapters of the catalogue ({SCOPE}), in Munk&nbsp;Olsen's order: {e(AUTHOR_SPAN)}, closing with the florilegia (anthologies of excerpts), which Munk&nbsp;Olsen catalogues as a chapter of their own.</p>
<ul class="reclist">{rows}</ul>"""
    write("browse/authors.html", page("Authors", body, 1, "authors",
          f"The {len(AUTHORS)} chapters (classical authors and florilegia) of Munk Olsen, {SCOPE_TXT}."))

# --------------------------------------------------------- BROWSE: works ---
def work_row(w):
    """One work row: title (+TM deep-link), date-range, genre, witness count.
    A div (not a single anchor) so the Trismegistos link can sit beside the
    title without illegally nesting anchors."""
    href = f'../search.html?work={e(w["id"])}'
    turl = tm_work_url(w)
    tm = (f' <a class="tmw" href="{turl}" target="_blank" rel="noopener" '
          f'title="Trismegistos authorwork {e(w["tm_work_id"])}: {e(w["tm_title"] or w["title"])}">TM&nbsp;↗</a>'
          if turl else "")
    tm += "".join(" " + x for x in wd_links(w.get("wikidata"), WD_WORK_LINKS[:2], "tmw"))
    dt = work_date(w)
    meta = " · ".join(filter(None, [
        f'<span class="sig">{e(w["key"])}</span>',
        f'<span class="wd">{dt}</span>' if dt else "",
        f'<span class="wg">{e(w["genre"])}</span>' if w.get("genre") else ""]))
    comm = (f' <span class="muted small">incl. {w["n_comm"]} comm.</span>'
            if w.get("n_comm") else "")
    rightn = w["n_ms"]
    right = f'{rightn} ms{"s" if rightn != 1 else ""}{comm}'
    return (f'<li><div class="rec wk">'
            f'<span class="sm"><a class="wt" href="{href}">{e(w["title"])}</a>{tm}</span>'
            f'<span class="right"><a class="wt" href="{href}">{right}</a></span>'
            f'<span class="meta">{meta}</span></div></li>')


def build_browse_works():
    by_auth = defaultdict(list)
    for w in WORKS:
        by_auth[w["author_abbr"]].append(w)
    n_linked = sum(1 for w in WORKS if w.get("tm_work_id"))
    groups = ""
    for a in AUTHORS:
        wl = by_auth.get(a["abbr"])
        if not wl:
            continue
        rows = "".join(work_row(w) for w in wl)
        groups += (f'<section class="wkgrp"><h2><a href="../author/{AUTHOR_SLUG[a["abbr"]]}.html">'
                   f'{e(a["common"])}</a> <span class="muted small">{len(wl)} '
                   f'work{"s" if len(wl) != 1 else ""}</span></h2>'
                   f'<ul class="reclist">{rows}</ul></section>')
    body = f"""<div class="breadcrumb"><a href="../index.html">Home</a> › Works</div>
<h1>Works</h1>
<p class="lead muted">The individual texts transmitted in these manuscripts, grouped by author and ranked by how many manuscripts carry each. Dates and genre come from <a href="https://www.trismegistos.org/" target="_blank" rel="noopener">Trismegistos</a>; <b>{n_linked} of {len(WORKS)}</b> works deep-link to their Trismegistos authorwork record (<span class="tmw">TM&nbsp;↗</span>). Counts are of distinct manuscripts whose contents rows in Munk&nbsp;Olsen name the work (texts listed under <i>ACC.</i> included); excerpts embedded in florilegia are not counted as witnesses, and the printed notice remains the authority.</p>
{groups}"""
    write("browse/works.html", page("Works", body, 1, "works",
          f"The classical Latin works transmitted in Munk Olsen, {SCOPE_TXT}, linked to Trismegistos."))

# -------------------------------------------------------- BROWSE: places ---
def build_browse_places():
    rows = ""
    for p in PLACES:
        libs = ", ".join(f'{e(l["name"])} ({l["n"]})' for l in p["libraries"][:4])
        more = "…" if len(p["libraries"]) > 4 else ""
        rows += (f'<li><a class="rec" href="../place/{p["slug"]}.html">'
                 f'<span class="sm">{e(p["city"])}</span>'
                 f'<span class="right">{p["n_manuscripts"]} mss</span>'
                 f'<span class="meta">{libs}{more}</span></a></li>')
    body = f"""<div class="breadcrumb"><a href="../index.html">Home</a> › Places</div>
<h1>Holding places</h1>
<p class="lead muted">{len(PLACES)} cities, ranked by the number of manuscripts they now hold. City forms follow Kristeller, as in Munk&nbsp;Olsen.</p>
<ul class="reclist">{rows}</ul>"""
    write("browse/places.html", page("Places", body, 1, "places",
          "Cities and libraries holding classical Latin manuscripts."))

# --------------------------------------------------------- BROWSE: dates ---
def build_browse_dates():
    cents = {int(k): v for k, v in STATS["centuries"].items()}
    mx = max(cents.values())
    bars = ""
    for c in range(8, 15):
        v = cents.get(c, 0)
        h = int(100 * v / mx) if mx else 0
        bars += (f'<a class="bar" href="../search.html?century={c}" title="{v} manuscripts dated s. {ROM[c]} ({c}th c.)">'
                 f'<span class="v">{v}</span>'
                 f'<span class="track"><span class="b" style="height:{h}%"></span></span>'
                 f'<span class="c">{c}th c.</span></a>')
    body = f"""<div class="breadcrumb"><a href="../index.html">Home</a> › Dates</div>
<h1>By century</h1>
<p class="lead muted">How many manuscripts fall in each century (a manuscript dated across a boundary, e.g. s. XI/XII, is counted in both). Click a bar to search that century.</p>
<div class="histo">{bars}</div>
<p class="muted small">Dating follows Munk&nbsp;Olsen's own attributions (<span class="sig">s.&nbsp;ix</span>–<span class="sig">xii</span>, with halves <span class="sig">1</span>/<span class="sig">2</span> and <span class="sig">in./m./ex.</span>); Serendip reduces each to a century span for filtering while preserving the exact wording on every record.</p>"""
    write("browse/dates.html", page("Dates", body, 1, "dates",
          "Distribution of classical Latin manuscripts by century."))

# ----------------------------------------------------- BROWSE: composite ---
def build_browse_composite():
    def comp_rows(group):
        out = ""
        for m in sorted(group, key=lambda m: (-m["n_authors"], m["city"])):
            au = " · ".join(author_name_short(a) for a in m["authors"])
            els = (f' <span class="sig">parts {e(", ".join(m["elements"]))}</span>'
                   if m.get("composite_kind") == "factice" and m.get("elements") else "")
            out += (f'<li><a class="rec" href="../manuscript/{m["id"]}.html">'
                    f'<span class="sm">{e(m["city"])}, {e(m["library"])}, {e(m["shelfmark"])}</span>'
                    f'<span class="right" title="Munk Olsen: {e(m["date_label"] or "")}">{m["n_authors"]} authors · {e(humanize_date(m["date_label"]))}</span>'
                    f'<span class="meta">{e(au)}{els}</span></a></li>')
        return out
    together = [m for m in MSS if m.get("composite_kind") == "together"]
    factice = [m for m in MSS if m.get("composite_kind") == "factice"]
    tog_explicit = sum(1 for m in together if len(m.get("elements") or []) == 1)
    tog_presumed = len(together) - tog_explicit
    body = f"""<div class="breadcrumb"><a href="../index.html">Home</a> › Composite codices</div>
<h1>Composite codices</h1>
<p class="lead muted">{len(together) + len(factice)} manuscripts in Munk&nbsp;Olsen's catalogue ({SCOPE}) carry <b>more than one</b> of the catalogued classical authors, reconstructed here by uniting Munk&nbsp;Olsen's principal and secondary notices that share a shelfmark. Serendip separates two historically different things — a single book written with several authors, and several books bound together later.</p>

<h2>A single codicological unit <span class="muted small">({len(together)})</span></h2>
<p class="muted">Several classical authors that Munk&nbsp;Olsen catalogues under one shelfmark <b>without distinguishing separate parts</b> — presented as one book, not a later binding of distinct pieces. For <b>{tog_explicit}</b> of these the notices carry one shared <i>element</i> in the catalogue (positive evidence, as with the featured codex); for the other <b>{tog_presumed}</b> no element is recorded, so the single-unit reading is inferred from its absence — confirm a given case against the printed notices (linked from each record) before leaning on it. These are where serendipity lives.</p>
<ul class="reclist">{comp_rows(together)}</ul>

<h2>Recueils factices <span class="muted small">({len(factice)})</span></h2>
<p class="muted">Authors that occupy <b>separate parts</b> (Munk&nbsp;Olsen's <i>elements</i>, cited <span class="sig">-I</span>, <span class="sig">-II</span>…) bound into one volume. The binding may be modern or post-medieval; the parts were not necessarily companions when written. Grouped here because they now share a shelfmark, but flagged so you are not misled.</p>
<ul class="reclist">{comp_rows(factice)}</ul>"""
    write("browse/composite.html", page("Composite codices", body, 1, "composite",
          "Manuscripts carrying several classical authors: textual anthologies vs. recueils factices."))

# -------------------------------------------------------- AUTHOR pages ----
def build_authors():
    notices_by_author = defaultdict(list)
    for ref, n in NOTICES.items():
        notices_by_author[n["author_abbr"]].append(n)
    for a in AUTHORS:
        ab = a["abbr"]
        nn = sorted(notices_by_author.get(ab, []),
                    key=lambda n: (0 if not n["is_commentary"] else 1,
                                   0 if n["letter"]!="A" else -1, float(n["number"])))
        wl = a.get("works_list") or []
        worktbl = ""
        if wl:
            wrows = ""
            for w in wl:
                turl = tm_work_url(w)
                tcell = (f'<a href="{turl}" target="_blank" rel="noopener" '
                         f'title="Trismegistos authorwork {e(w["tm_work_id"])}: {e(w["tm_title"] or w["title"])}">'
                         f'{e(w["title"])} <span class="ext">↗</span></a>' if turl else e(w["title"]))
                dt = work_date(w)
                nm = w["n_ms"]
                cnt = (f'<a href="../search.html?work={e(w["id"])}">{nm}</a>'
                       + (f' <span class="muted small" title="of which {w["n_comm"]} carry it only in a commentary">({w["n_comm"]}c)</span>' if w.get("n_comm") else ""))
                tcell += "".join(" " + x for x in wd_links(w.get("wikidata"), WD_WORK_LINKS, "tmw"))
                wrows += (f'<tr><td class="sig">{e(w["key"])}</td><td>{tcell}</td>'
                          f'<td class="muted">{e(dt)}</td><td class="cno-c">{cnt}</td></tr>')
            worktbl = ('<h2>Works</h2><table class="tbl worktbl"><tr><th>Abbr.</th>'
                       '<th>Work</th><th>Date</th><th title="manuscripts carrying the work">Mss</th></tr>'
                       f'{wrows}</table>')
        subtbl = ""
        if a["subsections"]:
            subtbl = '<h2>Sections</h2><ul class="muted">'
            for sx in a["subsections"]:
                rng = e(sx["ranges_raw"])
                subtbl += f'<li><b>{e(sx["label"])}.</b> {e(sx["title"].strip("«». "))} <span class="sig">({rng})</span></li>'
            subtbl += "</ul>"
        rows = ""
        for n in nn:
            m = MS_BY_ID.get(n["ms_id"])
            sec = ' <span class="badge ghost">sec.</span>' if n["is_secondary"] else ""
            rows += (f'<li><a class="rec" href="../manuscript/{n["ms_id"]}.html">'
                     f'<span class="sm"><span class="sig">{e(n["siglum"])}</span> &nbsp; {e(n["shelfmark_full"])}</span>'
                     f'<span class="right" title="Munk Olsen: {e(n["date_raw"] or n["date_label"] or "")}">{e(humanize_date(n["date_label"] or n["date_raw"]) or "—")}</span>'
                     f'<span class="meta">{badge(n["letter"]+("c" if n["is_commentary"] else ""))}{sec}'
                     f'{" · " + e(n["origin"]) if n["origin"] else ""} · {mo_page(src(n), n["printed_page"])}</span></a></li>')
        tm_html = ""
        if a.get("tm_id"):
            turl = f'https://www.trismegistos.org/authors/detail.php?tm={e(a["tm_id"])}'
            nm = f' · {e(a["tm_name"])}' if a.get("tm_name") else ""
            tm_html = (f'<p class="authority"><span class="k">Authority file</span> '
                       f'<a href="{turl}" target="_blank" rel="noopener">Trismegistos TM&nbsp;{e(a["tm_id"])}{nm} '
                       f'<span class="ext">↗</span></a> '
                       f'<span class="muted small">— a stable identifier linking onward to Wikidata, VIAF and the standard reference works</span></p>')
        wl_html = wd_links(a.get("wikidata"), WD_AUTHOR_LINKS)
        if wl_html:
            tm_html += (f'<p class="authority"><span class="k">See also</span> '
                        + ' <span class="muted">·</span> '.join(wl_html) + '</p>')
        body = f"""<div class="breadcrumb"><a href="../index.html">Home</a> › <a href="../browse/authors.html">Authors</a> › {e(a["name"])}</div>
<h1>{e(a["name"])}</h1>
<div class="chips" style="margin:.2rem 0 1rem">
  <span class="chip">siglum <span class="sig">{e(ab)}</span></span>
  <span class="chip">chapter {roman_num(a["roman"])} · {e(VOLS[a["volume"]]["label"])}</span>
  <span class="chip">{a["n_manuscripts"]} manuscripts</span>
  <span class="chip">{a["n_notices"]} notices</span>
  {f'<span class="chip inv">{len(MENTIONS_BY_AUTHOR[ab])} inventory entries</span>' if MENTIONS_BY_AUTHOR.get(ab) else ''}
  <a class="chip" href="../search.html?author={e(ab)}">search this author ›</a>
</div>
{tm_html}
{worktbl}{subtbl}
<h2>Manuscripts &amp; notices <span class="muted small">({len(nn)})</span></h2>
<ul class="reclist">{rows}</ul>
{author_inventory_html(ab)}"""
        write(f"author/{AUTHOR_SLUG[ab]}.html", page(a["name"], body, 1, "authors",
              f'Classical Latin manuscripts of {a["name"]} in Munk Olsen, {VOLS[a["volume"]]["label"]}.'))

# --------------------------------------------------------- PLACE pages ----
def build_places():
    ms_by_city = defaultdict(list)
    for m in MSS:
        ms_by_city[m["city"]].append(m)
    for p in PLACES:
        mss = sorted(ms_by_city.get(p["city"], []), key=lambda m: m["shelfmark"])
        libtbl = '<table class="tbl"><tr><th>Library</th><th>Notices</th></tr>'
        for l in p["libraries"]:
            libtbl += f'<tr><td>{e(l["name"])}</td><td class="muted">{l["n"]}</td></tr>'
        libtbl += "</table>"
        rows = "".join(ms_row(m, 1) for m in mss)
        body = f"""<div class="breadcrumb"><a href="../index.html">Home</a> › <a href="../browse/places.html">Places</a> › {e(p["city"])}</div>
<h1>{e(p["city"])}</h1>
<div class="chips" style="margin:.2rem 0 1rem">
  <span class="chip">{p["n_manuscripts"]} manuscripts</span>
  <span class="chip">{len(p["libraries"])} libraries</span>
  <a class="chip" href="../search.html?place={e(p["city"])}">search this place ›</a>
</div>
<h2>Libraries</h2>{libtbl}
<h2>Manuscripts <span class="muted small">({len(mss)})</span></h2>
<ul class="reclist">{rows}</ul>"""
        write(f"place/{p['slug']}.html", page(p["city"], body, 1, "places",
              f'Classical Latin manuscripts held at {p["city"]}.'))


# ------------------------------------------------- MEDIEVAL LIBRARIES (III.1) ----
# Two kinds of evidence, kept visibly apart everywhere:
#   surviving manuscript  -> the usual record row (.rec), a book you can consult today
#   inventory entry       -> .invm: a dashed "slip" with a small-caps INVENTORY ENTRY label and the
#                            medieval list's own words; it is a mention, not a manuscript
LIB_BY_ID = {l["id"]: l for l in LIBS}
EV_LATER = ("later ex-libris (after s. xii)", "later provenance (after s. xii)")
INV_TITLE = ("Medieval libraries: what survives, and what their book lists record")


def roman_inv(n):
    return roman_num(n) if isinstance(n, int) else str(n)


def lib_vol(rec):
    """The volume a library record (library, holding, inventory) comes from."""
    return rec.get("volume", "III.1")


def lib_page(rec):
    """Its printed page: III.1 inventories carry only their PDF index."""
    return rec.get("printed_page") or rec["pdf_index"] - LIB_PG_OFFSET


def lib_cite(vol, pg, cls=""):
    """'III.1, p. 57 ↗' / 'V, p. 382 ↗', linked to that page on Persée."""
    c = f' class="{cls}"' if cls else ""
    return (f'<a{c} href="{persee(vol, pg)}" target="_blank" rel="noopener">'
            f'{vol}, p.&nbsp;{pg}&nbsp;↗</a>')


def inv_label(inv):
    """'inventory iii' / 'inventory' (Tome V may leave a list unnumbered)."""
    n = inv["n"]
    n = int(n) if isinstance(n, str) and n.isdigit() else n
    return "inventory" + (f' {roman_inv(n)}' if n not in ("", None) else "")


def lib_link(l, depth):
    return f'<a href="{"../" * depth}library/{l["id"]}.html">{e(l["name"])}</a>'


def ev_chips(ev):
    return "".join(f'<span class="ev{" later" if x in EV_LATER else ""}">{e(x)}</span>' for x in ev)


def holding_row(l, h, depth):
    pre = "../" * depth
    sig = " ".join(f'<span class="sig">{e(r)}</span>' for r in h["sigla"])
    cf = ' <span class="muted small">(cf.)</span>' if h.get("cf") else ""
    if lib_vol(h) == "V" and lib_vol(l) != "V":
        cf += f' · <span class="ev t5">added in Tome&nbsp;V, p.&nbsp;{h["printed_page"]}</span>'
    elif h.get("tome5"):
        cf += f' · <span class="muted small">also Tome&nbsp;V, p.&nbsp;{h["tome5"]["printed_page"]}</span>'
    if h["ms_ids"]:
        m = MS_BY_ID[h["ms_ids"][0]]
        au = " · ".join(author_name_short(a) for a in m["authors"])
        return (f'<li><a class="rec" href="{pre}manuscript/{m["id"]}.html">'
                f'<span class="sm">{e(m["city"])}, {e(m["library"])}, {e(m["shelfmark"])}</span>'
                f'<span class="right">{e(humanize_date(m["date_label"]) or "—")}</span>'
                f'<span class="meta">{sig}{cf} · {e(au)} · {ev_chips(h["evidence"])}</span></a></li>')
    return (f'<li><div class="rec"><span class="sm">{e(h["shelfmark"])}</span>'
            f'<span class="meta">{sig}{cf} · not found in Serendip · {ev_chips(h["evidence"])}</span></div></li>')


def mention_row(l, inv, mt, depth, show_lib=True):
    pre = "../" * depth
    a = mt["abbr"]
    who = (f'<a href="{pre}author/{AUTHOR_SLUG[a]}.html">{e(author_name_short(a))}</a>'
           if a in AUTHOR_SLUG else e(a))
    q = (f'<span class="invm-q">« {e(mt["quote"])} »</span>' if mt.get("quote") else
         '<span class="invm-q none">named in the text of the source</span>')
    where = [lib_link(l, depth), f'{inv_label(inv)}, {e(inv["date"])}'] if show_lib else []
    if mt.get("locus"):
        where.append(e(mt["locus"]))
    if show_lib:
        where.append(lib_cite(lib_vol(inv), lib_page(inv)))
    if mt["ms_ids"]:
        ident = "identified by Munk&nbsp;Olsen with " + ", ".join(
            f'<a href="{pre}manuscript/{x}.html">{e(MS_BY_ID[x]["city"].title())}, {e(MS_BY_ID[x]["shelfmark"])}</a>'
            for x in mt["ms_ids"])
    elif mt.get("identified_as"):
        ident = f'identified by Munk&nbsp;Olsen with {e(mt["identified_as"])} (not in Serendip)'
    else:
        ident = "no surviving manuscript identified"
    com = ' <span class="muted small">(commentary)</span>' if mt.get("commentary") else ""
    return (f'<li class="invm"><span class="invm-tag">Inventory entry</span>'
            f'<span class="invm-au">{who}{com}</span>{q}' +
            (f'<span class="invm-meta">{" · ".join(where)}</span>' if where else "") +
            f'<span class="invm-id">{ident}</span></li>')


EVIDENCE_KEY = """<p class="small muted legend">
<b>Surviving manuscripts</b> (plain rows) are books that still exist and are described in the catalogue;
the labels give Munk&nbsp;Olsen's grounds for placing them in this library. Evidence later than the
XII<sup>th</sup> century, which he prints in square brackets, is marked <span class="ev later">later</span>.
<b>Inventory entries</b> (dashed slips) are items in a medieval book list: a record that the library owned
such a book, not a manuscript. Most cannot be matched to a surviving copy.</p>"""


def build_libraries():
    if not LIBS:
        return
    for l in LIBS:
        live = [h for h in l["holdings"] if not h.get("retracted")]
        gone = [h for h in l["holdings"] if h.get("retracted")]
        hold = "".join(holding_row(l, h, 1) for h in live)
        if gone:
            hold += "".join(
                f'<li><div class="rec withdrawn"><span class="sm">'
                + (f'<a href="../manuscript/{h["ms_ids"][0]}.html">{e(MS_BY_ID[h["ms_ids"][0]]["city"])}, '
                   f'{e(MS_BY_ID[h["ms_ids"][0]]["library"])}, {e(MS_BY_ID[h["ms_ids"][0]]["shelfmark"])}</a>'
                   if h["ms_ids"] else e(h["shelfmark"]))
                + f'</span><span class="meta">{" ".join(f"<span class=sig>{e(r)}</span>" for r in h["sigla"])} · '
                f'withdrawn by Munk&nbsp;Olsen (<i>Retractatio</i>), '
                f'{lib_cite(lib_vol(h["retracted"]), h["retracted"]["printed_page"])}</span></div></li>'
                for h in gone)
        n_m = sum(len(i["mentions"]) for i in l["inventories"])
        invs = ""
        for inv in l["inventories"]:
            pg = lib_page(inv)
            src_ = f' · in {e(inv["source"])}' if inv.get("source") else ""
            if inv.get("new"):
                src_ += ' · <span class="ev t5">first described in Tome&nbsp;V</span>'
            if inv["mentions"]:
                body_ = '<ul class="invlist">' + "".join(mention_row(l, inv, mt, 1, False) for mt in inv["mentions"]) + "</ul>"
            elif inv["no_classics"]:
                body_ = '<p class="small muted">No classical texts in this list.</p>'
            else:
                body_ = '<p class="small muted">Classical items not read automatically; see the printed page.</p>'
            invs += (f'<div class="invsrc"><div class="invsrc-hd"><b>{inv_label(inv).capitalize()}</b> · {e(inv["date"])} · '
                     f'{e(inv["kind"])}{src_} · {lib_cite(lib_vol(inv), pg)}</div>{body_}</div>')
        adds = [a for a in LIB_ADD if a["library_id"] == l["id"]]
        if adds:
            invs += ('<div class="invsrc"><div class="invsrc-hd"><b>Reported elsewhere</b> · not in Munk&nbsp;Olsen</div><ul class="invlist">'
                     + "".join(f'<li class="invm"><span class="invm-tag">{e(a["kind"].capitalize())}</span>'
                               f'<span class="invm-au">{e(author_name_short(a["author"]) if a["author"] in AUTHOR_SLUG else a["author"])}</span>'
                               + (f'<span class="invm-q">« {e(a["item"])} »</span>' if a["item"] else "")
                               + f'<span class="invm-meta">{" · ".join(x for x in (e(a["where"]), e(a["evidence"]), addition_src(a)) if x)}</span></li>'
                               for a in adds) + "</ul></div>")
        facts = [x for x in (l["order"], f'founded {l["founded"]}' if l["founded"] else "",
                             f'diocese of {l["diocese"]}' if l["diocese"] else "", l["region"]) if x]
        chips = "".join(f'<span class="chip">{e(x)}</span>' for x in facts)
        pg = l["printed_page"]
        if lib_vol(l) == "V":
            br = l.get("back_ref") or {}
            back = (f' Tome&nbsp;V refers back to {lib_cite(br["volume"], br["page"])}'
                    + (", a part of III.1 (libraries of individuals and of undetermined houses) Serendip has not ingested."
                       if br.get("volume") == "III.1" else ", the III.2 Addenda.")
                    if br else " Tome&nbsp;III.1 does not describe it.")
            printed = (f'Munk&nbsp;Olsen, Tome&nbsp;V (2020), p.&nbsp;{pg} — <a href="{persee("V", pg)}" target="_blank" '
                       f'rel="noopener">read the entry on Persée&nbsp;↗</a>, with his bibliography and his account of each '
                       f'source.{back}')
            vols = "Tome&nbsp;V"
        else:
            printed = (f'Munk&nbsp;Olsen, Tome&nbsp;III.1 (1987), p.&nbsp;{pg} — <a href="{persee("III.1", pg)}" '
                       f'target="_blank" rel="noopener">read the entry on Persée&nbsp;↗</a>, with his bibliography and '
                       f'his account of each source.')
            if l.get("tome5_pages"):
                printed += (" Revisited in Tome&nbsp;V (2020): " +
                            ", ".join(lib_cite("V", p5) for p5 in sorted(set(l["tome5_pages"]))) + ".")
            vols = "Tomes&nbsp;III.1 and V" if l.get("tome5_pages") else "Tome&nbsp;III.1"
        body = f"""<div class="breadcrumb"><a href="../index.html">Home</a> › <a href="../browse/libraries.html">Medieval libraries</a> › {e(l["name"])}</div>
<h1>{e(l["name"])}</h1>
<div class="chips" style="margin:.2rem 0 1rem">{chips}
  <span class="chip">{len(live)} surviving manuscripts</span>
  <span class="chip inv">{n_m} inventory entries in {len(l["inventories"])} sources</span>
</div>
<p class="printed small">{printed}</p>
{EVIDENCE_KEY}
<h2>Surviving manuscripts <span class="muted small">({len(live)})</span></h2>
{'<ul class="reclist">' + hold + '</ul>' if hold else '<p class="small muted">None traced.</p>'}
<h2>Medieval inventories <span class="muted small">({len(l["inventories"])} sources, {n_m} classical entries)</span></h2>
{invs or '<p class="small muted">No inventory survives.</p>'}"""
        write(f"library/{l['id']}.html", page(l["name"], body, 1, "libraries",
              f'{l["name"]}: classical manuscripts and medieval book lists, after Munk Olsen, {vols.replace("&nbsp;", " ")}.'))
    # index
    rows = ""
    for l in LIBS:
        n_m = sum(len(i["mentions"]) for i in l["inventories"])
        t5 = (' <span class="badge ghost" title="described in Tome V (2020), not in Tome III.1">Tome V</span>'
              if lib_vol(l) == "V" else "")
        n_live = sum(1 for h in l["holdings"] if not h.get("retracted"))
        rows += (f'<tr><td><a href="../library/{l["id"]}.html">{e(l["name"])}</a>{t5}</td>'
                 f'<td class="muted small">{e(l["order"])}</td>'
                 f'<td class="cno-c">{n_live or ""}</td>'
                 f'<td class="cno-c inv">{n_m or ""}</td></tr>')
    n_h = sum(1 for l in LIBS for h in l["holdings"] if not h.get("retracted"))
    body = f"""<div class="breadcrumb"><a href="../index.html">Home</a> › Medieval libraries</div>
<h1>Medieval libraries</h1>
<p>Munk&nbsp;Olsen's Tome&nbsp;III.1 (1987) takes the catalogue's evidence library by library: for the medieval
libraries of churches and religious houses it lists the <b>surviving manuscripts</b> that can be traced there
and the classical items recorded in their <b>medieval inventories</b>. Tome&nbsp;V (2020), Part&nbsp;2 ch.&nbsp;II,
revisits them: {LIB_V["new"]} libraries (marked <span class="badge ghost">Tome V</span>) are described there for
the first time, and {LIB_V["holdings"]} manuscripts are newly traced to a library. In all: {len(LIBS)} libraries,
{n_h} surviving manuscripts and {N_MENTIONS} inventory entries.
The two are different kinds of evidence, and Serendip keeps them apart.</p>
{EVIDENCE_KEY}
<p class="small muted">Not yet included: libraries of individuals (III.1 ch.&nbsp;v) and of undetermined houses (ch.&nbsp;iv), and Tome&nbsp;V's additions to them (Part&nbsp;2 ch.&nbsp;III–IV).
Cross-references to them in the printed volume ("voir …") are not followed.</p>
<table class="tbl"><tr><th>Library</th><th>Order</th><th title="surviving manuscripts">Surviving mss</th><th title="classical entries in medieval inventories">Inventory entries</th></tr>
{rows}</table>"""
    write("browse/libraries.html", page("Medieval libraries", body, 1, "libraries",
          "Medieval libraries and their classical books, after Munk Olsen, Tomes III.1 and V."))


def provenance_html(m):
    prov, inv = PROV_BY_MS.get(m["id"]), INV_BY_MS.get(m["id"])
    if not (prov or inv):
        return ""
    vols = {lib_vol(h) if lib_vol(h) == "V" else lib_vol(l) for l, h in prov or []} | \
           {lib_vol(i) for _, i, _ in inv or []} | {"V" for _, h in prov or [] if h.get("tome5")}
    lab = "Tomes&nbsp;III.1 and V" if len(vols) > 1 else ("Tome&nbsp;V" if vols == {"V"} else "Tome&nbsp;III.1")
    out = f'<h2>Medieval libraries <span class="muted small">(Munk&nbsp;Olsen, {lab})</span></h2>'
    if prov:
        def _cites(l, h):
            c = [lib_cite("V", h["printed_page"], "small") if lib_vol(h) == "V"
                 else lib_cite(lib_vol(l), l["printed_page"], "small")]
            if h.get("tome5"):
                c.append(lib_cite("V", h["tome5"]["printed_page"], "small"))
            return " ".join(c)
        out += '<ul class="provlist">' + "".join(
            f'<li>{lib_link(l, 1)} {ev_chips(h["evidence"])} {_cites(l, h)}</li>'
            for l, h in prov) + "</ul>"
    if inv:
        out += ('<p class="small muted">Munk&nbsp;Olsen identifies this manuscript with an entry in a medieval inventory:</p>'
                '<ul class="invlist">' + "".join(mention_row(l, i, mt, 1) for l, i, mt in inv) + "</ul>")
    return out


def author_inventory_html(ab):
    ms_ = MENTIONS_BY_AUTHOR.get(ab)
    if not ms_:
        return ""
    ms_ = sorted(ms_, key=lambda x: (x[0]["name"], lib_vol(x[1]), str(x[1]["n"]).zfill(4)))
    n_lib = len({l["id"] for l, _, _ in ms_})
    return (f'<h2>In medieval inventories <span class="muted small">({len(ms_)} entries in {n_lib} libraries · '
            f'not manuscripts)</span></h2>'
            '<p class="small muted legend">Entries in medieval book lists that name this author, after Munk&nbsp;Olsen, '
            'Tomes&nbsp;III.1 and V. Each records that a library owned such a book; it is not a surviving manuscript, and '
            'it is not counted among the manuscripts above.</p>'
            '<ul class="invlist">' + "".join(mention_row(l, i, mt, 1) for l, i, mt in ms_) + "</ul>")

# ---------------------------------------------------- MANUSCRIPT pages ----
def xref_html(x, depth):
    pre = "../" * depth
    if x.get("target_ms") and x.get("matched_ref"):
        return (f'<a href="{pre}manuscript/{x["target_ms"]}.html" title="the notice is printed as '
                f'{e(x["matched_ref"])}: B and C share one number series, and one of the two '
                f'letters is misread">{e(x["target_ref"])} <span class="muted small">(= {e(x["matched_ref"])})</span></a>')
    if x.get("target_ms"):
        return f'<a href="{pre}manuscript/{x["target_ms"]}.html">{e(x["target_ref"])}</a>'
    lab = e(x.get("target_ref") or x["raw"])
    if x.get("in_tome") is False:
        return f'<span title="an author outside the volumes ingested here">{lab} <span class="badge ghost">not ingested</span></span>'
    return f'<span>{lab}</span>'

_RE_EXCERPT = re.compile(r"\s*,?\s*(?:extraits?|extr\.?|exc\.?)\s*$", re.I)
_RE_BOOKRANGE = re.compile(r"\s+[IVXLC]+\s*[-–]\s*[IVXLC]+\s*$")


def resolve_work(works, w):
    """Map a contents work-siglum to its title. Falls back through an 'extraits'
    (excerpts) suffix and a trailing book range (' I-IV'), which otherwise defeat
    the exact-key lookup. Returns (title_or_None, is_excerpt)."""
    def look(k):
        return (works.get(k) or works.get(k.rstrip("."))
                or works.get(k.rstrip(".") + ".") or {}).get("title")
    t = look(w)
    if t:
        return t, False
    base = _RE_EXCERPT.sub("", w)
    excerpt = base != w
    base2 = _RE_BOOKRANGE.sub("", base)
    for cand in (base, base2):
        if cand and cand != w:
            t = look(cand)
            if t:
                return t, excerpt
    return None, False


# Apparatus sections of a printed notice, named (their text is not published).
APPARATUS_SHORT = {
    "DESCR": "scholarly description", "CAT": "library catalogues", "BIBL": "bibliography",
    "CONT": "other contents", "COMP": "quire structure", "GL": "glosses",
    "ILL": "illustration", "ACC": "accompanying texts", "CLASS": "other classical texts",
    "FACS": "facsimile", "INDIC": "bare mention", "LOC": "medieval owner / provenance",
    "NOT": "notabilia", "RENS": "further information", "FDG": "flyleaf",
    "REL": "fragment in a binding", "DECOR": "decoration",
}


ID_NAMES = {"ldab": "TM", "elmss": "ELMSS", "fragmentarium": "Fragmentarium", "gallica": "Gallica",
            "digivatlib": "DigiVatLib", "ecodices": "e-codices",
            "bodleian": "Oxford MMOL", "hsp": "Handschriftenportal",
            "arca": "Arca", "kbr": "KBR", "manuscripta": "manuscripta.at", "library": "library catalogue"}


def render_parsed(p, author_abbr, origin=None):
    """Structured view of the published facts of a notice: codicology chips, a
    contents table, origin, editorial sigla, and which apparatus sections the
    printed notice carries (their text is on the linked printed page)."""
    p = p or {}
    parts = []
    cod = p.get("codicology")
    if cod:
        order = [("folios", "Extent"), ("dimensions", "Size"),
                 ("layout", "Layout"), ("lines", "Lines")]
        chips = "".join(f'<span class="cf"><span class="l">{lab}</span>{e(cod[k])}</span>'
                        for k, lab in order if cod.get(k))
        if chips:
            parts.append(f'<div class="cod">{chips}</div>')
    contents = p.get("contents")
    if contents:
        works = AUTH_BY_ABBR.get(author_abbr, {}).get("works", {})
        rows = ""
        for c in contents:
            w = c.get("work", "")
            # curated crosswalk titles first (clean), raw incipit index as fallback
            cur = [WORK_BY_ID[i]["title"] for i in c.get("wk", []) if i in WORK_BY_ID]
            if cur:
                title = " · ".join(cur)
                is_exc = bool(_RE_EXCERPT.search(w.split(",")[0]) or "extrait" in w.lower())
            else:
                title, is_exc = resolve_work(works, w)
            if title:
                exc = ' <span class="muted">(excerpts)</span>' if is_exc else ""
                tcell = f'{e(title)}{exc} <span class="sig">{e(w)}</span>'
            elif w:
                tcell = f'<span class="sig">{e(w)}</span>'
            else:
                tcell = '<span class="muted">—</span>'
            ref = f'<span class="cno">{e(c["ref"])}</span>' if c.get("ref") else ""
            inc = f'<div class="inc">« {e(c["incipit"])} »</div>' if c.get("incipit") else ""
            rows += (f'<tr><td class="fol">{e(c.get("folios",""))}</td>'
                     f'<td>{tcell}{inc}</td><td class="cno-c">{ref}</td></tr>')
        parts.append('<table class="contents"><thead><tr><th>Folios</th>'
                     '<th>Text &amp; incipit</th>'
                     '<th title="Munk Olsen&#x27;s catalogue number for the work / incipit">№</th></tr></thead>'
                     f'<tbody>{rows}</tbody></table>')
    if origin:
        parts.append('<div class="appx"><span class="code" title="Place of production">'
                     f'Origin</span> <span class="val">{e(origin)}</span></div>')
    if p.get("sigla"):
        parts.append('<div class="appx"><span class="code" title="Editorial sigla '
                     'used by modern editors">Sigla</span> '
                     f'<span class="val">{e(p["sigla"])}</span></div>')
    if p.get("apparatus"):
        labs = ", ".join(APPARATUS_SHORT.get(c, c) for c in p["apparatus"])
        parts.append('<div class="appx"><span class="code" title="Sections of the printed '
                     'notice, readable on the linked page">Also recorded</span> '
                     f'<span class="val muted">{e(labs)} — on the printed page</span></div>')
    return f'<div class="parsed">{"".join(parts)}</div>' if parts else ""


def build_manuscripts():
    for m in MSS:
        notices = [NOTICES[r] for r in m["notices"] if r in NOTICES]
        dead = ""
        if m["state"] == "destroyed":
            dead = '<span class="badge dead">destroyed</span>'
        elif m["state"] == "lost":
            dead = '<span class="badge ghost">lost / untraced</span>'
        fields = []
        _dl = m["date_label"]
        fields.append(("Date", f'<span title="Munk Olsen: {e(_dl)}">{e(humanize_date(_dl))}</span>'
                       if _dl else "—"))
        if m["origins"]: fields.append(("Origin", " ; ".join(m["origins"])))
        if m["folios"]: fields.append(("Folios (pre-XIII)", m["folios"] + " f."))
        classes = sorted({n["letter"]+("c" if n["is_commentary"] else "") for n in notices})
        fields.append(("Munk Olsen class", " ".join(classes)))
        fields.append(("Classical authors", str(m["n_authors"])))
        vp = {(src(n), n["printed_page"]) for n in notices if n["printed_page"]}
        vp |= {(a.get("source_volume") or "III.2", a["printed_page"]) for n in notices for a in n.get("addenda") or []}
        cite = []
        for v in SRC:
            pp = sorted({p for vv, p in vp if vv == v})
            if pp:
                cite.append(f'{e(SRC[v]["label"])}, p.&nbsp;' + ", ".join(
                    f'<a href="{persee(v, p)}" target="_blank" rel="noopener">{p}</a>' for p in pp))
        fields.append(("Printed pages", " ; ".join(cite) if cite else "—"))
        if m.get("former"):
            fields.append(("Earlier entry", " ; ".join(
                f'<span class="sig">{e(f["ref"])}</span> {e(f["shelfmark_full"])}' for f in m["former"])
                + ' <span class="muted">(the book as first catalogued; Munk&nbsp;Olsen\'s later updates'
                  ' move it here or describe it with this book)</span>'))
        fieldhtml = "".join(f'<div class="f"><div class="l">{e(l)}</div><div class="v">{v}</div></div>'
                            for l, v in fields)
        auchips = "".join(f'<a class="chip" href="../author/{AUTHOR_SLUG[a]}.html">{e(author_name_short(a))}</a>'
                          for a in m["authors"])
        comp_note = ""
        au_list = e(", ".join(author_name_short(a) for a in m["authors"]))
        if m.get("composite_kind") == "together":
            if len(m.get("elements") or []) == 1:
                ev = (f'All sit in the same part of the codex (element '
                      f'<span class="sig">{e(m["elements"][0])}</span>) — positive evidence of a '
                      f'single codicological unit.')
            else:
                ev = ('Munk&nbsp;Olsen records no separate parts, so Serendip reads this as a single '
                      'codicological unit; the inference rests on the absence of element markers, so '
                      'check the notices below before relying on it.')
            comp_note = (f'<div class="callout"><b>Several authors, one volume.</b> This shelfmark carries '
                         f'{m["n_authors"]} of the catalogued classical authors — {au_list}. {ev} '
                         f'Each is described by Munk&nbsp;Olsen under its own chapter; Serendip unites them here.</div>')
        elif m.get("composite_kind") == "factice":
            parts = ", ".join(m["elements"]) if m.get("elements") else "distinct parts"
            comp_note = (f'<div class="callout"><b>Recueil factice.</b> This shelfmark gathers '
                         f'{m["n_authors"]} classical authors — {au_list} — but they sit in '
                         f'<b>separate parts</b> (elements {e(parts)}) bound together later, not a single '
                         f'book copied as one. Serendip groups them under the shared shelfmark; treat them as '
                         f'physically distinct codicological units.</div>')
        # Biblissima authority + IIIF links (present only for confident matches)
        bib = m.get("biblissima")
        bib_html = ""
        if bib and bib.get("qid"):
            links = [f'<a href="https://data.biblissima.fr/entity/{e(bib["qid"])}">Biblissima record</a>']
            if bib.get("digitized"):
                links.append(f'<a href="{e(bib["digitized"])}">digitized copy</a>')
            if bib.get("manifest"):
                links.append(f'<a href="{e(bib["manifest"])}" title="IIIF Presentation manifest — '
                             f'open in any IIIF viewer (Mirador, UV)">IIIF manifest</a>')
        else:
            links = []
        # further persistent identifiers (data/authorities/ids_*.csv) and CLA
        for x in m.get("ids") or []:
            if x["scheme"] == "gallica":
                continue   # already linked above as the digitised copy; kept in the data
            name = ID_NAMES.get(x["scheme"], x["scheme"])
            # the holding library's own record: its internal id means nothing to a reader
            shown = (f'{name} ({x["note"]})' if x.get("note") else name) if x["scheme"] == "library" \
                else f'{name} {x["id"]}'
            links.append(f'<a href="{e(x["url"])}" title="{e(x["label"] or name)}">{e(shown)}</a>'
                         if x.get("url") else e(shown))
        if not (bib or {}).get("manifest"):
            seen = set()
            several = len({x["manifest"] for x in m.get("ids") or [] if x.get("manifest")}) > 1
            for x in m.get("ids") or []:
                man = x.get("manifest")
                if not man or man in seen:
                    continue
                seen.add(man)
                what = (f' ({x["note"]})' if x.get("note")
                        else f' ({ID_NAMES.get(x["scheme"], x["scheme"])})' if several else "")
                tip = ("IIIF Presentation manifest — open in any IIIF viewer (Mirador, UV)"
                       + ("; reproduces only selected pages" if x.get("coverage") == "partial" else ""))
                links.append(f'<a href="{e(man)}" title="{e(tip)}">IIIF manifest{e(what)}</a>')
        for c in m.get("cla") or []:
            links.append(f'<span title="E. A. Lowe, Codices Latini Antiquiores">{e(c)}</span>')
        prov_add = [a for a in LIB_ADD if a["ms_id"] == m["id"] and a["kind"] == "provenance"]
        if links:
            bib_html = ('<p class="authority"><span class="tag">Linked data</span> '
                        + " · ".join(links) + '</p>')
        # notices
        nblocks = ""
        for n in sorted(notices, key=lambda n: (n["author_idx"], float(n["number"]))):
            sec = '<span class="badge ghost">secondary notice</span>' if n["is_secondary"] else '<span class="badge ghost">principal</span>'
            wg = ""
            if n.get("workgroup"):
                wg = f' · <span class="muted">{e(n["workgroup"]["label"])}. {e(n["workgroup"]["title"])}</span>'
            tags = ""
            if n.get("works"):
                chips = ""
                for wid in n["works"]:
                    w = WORK_BY_ID.get(wid)
                    if not w:
                        continue
                    chips += (f'<a class="chip" href="../search.html?work={e(wid)}" '
                              f'title="{e(w["key"])} — browse manuscripts of this work">{e(w["title"])}</a>')
                if chips:
                    tags = f'<div class="chips wkchips" style="margin:.4rem 0">{chips}</div>'
            xr = ""
            if n.get("xrefs"):
                xr = '<div class="small muted" style="margin-top:.4rem">Cross-references: ' + \
                     " ; ".join(xref_html(x, 1) for x in n["xrefs"]) + "</div>"
            el = f' <span class="muted">element {e(n["element"])}</span>' if n.get("element") else ""
            structured = render_parsed(n.get("parsed"), n["author_abbr"], n.get("origin"))
            if not structured:
                structured = '<p class="small muted">No structured fields could be read from this notice; consult the printed page.</p>'
            date_disp = humanize_date(n.get("date_raw") or n.get("date_label") or "")
            nblocks += f"""<div class="notice" id="{e(n['ref'].replace(' ','_').replace('.',''))}">
  <div class="hd">
    <span class="sig">{e(n['ref'])}</span> {badge(n['letter']+('c' if n['is_commentary'] else ''))} {sec}
    <span class="author"><a href="../author/{AUTHOR_SLUG[n['author_abbr']]}.html">{e(n['author_name'])}</a></span>{el}
    <span class="muted" style="margin-left:auto" title="{e(n['date_raw'] or '')}">{e(date_disp)}{wg}</span>
  </div>
  {tags}
  {structured}
  {addenda_html(n)}
  <div class="printed small">Munk&nbsp;Olsen's notice: <b>{e(SRC[src(n)]['label'])}, p.&nbsp;{n['printed_page']}</b> — <a href="{persee(src(n), n['printed_page'])}" target="_blank" rel="noopener">{"read the article at " + host(src(n)) if host(src(n)) != "Persée" else "read the page on Persée"}&nbsp;↗</a></div>
  {xr}
</div>"""
        body = f"""<div class="breadcrumb"><a href="../index.html">Home</a> › <a href="../browse/places.html">Places</a> › <a href="../place/{slug(m['city'])}.html">{e(m['city'])}</a></div>
<div class="mshead"><h1>{ms_shelf_display(m)}</h1> {dead}</div>
<div class="chips" style="margin:.2rem 0">{auchips}</div>
<div class="msmeta">{fieldhtml}</div>
{bib_html}{"".join(f'<p class="authority"><span class="tag">Provenance</span> {e(a["library_name"])}, proposed outside Munk&nbsp;Olsen: {e(a["evidence"])} — {addition_src(a)}</p>' for a in prov_add)}
{comp_note}
{provenance_html(m)}
<h2>Notices in the catalogue <span class="muted small">({len(notices)})</span></h2>
{nblocks}
<hr>
<p class="small muted">Cite the manuscript from the catalogue, e.g. <span class="sig">{e(notices[0]['ref']) if notices else ''}</span> (Munk&nbsp;Olsen, {cite_src(src(notices[0])) if notices else ''}, p. {notices[0]['printed_page'] if notices else ''}). Serendip is a derived finding aid; verify against the <a href="{persee(src(notices[0]), notices[0]['printed_page']) if notices else PERSEE}">printed catalogue</a>.</p>"""
        title = f'{m["city"]}, {m["shelfmark"]}'
        write(f"manuscript/{m['id']}.html", page(title, body, 1, "",
              f'{m["shelfmark_full"]} — classical Latin manuscript in Munk Olsen, {SCOPE_TXT}.'))

# --------------------------------------------------- GLOSSARY / ABOUT ----
ABBR_LETTERS = [
    ("ACC.", "Accessoires (parerga) — accompanying texts"),
    ("BIBL.", "Bibliography concerning the classical author"),
    ("CAT.", "Printed catalogue(s) of the holding library"),
    ("CLASS.", "Classical texts in the manuscript (→ cross-references to other notices)"),
    ("COMP.", "Composition — quire structure"),
    ("CONT.", "Context — the non-classical contents of the codex"),
    ("DESCR.", "Description of the manuscript (e.g. by the IRHT)"),
    ("FACS.", "Facsimile"),
    ("FDG.", "Feuille de garde — flyleaf (FDG(d) at front, FDG(f) at end)"),
    ("GL.", "Glosses"),
    ("ILL.", "Illustration(s)"),
    ("INDIC.", "Indication (a bare mention of the manuscript)"),
    ("LOC.", "Localisation — medieval owner / Bibliotheksheimat"),
    ("NOT.", "Notabilia — other useful information"),
    ("OR.", "Origin — place of production / Schriftheimat"),
    ("REL.", "Fragment in a binding (REL(i) lower, REL(s) upper pastedown)"),
    ("RENS.", "Information about a manuscript"),
    ("a. m. (c.)", "Autre main (contemporaine) — another (contemporary) hand"),
    ("col. / l. / f.", "Column(s) / line(s) / folio(s)"),
    ("p. s. / m. p.", "Pointe sèche / mine de plomb — dry-point / lead ruling"),
    ("pl. p.", "Pleine page — long lines (not columns)"),
    ("s. t. / s. s.", "Sans titre / sans souscription — without title / without subscription"),
]
ABBR_SIGNS = [
    ("∞ · (∞)", "Manuscript seen · seen rapidly by Munk Olsen"),
    ("φ · (φ)", "Microfilm/photo consulted · consulted rapidly or partial"),
    ("□", "Page blank at the end of the XIIth century"),
    ("#", "Incipit number (in the repertory at the head of each chapter)"),
    ("/ /", "Text mutilated at the start ( / / …) or end ( … / /)"),
    ("—", "Start or end illegible"),
    ("⁋ (If)", "Change of quire, before the folio reference"),
    ("† · †?", "Manuscript destroyed · lost / untraced (shown here as badges)"),
    ("( )  around a date", "Date proposed by a catalogue, in single quotes"),
    ("s. xi / xii", "End of the XIth or beginning of the XIIth century"),
    ("-I, -II …", "Element (part) number within a composite codex (recueil factice)"),
    ("(α) (β) …", "Membrum of a reconstructed manuscript (membra disiecta)"),
]

def build_glossary():
    lt = "".join(f'<tr><td class="sig">{e(a)}</td><td>{e(d)}</td></tr>' for a,d in ABBR_LETTERS)
    sg = "".join(f'<tr><td class="sig">{e(a)}</td><td>{e(d)}</td></tr>' for a,d in ABBR_SIGNS)
    body = f"""<div class="breadcrumb"><a href="index.html">Home</a> › Glossary</div>
<h1>How to read a notice</h1>
<p class="lead muted">Munk&nbsp;Olsen records the same series of data, in a fixed order and a dense sigla system, for every manuscript. Serendip keeps his notation intact. This page decodes it.</p>

<h2>The siglum: date classes</h2>
<p>Every manuscript has a running number within its author-chapter, prefixed by a letter that encodes its date. Numbering is continuous across B and C within a chapter (with gaps for eliminated items and decimals, e.g. <span class="sig">61.5</span>, for insertions).</p>
<table class="tbl">
<tr><th>Siglum</th><th>Meaning</th></tr>
<tr><td>{badge('A')}</td><td><b>Before the IXth century</b> (&lt; <i>Codices Latini Antiquiores</i>). Listed for memory at the head of a section; <b>not</b> fully catalogued.</td></tr>
<tr><td>{badge('B')}</td><td>Copied in the <b>IXth or Xth</b> century.</td></tr>
<tr><td>{badge('C')}</td><td>Copied in the <b>XIth or XIIth</b> century.</td></tr>
<tr><td>{badge('Cc')}</td><td>Lower-case <b>c</b> (Ac/Bc/Cc): a manuscript of <b>accessus or commentaries</b> independent of the text itself.</td></tr>
</table>
<p class="muted small">Serendip cites each notice as <b>author&nbsp;+&nbsp;siglum</b>, exactly as the book does — e.g. <span class="sig">Cic. C. 137</span> — because bare sigla repeat across chapters.</p>

<h2>Principal and secondary notices</h2>
<p>A codex holding several classical authors is described once in full (the <b>principal notice</b>) and briefly elsewhere (<b>secondary notices</b>: date, a cross-reference, and the contents for that author). Serendip re-unites them on a single manuscript page by shared shelfmark — the heart of its “serendipity”.</p>

<h2>Composite codices: together vs. factice</h2>
<p>When a shelfmark carries more than one classical author, two things must be kept apart. A <b>textual anthology</b> gathers them in one <b>codicological unit</b> — copied as a single book, a genuine medieval companionship. A <b>recueil factice</b> is a volume assembled later from physically distinct parts — Munk&nbsp;Olsen's <b>elements</b>, cited <span class="sig">-I</span>, <span class="sig">-II</span>… after the cote (e.g. <span class="sig">lat. 8069-I</span>). Serendip distinguishes the two automatically from the elements: authors spread across two or more elements are labelled <b>recueil factice</b>; otherwise the codex is presented as a single unit — positively when all notices share one element, by inference when no element is recorded. Each manuscript page says which. The <a href="browse/composite.html">Composite codices</a> page lists the two kinds separately.</p>

<div class="layout" style="grid-template-columns:1fr 1fr">
<div><h2>Abbreviations by letters</h2><table class="tbl">{lt}</table></div>
<div><h2>Abbreviations by signs</h2><table class="tbl">{sg}</table></div>
</div>
<p class="muted small">Source: Munk&nbsp;Olsen, Tome&nbsp;I, <i>Abréviations par lettres / par signes</i> (pp. xxvii–xxix) and the <i>Méthode employée pour la description</i> (pp. xix–xxvi).</p>"""
    write("glossary.html", page("Glossary", body, 0, "glossary",
          "The siglum system and abbreviations of Munk Olsen's catalogue."))

def build_methodology():
    body = f"""<div class="breadcrumb"><a href="index.html">Home</a> › Methodology</div>
<h1>How Serendip was built</h1>
<p class="lead muted">Serendip is generated by an open, reproducible pipeline from the OCR text layer of the Persée digitisation. The structured fields are extracted mechanically; nothing is invented. The only hand-entered values are a short table of chapter start-pages (from the printed table of contents) and the authority-override tables — both visible in the pipeline. Every record cites Munk&nbsp;Olsen's volume and printed page, linked to that page on Persée. Munk&nbsp;Olsen's catalogue is in copyright, so Serendip publishes <b>facts only</b>: shelfmark, date, extent, size and layout, a short origin with its attribution, the contents by folio (work, catalogue number and a short incipit of the medieval text), editorial sigla, cross-references, and the <i>names</i> of the further sections each notice carries (description, bibliography, glosses, provenance…). His descriptions and commentary are not reproduced; read them on the linked printed page.</p>

<h2>Pipeline</h2>
<ol>
<li><b>Extract</b> the text layer of each volume page-by-page (PyMuPDF), capturing the printed page number from each running head.</li>
<li><b>Segment</b> into notices on the bracketed siglum <span class="sig">[B/C/Ac… n]</span>, including its OCR-damaged forms (<span class="sig">[Ce. 11]</span> for Cc., <span class="sig">[G. 21]</span> for C., <span class="sig">fC. 118]</span>), which count only at a line start followed by an upper-case city; assign each to its author-chapter by the nearest preceding <i>Chapitre</i> heading (all {QA_CHAPTERS} detected in order across {SCOPE}). Chapter openings (work lists, bibliographies, incipits) are cut off from the preceding notice.</li>
{ADD_METHOD}{CHRON_METHOD}{T5_METHOD}{C7_METHOD}<li><b>Parse</b> each notice: shelfmark (city / library / cote / element), date, origin, folios, source symbol, state, work references and cross-references.</li>
<li><b>Authority control</b> for places and libraries (Kristeller city forms; diacritic-OCR variants merged by edit distance; Vatican fonds repaired). The pipeline <i>emits</i> every raw→canonical mapping it made to <code>data/authorities/places.csv</code> and <code>libraries.csv</code> for review; hand corrections go into <code>place_overrides.csv</code> / <code>library_overrides.csv</code> in the same folder, which the next run reads back and applies before its own heuristics.</li>
<li><b>Unite OCR variants of one book.</b> Two shelfmark keys are merged when they differ only by letters the OCR confuses (<i>Voss. lat. O. 79</i> / <i>Yoss. lat. 0. 79</i>, <i>Clm</i> / <i>Cim</i>), or when Munk&nbsp;Olsen's own <i>Vid.</i> cross-reference (secondary notice → principal notice of the same book) joins them and the shelfmarks agree up to such noise; city misreadings evidenced the same way (<i>HEUIGENKREUZ</i>, <i>VOUAU</i>) are corrected everywhere. Differences of digit for digit (<i>Chartres 497 / 498</i>, two genuine volumes) are never merged.</li>
<li><b>Assemble</b> manuscripts by normalised shelfmark, uniting principal and secondary notices — across volumes — into {STATS['n_manuscripts']:,} codices.</li>
</ol>

<h2>Validation</h2>
<ul>
<li>Notice numbering is <b>strictly monotonic</b> within every author/series ({QA_SERIES} series, {QA_NONASC} reversals) — no segmentation drift.</li>
<li>The recto running heads carry a siglum range (e.g. “CATALOGUE : IVV. C. 107–C. 116”); <b>{QA_HEAD_OK}/{QA_HEAD_N}</b> parseable ranges overlap the sigla captured on their page.</li>
<li>Large numbering gaps coincide <b>exactly</b> with the reserved ranges printed between work-subsections (e.g. Cicero C. 592→600→620→681→701), confirming nothing was dropped.</li>
<li>Dates are validated against a closed grammar (centuries ix–xiii, halves <span class="sig">1/2</span>, <span class="sig">in./m./ex.</span>, boundaries <span class="sig">x/xi</span>); parses that fail are left blank and flagged, never guessed.</li>
</ul>

<h2>Known limitations</h2>
<p>The underlying text is OCR of a dense 1982 typescript. Expect residual noise in Roman numerals, diacritics and library spellings; the volume-and-page link on every notice takes you to the original for checking, and the measured error rate is published on the <a href="about.html">About</a> page. Of the {XR_N:,} cross-references between notices, <b>{XR_OK:,}</b> resolve to a manuscript ({XR_LETTER} of them only after ignoring the B/C letter, which shares one number series and is occasionally misread). The {XR_N - XR_OK} that do not name a number absent from the target chapter — an OCR misreading of author or number, or an addenda number Munk&nbsp;Olsen later changed (the provisional list of Tome&nbsp;II gives <span class="sig">Cic. C. 345.7</span>, Tome&nbsp;III.2 prints it as C.&nbsp;345.5) — and are shown unlinked.</p>

<h2>Reproduce it</h2>
<p>The <code>pipeline/</code> folder holds the seven numbered stages (<code>01_extract</code> → <code>07_site</code>); <code>volumes.py</code> configures each volume (PDF, chapter list, Persée record). Stages 1–3 run once per volume, stages 4–7 over all of them; the full dataset and site regenerate. The source PDF is <b>not</b> redistributed (see About).</p>
<p class="muted small">Data downloads: <a href="data/serendip_manuscripts.csv">manuscripts (CSV)</a> · <a href="data/manuscripts.json">manuscripts (JSON)</a> · <a href="data/notices.json">notices (JSON)</a>.</p>"""
    write("methodology.html", page("Methodology", body, 0, "", "How the Serendip dataset was extracted and validated."))

def audit_html():
    s = STATS
    pa = f'{100*s.get("date_cov_all",0):.1f}'
    pb = f'{100*s.get("date_cov_bc",0):.1f}'
    nd = s.get("n_dated", 0)
    return f"""
<p>Two kinds of check underlie Serendip's reliability: one computed over the whole catalogue and exactly reproducible, one a spot-check by eye.</p>
<h3>Automated structural checks (whole catalogue, reproducible)</h3>
<ul>
<li><b>Segmentation.</b> Notice numbers rise <b>strictly monotonically</b> within every one of the {QA_SERIES} author-series ({QA_NONASC} reversals) — no notice is mis-filed. Where numbers jump (e.g. Cicero 592→600→620→681→701), the jumps coincide <b>exactly</b> with the reserved ranges printed between work-subsections, confirming none were dropped.</li>
<li><b>Coverage.</b> The recto running heads carry a siglum range; <b>{QA_HEAD_OK} of {QA_HEAD_N}</b> parseable ranges overlap the sigla captured on their page.</li>
<li><b>Dates.</b> A validated grammar parses a century for <b>{pa}%</b> of all {s['n_notices']:,} notices and <b>{pb}%</b> of the {nd:,} dated (B/C) notices; the unparsed remainder are overwhelmingly the pre-IX “A” entries, which carry no date by design. Failures are left blank, never guessed.</li>
</ul>
<h3>Manual field audit (spot-check against the page images)</h3>
<p>A spread of Tome&nbsp;I notices — sampled across chapters, date-classes and cities, and rendered back to the scanned pages — was read field by field. In that sample, author assignment, date-class and century matched the page in every notice checked, and the holding city in all but one. This is a calibrating spot-check, not an exhaustive census. The residual errors it surfaced are of three kinds, each visible by checking the record against the printed page it cites:</p>
<ul>
<li><b>OCR glyph dropout</b> in a proper name (e.g. <i>Kues</i> read as “Eues” when the scan lost the initial K) — rare, affecting a handful of singleton places.</li>
<li><b>Library / shelfmark boundary</b> when a <i>fonds</i> name itself contains a comma (e.g. Florence, “Conventi Soppressi I, IX.39”): the library field over-reaches and the call-number under-reaches. The city remains correct, and the full shelfmark can be read on the printed page.</li>
<li><b>Minor OCR</b> inside call-numbers and library spellings (<i>1</i>↔<i>l</i>, umlaut noise), which does not affect identification.</li>
</ul>
<p class="small muted">Place and library normalisation is driven by curated override tables — <code>place_overrides.csv</code> and <code>library_overrides.csv</code> in <code>data/authorities/</code> — which the pipeline reads back on every run and applies before its own fuzzy merging; alongside them it writes <code>places.csv</code> / <code>libraries.csv</code> listing every mapping it made, for review. Correcting a spelling in an overrides table and re-running propagates it everywhere. Found an error? It is almost certainly in the derived field, not in Munk Olsen — check the printed page linked from the notice and add a row to the override table.</p>
"""

def build_about(error_report=None):
    err = error_report or audit_html()
    n_tm_linked = sum(1 for a in AUTHORS if a.get("tm_id"))
    n_bib = sum(1 for m in MSS if m.get("biblissima"))
    n_iiif_bib = sum(1 for m in MSS if (m.get("biblissima") or {}).get("manifest"))
    n_iiif = sum(1 for m in MSS if (m.get("biblissima") or {}).get("manifest")
                 or any(x.get("manifest") for x in m.get("ids") or []))
    id_n = {k: sum(1 for m in MSS if any(x["scheme"] == k for x in m.get("ids") or []))
            for k in ID_NAMES}
    n_cla = sum(1 for m in MSS if m.get("cla"))
    # IIIF manifests only through Arca (no Biblissima or other manifest), complete or selected pages
    def only_arca(m):
        xs = [x for x in m.get("ids") or [] if x.get("manifest")]
        return (not (m.get("biblissima") or {}).get("manifest")) and xs and all(x["scheme"] == "arca" for x in xs)
    n_arca_full = sum(1 for m in MSS if only_arca(m)
                      and any(x["scheme"] == "arca" and x.get("coverage") == "complete" for x in m["ids"]))
    n_arca_part = sum(1 for m in MSS if only_arca(m)) - n_arca_full
    n_works = len(WORKS)
    n_works_tm = sum(1 for w in WORKS if w.get("tm_work_id"))
    n_wd_a = sum(1 for a in AUTHORS if a.get("wikidata"))
    n_wd_w = sum(1 for w in WORKS if w.get("wikidata"))
    body = f"""<div class="breadcrumb"><a href="index.html">Home</a> › About</div>
<h1>About Serendip</h1>
<p class="lead">Serendip is a searchable, navigable finding aid for the <b>classical Latin manuscripts</b> copied between the IX<sup>th</sup> and XII<sup>th</sup> centuries, in the spirit of <a href="https://pinakes.irht.cnrs.fr/">Pinakes</a> for Greek manuscripts. It is derived from the standard printed repertory and is meant to send you <i>to</i> that repertory, faster and from more angles.</p>

<h2>Source &amp; scope</h2>
<p>All data derive from:</p>
<div class="callout">Birger <b>Munk&nbsp;Olsen</b>, <i>L'étude des auteurs classiques latins aux XI<sup>e</sup> et XII<sup>e</sup> siècles</i>. Paris: Éditions du CNRS.<br>
{"<br>".join(f'<b>{e(v["label"])}</b> ({v["year"]}): <i>{e(v["title"].split(": ", 1)[-1])}</i> — {v["n_notices"]:,} notices, {v["n_authors"]} chapters; <a href="{v["persee"]}">Persée</a>.' for v in STATS["volumes"])}</div>
<p><b>The whole catalogue of manuscripts</b> ({SCOPE}): {STATS['n_authors']} chapters, from Apicius to Vitruvius, with the florilegia as a chapter of their own; a manuscript holding authors from both volumes appears once, with its notices from each. {ADD_ABOUT}{CHRON_ABOUT}{T5_ABOUT}{C7_ABOUT}{LIB_ABOUT}Not yet included: the <i>Essais de plume</i> (pen trials, ch. lix of Tome&nbsp;II), chapters iv–v and the second part of Tome&nbsp;III.1, and Part&nbsp;2 ch.&nbsp;III–IV and Part&nbsp;4 of Tome&nbsp;V (2020: libraries of individuals and of undetermined houses; addenda to Tome&nbsp;IV). The catalogue covers manuscripts copied <b>IX<sup>th</sup>–XII<sup>th</sup> c.</b> (the title page's “du IX<sup>e</sup> au XII<sup>e</sup> siècle”; the Persée cover sheet's “XI<sup>e</sup> au XII<sup>e</sup>” is an error).</p>

<h2 id="not-covered">Authors not covered</h2>
<p>Serendip covers the authors Munk&nbsp;Olsen catalogues, and no others; an author missing here is not evidence that no early manuscripts survive. Munk&nbsp;Olsen stops at the accession of Constantine, early in the IV<sup>th</sup> century, and names some of the late authors this leaves out (Tome&nbsp;I, p.&nbsp;XII): <b>Avienus, Ausonius</b>, the <b><i>Historia Augusta</i>, Festus, Eutropius, Calcidius, Nonius Marcellus, Marius Victorinus, Vegetius</b> and <b>Claudianus</b>. He also sets aside groups of secondary texts that cannot be studied apart from later ones (pp.&nbsp;XII–XIII): the agrimensores (even texts attributed to Censorinus, Caesar, Frontinus or Hyginus), legal texts, grammatical texts other than commentaries on his authors, some medical texts (Gargilius Martialis, Antonius Musa) and short poems such as those of the <i>Anthologia Latina</i> (Pentadius, Reposianus, Vespa), unless they travel in manuscripts of his authors.</p>
<p>Comparing his chapters with the author list of the <a href="https://catalogustranslationum.org/"><i>Catalogus Translationum et Commentariorum</i></a> turns up a few further late non-Christian authors who are absent as well: <b>Ammianus Marcellinus, Caelius Aurelianus, Firmicus Maternus, Fronto, Rutilius Namatianus</b> and <b>Silius Italicus</b> (for several of these the tradition only takes off in the Renaissance; Fronto and Rutilius survive before then only in fragments), and the grammarians <b>Donatus</b> and <b>Sergius</b>, whose many and varied copies are hard to pin down. Donatus appears in Serendip only as the commentator on Terence. Nepos and Propertius, whose traditions are also largely humanist, <i>are</i> catalogued: a handful of their manuscripts predate 1200.</p>
<p>A review of Tome&nbsp;III.1 (B.&nbsp;C. Barker-Benfield, <a href="https://www.jstor.org/stable/3065638"><i>The Classical Review</i> 38 (1988), 371–375</a>) draws the wider frame: Munk&nbsp;Olsen's 57 authors against the some 250 author headings of M.&nbsp;Manitius's survey of medieval library catalogues (1935), which reaches down to Aldhelm and Bede; late Latin texts left out of the inventory excerpts; and a few provenances not entered (Salisbury, St Paul's, Christ Church Canterbury and Llanbadarn Fawr). These gaps, the authors above, candidate repertories to build on and known errors in Serendip's own data are kept for future campaigns in a reviewable table, <a href="https://github.com/mikekestemont/serendip/blob/main/data/lacunae.csv"><code>data/lacunae.csv</code></a>.</p>

<h2>Accuracy</h2>
{err}
<p>Every notice cites Munk&nbsp;Olsen's <b>volume and printed page</b>, linked to the Persée digitisation: treat the structured fields as a finding aid and the printed notice as the record of authority. Report problems against the printed catalogue, not this page.</p>

<h2>Linked data</h2>
<p>Author pages carry their <a href="https://www.trismegistos.org/authors/">Trismegistos</a> Author id — a stable identifier that itself links onward to Wikidata, VIAF and the standard reference works. <b>{n_tm_linked} of the {STATS['n_authors']} chapters are linked</b> — every author chapter of Tomes&nbsp;I and II; the chapter of florilegia has no single author — each id verified against the work Trismegistos records for it. The mapping lives in a reviewable table, <code>data/authorities/tm_authors.csv</code>.</p>
<p>From the Trismegistos id Serendip also reaches <a href="https://www.wikidata.org/">Wikidata</a>, through Wikidata's own Trismegistos author property (P11252). <b>{n_wd_a} authors</b> link this way (two, Apicius and Manilius, whose Wikidata items lack the property, were set by hand) and from Wikidata onward to VIAF, PHI Latin Texts, the Perseus Catalog, the Digital Latin Library, CIRIS, the GND, the BnF and Wikipedia. <b>{n_wd_w} works</b> carry a Wikidata link as well: Wikidata has no Trismegistos work property, so a work was matched by title among the works Wikidata attributes to the same author, and only a unique match was kept (where editions and translations share the title, the item PHI catalogues was preferred). Both tables are reviewable: <code>data/authorities/wikidata_authors.csv</code> and <code>wikidata_works.csv</code>.</p>
<p>The individual <a href="browse/works.html">works</a> go a level deeper. The work crosswalk covers every author chapter of Tomes&nbsp;I and II. Each Munk&nbsp;Olsen work was matched by hand to a <b>Trismegistos authorwork</b> record, from which Serendip draws the composition date-range and genre shown on the <a href="browse/works.html">Works</a> page; <b>{n_works_tm} of the {n_works} works</b> carry a verified work-level link. Matches were accepted only on a confident Latin-title match <i>within the author's own Trismegistos works</i> — never the closest string — with one deliberate extension: Nepos's <i>Liber de excellentibus ducibus</i> and <i>Atticus</i> — the surviving parts of his <i>De uiris illustribus</i> — point to that record. Works transmitted under a classical author but written by another (the <i>Rhetorica ad Herennium</i>; Macrobius's commentary on the <i>Somnium Scipionis</i>; the elder Seneca's <i>Controuersiae</i>; the <i>Appendix Vergiliana</i>; Donatus on Terence) point to their <i>own</i> Trismegistos author. Trismegistos reviewed the crosswalk (8 December 2026): it confirmed these matches and supplied authorworks for most of the works we had left unlinked, the pseudepigrapha, continuations, prologues and prefaces among them (the <i>Bellum Alexandrinum</i> under Pseudo-Caesar, the <i>Synonyma</i> under Pseudo-Charisius; a preface or prologue points to the work it opens), creating many records for the occasion. It keeps no record for the florilegia, the Solinus <i>Norwegiana</i> or the letter to Callistus that Munk&nbsp;Olsen files under Celsus (it is Scribonius Largus'). Its answers are kept in <code>data/authorities/tm_review.csv</code>. Commentaries are tagged only where Munk&nbsp;Olsen gives them a work siglum of their own (Macrobius on the <i>Somnium</i>; Donatus and Eugraphius on Terence); Servius, Lactantius Placidus and the other commentaries that run alongside a text are left untagged. The crosswalk is a reviewable table, <code>data/authorities/works.csv</code>.</p>
<p>Manuscripts are linked to <a href="https://data.biblissima.fr/">Biblissima</a>, the authority hub for medieval Western manuscripts. <b>{n_bib} of the {STATS['n_manuscripts']} manuscripts</b> carry a Biblissima record, and <b>{n_iiif_bib}</b> of those resolve to a <a href="https://iiif.io/">IIIF</a> manifest — so you can open the digitised codex in any IIIF viewer. Matches were made by Biblissima's reconciliation service but accepted only on an <b>exact shelfmark within the same holding institution</b>; the service's own fuzzy verdict was not trusted, because it produces cross-shelfmark false positives. The mapping is a reviewable table, <code>data/authorities/biblissima_manuscripts.csv</code>; a second table, <code>biblissima_additions.csv</code>, holds Paris manuscripts whose OCR'd shelfmark defeated the matcher (<i>n. a. 1.</i> for <i>n. a. l.</i>, a part number run into the shelfmark), matched again on the cleaned shelfmark. Coverage is partial: Biblissima has catalogued some holdings far more fully than others, and many smaller libraries are absent.</p>
<p>Further persistent identifiers, each from a reviewable table <code>data/authorities/ids_&lt;source&gt;.csv</code> and accepted on the same rule (city, holding institution and exact shelfmark):</p>
<ul class="small">
<li><b>Trismegistos</b> — {id_n["ldab"]} books. Trismegistos (through its Leuven Database of Ancient Books) covers books written before c. 800, so only Munk&nbsp;Olsen's A-class manuscripts can be linked. {n_cla} of them cite Lowe's <i>Codices Latini Antiquiores</i>; the CLA number is joined to its TM number through the <a href="https://elmss.universityofgalway.ie/">Earlier Latin Manuscripts</a> database ({id_n["elmss"]} records linked) and every match is confirmed by the holding city. The IX<sup>th</sup>–XII<sup>th</sup>-century copies have no Trismegistos record.</li>
<li><b>DigiVatLib</b> (Vatican) — {id_n["digivatlib"]}; <b>Handschriftenportal</b> (German libraries) — {id_n["hsp"]}; <b>Medieval Manuscripts in Oxford Libraries</b> — {id_n["bodleian"]}; <b>e-codices</b> (Swiss libraries and others) — {id_n["ecodices"]}; <b>Gallica</b> (BnF digitisations, via Biblissima) — {id_n["gallica"]}; <b>Fragmentarium</b> — {id_n["fragmentarium"]}.</li>
<li><b><a href="https://arca.irht.cnrs.fr/">Arca</a></b> (IRHT, French municipal and other libraries) — {id_n["arca"]}, matched by searching Arca for the manuscripts that had no IIIF manifest yet: {n_arca_full} complete reproductions and {n_arca_part} of selected pages (decoration or a partial campaign), marked as such. Arca's current library names (a <i>médiathèque</i> for the old <i>bibliothèque municipale</i>) were matched to Munk&nbsp;Olsen's, and an old number in brackets was accepted only where both numbers agree.</li>
<li><b><a href="https://www.kbr.be/">KBR</a></b> (Royal Library of Belgium) — {id_n["kbr"]}, found by searching KBR's catalogue for each Brussels shelfmark that had no manifest yet; the manifest comes from the catalogue record's permalink, and its contents were checked against the authors Munk&nbsp;Olsen records.</li>
<li><b><a href="https://manuscripta.at/">manuscripta.at</a></b> (Austrian Academy of Sciences) — {id_n["manuscripta"]}, Austrian manuscripts matched on city, library and exact shelfmark in manuscripta.at's library lists; each links to its description there, and those digitised on manuscripta.at also open in its IIIF viewer.</li>
<li><b>The holding library's own catalogue</b> — {id_n["library"]}: Leiden University Libraries (searched by shelfmark, with shelfmark and author checked in each IIIF manifest; several links suggested by Pieter Beullens), Milan, Biblioteca Ambrosiana (searched by shelfmark in its catalogue; those digitised open from the Veneranda Biblioteca Ambrosiana's digital library, with the shelfmark checked in the IIIF manifest), Antwerp, Stadsbibliotheek, Siena, Biblioteca Comunale degli Intronati, Deventer, Athenaeumbibliotheek, and Wolfenbüttel, Herzog August Bibliothek (checked by hand).</li>
<li>With these, <b>{n_iiif}</b> manuscripts open in a IIIF viewer.</li>
</ul>

<h2>How to cite</h2>
<p>Cite the <b>manuscript and the catalogue</b>, not Serendip: e.g. “Paris, BnF, lat. 18104 (Munk&nbsp;Olsen, <i>Catalogue</i>, I, 1982, Cic. C.&nbsp;453).” You may credit the tool as “consulted via Serendip, {BUILD_DATE}”.</p>

<h2 id="rights">Rights</h2>
<p><b>The source.</b> Munk&nbsp;Olsen's catalogue ({SRC_YEARS}, Institut de Recherche et d'Histoire des Textes / CNRS){" and his <i>Chroniques des manuscrits classiques latins</i> in the <i>Revue d&#x27;histoire des textes</i> (1991–2002" + ("; VII, 2024, © Brepols" if C7 else "") + ") are" if CHRON else " is"} in copyright. Persée distributes the digitisation{" of all but Chronique&nbsp;VII" if C7 else ""} under the <a href="https://creativecommons.org/share-your-work/cclicenses/">Creative Commons</a> licence shown on each cover sheet, <b>CC BY-NC-ND</b> (attribution, non-commercial, no derivatives). Serendip does <b>not</b> republish the catalogue's text: it records <b>facts</b> about each manuscript (shelfmark, date, origin, contents, folios, short incipits, sigla), each with Munk&nbsp;Olsen's volume and page and a link to that page on Persée{" (for Chronique&nbsp;VII, to the article at the publisher&#x27;s)" if C7 else ""}, where the notice itself is to be read.{" From Tome&nbsp;III.1 it also gives the classical entries of medieval book lists in the lists&#x27; own Latin, cut to at most 90 characters, not Munk&nbsp;Olsen&#x27;s commentary." if LIBS else ""} The source PDFs are not part of the repository.</p>
<p><b>Serendip's data</b> — the structured records, the authority tables and the Trismegistos export — are offered under <a href="{DATA_LICENCE_URL}">{DATA_LICENCE}</a>, with credit to Serendip, Munk&nbsp;Olsen and Persée. The licence covers Serendip's own work; it does not relicense Munk&nbsp;Olsen's text, which stays under its own terms. Third-party identifiers keep their own terms: Biblissima (open data), Wikidata and the Handschriftenportal (CC0), Fragmentarium (CC BY), the Earlier Latin Manuscripts database (CC BY-NC). <b>The pipeline code</b> is MIT-licensed.</p>
<p><b>Status.</b> This is experimental work, extracted automatically and <b>not manually validated by human experts</b>; use it at your own risk. Its identifiers and page addresses are not yet frozen.</p>

<h2>Acknowledgements</h2>
<p>To Birger Munk&nbsp;Olsen, whose decades of autopsy underlie every line here, and to the IRHT / CNRS and Persée for the catalogue and its digitisation.</p>
<p class="muted small">Built {BUILD_DATE}. Pipeline &amp; data: see <a href="methodology.html">Methodology</a>.</p>"""
    write("about.html", page("About", body, 0, "about",
          "Source, scope, accuracy and rights of the Serendip catalogue."))

def build_all(error_report=None):
    # Remove generated per-record pages so stale pages from earlier runs (e.g.
    # an older, larger manuscript grouping) never linger and deploy.
    for sub in ("manuscript", "place", "author", "library"):
        d = os.path.join(SITE, sub)
        if os.path.isdir(d):
            shutil.rmtree(d)
    build_index(); build_search()
    build_browse_authors(); build_browse_works(); build_browse_places(); build_browse_dates(); build_browse_composite()
    build_authors(); build_places(); build_manuscripts(); build_libraries()
    build_glossary(); build_methodology(); build_about(error_report)
    # count
    import subprocess
    n = sum(len(files) for _,_,files in os.walk(SITE) for _ in [0])
    total = sum(1 for root,_,files in os.walk(SITE) for f in files if f.endswith(".html"))
    print(f"generated {total} HTML pages into {SITE}")

if __name__ == "__main__":
    build_all()
