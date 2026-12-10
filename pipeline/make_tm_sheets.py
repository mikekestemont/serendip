#!/usr/bin/env python3
"""Two workbooks for Trismegistos, written for TM's first review (2026-12-08).

  1. exports/trismegistos/serendip_tm_review_2026-12-08.xlsx: today's review
     sheet with TM's answers (data/authorities/tm_review.csv) carried over, what
     changed since the version TM reviewed (commit a3bd9f30, 3 Dec. 2026), the
     B/C/A counts per work, and our questions back to TM.
  2. exports/trismegistos/serendip_authors_not_covered.xlsx (+ .csv): the authors
     Munk Olsen is known to leave out (his own list, Tome I pp. XII-XIII, and the
     comparison with the CTC author list), with TM author ids from TM's export.

Needs the TM (Hades) export for author names and dates, like
build_works_crosswalk.py. Run after make_tm_review.py:
    python3 -I make_tm_sheets.py
"""
import csv, os, subprocess, sys, warnings, collections
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
OUT = f"{REPO}/exports/trismegistos"
REVIEWED = "a3bd9f30"          # the commit whose serendip_tm_review.csv TM reviewed
HADES = "/Users/mikekestemont/GitRepos/hades/data/export_2026"
AU = {r["author_id"]: r for r in csv.DictReader(open(f"{HADES}/author.csv", encoding="utf-8"))}

BOLD = Font(bold=True)
HEAD_FILL = PatternFill("solid", fgColor="E8E4DA")
WRAP = Alignment(wrap_text=True, vertical="top")
TOP = Alignment(vertical="top")


def write_sheet(ws, header, rows, widths, wrap_cols=()):
    ws.append(header)
    for c in ws[1]:
        c.font, c.fill, c.alignment = BOLD, HEAD_FILL, WRAP
    for r in rows:
        ws.append([r.get(h, "") for h in header])
    for i, h in enumerate(header, 1):
        ws.column_dimensions[get_column_letter(i)].width = widths.get(h, 14)
        al = WRAP if h in wrap_cols else TOP
        for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
            row[0].alignment = al
    ws.freeze_panes = "C2" if len(header) > 6 else "A2"
    ws.auto_filter.ref = ws.dimensions


def num(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return x


def text_sheet(ws, lines, width=110):
    ws.column_dimensions["A"].width = width
    for ln in lines:
        ws.append([ln])
        c = ws.cell(row=ws.max_row, column=1)
        c.alignment = WRAP
        if ln and (ln.isupper() or ln.endswith(":") and len(ln) < 60):
            c.font = BOLD


# ---------------------------------------------------------------- 1. review update
v1_text = subprocess.run(["git", "-C", REPO, "show", f"{REVIEWED}:exports/trismegistos/serendip_tm_review.csv"],
                         capture_output=True, text=True, check=True).stdout
v1 = {r["serendip_id"]: r for r in csv.DictReader(v1_text.splitlines())}
now = list(csv.DictReader(open(f"{OUT}/serendip_tm_review.csv", encoding="utf-8")))
tmrev = {r["serendip_id"]: r for r in csv.DictReader(open(f"{REPO}/data/authorities/tm_review.csv", encoding="utf-8"))}

# B / C counts (distinct manuscripts) per work and per author chapter, from the witness export
byw, bya = collections.defaultdict(lambda: collections.defaultdict(set)), collections.defaultdict(lambda: collections.defaultdict(set))
for r in csv.DictReader(open(f"{OUT}/serendip_tm_witnesses.csv", encoding="utf-8")):
    for cls in set(r["mo_class"].replace("c", "").split()):
        if r["serendip_work_id"]:
            byw[r["serendip_work_id"]][cls].add(r["serendip_ms_id"])
        bya[r["author_mo"]][cls].add(r["serendip_ms_id"])

REKEYED = {"marburg-319spangenbergdephrnr1": "spangenberg-sc"}
NEWBOOK = {"berlin-diezbsant66": "a notice Munk Olsen added in Tome V (2020); matched to LDAB through its CLA number",
           "paris-lat7530": "a notice Munk Olsen added in Tome V (2020); matched to LDAB through its CLA number",
           "roma-sn": "a notice Munk Olsen added in his Chroniques (RHT, 1991-2002); matched to LDAB through its CLA number"}
rows = []
for r in now:
    sid = r["serendip_id"]
    old = v1.get(sid) or v1.get(REKEYED.get(sid, ""))
    t = tmrev.get(sid)
    change = []
    if old is None:
        change.append("new row: " + NEWBOOK.get(sid, "newly matched to its LDAB record"))
    else:
        if sid in REKEYED:
            change.append(f"same book, new id: was {REKEYED[sid]} (the fragment is now in Marburg, Hessisches Staatsarchiv)")
        if old["tm_id"] != r["tm_id"]:
            if not old["tm_id"]:
                change.append(f"now linked to TM {r['tm_id']} (your id)" if t and t["decision"] == "supplied" else f"now linked to TM {r['tm_id']}")
            else:
                change.append(f"TM id {old['tm_id']} -> {r['tm_id']} (your correction)")
        if t and t["decision"] == "no_tm_entry":
            change.append("left unlinked, as you asked (0)")
        if t and t["decision"] == "queried":
            change.append("your id not applied: see Questions")
        if old["serendip_label"] != r["serendip_label"] and sid not in REKEYED:
            change.append(f"label corrected (OCR): was '{old['serendip_label']}'")
        if old["n_manuscripts"] != r["n_manuscripts"]:
            change.append(f"manuscripts {old['n_manuscripts']} -> {r['n_manuscripts']}")
    cnt = byw.get(sid) if r["kind"] in ("work", "work_unlinked") else (bya.get(sid) if r["kind"] == "author" else None)
    rows.append({
        "kind": r["kind"], "serendip_id": sid, "author": r["author"], "serendip_label": r["serendip_label"],
        "tm_id": num(r["tm_id"]), "tm_label": r["tm_label"], "tm_url": r["tm_url"],
        "n_manuscripts": num(r["n_manuscripts"]),
        "n_B (s. IX-X)": len(cnt["B"]) if cnt else "", "n_C (s. XI-XII)": len(cnt["C"]) if cnt else "",
        "n_A (before s. IX)": len(cnt["A"]) if cnt else "",
        "n_manuscripts in your version (3 Dec)": num(old["n_manuscripts"]) if old else "",
        "changed since your version": "; ".join(change) if change else "unchanged",
        "how_matched": r["how_matched"],
        "your tm_correct_id": "" if not t else (t["tm_id"] or ("0" if t["decision"] == "no_tm_entry" else "")),
        "TM's note / our answer": (t or {}).get("note", ""),
        "serendip_url": r["serendip_url"],
    })
gone = [k for k in v1 if k not in {r["serendip_id"] for r in now} and k not in REKEYED.values()]
assert not gone, gone

pend = [r for r in tmrev.values() if r["applied"] == "yes" and r["in_tm_export_2026_10"] == "no"]
n_pend = len({r["tm_id"] for r in pend})
wb = openpyxl.Workbook()
ws = wb.active; ws.title = "Read me"
n_link_v1 = sum(1 for r in v1.values() if r["kind"] == "work")
n_link_now = sum(1 for r in now if r["kind"] == "work")
n_cnt = sum(1 for r in rows if "manuscripts " in r["changed since your version"])
text_sheet(ws, [
    "SERENDIP -> TRISMEGISTOS: REVIEW SHEET, UPDATED 8 DECEMBER 2026",
    "",
    "This is the review sheet you worked on (version of 3 December), regenerated from today's Serendip, with your answers applied.",
    "",
    "Sheet 'review': one row per TM link, as before, plus:",
    "  - n_B / n_C / n_A: distinct manuscripts per Munk Olsen class (B = s. IX-X, C = s. XI-XII, A = before s. IX, the CLA/LDAB overlap). A manuscript with notices in two classes counts in both.",
    "  - 'n_manuscripts in your version' and 'changed since your version': what moved since 3 December.",
    "  - 'your tm_correct_id' and 'TM's note / our answer': your input, carried over.",
    "",
    "Your corrections:",
    f"  - Work-level links: {n_link_v1} -> {n_link_now} of 283 works. Of your 56 new ids, 55 are applied; one is queried (see 'Questions').",
    "  - Disticha Catonis: the author is now 1933 (Pseudo-Marcus Porcius Cato); Breues sententiae -> 33230.",
    "  - The three zeros (Florilegia, Solinus' Norwegiana, the Celsus letter) stay unlinked, by TM's choice.",
    f"  - {n_pend} of your ids are newer than the TM export we work from (October 2026): their TM title and author are blank for now.",
    "",
    "Our own changes since 3 December (none of them touches an author or work link you reviewed):",
    "  - More sources: Munk Olsen's five Chroniques in the RHT (1991-2002) and Tome V (2020), each adding manuscripts and updates to known notices; Tome III.1's medieval libraries.",
    "  - Shelfmarks: every catalogue heading re-read with a better OCR model and checked against the printed page (c. 260 shelfmarks corrected), plus place-name fixes.",
    f"  - Hence new manuscript counts for {n_cnt} rows. Serendip now has 3,223 manuscripts and 4,632 notices (3 December: 3,005 and 4,280).",
    "  - LDAB books: 41 -> 44. Three A-class books Munk Olsen added in his later supplements, now matched through their CLA numbers: Berlin, Diez. B Sant. 66 and Paris, lat. 7530 (Tome V); Rome, Padri Maristi s.n. (Chroniques). The Spangenberg Vergil fragment now appears under its Marburg shelfmark.",
    "  - IIIF links (1,481 manuscripts) and other external ids: these do not touch TM.",
    "",
    "Counting by TM authorwork: several Munk Olsen works now share one authorwork (a preface or prologue goes with its work, e.g. Solinus' praefatio and prologus with the Collectanea, 361). In the witness export, count distinct manuscripts per tm_authorwork_id, not rows.",
    "",
    "The full export (witnesses with date and class, manuscripts, crosswalks) is at https://github.com/mikekestemont/serendip/tree/main/exports/trismegistos",
])
write_sheet(wb.create_sheet("review"), list(rows[0].keys()), rows,
            {"kind": 12, "serendip_id": 24, "author": 16, "serendip_label": 40, "tm_id": 8, "tm_label": 24,
             "tm_url": 36, "n_manuscripts": 9, "n_B (s. IX-X)": 8, "n_C (s. XI-XII)": 8, "n_A (before s. IX)": 8,
             "n_manuscripts in your version (3 Dec)": 11, "changed since your version": 46, "how_matched": 40,
             "your tm_correct_id": 10, "TM's note / our answer": 50, "serendip_url": 40},
            wrap_cols=("changed since your version", "TM's note / our answer", "serendip_label"))

# questions
pend = [r for r in tmrev.values() if r["applied"] == "yes" and r["in_tm_export_2026_10"] == "no"]
q = [
    {"#": 1, "about": "Dictys Cretensis, Prologus / Epistula (dict-prol, 4 mss)",
     "question": "You gave 21188, which in TM's October export is Censorinus, De accentibus (you also gave it to Censorinus' Fragmenta, where it fits). Did you mean Dictys' Ephemeris belli Troiani (5281), as for the Dares letter (2737), or a new record? We left it unlinked for now."},
    {"#": 2, "about": "Disticha Catonis (Cato Min.)",
     "question": "We moved the author to 1933 and kept 2486 for the Disticha and its prologue, as you left them. In TM's October export, 2486 'Distycha' is filed under Dionysius Cato (174), and 1933 has its own 21121 'Catonis disticha'. Should the Disticha and the prologue point to 21121 now?"},
    {"#": 3, "about": f"{n_pend} new authorwork ids",
     "question": "These ids are newer than the TM export we work from (October 2026): " + ", ".join(sorted({r['tm_id'] for r in pend}, key=int))
                 + ". Could you send a fresh authorwork export, or their titles and author ids, so that we can fill in TM title, author and dates? Until then their witness rows carry the authorwork id but no TM author id."},
    {"#": 4, "about": "Macrobius, Commentarii in Somnium Scipionis under Cicero (your question)",
     "question": "Answer: Munk Olsen does not catalogue Macrobius as an author. In the Cicero chapter he lists the ancient and medieval commentaries on Cicero (Macrobius on the Somnium, Favonius Eulogius, Grillius and Marius Victorinus on De inventione, Boethius on the Topica, Thierry of Chartres; Tome I, p. 100), and he records Macrobius' commentary only 'dans les manuscrits de Cicéron' (p. 118): in practice the Somnium Scipionis reached the Middle Ages with Macrobius' commentary, often copied at its head. The 113 manuscripts are therefore Macrobius witnesses that also carry the Somnium: not a census of the Commentarii, and nothing of the Saturnalia. In the export they carry TM 506 under Macrobius (540), separate from the Somnium itself (5597, 125 mss)."},
]
write_sheet(wb.create_sheet("Questions"), ["#", "about", "question"], q, {"#": 4, "about": 34, "question": 110}, wrap_cols=("about", "question"))
wb.move_sheet("Questions", offset=-1)
wb.save(f"{OUT}/serendip_tm_review_2026-12-08.xlsx")
print("review sheet:", len(rows), "rows;", collections.Counter(r["changed since your version"] == "unchanged" for r in rows))

# ---------------------------------------------------------------- 2. authors not covered
P12, P13 = "Munk Olsen, Tome I (1982), p. XII", "Munk Olsen, Tome I (1982), p. XIII"
CTC = "P. Beullens, comparison with the author list of the Catalogus Translationum et Commentariorum (email, 4 Dec. 2026)"
G1 = "1. named by Munk Olsen: late authors outside his frame"
G2 = "2. in a group of texts Munk Olsen excludes"
G3 = "3. further absentees (comparison with the CTC author list)"
G4 = "4. outside the frame, in Serendip only as a commentary"
G5 = "5. named as outside the frame in Barker-Benfield's review of Tome III.1"
BB = "B. C. Barker-Benfield, review of Tome III.1, The Classical Review 38 (1988), 371-375"
A = [  # group, author, tm ids (first = best match), source, note
    (G1, "Avienus (Rufius Festus Avienus)", ["141"], P12, "Aratea, Ora maritima, Descriptio orbis. Little or no tradition before the Renaissance (unverified). Not Avianus the fabulist (TM 5274), whom Munk Olsen does not name but who is also outside his frame."),
    (G1, "Ausonius", ["140"], P12, "tradition mostly humanist; a handful of pre-1200 witnesses (unverified)"),
    (G1, "Historia Augusta (Scriptores Historiae Augustae)", ["5058"], P12, "missing from our earlier list (now added to data/lacunae.csv)"),
    (G1, "Festus (most likely Rufius Festus, Breviarium)", ["821", "4833"], P12, "Munk Olsen names him between the Historia Augusta and Eutropius, among the late authors, so most likely the IVth-c. historian (821). Sex. Pompeius Festus, the IInd-c. lexicographer (4833), is out anyway as a grammatical text (group 2)."),
    (G1, "Eutropius", ["305"], P12, "travels with Paul the Deacon's Historia Romana and Landolfus Sagax"),
    (G1, "Calcidius", ["4912"], P12, "Timaeus translation and commentary; tradition centred on s. XI-XII (Waszink lists c. 150 mss)"),
    (G1, "Nonius Marcellus", ["4815"], P12, "TM dates him 250-325, on Munk Olsen's boundary; no modern census found"),
    (G1, "Marius Victorinus", ["556"], P12, "his commentary on Cicero's De inventione appears among the commentaries indexed in Munk Olsen's Cicero chapter (not tagged in Serendip); Ars grammatica"),
    (G1, "Vegetius", ["954"], P12, "Epitoma rei militaris (c. 220 unabridged mss, c. a dozen s. IX, unverified); Mulomedicina"),
    (G1, "Claudianus", ["189"], P12, ""),
    (G2, "Agrimensores (group)", ["4881", "2574", "4836", "5063", "5405"], P12, "Excluded as a group, even texts attributed to Censorinus, Caesar, Frontinus or Hyginus. Candidates in TM: Balbus, the two Hygini, Siculus Flaccus, Agennius Urbicus (see next column). Frontinus (322) is catalogued, but not for his surveying treatise."),
    (G2, "Legal texts (group)", [], P13, "excluded as a group; no authors named"),
    (G2, "Grammatical texts (group)", ["4833"], P13, "excluded as a group, except commentaries on the authors catalogued. Example: Sex. Pompeius Festus (4833); others for TM's sweep."),
    (G2, "Gargilius Martialis", ["327"], P13, "named among the medical texts left out"),
    (G2, "Antonius Musa", [], P13, "named among the medical texts left out (the De herba vettonica goes under his name). No author record in TM's October export."),
    (G2, "Pentadius", ["5602"], P13, "Anthologia Latina; left out unless carried as an accessory in manuscripts of the authors catalogued"),
    (G2, "Reposianus", ["6127"], P13, "Anthologia Latina; idem"),
    (G2, "Vespa", ["5692"], P13, "Anthologia Latina (Iudicium coci et pistoris); idem"),
    (G3, "Ammianus Marcellinus", ["47"], CTC, "Vat. lat. 1873 (Fulda, s. IX) and the Hersfeld fragments (Kassel); otherwise Renaissance copies"),
    (G3, "Caelius Aurelianus", ["167"], CTC, "text known mainly from XVIth-c. editions; one s. IX fragment (unverified)"),
    (G3, "Firmicus Maternus", ["5511"], CTC, "oldest witnesses s. XI (unverified)"),
    (G3, "Fronto", ["323"], CTC, "a single palimpsest (Ambrosiana + Vat. lat. 5750), so nothing in Munk Olsen's period"),
    (G3, "Rutilius Namatianus", ["823"], CTC, "only a fragment before the Renaissance (Torino F.IV.25) (unverified)"),
    (G3, "Silius Italicus", ["852"], CTC, "humanist tradition, from Poggio's lost codex of 1417"),
    (G3, "Donatus (grammarian)", ["261", "5281"], CTC, "huge and varied tradition of the Artes. In Serendip only as Terence's commentator. Tiberius Claudius Donatus (5281, Interpretationes Vergilianae) is a separate author."),
    (G3, "Sergius (grammarian)", ["832"], CTC, "no census found"),
    (G4, "Macrobius", ["540"], "Munk Olsen, Tome I (1982), pp. 100, 118; " + BB, "Not a Munk Olsen author. His Commentarii in Somnium Scipionis are catalogued under Cicero, only where they carry the Somnium (113 mss, TM 506); the Saturnalia are not covered. Barker-Benfield also names him among Lupus of Ferrieres' books missing from Munk Olsen's list (III.1, pp. 306-8)."),
    (G5, "Symmachus", ["893"], BB, "Named among Lupus of Ferrieres' surviving books that Munk Olsen's list of them leaves out (III.1, pp. 306-8). Late (s. IV ex.)."),
    (G5, "Martianus Capella", ["560"], BB, "Named, with Boethius, as falling outside Munk Olsen's definition of the classical (in the discussion of Welsh learning). Widely copied in s. IX-XII; census: C. Leonardi, Aevum 33-34 (1959-60) (unverified)."),
    (G5, "Boethius", ["164"], BB, "Named, with Martianus Capella, as falling outside Munk Olsen's definition of the classical. Late (s. VI in.). His commentaries on Cicero's Topica appear among the commentaries indexed in Munk Olsen's Cicero chapter (Tome I, p. 100), not tagged in Serendip."),
]
out = []
for grp, name, ids, src, note in A:
    group_row = name.endswith("(group)")
    if group_row:                      # a group: no single author, only candidates
        ids = [""] + ids
    best = AU.get(ids[0]) if ids and ids[0] else None
    y1 = int(best["author_y1"]) if best else None
    y2 = int(best["author_y2"]) if best else None
    pre = "" if best is None else ("yes" if y2 <= 300 else ("partly" if y1 < 300 else "no"))
    out.append({
        "group": grp, "author": name,
        "tm_author_id": int(ids[0]) if ids and ids[0] else "",
        "tm_name": best["author_name"] if best else "",
        "tm_dates": f"{y1} - {y2}" if best else "",
        "tm_url": f"https://www.trismegistos.org/author/{ids[0]}" if ids and ids[0] else "",
        "before AD 300 (TM dates)": pre,
        "other TM candidates": "; ".join(f"{i} {AU[i]['author_name']} ({AU[i]['author_y1']} - {AU[i]['author_y2']})" for i in ids[1:] if i in AU),
        "source": src, "note": note,
    })
hdr = list(out[0].keys())
with open(f"{OUT}/serendip_authors_not_covered.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=hdr, lineterminator="\n"); w.writeheader(); w.writerows(out)
wb = openpyxl.Workbook()
ws = wb.active; ws.title = "Read me"
text_sheet(ws, [
    "AUTHORS MUNK OLSEN LEAVES OUT: WHAT WE KNOW (8 DECEMBER 2026)",
    "",
    "Munk Olsen covers the pagan authors up to the accession of Constantine, early in the IVth c. (roughly those of the first three volumes of Schanz-Hosius); see Tome I, pp. XII-XIII. Christian authors are outside his frame by design and are not listed here.",
    "",
    "Sheet 'authors' gathers the absences we can document. Each row names its source:",
    "  1. late authors Munk Olsen names himself as regrettable absences (p. XII; his list ends with 'etc.');",
    "  2. groups of texts he excludes (pp. XII-XIII): agrimensores, legal, grammatical, some medical texts, short verse of the Anthologia Latina, with the authors he names;",
    "  3. further absentees found by comparing his chapters with the author list of the Catalogus Translationum et Commentariorum (Pieter Beullens);",
    "  4. Macrobius, who appears in Serendip only as Cicero's commentator;",
    "  5. late authors named in B. C. Barker-Benfield's review of Tome III.1 (The Classical Review 38, 1988). It gives no list of absentees; it contrasts Munk Olsen's 57 authors with the c. 250 author headings of Manitius (down to Aldhelm and Bede) and names a few authors in passing. Listed here are the late authors of secular works it names; the Christian writers it names (the Eusebius/Jerome Chronicle, Augustine, Isidore, Juvencus) are outside Munk Olsen's frame by design.",
    "",
    "TM author ids, names and dates come from TM's author export of October 2026. Where a name is ambiguous, the most likely author comes first and the others are listed. 'Before AD 300' is read off TM's dates: yes = ends by 300, partly = straddles 300, no = starts after 300.",
    "",
    "Not a census. The transmission notes come from our lacunae table and are partly unverified. The systematic sweep of TM's pre-300 Latin authors (group 2 especially: agrimensores, jurists, grammarians) is still to be done.",
])
write_sheet(wb.create_sheet("authors"), hdr, out,
            {"group": 30, "author": 32, "tm_author_id": 9, "tm_name": 26, "tm_dates": 11, "tm_url": 36,
             "before AD 300 (TM dates)": 10, "other TM candidates": 40, "source": 30, "note": 70},
            wrap_cols=("group", "author", "other TM candidates", "source", "note"))
wb.save(f"{OUT}/serendip_authors_not_covered.xlsx")
print("authors sheet:", len(out), "rows;", collections.Counter(r["before AD 300 (TM dates)"] for r in out))
