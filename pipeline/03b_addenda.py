#!/usr/bin/env python3
"""
Stage 3b — Segment the Addenda et corrigenda of Tome III.2 (1989).

For each catalogue chapter of Tomes I-II, Munk Olsen's III.2 repeats the
chapter heading ('CHAPITRE VII (t. I, p. 61-86)') and, under 'CATALOGUE.',
lists entries headed by a siglum exactly like the main catalogue:

  * a siglum NOT in Tomes I-II  -> a NEW notice (a manuscript or fragment found
    after publication, almost always numbered between two existing notices:
    '[C. 58.5]'), described in full;
  * a siglum already in Tomes I-II -> a SUPPLEMENT to that notice (new
    descriptions, facsimiles, a corrected date or origin, a new location).

The 'Addenda novissima' (pdf 199-201) repeats the pattern under bare author
heads ('CATO MINOR.'). Only the CATALOGUE blocks are read: the bibliography
and incipit blocks carry tokens such as '(C. 3)' that are not notices.

Chapters are bound by their printed page range in Tome I/II (matched against
the table of contents), which survives OCR damage to the roman numeral.

Writes pipeline/_raw/addenda/{notices,supplements,qa}.json.
Needs stage 02 to have run for every volume (to know the existing sigla).
"""
import os, re, json
import pymupdf
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
vols = SourceFileLoader("volumes", os.path.join(HERE, "volumes.py")).load_module()
seg = SourceFileLoader("seg", os.path.join(HERE, "02_segment.py")).load_module()
CFG = vols.ADDENDA
OUT = os.path.join(vols.RAW, "addenda")

RE_CHAP = re.compile(r"^\s*CHAPITRE\b.*?\(\s*t\.\s*(I{1,2})\s*,\s*p\.\s*(\d+)")
# section heads are upper case and alone on their line ("CATALOGUE1." carries
# a footnote mark); a case-insensitive match would fire on "Catalogue général…"
# or "Bibliographie…" lines inside a notice.
RE_SECTION = re.compile(r"^\s*(BIBLIOGRAPHIE SOMMAIRE|INCIPIT ET EXPLICIT|CATALOGUE)\d?\s*[.:]?\s*$")
# a bare author head in the Addenda novissima: 'CATO MINOR.' / 'IWENALIS.'
NOVISSIMA_HEADS = {
    "CATOMINOR": "Cato Min.", "DARES": "Dares", "HORATIVS": "Hor.",
    "IVVENALIS": "Iuv.", "IWENALIS": "Iuv.", "MARTIALIS": "Mart.",
    "MARTIALS": "Mart.", "OVIDIVS": "Ov.", "PERSIVS": "Pers.",
    "PLINIVS": "Plin.", "SALLVSTIVS": "Sall.", "SENECA": "Sen.",
    "TERENTIVS": "Ter.", "TERENTIYS": "Ter.", "VERGILIVS": "Verg.",
    "YERGILIYS": "Verg.", "YERGILIVS": "Verg.",
}
NOVISSIMA_END = "BIBLIOTHÈQUES MÉDIÉVALES"
# one entry for consecutive notices of one book: '[C. 114-C. 115] MÜNCHEN, …'
RE_RANGE_HEAD = re.compile(
    r"^\s*\[\s*([ABC])\s*(c)?\s*\.\s*(\d+)\s*[-–]\s*(?:[ABC]\s*c?\s*\.\s*)?(\d+)\s*\]")
# a heading whose closing bracket was read as '1': '[B. 631 PARIS, …' (B. 63)
RE_OPEN_HEAD = re.compile(
    r"^\s*\[\s*([ABC])\s*(c)?\s*\.\s*(\d+)\s+(?=[A-ZÀ-ÝØ][A-ZÀ-ÝØ'’\- ]{2,}\s*[,.(])")


def head_key(ln):
    return re.sub(r"[^A-Z]", "", ln.upper())


def strip_head(lines):
    """Drop the running head: page number, 'ADDENDA ET CORRIGENDA' /
    'ADDENDA NOVISSIMA', and the author running title ('CICERO — CVRTIVS')."""
    out, k = [], 0
    while k < len(lines) and k < 4:
        s = lines[k].strip()
        if (re.fullmatch(r"[\dIVXLC ]{1,6}", s) and s) or not s \
                or s.upper().startswith("ADDENDA") or s.upper().startswith("TOME ") \
                or (s.upper() == s and len(s) <= 34 and not s.endswith(".")
                    and not RE_CHAP.match(s) and not RE_SECTION.match(s)
                    and "[" not in s and not any(c.isdigit() for c in s)):
            k += 1
            continue
        break
    return lines[k:]


def printed_page(doc, p):
    for s in doc[p].get_text().splitlines()[:3]:
        if re.fullmatch(r"\s*\d{1,3}\s*", s):
            return int(s)
    return p - CFG["page_offset"]


def chapter_by_page():
    """(tome, printed start page) -> chapter abbr, from the TOCs."""
    m = {}
    for v, cfg in vols.VOLUMES.items():
        for ab, pg in cfg["toc_start"].items():
            m[(v, pg)] = ab
    return m


def segment():
    doc = pymupdf.open(CFG["pdf"])
    by_page = chapter_by_page()
    chap_vol = {ab: v for ab, _n, v, _i in vols.all_chapters()}
    entries, unbound = [], []
    cur = None                    # the open entry
    author, in_cat, section = None, False, "addenda"

    def close():
        nonlocal cur
        if cur:
            cur["text"] = cur["text"].strip()
            entries.append(cur)
            cur = None

    pages = list(range(CFG["catalogue_pdf"][0], CFG["catalogue_pdf"][1] + 1)) + \
        list(range(CFG["novissima_pdf"][0], CFG["novissima_pdf"][1] + 1))
    for p in pages:
        lines = strip_head(doc[p].get_text().splitlines())
        pp = printed_page(doc, p)
        for ln in lines:
            s = ln.strip()
            if p >= CFG["novissima_pdf"][0]:
                if section != "novissima":
                    # the novissima begin mid-page, after the III.1 addenda
                    if s.upper().startswith("ADDENDA NOVISSIMA"):
                        close(); section, author, in_cat = "novissima", None, False
                    continue
                if s.upper().startswith(NOVISSIMA_END):
                    close(); author = None; in_cat = False
                    break
                hk = head_key(s)
                if s.endswith(".") and s.upper() == s and hk in NOVISSIMA_HEADS:
                    close(); author, in_cat = NOVISSIMA_HEADS[hk], True
                    continue
                if s.upper().startswith("CATALOGUE"):
                    continue
            else:
                mc = RE_CHAP.match(s)
                if mc:
                    close()
                    tome, start = mc.group(1), int(mc.group(2))
                    author = by_page.get((tome, start))
                    # ch. lix, the Essais de plume (t. II, p. 879-), is not ingested
                    if not author and not (tome == "II" and start >= 879):
                        unbound.append(s)
                    in_cat = False
                    continue
                msec = RE_SECTION.match(s)
                if msec:
                    close()
                    in_cat = msec.group(1).upper() == "CATALOGUE"
                    continue
            if not (author and in_cat):
                continue
            sg = seg.match_siglum(ln)
            mr = RE_RANGE_HEAD.match(ln) or RE_OPEN_HEAD.match(ln)
            if not sg and mr:
                # '[C. 114-C. 115] MÜNCHEN, … Clm 15961-I & -II.' — one entry
                # for consecutive notices of one book (expanded in main());
                # '[B. 631 PARIS' — the closing bracket read as '1'
                letter, comm = mr.group(1), bool(mr.group(2))
                num = mr.group(3)
                last = mr.group(4) if mr.re is RE_RANGE_HEAD else None
                sg = (letter, comm, num, None)
            if sg:
                letter, comm, num, end = sg
                close()
                sig = f"{letter}{'c' if comm else ''}. {num}"
                head = ln if end is None else f"[{sig}] " + ln[end:]
                cur = {
                    "source_volume": "III.2", "section": section,
                    "volume": chap_vol.get(author), "author_abbr": author,
                    "letter": letter, "is_commentary": comm, "number": num,
                    "siglum": sig, "ref": f"{author} {sig}",
                    "printed_page": pp, "pdf_index": p,
                    "text": head.strip() + "\n",
                }
                if not mr or sg[3] is not None:
                    pass
                elif mr.re is RE_RANGE_HEAD:
                    cur["range_to"] = last
                else:
                    cur["open_bracket"] = True
                mr = None
            elif cur:
                cur["text"] += ln.strip() + "\n"
    close()
    return entries, unbound


def main():
    os.makedirs(OUT, exist_ok=True)
    entries, unbound = segment()

    # the existing Tome I/II notices, by ref
    base = {}
    for v in vols.ORDER:
        for n in json.load(open(os.path.join(vols.raw_dir(v), "notices.json"),
                                encoding="utf-8")):
            base[n["ref"]] = n
    meta = {}
    for v in vols.ORDER:
        for c in json.load(open(os.path.join(vols.raw_dir(v), "chapters.json"),
                                encoding="utf-8")):
            meta[c["abbr"]] = c

    def city_word(t):
        m = re.search(r"\]\s*([A-ZÀ-ÝØ][A-ZÀ-ÝØ'’\- ]{2,})", t.splitlines()[0])
        return re.sub(r"[^A-Z]", "", m.group(1).upper())[:5] if m else ""

    # expand joint entries; repair '[B. 631' (bracket read as 1)
    expanded = []
    for e in entries:
        if e.get("open_bracket") and e["ref"] not in base and e["number"].endswith("1"):
            fix = f"{e['author_abbr']} {e['siglum'][:-1]}"
            if fix in base:
                e["siglum_as_printed"] = e["siglum"]
                e["number"], e["siglum"], e["ref"] = e["number"][:-1], e["siglum"][:-1], fix
        if e.get("range_to"):
            cls = e["letter"] + ("c" if e["is_commentary"] else "")
            for k in range(int(e["number"]), int(e["range_to"]) + 1):
                r = f"{e['author_abbr']} {cls}. {k}"
                if r in base:
                    expanded.append({**e, "number": str(k), "siglum": f"{cls}. {k}",
                                     "ref": r, "joint": True})
            continue
        expanded.append(e)
    entries = expanded

    # B and C share one number series, so 'C. 135' in III.2 and 'B. 135' in
    # Tome II (same city) are one notice whose letter one of the two OCR'd
    # differently; bind the supplement to the existing notice.
    letter_swaps = []
    for e in entries:
        if e["ref"] in base:
            continue
        other = {"B": "C", "C": "B"}.get(e["letter"])
        if not other:
            continue
        alt = f"{e['author_abbr']} {other}{'c' if e['is_commentary'] else ''}. {e['number']}"
        if alt in base and city_word(base[alt]["text"]) == city_word(e["text"]):
            letter_swaps.append((e["ref"], alt))
            e["siglum_as_printed"] = e["siglum"]
            e["ref"] = alt

    # an Addenda novissima entry under a number unknown elsewhere, but naming
    # the same shelfmark as a notice of the same author, supplements that
    # notice ('[C. 212.5] TARAZONA, … 64' for Sen. C. 215.5); fragments
    # without a number ('Fragm. s. c.') are never matched this way
    def head_shelf(t):
        return re.sub(r"[^a-z0-9]", "", re.sub(r"^\S*\s*[^\]]*\]", "", t.splitlines()[0]).lower())
    by_shelf = {}
    for r, n in base.items():
        by_shelf.setdefault((n["author_abbr"], head_shelf(n["text"])), r)
    for e in entries:
        if e["section"] != "novissima":
            by_shelf.setdefault((e["author_abbr"], head_shelf(e["text"])), e["ref"])
    shelf_matched = []
    for e in entries:
        k = (e["author_abbr"], head_shelf(e["text"]))
        if e["section"] == "novissima" and e["ref"] not in base \
                and k in by_shelf and by_shelf[k] != e["ref"] and re.search(r"\d", k[1]):
            shelf_matched.append((e["ref"], by_shelf[k]))
            e["siglum_as_printed"] = e["siglum"]
            e["ref"] = by_shelf[k]

    new, supp = [], {}
    new_refs = set()
    for e in entries:
        if e["ref"] in base or e["ref"] in new_refs:
            # a supplement (to a Tome I/II notice, or a novissima note on an
            # addenda notice)
            supp.setdefault(e["ref"], []).append({
                k: e[k] for k in ("source_volume", "section", "printed_page",
                                  "pdf_index", "text")})
            continue
        c = meta.get(e["author_abbr"], {})
        n = {**e, "author_name": c.get("name", e["author_abbr"]),
             "author_idx": c.get("idx"), "roman": c.get("roman")}
        new.append(n)
        new_refs.add(e["ref"])

    json.dump(new, open(os.path.join(OUT, "notices.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump(supp, open(os.path.join(OUT, "supplements.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    qa = {"n_entries": len(entries), "n_new": len(new),
          "n_supplemented": len(supp),
          "n_supplements": sum(len(v) for v in supp.values()),
          "letter_swaps": letter_swaps,
          "shelf_matched": shelf_matched,
          "unbound_chapters": unbound}
    json.dump(qa, open(os.path.join(OUT, "qa.json"), "w"), indent=1)
    print(f"[{CFG['label']}] addenda: {len(entries)} catalogue entries -> "
          f"{len(new)} new notices, {qa['n_supplements']} supplements to "
          f"{len(supp)} existing notices")
    if unbound:
        print("  UNBOUND chapter heads:", unbound)


if __name__ == "__main__":
    main()
