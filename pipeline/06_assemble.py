#!/usr/bin/env python3
"""
Stage 5 — Assemble the public dataset consumed by the static site.

Groups notices into manuscripts (shared shelf_key), derives facets
(authors, places, dates, works) and a compact client search index.

Writes into site/data/ :
  manuscripts.json   full manuscript records (grouped)
  notices.json       every notice (parsed fields + printed page; no notice text)
  authors.json       the author chapters (all ingested volumes) with works & subsections
  places.json        cities with their libraries & manuscript counts
  stats.json         headline numbers for the landing page
  search.json        compact per-manuscript search docs
Also a flat CSV export: site/data/serendip_manuscripts.csv
"""
import os, re, json, csv, unicodedata
from collections import defaultdict, Counter
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "_raw")
OUT = os.path.join(HERE, "..", "site", "data")
AUTH = os.path.join(HERE, "..", "data", "authorities")
notice_body = SourceFileLoader("notice_body",
                               os.path.join(HERE, "notice_body.py")).load_module()
work_match = SourceFileLoader("work_match",
                              os.path.join(HERE, "work_match.py")).load_module()
vols = SourceFileLoader("volumes", os.path.join(HERE, "volumes.py")).load_module()


def load_wikidata(name, key):
    """Wikidata authority links (enrich_wikidata.py): key -> row (empty cells dropped)."""
    path = os.path.join(AUTH, name)
    if not os.path.exists(path):
        return {}
    return {r[key]: {k: v for k, v in r.items() if v and k != key}
            for r in csv.DictReader(open(path, encoding="utf-8"))}


def load_tm_authors():
    """Curated map of author abbr -> Trismegistos Author id (reviewable CSV)."""
    path = os.path.join(AUTH, "tm_authors.csv")
    tm = {}
    if os.path.exists(path):
        for row in csv.DictReader(open(path, encoding="utf-8")):
            if row.get("abbr") and row.get("tm_id", "").strip():
                tm[row["abbr"].strip()] = {"id": row["tm_id"].strip(),
                                           "name": (row.get("tm_name") or "").strip()}
    return tm


# External manuscript identifiers, one reviewable table per source written by
# the enrich_ids_*.py scripts: data/authorities/ids_<scheme>.csv with columns
# ms_id, id, url, label, method. Order here is the display order.
ID_SCHEMES = {
    "ldab": "Trismegistos / LDAB",
    "elmss": "Earlier Latin Manuscripts (e-CLA)",
    "fragmentarium": "Fragmentarium",
    "gallica": "Gallica (BnF)",
    "digivatlib": "DigiVatLib",
    "ecodices": "e-codices",
    "bodleian": "Medieval Manuscripts in Oxford Libraries",
    "hsp": "Handschriftenportal",
    "arca": "Arca (IRHT)",
    "kbr": "KBR (Royal Library of Belgium)",
    "manuscripta": "manuscripta.at (Austrian Academy of Sciences)",
    "library": "Holding library's own catalogue",
}


# IIIF manifest of a record, where the scheme makes it derivable from the id
MANIFEST_OF = {
    "digivatlib": "https://digi.vatlib.it/iiif/{}/manifest.json",
    "ecodices": "https://www.e-codices.unifr.ch/metadata/iiif/{}/manifest.json",
    "fragmentarium": "https://fragmentarium.ms/metadata/iiif/{}/manifest.json",
}


def load_ids():
    out = defaultdict(list)
    for scheme in ID_SCHEMES:
        path = os.path.join(AUTH, f"ids_{scheme}.csv")
        if not os.path.exists(path):
            continue
        for row in csv.DictReader(open(path, encoding="utf-8")):
            mid, ident = (row.get("ms_id") or "").strip(), (row.get("id") or "").strip()
            if mid and ident:
                man = (row.get("manifest") or "").strip() or (
                    MANIFEST_OF[scheme].format(ident) if scheme in MANIFEST_OF else "")
                out[mid].append({"scheme": scheme, "id": ident,
                                 "url": (row.get("url") or "").strip(),
                                 "label": (row.get("label") or "").strip(),
                                 "manifest": man,
                                 # complete / partial (selected pages) / part (one part of the codex)
                                 "coverage": (row.get("coverage") or "").strip(),
                                 "note": (row.get("note") or "").strip()})
    return out


def load_biblissima():
    """Map ms_id -> Biblissima authority link (reviewable CSV from
    enrich_biblissima.py): the Biblissima id, IIIF manifest and digitised copy."""
    out = {}
    # biblissima_additions.csv: matches made by hand-cleaned shelfmark where the
    # OCR'd one defeated the matcher (reviewable; never overrides the main table)
    for name in ("biblissima_manuscripts.csv", "biblissima_additions.csv"):
        path = os.path.join(AUTH, name)
        if not os.path.exists(path):
            continue
        for row in csv.DictReader(open(path, encoding="utf-8")):
            mid = (row.get("ms_id") or "").strip()
            qid = (row.get("qid") or "").strip()
            if not mid or not qid or mid in out:
                continue
            out[mid] = {
                "qid": qid,
                "bbma_id": (row.get("bbma_id") or "").strip(),
                "manifest": (row.get("manifest") or "").strip(),
                "digitized": (row.get("digitized") or "").strip(),
            }
    return out

def load_works():
    """Curated Munk Olsen work -> Trismegistos authorwork crosswalk
    (build_works_crosswalk.py). Returns (works_by_author, tables):
      works_by_author[abbr] -> [work dict,...] in curated order
      tables[abbr] -> {normalised siglum/alias: canonical key}  (work_match)
    Each work dict carries clean title, TM ids/metadata and an id slug."""
    path = os.path.join(AUTH, "works.csv")
    by_author = defaultdict(list)
    rows = []
    if os.path.exists(path):
        rows = list(csv.DictReader(open(path, encoding="utf-8")))
        for row in rows:
            ab, key = row["author_abbr"].strip(), row["key"].strip()
            w = {
                "id": slug(f"{ab}-{key}"),
                "author_abbr": ab, "key": key, "title": row["title"].strip(),
                "tm_author_id": (row.get("tm_author_id") or "").strip(),
                "tm_work_id": (row.get("tm_work_id") or "").strip(),
                "tm_title": (row.get("tm_title") or "").strip(),
                "work_y1": (row.get("work_y1") or "").strip(),
                "work_y2": (row.get("work_y2") or "").strip(),
                "genre": (row.get("genre") or "").strip(),
            }
            by_author[ab].append(w)
    return by_author, work_match.build_tables(rows)


# Printed start page of each chapter (each volume's Table des matières).
TOC_START = {ab: st for v in vols.ORDER
             for ab, st in vols.VOLUMES[v]["toc_start"].items()}


# Common/English names users are likely to type (Cicero, not "M. Tullius Cicero").
# Owned here so the site and the search index share one source of truth.
COMMON = {
    "Apic.": "Apicius", "Apul.": "Apuleius", "Caes.": "Caesar",
    "Calp. Flacc.": "Calpurnius Flaccus", "Calp. Sic.": "Calpurnius Siculus",
    "Cato": "Cato the Elder", "Cato Min.": "Disticha Catonis",
    "Catull.": "Catullus", "Cels.": "Celsus", "Cens.": "Censorinus",
    "Cic.": "Cicero", "Colum.": "Columella", "Curt.": "Curtius Rufus",
    "Dares": "Dares Phrygius", "Dict.": "Dictys Cretensis", "Flor.": "Florus",
    "Frontin.": "Frontinus", "Gell.": "Gellius", "Germ.": "Germanicus",
    "Gratt.": "Grattius", "Homer.": "Homerus Latinus", "Hor.": "Horace",
    "Hyg.": "Hyginus", "Iustin.": "Justin", "Iuv.": "Juvenal",
    # Tome II
    "Liv.": "Livy", "Lucan.": "Lucan", "Lucr.": "Lucretius",
    "Manil.": "Manilius", "Mart.": "Martial", "Mela": "Pomponius Mela",
    "Nemes.": "Nemesianus", "Nep.": "Cornelius Nepos", "Ov.": "Ovid",
    "Pers.": "Persius", "Petron.": "Petronius", "Phaedr.": "Phaedrus",
    "Plaut.": "Plautus", "Plin.": "Pliny the Elder", "Plin. Min.": "Pliny the Younger",
    "Prop.": "Propertius", "Publil.": "Publilius Syrus", "Quint.": "Quintilian",
    "Sall.": "Sallust", "Sen.": "Seneca", "Ser. Samm.": "Serenus Sammonicus",
    "Sol.": "Solinus", "Stat.": "Statius", "Suet.": "Suetonius",
    "Tac.": "Tacitus", "Ter.": "Terence", "Tib.": "Tibullus",
    "Val. Fl.": "Valerius Flaccus", "Val. Max.": "Valerius Maximus",
    "Varro": "Varro", "Verg.": "Virgil", "Vitr.": "Vitruvius",
    "Floril.": "Florilegia",
}


def slug(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s or "x"


def century_label(c):
    rom = {8: "VIII", 9: "IX", 10: "X", 11: "XI", 12: "XII", 13: "XIII",
           14: "XIV", 15: "XV"}
    return "s. " + rom.get(c, str(c))


def roman_val(r):
    """Numeric value of a Roman-numeral element, for correct ordering (V < IX)."""
    m = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    tot = 0
    for i, ch in enumerate(r):
        v = m.get(ch, 0)
        if i + 1 < len(r) and m.get(r[i + 1], 0) > v:
            tot -= v
        else:
            tot += v
    return tot


# sources later than Tomes I-II, in date order (Chronique VII, 2024, is the most recent)
LATER_ORDER = ["III.2"] + [c["id"] for c in vols.CHRONIQUES] + ["V", vols.CHRONIQUE7["id"]]
LATER = set(LATER_ORDER)


def chronicle_stats(notices, manuscripts):
    """Counts per RHT chronicle (None if not ingested)."""
    qa_path = os.path.join(RAW, "chroniques", "qa.json")
    if not os.path.exists(qa_path):
        return None
    out = []
    for c in vols.CHRONIQUES:
        sup = [a for n in notices for a in n.get("addenda", []) if a.get("source_volume") == c["id"]]
        out.append({"id": c["id"], "label": c["label"], "year": c["year"], "title": c["title"],
                    "persee": c["persee"], "anchor": c["anchor"], "journal": c["journal"],
                    "n_new_notices": sum(1 for n in notices if n["source_volume"] == c["id"]),
                    "n_new_manuscripts": sum(1 for m in manuscripts if m.get("new_in") == c["id"]),
                    "n_updates": len(sup),
                    "n_moved": sum(1 for n in notices
                                   if any(a.get("source_volume") == c["id"] and (a.get("applied_now_at") or
                                          (a.get("relocated_to") and n.get("shelf_key_former")))
                                          for a in n.get("addenda", [])))})
    return out


def addenda_stats(notices, manuscripts):
    """Counts for the Tome III.2 Addenda et corrigenda (None if not ingested)."""
    qa_path = os.path.join(RAW, "addenda", "qa.json")
    if not os.path.exists(qa_path):
        return None
    cfg = vols.ADDENDA
    return {
        "label": cfg["label"], "year": cfg["year"], "title": cfg["title"],
        "persee": cfg["persee"],
        "n_new_notices": sum(1 for n in notices if n["source_volume"] == "III.2"),
        "n_supplemented": sum(1 for n in notices
                              if any(a.get("source_volume", "III.2") == "III.2" for a in n.get("addenda", []))),
        "n_redated": sum(1 for n in notices
                         if any(a.get("applied_date") and a.get("source_volume", "III.2") == "III.2"
                                for a in n.get("addenda", []))
                         or (n.get("date_original") is not None
                             and not any(a.get("applied_date") for a in n.get("addenda", [])))),
        "n_new_manuscripts": sum(1 for m in manuscripts if m.get("new_in") == "III.2"),
        "n_relocated": sum(1 for n in notices if n.get("shelf_key_former")
                           and any(a.get("relocated_to") and a.get("source_volume", "III.2") == "III.2"
                                   for a in n.get("addenda", []))),
        "qa": json.load(open(qa_path, encoding="utf-8")),
    }


def tome5_stats(notices, manuscripts):
    """Counts for the catalogue (Part 1) of Tome V (2020) (None if not ingested)."""
    qa_path = os.path.join(RAW, "tome5", "qa.json")
    if not os.path.exists(qa_path):
        return None
    cfg = vols.TOME5
    return {
        "id": cfg["id"], "label": cfg["label"], "year": cfg["year"],
        "title": cfg["title"], "persee": cfg["persee"], "anchor": cfg["anchor"],
        "planches": cfg.get("planches"),
        "n_new_notices": sum(1 for n in notices if n["source_volume"] == "V"),
        "n_new_manuscripts": sum(1 for m in manuscripts if m.get("new_in") == "V"),
        # revised by the catalogue proper (plates and Part 3 notes counted apart)
        "n_supplemented": sum(1 for n in notices
                              if any(a.get("source_volume") == "V" and a.get("section") == "tome5"
                                     for a in n.get("addenda", []))),
        "n_redated": sum(1 for n in notices
                         if any(a.get("applied_date") and a.get("source_volume") == "V"
                                for a in n.get("addenda", []))),
        "n_plates": sum(1 for n in notices for a in n.get("addenda", [])
                        if a.get("source_volume") == "V" and a.get("plate")),
        "n_part3": sum(1 for n in notices for a in n.get("addenda", [])
                       if a.get("source_volume") == "V" and a.get("section") == "part3"),
        "n_part3_moves": sum(1 for n in notices for a in n.get("addenda", [])
                             if a.get("source_volume") == "V" and (a.get("applied_now_at")
                                                                   or a.get("relocated_to"))),
        "qa": json.load(open(qa_path, encoding="utf-8")),
    }


def chronique7_stats(notices, manuscripts):
    """Counts for Chronique VII (RHT 2024), the supplement to Tome V (None if not ingested)."""
    qa_path = os.path.join(RAW, "chronique7", "qa.json")
    if not os.path.exists(qa_path):
        return None
    cfg = vols.CHRONIQUE7
    sup = [(n, a) for n in notices for a in n.get("addenda", []) if a.get("source_volume") == cfg["id"]]
    return {**{k: cfg[k] for k in ("id", "label", "year", "title", "url", "host", "journal")},
            "n_new_notices": sum(1 for n in notices if n["source_volume"] == cfg["id"]),
            "n_new_manuscripts": sum(1 for m in manuscripts if m.get("new_in") == cfg["id"]),
            "n_updates": len(sup),
            "n_redated": sum(1 for _n, a in sup if a.get("applied_date"))}


def main():
    notices = json.load(open(os.path.join(RAW, "notices_auth.json"), encoding="utf-8"))
    meta = json.load(open(os.path.join(RAW, "chapter_meta.json"), encoding="utf-8"))

    # ---- assign a stable manuscript id (slug of shelf_key) ----
    key_to_id = {}
    for n in notices:
        k = n["shelf_key"]
        if k not in key_to_id:
            key_to_id[k] = slug(k.replace("|", "-"))
        n["ms_id"] = key_to_id[k]

    # ---- group ----
    groups = defaultdict(list)
    for n in notices:
        groups[n["ms_id"]].append(n)

    manuscripts = []
    biblissima = load_biblissima()
    ext_ids = load_ids()
    for ms_id, nn in groups.items():
        # choose a representative notice for the shelfmark display:
        # prefer a principal (non-secondary) notice, then the longest text.
        # (a notice whose book was relocated in III.2 never supplies the shelfmark)
        rep = sorted(nn, key=lambda x: (bool(x.get("relocated_to")), x["is_secondary"],
                                        -len(x["text"])))[0]
        cent_lo = [n["century_low"] for n in nn if n["century_low"]]
        cent_hi = [n["century_high"] for n in nn if n["century_high"]]
        origins = sorted({o for o in (notice_body.origin_fact(n["origin_raw"]) for n in nn) if o})
        dmin = min(cent_lo) if cent_lo else None
        dmax = max(cent_hi) if cent_hi else None
        # Centuries for filtering: the UNION of each notice's own span, not the
        # full dmin..dmax range — so a codex with a s.IX part and a s.XII part is
        # found under IX and XII, not spuriously under X and XI.
        centuries = sorted({c for n in nn
                            if n["century_low"] and n["century_high"]
                            for c in range(n["century_low"], n["century_high"] + 1)})
        # a notice whose book III.2 relocated (e.g. a Berlin book counted as
        # destroyed, since found in Kraków) does not set the state
        state = next((n["state"] for n in nn if n["state"] and not n.get("relocated_to")), None)
        folios = next((n["folios_raw"] for n in nn if n["folios_raw"]), None)
        # composite kind: distinguish texts genuinely copied together from
        # separately-produced parts bound later (recueil factice).
        def elem_of(x):
            el = x.get("element") or x.get("shelf_element")
            return el if (el and not str(el).startswith(("FDG", "REL"))) else None
        roman_elems = {elem_of(n) for n in nn if elem_of(n)}
        authors = sorted({n["author_abbr"] for n in nn})
        # the florilegia are a chapter, not an author: an anthology holding
        # excerpts of one author does not make its codex 'composite'
        classical = [a for a in authors if a != "Floril."]
        composite = len(classical) > 1
        if not composite:
            composite_kind = None
        elif len(roman_elems) >= 2:
            composite_kind = "factice"      # authors in different bound parts
        else:
            composite_kind = "together"     # authors in one codicological unit
        manuscripts.append({
            "id": ms_id,
            "city": rep["city"],
            "library": rep["library"],
            "shelfmark": rep["shelfmark"],
            "shelfmark_full": f'{rep["city"]}, {rep["library"]}, {rep["shelfmark"]}'.replace(", ,", ","),
            "authors": authors,
            "n_authors": len(classical),
            "date_low": dmin,
            "date_high": dmax,
            "centuries": centuries,
            "date_label": (century_label(dmin) if dmin == dmax else
                           f"{century_label(dmin)}–{century_label(dmax)}") if dmin else None,
            "origins": origins,
            "state": state,
            "folios": folios,
            "volumes": sorted({n["volume"] for n in nn}, key=vols.ORDER.index),
            # III.2 (1989) addenda and the RHT chronicles (1991-2002): 'new' =
            # every notice of the book first appears there; 'new_in' says where
            "addenda": ("new" if all(n["source_volume"] in LATER for n in nn) else
                        "revised" if any(n["source_volume"] in LATER or n.get("addenda")
                                         for n in nn) else None),
            "new_in": (min((n["source_volume"] for n in nn), key=LATER_ORDER.index)
                       if all(n["source_volume"] in LATER for n in nn) else None),
            # earlier shelfmarks: a III.2 relocation, or a chronicle's 'now at'
            "former": [{"ref": n["ref"], "shelfmark_full": n.get("shelfmark_former_full") or n["shelfmark_full"]}
                       for n in nn if n.get("shelf_key_former") or n.get("shelfmark_former_full")],
            # Lowe's CLA number(s) of the book itself: only its A-class notices
            # (before the IXth c.) describe it as a CLA book; a B/C notice may
            # cite CLA for a related book ('cf. Plin. A. 5'), so those stay on
            # the notice only.
            "cla": list(dict.fromkeys(c for n in nn if n["letter"] == "A"
                                      for c in notice_body.cla_refs(n["text"]))),
            "n_notices": len(nn),
            "notices": [n["ref"] for n in sorted(nn, key=lambda x: (x["author_idx"], float(x["number"])))],
            "composite": composite,
            "composite_kind": composite_kind,
            "elements": sorted(roman_elems, key=roman_val),
            # the Biblissima cache is keyed by manuscript id; a book whose key
            # was corrected from an OCR variant keeps its earlier match
            "biblissima": biblissima.get(ms_id) or next(
                (biblissima[a] for a in sorted({slug(n["shelf_key_raw"].replace("|", "-"))
                                                for n in nn if n.get("shelf_key_raw")})
                 if a in biblissima), None),
            "ids": ext_ids.get(ms_id, []),
        })
    manuscripts.sort(key=lambda m: (m["city"], m["shelfmark"]))

    # id lookups so notice records can link to their manuscript
    ref_to_ms = {n["ref"]: n["ms_id"] for n in notices}
    num_to_refs = defaultdict(list)          # (author, number) -> B/C refs
    for n in notices:
        if not n["is_commentary"] and n["letter"] in "BC":
            num_to_refs[(n["author_abbr"], float(n["number"]))].append(n["ref"])

    def _num(sig):
        try:
            return float(sig.split(".", 1)[1])
        except (IndexError, ValueError):
            return None

    # ---- public notice records (trim internals) ----
    pub_notices = []
    for n in sorted(notices, key=lambda x: (x["author_idx"], float(x["number"]),
                                            0 if not x["is_commentary"] else 1)):
        # resolve in-tome xref targets to manuscript ids where possible
        xrefs = []
        for x in n["xrefs"]:
            tref = x.get("target_ref")
            tms = ref_to_ms.get(tref)
            via = None
            if not tms and tref and not x["siglum"][1:2] == "c":
                # B and C share one number series: 'cf. Sall. C. 115' for the
                # notice printed as B. 115 (one of the two letters is misread)
                alt = num_to_refs.get((x.get("author_abbr"), _num(x["siglum"])), [])
                if len(alt) == 1:
                    tms, via = ref_to_ms[alt[0]], alt[0]
            xrefs.append({**x, "target_ms": tms, "matched_ref": via})
        pub_notices.append({
            "ref": n["ref"], "ms_id": n["ms_id"], "volume": n["volume"],
            "source_volume": n["source_volume"],
            "addenda": n.get("addenda") or [], "relocated_to": n.get("relocated_to"),
            "date_original": n.get("date_original"),
            "origin_original": notice_body.origin_fact(n.get("origin_original")),
            "author_abbr": n["author_abbr"], "author_name": n["author_name"],
            "author_idx": n["author_idx"], "roman": n["author_idx"] + 1,
            "siglum": n["siglum"], "letter": n["letter"],
            "is_commentary": n["is_commentary"], "is_secondary": n["is_secondary"],
            "number": n["number"], "printed_page": n["printed_page"],
            "pdf_index": n["pdf_index"],
            "city": n["city"], "library": n["library"], "shelfmark": n["shelfmark"],
            "shelfmark_full": n["shelfmark_full"], "element": n.get("element") or n.get("shelf_element"),
            "date_raw": n["date_raw"], "date_label": n["date_label"],
            "century_low": n["century_low"], "century_high": n["century_high"],
            "origin": notice_body.origin_fact(n["origin_raw"]), "folios": n["folios_raw"],
            "source_symbol": n["source_symbol"], "state": n["state"],
            "workgroup": n["workgroup"], "work_tags": n["work_tags"],
            "xrefs": xrefs, "text": n["text"], "cla": notice_body.cla_refs(n["text"]),
            "parsed": notice_body.parse_body(n["text"]),
        })

    # ---- authors facet ----
    by_auth_n = Counter(n["author_abbr"] for n in notices)
    by_auth_ms = defaultdict(set)
    for n in notices:
        by_auth_ms[n["author_abbr"]].add(n["ms_id"])
    tm_authors = load_tm_authors()
    wd_authors = load_wikidata("wikidata_authors.csv", "author_mo")
    wd_works = load_wikidata("wikidata_works.csv", "serendip_work_id")
    authors = []
    for ab, m in meta.items():
        tm = tm_authors.get(ab)
        authors.append({
            "abbr": ab, "name": m["name"], "common": COMMON.get(ab, m["name"]),
            "roman": m["roman"], "volume": m["volume"],
            "pdf_index": m["pdf_index"], "printed_start": TOC_START.get(ab),
            "n_notices": by_auth_n.get(ab, 0),
            "n_manuscripts": len(by_auth_ms.get(ab, set())),
            "tm_id": tm["id"] if tm else None,
            "tm_name": tm["name"] if tm else None,
            "wikidata": wd_authors.get(m["abbr"]) or None,
            "works": m["works"], "subsections": m["subsections"],
        })
    authors.sort(key=lambda a: a["roman"])

    # ---- works facet (curated Munk Olsen work -> TM authorwork crosswalk) ----
    works_by_author, work_tables = load_works()
    # Resolve each notice's works from its contents rows (parsed rows plus raw
    # 'F./P. … :' locator rows) by exact siglum lookup in the curated crosswalk.
    # This replaces the old body-wide abbreviation scan, which fired on prose
    # ('mutilé de la fin.'), other authors' works ('Boeth. diff. top.') and
    # short sigla inside longer ones ('orat.' in 'de orat.').
    notice_works = {}
    for pn in pub_notices:
        tbl = work_tables.get(pn["author_abbr"], {})
        contents = (pn.get("parsed") or {}).get("contents") or []
        notice_works[pn["ref"]] = work_match.resolve_notice(pn["text"], contents, tbl)
        for c in contents:   # per-row ids, for clean titles in the contents table
            ks = work_match.resolve_row(c.get("work", ""), tbl)
            if ks:
                c["wk"] = [slug(f'{pn["author_abbr"]}-{k}') for k in ks]
    # distinct manuscripts per (author, canonical work), split witness/commentary
    wit_ms = defaultdict(set)   # (abbr,key) -> {ms_id} non-commentary
    com_ms = defaultdict(set)   # (abbr,key) -> {ms_id} commentary
    for pn in pub_notices:
        ab = pn["author_abbr"]
        for canon in notice_works[pn["ref"]]:
            (com_ms if pn["is_commentary"] else wit_ms)[(ab, canon)].add(pn["ms_id"])
    # ms_id -> [work id,...] for the search index
    ms_works = defaultdict(set)
    common_by_ab = {a["abbr"]: a["common"] for a in authors}
    works = []
    for ab, wl in works_by_author.items():
        for w in wl:
            k = (ab, w["key"])
            allms = wit_ms.get(k, set()) | com_ms.get(k, set())
            if not allms:
                continue  # no tagged manuscripts — omit from the view
            # headline count is distinct manuscripts carrying the work in any
            # form (so it matches the work-facet result count); of those, how
            # many carry it only as a commentary is reported separately.
            n_comm = len(com_ms.get(k, set()) - wit_ms.get(k, set()))
            rec = {**w, "author_common": common_by_ab.get(ab, ab),
                   "n_ms": len(allms), "n_comm": n_comm,
                   "wikidata": wd_works.get(slug(f"{ab}-{w['key']}")) or None}
            works.append(rec)
            for mid in allms:
                ms_works[mid].add(w["id"])
    # order: by author (roman), then manuscript count desc
    roman_of = {a["abbr"]: a["roman"] for a in authors}
    works.sort(key=lambda w: (roman_of.get(w["author_abbr"], 99), -w["n_ms"], w["title"]))

    # ---- places facet ----
    place_ms = defaultdict(set)
    place_lib = defaultdict(Counter)
    for n in notices:
        place_ms[n["city"]].add(n["ms_id"])
        place_lib[n["city"]][n["library"]] += 1
    places = []
    for city, mss in place_ms.items():
        places.append({
            "city": city, "slug": slug(city),
            "n_manuscripts": len(mss),
            "n_notices": sum(place_lib[city].values()),
            "libraries": [{"name": l, "n": c} for l, c in place_lib[city].most_common()],
        })
    places.sort(key=lambda p: (-p["n_manuscripts"], p["city"]))

    # ---- date facet (manuscript counts per century) ----
    cent_count = Counter()
    for m in manuscripts:
        for c in m["centuries"]:
            cent_count[c] += 1

    # ---- date-parse coverage (measured, for the About page) ----
    n_bc = [n for n in notices if n["letter"] in ("B", "C")]
    cov_all = sum(1 for n in notices if n["century_low"]) / len(notices)
    cov_bc = (sum(1 for n in n_bc if n["century_low"]) / len(n_bc)) if n_bc else 0.0

    # ---- stats ----
    stats = {
        "n_notices": len(notices),
        "n_manuscripts": len(manuscripts),
        "n_dated": len(n_bc),
        "date_cov_all": round(cov_all, 4),
        "date_cov_bc": round(cov_bc, 4),
        "n_composite": sum(1 for m in manuscripts if m["composite"]),
        "n_composite_together": sum(1 for m in manuscripts if m["composite_kind"] == "together"),
        "n_composite_factice": sum(1 for m in manuscripts if m["composite_kind"] == "factice"),
        "n_authors": len(authors),
        "n_cities": len(places),
        "n_destroyed": sum(1 for m in manuscripts if m["state"] == "destroyed"),
        "centuries": {str(c): cent_count[c] for c in sorted(cent_count)},
        "letters": dict(Counter((n["letter"] + ("c" if n["is_commentary"] else ""))
                                for n in notices)),
        "volumes": [{"id": v, "label": vols.VOLUMES[v]["label"],
                     "year": vols.VOLUMES[v]["year"],
                     "title": vols.VOLUMES[v]["title"],
                     "persee": vols.VOLUMES[v]["persee"],
                     "n_notices": sum(1 for n in notices if n["source_volume"] == v),
                     "n_authors": sum(1 for a in authors if a["volume"] == v),
                     "qa": json.load(open(os.path.join(vols.raw_dir(v), "qa.json"),
                                          encoding="utf-8"))}
                    for v in vols.ORDER],
        "addenda": addenda_stats(notices, manuscripts),
        "chroniques": chronicle_stats(notices, manuscripts),
        "tome5": tome5_stats(notices, manuscripts),
        "chronique7": chronique7_stats(notices, manuscripts),
        # books a chronicle moves to a new shelfmark, each counted once
        "chroniques_moved": sum(1 for n in notices
                                if any(a.get("source_volume") in {c["id"] for c in vols.CHRONIQUES}
                                       and (a.get("applied_now_at") or (a.get("relocated_to") and n.get("shelf_key_former")))
                                       for a in n.get("addenda", []))),
    }

    # ---- search docs ----
    ref_to_cls = {n["ref"]: (n["letter"] + ("c" if n["is_commentary"] else ""))
                  for n in notices}
    # per-author search keywords: abbr + full Latin name + common/English name,
    # so "Cicero", "Tullius", "Cic." and "Juvenal" all find the manuscript.
    auth_kw = {ab: f'{ab} {m["name"]} {COMMON.get(ab, "")}'.strip()
               for ab, m in meta.items()}
    search = []
    for m in manuscripts:
        classes = sorted({ref_to_cls.get(r) for r in m["notices"] if ref_to_cls.get(r)})
        ak = " ".join(auth_kw.get(a, a) for a in m["authors"])
        search.append({
            "ak": ak,
            "id": m["id"],
            "sm": m["shelfmark_full"],
            "ct": m["city"],
            "li": m["library"],
            "au": m["authors"],
            "dt": notice_body.humanize_date(m["date_label"]),
            "cs": m["centuries"],
            "cl": classes,
            # earlier shelfmarks (III.2 relocations) stay searchable
            "or": (" ; ".join(m["origins"])[:120]
                   + "".join(" " + f["shelfmark_full"] for f in m.get("former", []))),
            "rf": m["notices"],
            "co": m["composite"],
            "ck": m["composite_kind"] or "",
            "wk": sorted(ms_works.get(m["id"], set())),
        })

    # attach the curated work list to each author (for author pages)
    works_for_author = defaultdict(list)
    for w in works:
        works_for_author[w["author_abbr"]].append(w)
    for a in authors:
        a["works_list"] = works_for_author.get(a["abbr"], [])

    # attach resolved curated work ids to each notice (for the notice chips)
    live_ids = {w["id"] for w in works}
    for pn in pub_notices:
        ab = pn["author_abbr"]
        pn["works"] = [wid for wid in (slug(f"{ab}-{k}") for k in notice_works[pn["ref"]])
                       if wid in live_ids]

    os.makedirs(OUT, exist_ok=True)
    def dump(name, obj):
        json.dump(obj, open(os.path.join(OUT, name), "w", encoding="utf-8"),
                  ensure_ascii=False, separators=(",", ":"))
    dump("manuscripts.json", manuscripts)
    # Munk Olsen's notice text and prose stay internal (copyright): they feed
    # parsing and work matching above; only facts are published.
    dump("notices.json", [{**{k: v for k, v in pn.items() if k not in ("text", "parsed")},
                           "parsed": notice_body.public_facts(pn.get("parsed"))}
                          for pn in pub_notices])
    dump("authors.json", authors)
    dump("places.json", places)
    dump("stats.json", stats)
    dump("search.json", search)
    dump("works.json", works)

    # flat CSV
    with open(os.path.join(OUT, "serendip_manuscripts.csv"), "w", newline="",
              encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["ms_id", "city", "library", "shelfmark", "authors",
                    "date_low", "date_high", "date_label", "origins", "state",
                    "n_notices", "notice_refs"])
        for m in manuscripts:
            w.writerow([m["id"], m["city"], m["library"], m["shelfmark"],
                        "; ".join(m["authors"]), m["date_low"], m["date_high"],
                        m["date_label"] or "", " ; ".join(m["origins"]),
                        m["state"] or "", m["n_notices"], " ".join(m["notices"])])

    print(f"manuscripts={len(manuscripts)} (composite={stats['n_composite']}), "
          f"notices={len(notices)}, authors={len(authors)}, cities={len(places)}, "
          f"destroyed={stats['n_destroyed']}")
    print("per-century manuscript counts:", stats["centuries"])
    print("top places:", [(p["city"], p["n_manuscripts"]) for p in places[:8]])
    n_wlink = sum(1 for w in works if w["tm_work_id"])
    print(f"works={len(works)} ({n_wlink} TM work-linked), "
          f"manuscripts with a tagged work={sum(1 for s in search if s['wk'])}")


if __name__ == "__main__":
    main()
