"""Per-volume configuration of the Munk Olsen catalogue.

Stages 01-03 run once per volume and write to pipeline/_raw/<vol>/ ;
stage 04 concatenates the volumes into one stream, so from there on every
notice carries a `volume` field and a GLOBAL chapter index (Tome II's first
chapter, Livy, is chapter xxvi = author_idx 25). Notice refs ("Liv. B. 1")
are unique across volumes because Munk Olsen's author abbreviations are.

The PDFs live in pipeline/_raw/ (gitignored; copyrighted, never committed).
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "_raw")

VOLUMES = {
    "I": {
        "label": "Tome I",
        "year": 1982,
        "pdf": os.path.join(RAW, "munk-olsen-tome1.pdf"),
        "persee": "https://www.persee.fr/doc/dirht_0073-8212_1982_cat_26_1",
        "title": ("L'étude des auteurs classiques latins aux XIe et XIIe siècles, "
                  "Tome I: Catalogue des manuscrits classiques latins copiés du "
                  "IXe au XIIe siècle. Apicius–Juvenal"),
        "chapter_offset": 0,          # chapters i-xxv
        "body_end_pdf": 622,          # last page is the printer's colophon
        "printed_page_max": 700,
        # (abbr, full name) in printed order; bound to the detected chapter
        # openings by ordinal.
        "chapters": [
            ("Apic.", "Apicius"),
            ("Apul.", "Apuleius Madaurensis"),
            ("Caes.", "C. Iulius Caesar"),
            ("Calp. Flacc.", "Calpurnius Flaccus"),
            ("Calp. Sic.", "T. Calpurnius Siculus"),
            ("Cato", "M. Porcius Cato"),
            ("Cato Min.", "Dionysius Cato"),
            ("Catull.", "C. Valerius Catullus"),
            ("Cels.", "A. Cornelius Celsus"),
            ("Cens.", "Censorinus"),
            ("Cic.", "M. Tullius Cicero"),
            ("Colum.", "L. Iunius Moderatus Columella"),
            ("Curt.", "Quintus Curtius Rufus"),
            ("Dares", "Dares Phrygius"),
            ("Dict.", "Dictys Cretensis"),
            ("Flor.", "Annius Florus"),
            ("Frontin.", "Sex. Iulius Frontinus"),
            ("Gell.", "Aulus Gellius"),
            ("Germ.", "Germanicus Caesar"),
            ("Gratt.", "Grattius"),
            ("Homer.", "Homerus Latinus"),
            ("Hor.", "Q. Horatius Flaccus"),
            ("Hyg.", "Hyginus"),
            ("Iustin.", "M. Iunianius Iustinus"),
            ("Iuv.", "D. Iunius Iuuenalis"),
        ],
        # printed start page of each chapter (Table des matières, pp. vii-viii)
        "toc_start": {
            "Apic.": 3, "Apul.": 5, "Caes.": 35, "Calp. Flacc.": 53,
            "Calp. Sic.": 55, "Cato": 57, "Cato Min.": 61, "Catull.": 87,
            "Cels.": 89, "Cens.": 95, "Cic.": 99, "Colum.": 351, "Curt.": 355,
            "Dares": 363, "Dict.": 379, "Flor.": 383, "Frontin.": 389,
            "Gell.": 395, "Germ.": 403, "Gratt.": 411, "Homer.": 413,
            "Hor.": 421, "Hyg.": 523, "Iustin.": 537, "Iuv.": 553,
        },
    },
    "II": {
        "label": "Tome II",
        "year": 1985,
        "pdf": os.path.join(RAW, "munk-olsen-tome2.pdf"),
        "persee": "https://www.persee.fr/doc/dirht_0073-8212_1985_cat_26_2",
        "title": ("L'étude des auteurs classiques latins aux XIe et XIIe siècles, "
                  "Tome II: Catalogue des manuscrits classiques latins copiés du "
                  "IXe au XIIe siècle. Livius–Vitruvius, Florilèges, Essais de plume"),
        "chapter_offset": 25,         # chapters xxvi-lviii (+ lix, not segmented)
        # Ch. lix 'Essais de plume' (pen trials, pdf 889-) has no bracketed
        # sigla; it and the table of contents are kept out of the notice stream.
        "body_end_pdf": 889,
        "printed_page_max": 900,
        "chapters": [
            ("Liv.", "Titus Liuius"),
            ("Lucan.", "M. Annaeus Lucanus"),
            ("Lucr.", "T. Lucretius Carus"),
            ("Manil.", "M. Manilius"),
            ("Mart.", "M. Valerius Martialis"),
            ("Mela", "Pomponius Mela"),
            ("Nemes.", "M. Aurelius Olympius Nemesianus"),
            ("Nep.", "Cornelius Nepos"),
            ("Ov.", "P. Ouidius Naso"),
            ("Pers.", "A. Persius Flaccus"),
            ("Petron.", "Petronius Arbiter"),
            ("Phaedr.", "Phaedrus"),
            ("Plaut.", "T. Maccius Plautus"),
            ("Plin.", "C. Plinius Secundus"),
            ("Plin. Min.", "C. Plinius Caecilius Secundus"),
            ("Prop.", "Sex. Propertius"),
            ("Publil.", "Publilius Syrus"),
            ("Quint.", "M. Fabius Quintilianus"),
            ("Sall.", "C. Sallustius Crispus"),
            ("Sen.", "L. Annaeus Seneca"),
            ("Ser. Samm.", "Quintus Serenus Sammonicus"),
            ("Sol.", "C. Iulius Solinus"),
            ("Stat.", "P. Papinius Statius"),
            ("Suet.", "C. Suetonius Tranquillus"),
            ("Tac.", "Cornelius Tacitus"),
            ("Ter.", "P. Terentius Afer"),
            ("Tib.", "Albius Tibullus"),
            ("Val. Fl.", "C. Valerius Flaccus Setinus Balbus"),
            ("Val. Max.", "Valerius Maximus"),
            ("Varro", "M. Terentius Varro"),
            ("Verg.", "P. Vergilius Maro"),
            ("Vitr.", "M. Vitruuius Pollio"),
            ("Floril.", "Florilèges"),
        ],
        # printed start page of each chapter (Table des matières, p. 886)
        "toc_start": {
            "Liv.": 1, "Lucan.": 17, "Lucr.": 85, "Manil.": 91, "Mart.": 93,
            "Mela": 105, "Nemes.": 107, "Nep.": 109, "Ov.": 111, "Pers.": 183,
            "Petron.": 221, "Phaedr.": 227, "Plaut.": 229, "Plin.": 243,
            "Plin. Min.": 275, "Prop.": 281, "Publil.": 283, "Quint.": 289,
            "Sall.": 307, "Sen.": 365, "Ser. Samm.": 475, "Sol.": 485,
            "Stat.": 521, "Suet.": 569, "Tac.": 579, "Ter.": 583, "Tib.": 655,
            "Val. Fl.": 657, "Val. Max.": 659, "Varro": 669, "Verg.": 673,
            "Vitr.": 827, "Floril.": 837,
        },
    },
}

# Tome III, 2e partie (1989): the Addenda et corrigenda to the catalogue of
# Tomes I-II (about 200 new manuscripts, plus supplements to existing notices)
# and the 'Addenda novissima'. Its notices belong to the Tome I/II chapters;
# III.2 is recorded as their SOURCE volume (citation, Persée link, page).
ADDENDA = {
    "label": "Tome III.2",
    "year": 1989,
    "pdf": os.path.join(RAW, "munk-olsen-tome3-2-addenda.pdf"),
    "persee": "https://www.persee.fr/doc/dirht_0073-8212_1989_cat_26_32",
    "title": ("L'étude des auteurs classiques latins aux XIe et XIIe siècles, "
              "Tome III, 2e partie: Addenda et corrigenda – Tables"),
    "catalogue_pdf": (12, 166),     # Addenda et corrigenda to ch. i-lviii (lix, the
                                    # Essais de plume, ends pdf 166; not ingested)
    "novissima_pdf": (199, 201),    # Addenda novissima (catalogue part)
    "page_offset": 9,               # printed page = pdf index - 9
}


# Munk Olsen's "Chronique des manuscrits classiques latins (IXe-XIIe siècles)",
# I-V, in the Revue d'histoire des textes (1991-2002): new manuscripts found
# after Tome III.2, and updates to known ones (new locations, descriptions).
# Like III.2, a chronicle is recorded as the SOURCE of the notices it adds.
CHRONIQUES = [
    {"id": f"Chron. {r}", "n": k + 1, "year": y, "rht": t,
     "label": f"Chronique {r}", "pdf": os.path.join(RAW, f"munk-olsen-chronique-{k + 1}.pdf"),
     "persee": f"https://www.persee.fr/doc/{doc}",
     # Persée anchors a journal page by issue, not article: <issue>_T<n>_<page:04d>_0000
     "anchor": f"{doc.rsplit('_', 1)[0]}_T{tn}",
     "journal": f"Revue d'histoire des textes {t} ({y})",
     "title": f"Chronique des manuscrits classiques latins (IXe-XIIe siècles), {r}"}
    for k, (r, y, t, doc, tn) in enumerate([
        ("I", 1991, 21, "rht_0373-6075_1991_num_21_1991_1353", 2),
        ("II", 1994, 24, "rht_0373-6075_1994_num_24_1994_1406", 2),
        ("III", 1997, 27, "rht_0373-6075_1997_num_27_1997_1452", 1),
        ("IV", 2000, 30, "rht_0373-6075_2001_num_30_2000_1492", 1),
        ("V", 2002, 32, "rht_0373-6075_2003_num_32_2002_1526", 1)])]


# Tome V (2020): "Études et découvertes de 1987 à 2017" (Documents, études et
# répertoires de l'IRHT, 90; CNRS Éditions). A 30-year update that incorporates
# the data of the six Chroniques (1991-2007) and corrects them. Its FIRST PART
# is a catalogue built exactly like Tomes I-II (58 author sections Apicius-
# Vitruvius + Florilèges + Essais de plume): 250+ new manuscripts and fragments,
# plus supplements (new descriptions, datings, origins, moves) to known notices.
# Like III.2 and the Chroniques, Tome V is recorded as the SOURCE of what it
# adds. Only Part 1 (catalogue) is ingested here; Parts 2-4 (medieval libraries,
# lost/found books, addenda to Tomes IV) and the Planches are not.
#
# Kept OUT of VOLUMES/ORDER on purpose: stages 01-03 and the toc_start loops run
# only over the catalogue tomes I-II; Tome V has its own stage (03d_tome5.py).
TOME5 = {
    "id": "V",
    "label": "Tome V",
    "year": 2020,
    "pdf": os.path.join(RAW, "munk-olsen-tome5.pdf"),
    # the readable monograph document (the bare .../cat_90_1 is only the issue's
    # contents page); the page anchor uses the issue id, verified in the Persée
    # reader to land on the printed page (e.g. _0047_ -> p. 47, [B. 66] Vatican)
    "persee": "https://www.persee.fr/doc/dirht_0073-8212_2020_cat_90_1_1266",
    # Persée anchors each page as <issue>_T1_<page:04d>_0000 (the Chroniques pattern)
    "anchor": "dirht_0073-8212_2020_cat_90_1_T1",
    # the plates are a separate, unpaginated Persée document ("Planches hors-texte")
    "planches": "https://www.persee.fr/doc/dirht_0073-8212_2020_cat_90_1_1267",
    "title": ("L'étude des auteurs classiques latins aux XIe et XIIe siècles, "
              "Tome V: Études et découvertes de 1987 à 2017"),
    # Part 1 = Catalogue: ch. I (general bibliography A, printed 15-26, no
    # notices) then ch. II (the catalogue, printed 27-345). Part 2 (medieval
    # libraries) opens printed 347. printed page = pdf_index + 2.
    "catalogue_pdf": (24, 344),         # generous span; section gating does the rest
    "part2_head": "LES CLASSIQUES DANS LES BIBLIOTH",   # start of Part 2: stop here
}


# Chronique VII (RHT n.s. XIX, 2024, pp. 123-186): the supplement to Tome V, which
# had absorbed Chroniques I-VI. It is LATER than Tome V, so it is not in CHRONIQUES
# above (read before Tome V) but has its own stage (03e_chronique7.py), run and
# loaded last. A born-digital Brepols PDF without a Persee cover sheet; it is not on
# Persee, so it is cited by DOI, without a page anchor.
CHRONIQUE7 = {
    "id": "Chron. VII",
    "label": "Chronique VII",
    "year": 2024,
    "pdf": os.path.join(RAW, "munk-olsen-chronique-7.pdf"),
    "url": "https://doi.org/10.1484/J.RHT.5.137112",
    "host": "Brepols",
    "journal": "Revue d'histoire des textes n.s. 19 (2024)",
    "title": "Chronique des manuscrits classiques latins antérieurs au XIIIe siècle, VII",
    "page_offset": 123,                 # printed page = pdf_index + 123
    "stop_head": "BIBLIOGRAPHIE B",     # the catalogue ends here
}


# volumes ingested, in catalogue order (SERENDIP_VOLUMES=I limits a test run)
ORDER = [v for v in os.environ.get("SERENDIP_VOLUMES", "I,II").split(",") if v]


def raw_dir(vol):
    d = os.path.join(RAW, f"t{ORDER.index(vol) + 1}")
    os.makedirs(d, exist_ok=True)
    return d


def vol_arg(argv):
    """Volume id from argv[1] ('I' / 'II' / '1' / '2'); defaults to 'I'."""
    v = (argv[1] if len(argv) > 1 else "I").upper()
    return {"1": "I", "2": "II"}.get(v, v)


def all_chapters():
    """[(abbr, name, volume, global_idx)] across the ingested volumes."""
    out = []
    for v in ORDER:
        cfg = VOLUMES[v]
        for k, (ab, nm) in enumerate(cfg["chapters"]):
            out.append((ab, nm, v, cfg["chapter_offset"] + k))
    return out
