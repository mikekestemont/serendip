#!/usr/bin/env python3
"""
Stage 3e — Munk Olsen's Chronique VII (Revue d'histoire des textes n.s. XIX, 2024,
pp. 123-186), the supplement to Tome V.

Same model as 3c/3d: an entry under a known siglum supplements that notice; an
entry marked '*' is a new notice. It is LATER than Tome V, so it is matched against
Tomes I-II + III.2 + Chroniques I-V + Tome V, and 04_parse loads it last.

The PDF is born digital: sigla and headings are read as printed, and every
heading carries its references back ('(I, p. 4 ; III2, p. 3 ; V, p. 27-28)').
So nothing is guessed here: an entry whose star and siglum disagree with the
corpus is held in qa['unplaced'].

Only the 'Catalogue' blocks are read; the bibliographies, the 'Incipit et explicit'
lists and everything from 'BIBLIOGRAPHIE B' on are not. The 'Bibliothèques
médiévales' after it (pp. 174-185) were read by hand: literature and new descriptions
of inventories already recorded, with no new sigla and no classical entries.

Writes pipeline/_raw/chronique7/{notices,supplements,qa}.json
"""
import os, re, json
from importlib.machinery import SourceFileLoader
import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, f):
    return SourceFileLoader(name, os.path.join(HERE, f)).load_module()


vols = _load("volumes", "volumes.py")
chr_ = _load("chr3c", "03c_chroniques.py")
CFG = vols.CHRONIQUE7
OUT = os.path.join(vols.RAW, "chronique7")

# the section heads, in the order of the article (small capitals: V for U)
HEADS = [("Apicivs", "Apic."), ("Apvleivs", "Apul."), ("Caesar", "Caes."), ("Cato Minor", "Cato Min."),
         ("Censorinvs", "Cens."), ("Cicero", "Cic."), ("Cvrtivs", "Curt."), ("Dares", "Dares"),
         ("Dictys Cretensis", "Dict."), ("Florvs", "Flor."), ("Frontinvs", "Frontin."), ("Gellivs", "Gell."),
         ("Germanicvs", "Germ."), ("Grattivs", "Gratt."), ("Homervs latinvs", "Homer."), ("Horativs", "Hor."),
         ("Hyginvs", "Hyg."), ("Ivstinvs", "Iustin."), ("Ivvenalis", "Iuv."), ("Livivs", "Liv."),
         ("Lvcanvs", "Lucan."), ("Lvcretivs", "Lucr."), ("Martialis", "Mart."), ("Mela", "Mela"),
         ("Ovidivs", "Ov."), ("Persivs", "Pers."), ("Petronivs", "Petron."), ("Plavtvs", "Plaut."),
         ("Plinivs", "Plin."), ("Plinivs Minor", "Plin. Min."), ("Propertivs", "Prop."),
         ("Qvintilianvs", "Quint."), ("Sallvstivs", "Sall."), ("Seneca", "Sen."), ("Solinvs", "Sol."),
         ("Stativs", "Stat."), ("Svetonivs", "Suet."), ("Tacitvs", "Tac."), ("Terentivs", "Ter."),
         ("Valerivs Maximvs", "Val. Max."), ("Vergilivs", "Verg."), ("Vitrvvivs", "Vitr."),
         ("Florilegia", "Floril.")]
SECTIONS = {"Bibliographie": "bibl", "Incipit et explicit": "incipit", "Catalogue": "catalogue"}
RE_RUNHEAD = re.compile(r"^(?:birger munk olsen|chronique des manuscrits classiques latins – vii|\d{3})$")
RE_ENTRY = re.compile(r"^(\*?)\[([ABC])(c?)\. ?(\d+(?:\.\d+)?)\] (.+)$")
RE_SUBHEAD = re.compile(r"^(?:Première|Troisième|Quatrième|Cinquième) décade$")
RE_BACK = re.compile(r"\((?:I{1,2}|III2|V)\b[^)]*\bp\. ?\d")
# a heading line that ends in an abbreviation goes on in the next line
RE_OPEN = re.compile(r"(?:\b(?:Aug|Gud|Reg|sin|lat|Fragm|Sign|Nr)\.|[,+–-])$")
# a siglum Munk Olsen had already given to another book: the earlier notice keeps the reference
TWICE = {"Liv. C. 27.5": "Liv. C. 27.5 bis"}        # Nancy in III.2, p. 90; Napoli here
# a shelfmark the book did not have before ('Fragm. s.c.' in I, Chron. III and V)
NOW_AT = {"Cic. B. 92": "CHUR, Bischöfliches Archiv, Fragm. 41.7"}


def clean(s):
    s = re.sub(r"[\u00a0\u2000-\u200a\u202f\t]", " ", s).replace("ϕ", "φ")
    return re.sub(r" +", " ", s).strip()


def segment():
    lines = []
    for p, page in enumerate(pymupdf.open(CFG["pdf"])):
        pl = [x for x in (clean(l) for l in page.get_text().splitlines()) if x]
        # running head and page number: the first two lines of a page
        while pl and RE_RUNHEAD.match(pl[0]):
            pl.pop(0)
        lines += [(s, p) for s in pl]
    names = [h for h, _ in HEADS]
    entries, pos, sec, cur, head_open = [], -1, None, None, False
    for i, (s, p) in enumerate(lines):
        if s == CFG["stop_head"]:
            break
        nxt = lines[i + 1][0] if i + 1 < len(lines) else ""
        if s in names and nxt in SECTIONS:
            if names.index(s) <= pos:
                raise SystemExit(f"author head out of order: {s}")
            pos, sec, cur = names.index(s), None, None
            continue
        if s in SECTIONS:
            sec, cur = SECTIONS[s], None
            continue
        if sec != "catalogue" or RE_SUBHEAD.match(s):
            continue
        m = RE_ENTRY.match(s)
        if m:
            sig = f"{m[2]}{m[3]}. {m[4]}"
            ab = HEADS[pos][1]
            cur = {"source_volume": CFG["id"], "section": "chronique", "author_abbr": ab,
                   "letter": m[2], "is_commentary": bool(m[3]), "number": m[4], "siglum": sig,
                   "ref": f"{ab} {sig}", "printed_page": p + CFG["page_offset"], "pdf_index": p,
                   "star": bool(m[1]), "lines": [f"[{sig}] {m[5]}"]}
            entries.append(cur)
            head_open = True
        elif cur:
            h = cur["lines"][0]
            # the heading runs to its closing full stop, over as many lines as it needs
            if head_open and (h.count("(") > h.count(")") or RE_OPEN.search(h) or not h.endswith(".")):
                cur["lines"][0] = h + ("" if h.endswith("-") else " ") + s
            else:
                head_open = False
                # '¶II, s. xii2.' -> '¶II. S. xii2.': the form the date parser reads
                s = re.sub(r"^(¶[IVX]+)[.,] [Ss]\.", r"\1. S.", s)
                # 'S.t. – (f. 2v : « Explicit prologus », 5.1)': a rubric further on, not the title
                s = re.sub(r"(?<=S\.t\. – )\([^()]*\)", lambda m: m[0].replace("«", "‘").replace("»", "’"), s)
                cur["lines"].append(s)
    for e in entries:
        e["text"] = "\n".join(e.pop("lines"))
    return entries


def main():
    os.makedirs(OUT, exist_ok=True)
    if not os.path.exists(CFG["pdf"]):
        for f in ("notices", "supplements", "qa"):      # never leave a stale run behind
            if os.path.exists(os.path.join(OUT, f + ".json")):
                os.remove(os.path.join(OUT, f + ".json"))
        print(f"[{CFG['label']}] PDF not found, skipping:", CFG["pdf"])
        return
    base, meta = {}, {}
    chap_vol = {ab: v for ab, _n, v, _i in vols.all_chapters()}
    for v in vols.ORDER:
        for n in json.load(open(os.path.join(vols.raw_dir(v), "notices.json"), encoding="utf-8")):
            base[n["ref"]] = n
        for c in json.load(open(os.path.join(vols.raw_dir(v), "chapters.json"), encoding="utf-8")):
            meta[c["abbr"]] = c
    for sub in ("addenda", "chroniques", "tome5"):
        f = os.path.join(vols.RAW, sub, "notices.json")
        if os.path.exists(f):
            for n in json.load(open(f, encoding="utf-8")):
                base.setdefault(n["ref"], n)

    new, supp, qa = [], {}, {"unplaced": [], "heading_differs": [], "siglum_twice": [], "new": []}
    entries = segment()
    for e in entries:
        head = e["text"].splitlines()[0]
        star = e.pop("star")
        if star:
            if e["ref"] in TWICE:
                qa["siglum_twice"].append((e["ref"], head))
                e["ref"] = TWICE[e["ref"]]
            if e["ref"] in base or e["author_abbr"] not in meta:
                qa["unplaced"].append((e["ref"], head))
                continue
            c = meta[e["author_abbr"]]
            n = {**e, "volume": chap_vol[e["author_abbr"]], "author_name": c.get("name", e["author_abbr"]),
                 "author_idx": c.get("idx"), "roman": c.get("roman")}
            new.append(n)
            base[e["ref"]] = n
            qa["new"].append((e["ref"], head))
            continue
        b = base.get(e["ref"])
        if not b or not RE_BACK.search(head):
            qa["unplaced"].append((e["ref"], head))
            continue
        if not chr_.same_place(b["text"], e["text"]):
            # same siglum, another wording of the shelfmark: listed for reading
            qa["heading_differs"].append((e["ref"], head, b["text"].splitlines()[0][:90]))
        s_ = {f: e[f] for f in ("source_volume", "section", "printed_page", "pdf_index", "text")}
        if e["ref"] in NOW_AT:
            if NOW_AT[e["ref"]] not in head:
                raise SystemExit(f"NOW_AT does not match the page: {head}")
            s_["now_at"] = NOW_AT[e["ref"]]
        supp.setdefault(e["ref"], []).append(s_)

    qa.update(n_entries=len(entries), n_new=len(new), n_supplements=sum(map(len, supp.values())))
    for f, d in (("notices", new), ("supplements", supp), ("qa", qa)):
        json.dump(d, open(os.path.join(OUT, f + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[{CFG['label']}] {len(entries)} entries -> {len(new)} new notices, {qa['n_supplements']} updates; "
          f"{len(qa['heading_differs'])} headings worded differently, {len(qa['unplaced'])} unplaced")


if __name__ == "__main__":
    main()
