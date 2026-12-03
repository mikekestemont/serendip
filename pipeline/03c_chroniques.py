#!/usr/bin/env python3
"""
Stage 3c — Munk Olsen's five "Chroniques des manuscrits classiques latins
(IXe-XIIe siècles)" in the Revue d'histoire des textes (1991-2002).

Each chronicle first surveys recent work, then goes author by author
('CICERO.', or in small capitals 'Cicero'): a short bibliography, then
entries headed by a siglum exactly like the catalogue,

  [C. 700] ANGERS, Bibliothèque municipale, 195 (187).          <- no reference back
  [C. 24]  LEIDEN, …, Voss. lat. Q. 10 (I 16).                  <- Tome I, p. 16

  * a siglum not yet known (in Tomes I-II, III.2 or an earlier chronicle)
    -> a NEW notice, described in full;
  * a known siglum -> a SUPPLEMENT to that notice: new descriptions and
    facsimiles, a new date or origin, and changes of place:
      'Voir maintenant Roma, …, Vitt. Em. 1630 [C. 459.5].'   (now described under another notice)
      '[C. 336] MÜNCHEN, …, Clm 29222 (5 [anc. Clm 29222 …'   (the book has a new shelfmark)

The chronicles are read in order, so a notice new in Chronique II can be
supplemented by Chronique IV. The author heading is checked against the
reference back to Tome I/II ('(I 16)' -> the chapter printed on that page);
where the OCR lost a heading, that reference decides.

Writes pipeline/_raw/chroniques/{notices,supplements,qa}.json.
Run after 03b_addenda.py (needs stage 02 of every volume and the addenda).
"""
import difflib, json, os, re
import pymupdf
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
vols = SourceFileLoader("volumes", os.path.join(HERE, "volumes.py")).load_module()
seg = SourceFileLoader("seg", os.path.join(HERE, "02_segment.py")).load_module()
OUT = os.path.join(vols.RAW, "chroniques")

GREEK = str.maketrans("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧΠΙΙ", "ABEZHIKMNOPTYXIII")

# author headings, normalised (upper case, U written V) -> chapter abbreviation
HEADS = {
    "APICIVS": "Apic.", "APVLEIVS": "Apul.", "CAESAR": "Caes.", "CALPVRNIVSFLACCVS": "Calp. Flacc.",
    "CALPVRNIVSSICVLVS": "Calp. Sic.", "CATO": "Cato", "CATOMAIOR": "Cato", "CATOMINOR": "Cato Min.",
    "CATVLLVS": "Catull.", "CELSVS": "Cels.", "CENSORINVS": "Cens.", "CICERO": "Cic.",
    "COLVMELLA": "Colum.", "CVRTIVS": "Curt.", "DARES": "Dares", "DICTYS": "Dict.", "FLORVS": "Flor.",
    "FRONTINVS": "Frontin.", "GELLIVS": "Gell.", "GERMANICVS": "Germ.", "GRATTIVS": "Gratt.",
    "HOMERVS": "Homer.", "HOMERVSLATINVS": "Homer.", "HORATIVS": "Hor.", "HYGINVS": "Hyg.",
    "IVSTINVS": "Iustin.", "IVVENALIS": "Iuv.", "LIVIVS": "Liv.", "LVCANVS": "Lucan.",
    "LVCRETIVS": "Lucr.", "MANILIVS": "Manil.", "MARTIALIS": "Mart.", "MELA": "Mela",
    "NEMESIANVS": "Nemes.", "NEPOS": "Nep.", "OVIDIVS": "Ov.", "PERSIVS": "Pers.",
    "PETRONIVS": "Petron.", "PHAEDRVS": "Phaedr.", "PLAVTVS": "Plaut.", "PLINIVS": "Plin.",
    "PLINIVSMAIOR": "Plin.", "PLINIVSMINOR": "Plin. Min.", "PROPERTIVS": "Prop.",
    "PVBLILIVS": "Publil.", "PVBLILIVSSYRVS": "Publil.", "QVINTILIANVS": "Quint.",
    "SALLVSTIVS": "Sall.", "SENECA": "Sen.", "SERENVSSAMMONICVS": "Ser. Samm.",
    "QVINTVSSERENVSSAMMONICVS": "Ser. Samm.", "SOLINVS": "Sol.", "STATIVS": "Stat.",
    "SVETONIVS": "Suet.", "TACITVS": "Tac.", "TERENTIVS": "Ter.", "TIBVLLVS": "Tib.",
    "VALERIVSFLACCVS": "Val. Fl.", "VALERIVSMAXIMVS": "Val. Max.", "VARRO": "Varro",
    "VERGILIVS": "Verg.", "VITRVVIVS": "Vitr.", "FLORILEGIA": "Floril.",
}
# section headings that end the author part (or precede it)
STOP = ("ESSAIS DE PLUME", "PROBATIONES PENNAE", "ADDENDA", "INDEX", "TABLE")
RE_RUNHEAD = re.compile(r"^(\d{1,3}|[BΒ]\.\s?MUNK OLSEN|BIRGER MUNK OLSEN|MANUSC\w+ CLASSIQUES LATINS|"
                        r"CHRONIQUE DES MANUSCRITS CLASSIQUES LATINS)$")
# reference back to the volumes on the heading line: '(I 16)', '(II 256, III2 5, Chron. I 43)'
RE_BACKREF = re.compile(r"\((I{1,2}|1{1,2})\s?(\d{1,3})(?=[\s,).:-])")
RE_RANGE_HEAD = re.compile(
    r"^\s*\[\s*([ABC])\s*([ce])?\s*\.\s*(\d+(?:\.\d+)?)\s*[-–]\s*(?:[ABC]\s*[ce]?\s*\.\s*)?(\d+(?:\.\d+)?)\s*\]")


def head_key(s):
    return re.sub(r"[^A-Z]", "", s.translate(GREEK).upper().replace("U", "V"))


def author_head(s):
    """'CICERO.' / 'Cicero' / 'IWENALIS' (OCR) -> chapter abbr, else None."""
    t = s.strip().translate(GREEK)
    if not re.fullmatch(r"[A-Za-zÀ-ÿ .]{3,32}\.?", t) or re.search(r"\b(?:et|de|des|la|le)\b", t):
        return None
    if not (t.isupper() or re.fullmatch(r"(?:[A-Z][a-z]+\s?){1,4}\.?", t)):
        return None
    k = head_key(t)
    if k in HEADS:
        return HEADS[k]
    best = difflib.get_close_matches(k, HEADS, n=1, cutoff=0.82)
    return HEADS[best[0]] if best else None


def chapter_at():
    """(tome, printed page) -> chapter abbr, from the tables of contents."""
    spans = []
    for v, cfg in vols.VOLUMES.items():
        for ab, pg in cfg["toc_start"].items():
            spans.append((v, pg, ab))
    spans.sort(key=lambda x: (x[0], x[1]))

    def f(tome, page):
        cand = [ab for v, pg, ab in spans if v == tome and pg <= page]
        return cand[-1] if cand else None
    return f


def printed_page(page_text, prev):
    for s in page_text.splitlines()[:3]:
        if re.fullmatch(r"\s*\d{1,3}\s*", s):
            return int(s)
    return prev + 1 if prev else None


def segment(cfg):
    doc = pymupdf.open(cfg["pdf"])
    entries, author, started, pp, block = [], None, False, None, 0
    cur = None

    def close():
        nonlocal cur
        if cur:
            cur["text"] = cur["text"].strip()
            entries.append(cur)
            cur = None

    for p in range(1, len(doc)):             # page 0 is Persée's cover sheet
        txt = doc[p].get_text()
        pp = printed_page(txt, pp)
        for ln in txt.splitlines():
            s = ln.strip()
            if not s or RE_RUNHEAD.match(s.translate(GREEK)):
                continue
            if re.match(r"^LES (MANUSCRITS|AUTEURS) CLASSIQUES", s):
                started = True
                continue
            a = author_head(s)
            if a and (started or a in ("Apic.", "Apul.")):
                close()
                started, author, block = True, a, block + 1
                continue
            if not started:
                continue
            if any(s.upper().startswith(x) for x in STOP) and s.upper() == s:
                close(); author = None
                continue
            # a bullet marks an entry too ('• [C. 15.7] HANNOVER, ...'), mostly new manuscripts
            bullet = bool(re.match(r"^\s*[•·●▪]\s*(?=\[)", ln.translate(GREEK)))
            ln_n = re.sub(r"^\s*[•·●▪]\s*(?=\[)", "", ln.translate(GREEK))
            sg = seg.match_siglum(ln_n)
            mr = RE_RANGE_HEAD.match(ln_n)
            if mr and not sg:
                sg = (mr.group(1), bool(mr.group(2)), mr.group(3), None)
            if sg and author:
                close()
                letter, comm, num, end = sg
                sig = f"{letter}{'c' if comm else ''}. {num}"
                head = ln_n if end is None else f"[{sig}] " + ln_n[end:]
                cur = {"source_volume": cfg["id"], "section": "chronique",
                       "author_abbr": author, "author_head": author,
                       "letter": letter, "is_commentary": comm, "number": num, "siglum": sig,
                       "ref": f"{author} {sig}", "printed_page": pp, "pdf_index": p, "block": block,
                       "text": head.strip() + "\n"}
                if bullet:
                    cur["bullet"] = True
                if mr:
                    cur["range_to"] = mr.group(4)
            elif cur:
                cur["text"] += s + "\n"
    close()
    return entries


def city_word(t):
    m = re.search(r"\]\s*([A-ZÀ-ÝØ][A-ZÀ-ÝØ'’\- ]{2,})", t.splitlines()[0])
    return re.sub(r"[^A-Z]", "", m.group(1).upper())[:5] if m else ""


def head_line(t):
    """The heading of an entry, joined over a line break inside its parenthesis."""
    ls = t.splitlines()
    h = ls[0]
    if h.count("(") > h.count(")") and len(ls) > 1:
        h += " " + ls[1]
    return h


def _city(t):
    m = re.search(r"\]\s*([A-ZÀ-ÝØ][A-ZÀ-ÝØ'’\-) ]{2,}?)\s*[,.(]", t.splitlines()[0])
    c = re.sub(r"[^A-Z]", "", (m.group(1) if m else "").upper().replace("Y", "V"))
    # a city renamed between the volumes is not a move (Leningrad -> Sankt Peterburg, 1991)
    return {"SANKTPETERBURG": "LENINGRAD", "STPETERSBURG": "LENINGRAD"}.get(c, c)


def _core(t):
    """Digits of the shelfmark proper: no element (-II), no old signature, no reference back."""
    h = re.sub(r"^\s*\[[^\]]*\]\s*", "", t.splitlines()[0])
    h = re.split(r"\s?[({α]|\sai\s|\s\[|-\[|\s\+\s|\s-f\s|\s?-\|-\s?", h)[0]
    h = h.split(",")[-1]
    h = re.sub(r"\s*-\s*(?:[IVXLHl1]+|FDG|REL)\b.*$", "", h)
    return re.sub(r"\D", "", h)


def same_place(a, b):
    """Is the heading of chronicle entry b the same shelfmark as notice a, OCR apart?"""
    ca, cb = _city(a), _city(b)
    if ca and cb and difflib.SequenceMatcher(None, ca, cb).ratio() < 0.7:
        return False
    da, db = _core(a), _core(b)
    if not (da and db) or da == db or da.startswith(db) or db.startswith(da) \
            or da.endswith(db) or db.endswith(da):
        return True
    # one misread digit (29204 / 20204), or the same numbers in another order ('39 (S. 42)' / 'S. 42 (39)')
    if len(da) == len(db) and sum(x != y for x, y in zip(da, db)) <= 1:
        return True
    return sorted(re.sub(r"\D", "", re.sub(r"^\s*\[[^\]]*\]\s*", "", a.splitlines()[0]).split(",")[-1])) == \
        sorted(re.sub(r"\D", "", re.split(r"\s\((?=[IVX1l]{1,3}\s?\d|Chron)", re.sub(r"^\s*\[[^\]]*\]\s*", "", b.splitlines()[0]))[0].split(",")[-1]))


def main():
    os.makedirs(OUT, exist_ok=True)
    chap_vol = {ab: v for ab, _n, v, _i in vols.all_chapters()}
    meta = {}
    base = {}
    for v in vols.ORDER:
        for n in json.load(open(os.path.join(vols.raw_dir(v), "notices.json"), encoding="utf-8")):
            base[n["ref"]] = n
        for c in json.load(open(os.path.join(vols.raw_dir(v), "chapters.json"), encoding="utf-8")):
            meta[c["abbr"]] = c
    add = os.path.join(vols.RAW, "addenda", "notices.json")
    if os.path.exists(add):
        for n in json.load(open(add, encoding="utf-8")):
            base.setdefault(n["ref"], n)
    at = chapter_at()

    new, supp, qa = [], {}, {"by_chronicle": {}, "author_fixed": [], "letter_swaps": [],
                             "moved": [], "unplaced": []}
    for cfg in vols.CHRONIQUES:
        if not os.path.exists(cfg["pdf"]):
            continue
        entries = segment(cfg)
        # expand '[C. 114-C. 115]' joint entries
        ex = []
        for e in entries:
            if e.get("range_to") and re.fullmatch(r"\d+", e["number"]) and re.fullmatch(r"\d+", e["range_to"]):
                cls = e["letter"] + ("c" if e["is_commentary"] else "")
                for k in range(int(e["number"]), int(e["range_to"]) + 1):
                    ex.append({**e, "number": str(k), "siglum": f"{cls}. {k}",
                               "ref": f"{e['author_abbr']} {cls}. {k}", "joint": True})
            else:
                ex.append(e)
        n_new = n_supp = 0
        by_sig = {}
        for r in base:
            by_sig.setdefault(r.split(" ", 1)[0] if False else r[r.rfind(" ", 0, r.rfind(" ")) + 1:], []).append(r)
        override, last_num = {}, {}
        pending = []            # entries of this chronicle, in order, with their decision
        for e in ex:
            h = head_line(e["text"])
            cls = e["letter"] + ("c" if e["is_commentary"] else "")
            sig = f"{cls}. {e['number']}"
            blk = e["block"]
            if blk in override:          # a heading the OCR lost, found from an earlier entry
                e["author_abbr"], e["ref"] = override[blk], f"{override[blk]} {sig}"
            # a drop in numbering inside one heading's block also marks a lost heading
            try:
                num = float(e["number"])
            except ValueError:
                num = None
            dropped = num is not None and blk in last_num and num + 20 < last_num[blk]
            if num is not None:
                last_num[blk] = num
            mb = RE_BACKREF.search(h)
            back_ab = None
            if mb:
                back_ab = at({"1": "I", "11": "II"}.get(mb.group(1), mb.group(1)), int(mb.group(2)))
            decision = None
            # '(I 516 [Cc. 9])': Munk Olsen re-numbers a known notice -- it is that notice
            mf = re.search(r"\((?:I{1,2}|1{1,2}|III2|Chron\.?\s*[IVXl1]+)\s?\d[^\[\)]*\[\s*([ABC])\s*([ce])?\s*\.\s*(\d+(?:\.\d+)?)\s*\]", h)
            former = f"{e['author_abbr']} {mf.group(1)}{'c' if mf.group(2) else ''}. {mf.group(3)}" if mf else None

            def printed_near(r):
                b = base.get(r)
                return bool(mb and b and b.get("printed_page") and abs(b["printed_page"] - int(mb.group(2))) <= 2)
            if e["ref"] in base and same_place(base[e["ref"]]["text"], e["text"]):
                decision = ("supp", e["ref"])
            elif former and former in base and former != e["ref"]:
                decision = ("moved" if not same_place(base[former]["text"], e["text"]) else "supp", former)
                e["resiglum"] = e["siglum"]
                qa.setdefault("resiglum", []).append((cfg["id"], former, e["ref"]))
            else:
                # the same siglum, city and shelfmark under any author (a lost heading)
                cands = [r for r in by_sig.get(sig, []) if same_place(base[r]["text"], e["text"])]
                if len(cands) > 1 and back_ab:
                    cands = [r for r in cands if r.startswith(back_ab + " ")] or cands
                if len(cands) == 1:
                    decision = ("supp", cands[0])
                    ab = cands[0][:-len(sig) - 1]
                    if ab != e["author_abbr"]:
                        qa["author_fixed"].append((cfg["id"], e["ref"], cands[0]))
                        override[blk] = ab
                        # earlier entries of this block since the last drop in numbering were that author's too
                        for q in reversed(pending):
                            if q[0]["block"] != blk or q[2]:
                                break
                            if q[1][0] == "new":
                                q[0]["author_abbr"] = ab
                                q[0]["ref"] = f"{ab} {q[0]['siglum']}"
                        e["author_abbr"], e["ref"] = ab, cands[0]
                else:
                    # B and C share one number series: a letter the OCR swapped
                    other = {"B": "C", "C": "B"}.get(e["letter"])
                    alt = f"{e['author_abbr']} {other}{'c' if e['is_commentary'] else ''}. {e['number']}" if other else None
                    # a misprinted or misread number ('A. 3' for A. 4): another notice of
                    # the author, on the very page the entry refers back to, with this shelfmark
                    tome = {"1": "I", "11": "II"}.get(mb.group(1), mb.group(1)) if mb else None
                    near = [r for r, b in base.items() if mb and r != e["ref"]
                            and r.startswith(e["author_abbr"] + " ") and b.get("volume") == tome
                            and (b.get("source_volume") or tome) == tome
                            and abs((b.get("printed_page") or -9) - int(mb.group(2))) <= 1
                            and same_place(b["text"], e["text"]) and _city(b["text"])[:4] == _city(e["text"])[:4]]
                    if len(near) == 1:
                        qa.setdefault("number_swaps", []).append((cfg["id"], e["ref"], near[0]))
                        e["siglum_as_printed"], e["ref"] = e["siglum"], near[0]
                        decision = ("supp", near[0])
                    elif alt in base and (same_place(base[alt]["text"], e["text"])
                                        or (_city(base[alt]["text"])[:4] == _city(e["text"])[:4] and printed_near(alt))):
                        qa["letter_swaps"].append((cfg["id"], e["ref"], alt))
                        e["siglum_as_printed"], e["ref"] = e["siglum"], alt
                        decision = ("supp", alt)
                    elif e.get("bullet") and e["ref"] in base and not mb:
                        # a bulleted entry is a new manuscript; a siglum already taken
                        # elsewhere means its author heading was lost: leave it for review
                        decision = ("unplaced", None)
                    elif e["ref"] in base and (back_ab == e["author_abbr"]
                                               or (back_ab is None and blk not in override and not dropped)):
                        decision = ("moved", e["ref"])     # same siglum, same chapter page: the book moved
                    elif e["ref"] in base or (mb and not back_ab):
                        decision = ("unplaced", None)      # a known siglum elsewhere: heading lost, cannot tell
                    else:
                        decision = ("new", None)
            pending.append((e, decision, dropped))
        for e, (kind, ref), _d in pending:
            if kind in ("supp", "moved"):
                s_ = {k: e[k] for k in ("source_volume", "section", "printed_page", "pdf_index", "text")}
                if e.get("resiglum"):
                    s_["resiglum"] = e["resiglum"]
                if kind == "moved":
                    s_["now_at"] = re.split(r"\s?[({]\s?(?=[IVX1l]{1,3}P?\s?\d|III2|IIP|Chron|anc|olim)|\sα\s|\sai\s",
                                            re.sub(r"^\s*\[[^\]]*\]\s*", "", head_line(e["text"])))[0].strip(" .,") \
                        .replace("Schtfyen", "Schøyen").replace("PhiUipps", "Phillipps")
                    qa["moved"].append((cfg["id"], ref, base[ref]["text"].splitlines()[0][:70], s_["now_at"]))
                supp.setdefault(ref, []).append(s_)
                n_supp += 1
            elif kind == "unplaced" or e["author_abbr"] not in meta:
                qa["unplaced"].append((cfg["id"], e["ref"], e["text"].splitlines()[0][:90]))
            else:
                c = meta[e["author_abbr"]]
                n = {**e, "volume": chap_vol.get(e["author_abbr"]), "author_name": c.get("name", e["author_abbr"]),
                     "author_idx": c.get("idx"), "roman": c.get("roman")}
                new.append(n)
                base[e["ref"]] = n                    # later chronicles may supplement it
                n_new += 1
        qa["by_chronicle"][cfg["id"]] = {"entries": len(ex), "new": n_new, "supplements": n_supp}
        print(f"[{cfg['id']}] {len(ex)} entries -> {n_new} new notices, {n_supp} supplements")

    json.dump(new, open(os.path.join(OUT, "notices.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(supp, open(os.path.join(OUT, "supplements.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    qa.update(n_new=len(new), n_supplemented=len(supp), n_supplements=sum(len(v) for v in supp.values()))
    json.dump(qa, open(os.path.join(OUT, "qa.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"chronicles: {len(new)} new notices, {qa['n_supplements']} supplements to {len(supp)} notices; "
          f"{len(qa['author_fixed'])} headings corrected from the reference back, "
          f"{len(qa['letter_swaps'])} letter swaps, {len(qa.get('number_swaps', []))} number misreadings, {len(qa['moved'])} new shelfmarks")


if __name__ == "__main__":
    main()
