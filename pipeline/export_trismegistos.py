#!/usr/bin/env python3
"""
Export Serendip for ingestion into Trismegistos (TM).

The aim parallels what Pinakes gives TM for Greek: for every TM authorwork,
the medieval manuscripts that transmit it, with date, place and a stable
reference. TM ids are the join keys:

  serendip_tm_witnesses.csv     one row per manuscript x author x work
                                (tm_author_id, tm_authorwork_id, ms, date, refs)
  serendip_tm_manuscripts.csv   one row per manuscript (the carriers)
  serendip_tm_works.csv         crosswalk: Munk Olsen work -> TM authorwork
  serendip_tm_authors.csv       crosswalk: Munk Olsen author -> TM author
  README.md                     data dictionary, counts, caveats

Facts only, as on the site (Munk Olsen's catalogue is in copyright): no
incipits, descriptions or commentary; every row cites the Munk Olsen notice
(siglum, volume, printed page) with a deep link to that page on Persée.

Reads the built site data (site/data/*.json), so run ./run_all.sh first.
Run:  python3 -I export_trismegistos.py [OUT_DIR]   (default: ../exports/trismegistos)
"""
import csv, json, os, re, sys, datetime
from collections import defaultdict, Counter

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "site", "data")
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1
                      else os.path.join(HERE, "..", "exports", "trismegistos"))

# Base URL of the published site (GitHub Pages); override with SERENDIP_SITE_URL,
# or set it to "" for relative paths.
SITE = os.environ.get("SERENDIP_SITE_URL", "https://mikekestemont.github.io/serendip").rstrip("/")
TM_AUTHOR = "https://www.trismegistos.org/author/{}"
TM_AUTHORWORK = "https://www.trismegistos.org/authorwork/{}"
BIBLISSIMA = "https://data.biblissima.fr/entity/{}"
RE_EXCERPT = re.compile(r"\b(?:extraits?|extr\.?|exc\.?|excerpta?)\b", re.I)


def load(name):
    return json.load(open(os.path.join(DATA, name), encoding="utf-8"))


def roman(c):
    return {8: "VIII", 9: "IX", 10: "X", 11: "XI", 12: "XII", 13: "XIII", 14: "XIV"}.get(c, "")


# external identifier schemes (data/authorities/ids_<scheme>.csv), as columns
ID_COLS = [("ldab", "tm_ldab"), ("elmss", "elmss"), ("fragmentarium", "fragmentarium"), ("gallica", "gallica_ark"),
           ("digivatlib", "digivatlib"), ("ecodices", "ecodices"),
           ("bodleian", "oxford_mmol"), ("hsp", "handschriftenportal"),
           ("arca", "arca"), ("kbr", "kbr"), ("manuscripta", "manuscripta"), ("library", "library_record")]


def ext_cols(m):
    out = {}
    for scheme, col in ID_COLS:
        xs = [x for x in (m.get("ids") or []) if x["scheme"] == scheme]
        out[f"{col}_id"] = " ; ".join(x["id"] for x in xs)
        out[f"{col}_url"] = " ; ".join(x["url"] for x in xs if x.get("url"))
    return out


def main():
    MSS = load("manuscripts.json")
    NOT = load("notices.json")
    AUT = load("authors.json")
    WRK = load("works.json")
    STATS = load("stats.json")

    # Persée base URL per source volume (I, II, III.2, Chron. I-V)
    src = {v["id"]: v for v in STATS["volumes"]}
    if STATS.get("addenda"):
        src["III.2"] = {"label": STATS["addenda"]["label"], "persee": STATS["addenda"]["persee"]}
    # Munk Olsen's RHT chronicles (1991-2002)
    for c in STATS.get("chroniques") or []:
        src[c["id"]] = {"label": f'{c["label"]} (RHT {c["year"]})', "persee": c["persee"], "anchor": c["anchor"]}
    # Tome V (2020)
    if STATS.get("tome5"):
        src["V"] = {"label": STATS["tome5"]["label"], "persee": STATS["tome5"]["persee"],
                    "anchor": STATS["tome5"]["anchor"]}

    # Chronique VII (2024), not on Persée: its DOI, without a page anchor
    if STATS.get("chronique7"):
        c = STATS["chronique7"]
        src[c["id"]] = {"label": f'{c["label"]} (RHT {c["year"]})', "persee": c["url"], "doi": True}

    def persee(vol, page):
        url = src[vol]["persee"]
        if src[vol].get("doi"):
            return url
        if str(page).isdigit():
            url += f"#{src[vol].get('anchor') or url.rsplit('/', 1)[1] + '_T1'}_{int(page):04d}_0000"
        return url

    def page_cite(n):
        v = n.get("source_volume") or n["volume"]
        return f'{src[v]["label"]}, p. {n["printed_page"]}', persee(v, n["printed_page"])

    author = {a["abbr"]: a for a in AUT}
    work = {w["id"]: w for w in WRK}
    ms_by_id = {m["id"]: m for m in MSS}
    notices_by_ms = defaultdict(list)
    for n in NOT:
        notices_by_ms[n["ms_id"]].append(n)

    # ---- previous export, to report manuscript-id changes between runs ----
    prev_ids = set()
    prev_path = os.path.join(OUT, "serendip_tm_manuscripts.csv")
    if os.path.exists(prev_path):
        prev_ids = {r["serendip_ms_id"] for r in csv.DictReader(open(prev_path, encoding="utf-8"))}

    def ms_cols(m):
        b = m.get("biblissima") or {}
        return {
            "serendip_ms_id": m["id"],
            "serendip_url": f'{SITE + "/" if SITE else ""}manuscript/{m["id"]}.html',
            "city": m["city"], "library": m["library"], "shelfmark": m["shelfmark"],
            "century_from": m["date_low"] or "", "century_to": m["date_high"] or "",
            "date_label": m["date_label"] or "",
            "origin": " ; ".join(m.get("origins") or []),
            "state": m.get("state") or "",
            "biblissima_qid": b.get("qid", ""),
            "biblissima_url": BIBLISSIMA.format(b["qid"]) if b.get("qid") else "",
            "iiif_manifest": b.get("manifest", "") or " ; ".join(dict.fromkeys(
                x["manifest"] for x in m.get("ids") or [] if x.get("manifest"))),
            "digitised": b.get("digitized", ""),
            "cla": " ; ".join(m.get("cla") or []),
            **ext_cols(m),
        }

    # ---- witnesses: manuscript x author x work (x commentary) ----
    agg = {}
    for m in MSS:
        for n in sorted(notices_by_ms[m["id"]], key=lambda n: n["ref"]):
            rows = (n.get("parsed") or {}).get("contents") or []
            wids = list(n.get("works") or []) or [None]
            for wid in wids:
                key = (m["id"], n["author_abbr"], wid, n["is_commentary"])
                a = agg.setdefault(key, {"notices": [], "folios": [], "exc": []})
                a["notices"].append(n)
                for r in rows:
                    if wid and wid in (r.get("wk") or []):
                        if r.get("folios"):
                            a["folios"].append(r["folios"])
                        a["exc"].append(bool(RE_EXCERPT.search(r.get("work", ""))))

    wit_rows = []
    for (mid, ab, wid, comm), a in agg.items():
        m, au, w = ms_by_id[mid], author.get(ab, {}), work.get(wid) if wid else None
        ns = a["notices"]
        cites = [page_cite(n) for n in ns]
        excerpts = "" if not a["exc"] else ("yes" if all(a["exc"]) else "no")
        tm_aw = (w or {}).get("tm_work_id", "")
        # a linked work keeps TM's own author for it (empty while TM's export lags
        # behind an authorwork TM has just created); an unlinked one falls back
        # to the chapter's author
        tm_au = (w or {}).get("tm_author_id", "") if tm_aw else (au.get("tm_id") or "")
        wit_rows.append({
            "tm_authorwork_id": tm_aw,
            "tm_author_id": tm_au,
            "tm_authorwork_url": TM_AUTHORWORK.format(tm_aw) if tm_aw else "",
            "author": au.get("common") or au.get("name") or ab,
            "author_mo": ab,
            "work_title": (w or {}).get("title", ""),
            "work_mo": (w or {}).get("key", ""),
            "serendip_work_id": wid or "",
            "relation": "commentary" if comm else ("text" if wid else "text (work not identified)"),
            "excerpts": excerpts,
            "folios": " ; ".join(dict.fromkeys(a["folios"])),
            **ms_cols(m),
            "mo_class": " ".join(sorted({n["letter"] + ("c" if n["is_commentary"] else "") for n in ns})),
            "mo_notice": " ; ".join(n["ref"] for n in ns),
            "mo_printed_page": " ; ".join(c[0] for c in cites),
            "mo_persee_url": cites[0][1],
            "mo_addenda": "yes" if any(n.get("source_volume") not in (None, "I", "II") for n in ns) else "",
        })
    wit_rows.sort(key=lambda r: (r["author_mo"], r["work_title"], r["city"], r["shelfmark"]))

    # ---- manuscripts ----
    ms_rows = []
    for m in MSS:
        ns = sorted(notices_by_ms[m["id"]], key=lambda n: n["ref"])
        abs_ = list(dict.fromkeys(n["author_abbr"] for n in ns))
        wids = list(dict.fromkeys(w for n in ns for w in (n.get("works") or [])))
        cites = [page_cite(n) for n in ns]
        ms_rows.append({
            **ms_cols(m),
            "authors_mo": " ; ".join(abs_),
            "tm_author_ids": " ; ".join(dict.fromkeys(str(author[a]["tm_id"]) for a in abs_
                                                       if author.get(a, {}).get("tm_id"))),
            "tm_authorwork_ids": " ; ".join(dict.fromkeys(work[w]["tm_work_id"] for w in wids
                                                           if work.get(w, {}).get("tm_work_id"))),
            "n_classical_authors": m["n_authors"],
            "composite": m.get("composite_kind") or "",
            "former_shelfmarks": " ; ".join(f["shelfmark_full"] for f in (m.get("former") or [])),
            "mo_notices": " ; ".join(n["ref"] for n in ns),
            "mo_printed_pages": " ; ".join(dict.fromkeys(c[0] for c in cites)),
            "mo_persee_url": cites[0][1] if cites else "",
            "mo_addenda": m.get("addenda") or "",
        })
    ms_rows.sort(key=lambda r: (r["city"], r["library"], r["shelfmark"]))

    # ---- crosswalks ----
    work_rows = [{
        "serendip_work_id": w["id"], "author_mo": w["author_abbr"], "author": w["author_common"],
        "tm_author_id": w["tm_author_id"], "work_mo": w["key"], "work_title": w["title"],
        "tm_authorwork_id": w["tm_work_id"], "tm_title": w["tm_title"],
        "tm_authorwork_url": TM_AUTHORWORK.format(w["tm_work_id"]) if w["tm_work_id"] else "",
        **{("wikidata_qid" if k == "qid" else f"{k}_id"): (w.get("wikidata") or {}).get(k, "")
           for k in ("qid", "phi_work", "dll_work")},
        "n_manuscripts": w["n_ms"], "n_commentary_only_manuscripts": w["n_comm"],
    } for w in WRK]
    author_rows = [{
        "author_mo": a["abbr"], "author": a["common"], "mo_chapter": a["roman"],
        "mo_volume": a["volume"], "tm_author_id": a.get("tm_id") or "",
        "tm_author_url": TM_AUTHOR.format(a["tm_id"]) if a.get("tm_id") else "",
        "tm_name": a.get("tm_name") or "",
        **{("wikidata_qid" if k == "qid" else k if k == "viaf_url" else f"{k}_id"):
           (a.get("wikidata") or {}).get(k, "")
           for k in ("qid", "viaf_url", "phi", "perseus", "dll", "ciris", "gnd", "bnf")},
        "n_manuscripts": a["n_manuscripts"],
        "n_notices": a["n_notices"],
    } for a in AUT]

    os.makedirs(OUT, exist_ok=True)

    def write(name, rows):
        with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print(f"wrote {name}: {len(rows):,} rows")

    write("serendip_tm_witnesses.csv", wit_rows)
    write("serendip_tm_manuscripts.csv", ms_rows)
    write("serendip_tm_works.csv", work_rows)
    write("serendip_tm_authors.csv", author_rows)

    # ---- counts for the README ----
    n_wit_tm = sum(1 for r in wit_rows if r["tm_authorwork_id"])
    n_ms_tm = sum(1 for r in ms_rows if r["tm_authorwork_ids"])
    rel = Counter(r["relation"] for r in wit_rows)
    exc = Counter(r["excerpts"] or "unknown" for r in wit_rows if r["relation"] == "text")
    ids = {r["serendip_ms_id"] for r in ms_rows}
    changes = ""
    if prev_ids:
        gone, new = sorted(prev_ids - ids), sorted(ids - prev_ids)
        changes = (f"\n## Changes since the previous export\n\n"
                   f"- manuscript ids no longer present: {len(gone)}"
                   + (f" ({', '.join(gone[:20])}{' …' if len(gone) > 20 else ''})" if gone else "")
                   + f"\n- new manuscript ids: {len(new)}\n")
        print(f"manuscript ids vs previous export: -{len(gone)} +{len(new)}")
    readme = README.format(
        date=datetime.date.today().isoformat(),
        n_wit=len(wit_rows), n_wit_tm=n_wit_tm, n_ms=len(ms_rows), n_ms_tm=n_ms_tm,
        n_works=len(work_rows), n_works_tm=sum(1 for r in work_rows if r["tm_authorwork_id"]),
        n_auth=len(author_rows), n_auth_tm=sum(1 for r in author_rows if r["tm_author_id"]),
        n_auth_wd=sum(1 for r in author_rows if r["wikidata_qid"]),
        n_works_wd=sum(1 for r in work_rows if r["wikidata_qid"]),
        n_text=rel.get("text", 0), n_comm=rel.get("commentary", 0),
        n_unid=rel.get("text (work not identified)", 0),
        n_exc_yes=exc.get("yes", 0), n_exc_no=exc.get("no", 0), n_exc_unk=exc.get("unknown", 0),
        n_bib=sum(1 for r in ms_rows if r["biblissima_qid"]),
        n_iiif=sum(1 for r in ms_rows if r["iiif_manifest"]),
        n_A=sum(1 for m in MSS if any(n["letter"] == "A" for n in notices_by_ms[m["id"]])),
        n_ldab=sum(1 for r in ms_rows if r["tm_ldab_id"]),
    ) + changes
    open(os.path.join(OUT, "README.md"), "w", encoding="utf-8").write(readme)
    print(f"wrote README.md -> {OUT}")


README = """# Serendip → Trismegistos export

Generated {date} from the Serendip build (Munk Olsen, *L'étude des auteurs
classiques latins aux XIe et XIIe siècles*, Tomes I–II, 1982–1985, with the
Tome III.2 *Addenda et corrigenda*, 1989, the five *Chroniques des manuscrits
classiques latins* in the *Revue d'histoire des textes*, 1991–2002, the
catalogue of Tome V, 2020, and its supplement *Chronique VII*, 2024). UTF-8, comma-separated, one header row.

## Files

| File | Rows | One row per |
|---|---|---|
| `serendip_tm_witnesses.csv` | {n_wit:,} | manuscript × author × work (× commentary) |
| `serendip_tm_manuscripts.csv` | {n_ms:,} | manuscript |
| `serendip_tm_works.csv` | {n_works:,} | Munk Olsen work (crosswalk to TM authorwork) |
| `serendip_tm_authors.csv` | {n_auth:,} | Munk Olsen author chapter (crosswalk to TM author) |
| `serendip_tm_review.csv` | | every TM link Serendip makes (authors, works, works left unlinked, LDAB books), with columns for TM's verdict (TM's review of 2026-12-08 carried in); written by `make_tm_review.py` |

Coverage of TM identifiers: {n_auth_tm} / {n_auth} authors (the florilegia have
none), {n_works_tm} / {n_works} works, {n_wit_tm:,} / {n_wit:,} witness rows carry a
`tm_authorwork_id`, and {n_ms_tm:,} / {n_ms:,} manuscripts carry at least one.

TM reviewed these links on 2026-12-08 (`data/authorities/tm_review.csv`): it
confirmed our matches, gave author 1933 for the Disticha Catonis, and supplied
authorwork ids for most works we had left unlinked, many of them created for the
occasion. Where an authorwork is newer than the TM export Serendip works from
(October 2026), its `tm_author_id` and `tm_title` are empty until the next
export. Several Munk Olsen works can share one TM authorwork (a preface or
prologue filed with its work, e.g. Solinus' praefatio with the Collectanea), so
count distinct `serendip_ms_id` per `tm_authorwork_id`, not rows.

The two crosswalks also carry Wikidata links: {n_auth_wd} authors (through
Wikidata's TM author property P11252, plus VIAF, PHI, Perseus, DLL, CIRIS, GND
and BnF ids taken from the Wikidata item) and {n_works_wd} works (matched by
title among the Wikidata works of the same author; unique matches only, with
PHI and DLL work ids). Wikidata has no TM authorwork property, so these are
our matches, not TM's.

## Witness rows

- `relation`: `text` ({n_text:,}), `commentary` ({n_comm:,}: a manuscript of
  accessus or commentary on the work, Munk Olsen's Ac/Bc/Cc), or
  `text (work not identified)` ({n_unid:,}: the author is certain, the work was
  not resolved; `tm_author_id` is still given).
- `excerpts`: `yes` when every contents row for the work is marked as excerpts,
  `no` when at least one is not, empty when the notice has no parsed contents
  row for it ({n_exc_yes:,} yes, {n_exc_no:,} no, {n_exc_unk:,} unknown).
- A manuscript with both the text and a commentary on it has two rows.
  `serendip_tm_works.csv` counts distinct manuscripts carrying the work in any
  form (`n_manuscripts`) and those carrying only a commentary on it.
- Excerpts embedded in florilegia are not counted as witnesses of the works
  excerpted (the florilegia appear under author `Floril.`).
- `century_from` / `century_to`: centuries as integers (11 = XIth c.);
  `date_label` keeps Munk Olsen's dating in short form (e.g. `s. XII 1/2`).
- `mo_class`: A = before the IXth c. (listed for memory, cf. *CLA*),
  B = IXth–Xth c., C = XIth–XIIth c.; a trailing `c` marks commentary.
- `mo_notice` / `mo_printed_page` / `mo_persee_url`: Munk Olsen's printed
  siglum (e.g. `Cic. C. 137`), volume and page, and a link to that page on Persée
  (for Chronique VII, which is not on Persée, the article's DOI). One siglum carries a suffix that is Serendip's, not
  printed: `Liv. C. 27.5 bis` (Napoli, Vindob. lat. 33-II), because Munk Olsen
  gave `Liv. C. 27.5` to two manuscripts.

## Identifiers: what is stable

- **Stable:** TM ids; Munk Olsen sigla (`mo_notice`: printed, never change);
  Biblissima QIDs ({n_bib:,} manuscripts; {n_iiif:,} with a IIIF manifest).
- **Not yet guaranteed stable:** `serendip_ms_id`. It is derived from the
  normalised shelfmark and can change when an OCR correction regroups notices.
  Until Serendip freezes its ids, key manuscripts on the Munk Olsen sigla
  (any one notice in `mo_notices` identifies the manuscript) or the Biblissima QID.
- `tm_ldab_id`: the **TM number of the LDAB book**, for {n_ldab} of the {n_A}
  manuscripts with an A-class notice (before the IXth c.). Joined via the CLA
  number Munk Olsen cites (`cla`) and the Earlier Latin Manuscripts database
  (`elmss_id`, CC BY-NC), and confirmed by the holding city. LDAB covers books to
  c. 800, so later manuscripts have no TM book number.
- Other persistent ids (with URLs), each matched on city, institution and exact
  shelfmark: `digivatlib`, `handschriftenportal`, `oxford_mmol`, `ecodices`,
  `gallica_ark`, `fragmentarium`, `arca` (IRHT), `kbr` (KBR permalink) and `library_record` (the holding
  library's own catalogue). `iiif_manifest` falls back to these sources when
  Biblissima has none; several manifests are separated by " ; ". Some Arca
  manifests reproduce only selected pages.

## Licence and credit

Serendip's data, including this export, are offered under **CC BY 4.0**
(https://creativecommons.org/licenses/by/4.0/). Credit: *Serendip, derived from
B. Munk Olsen, L'étude des auteurs classiques latins aux XIe et XIIe siècles
(IRHT / CNRS, 1982–1989), digitised by Persée*. The source volumes are distributed
by Persée under CC BY-NC-ND (Chronique VII, 2024, is © Brepols and not on Persée); this export holds facts about manuscripts with page
references and links, not the catalogue's text. Identifiers from other projects
keep their own terms (ELMSS: CC BY-NC; Fragmentarium: CC BY; Wikidata and the
Handschriftenportal: CC0).

## Caveats

- **Experimental**: extracted automatically and not manually validated by human
  experts. Use at your own risk.

- Derived by an automatic pipeline from the OCR of the printed catalogue; residual
  OCR noise in shelfmarks and library names is possible. The printed page is the
  authority; every row links to it.
- Facts only. Munk Olsen's catalogue is in copyright (CNRS / IRHT); this export
  carries no descriptions, incipits or commentary from it.
- Not yet included: the *Essais de plume* (Tome II, ch. lix) and later supplements.
"""


if __name__ == "__main__":
    main()
