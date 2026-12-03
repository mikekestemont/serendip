#!/usr/bin/env python3
"""
Stage 3a — Parse the chapter openings into structured metadata:

  - work abbreviations:   abbr -> {title, incipit_no}
  - subsections:          roman label, title, siglum ranges, printed pages

Writes pipeline/_raw/chapter_meta.json keyed by author abbr.

These power precise work-level browsing (each notice's number falls inside a
subsection's siglum range) and the expansion of content abbreviations.
"""
import os, re, json, sys
import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
from importlib.machinery import SourceFileLoader
vols = SourceFileLoader("volumes", os.path.join(HERE, "volumes.py")).load_module()
# chapter-heading abbreviations of every volume (to skip the heading lines)
HEAD_ABBRS = tuple(a.upper().rstrip(".") for a, _nm, _v, _i in vols.all_chapters())

# Range tokens inside a subsection parenthetical: "C. 1-C. 592 ; Ac. 1, Ce. 1-Cc. 42"
RE_RANGE = re.compile(r"\b([ABCc]{1,2})\s*\.?\s*(\d+(?:\.\d+)?)")
# Incipit marker: a real '#', or its OCR garblings that all begin with '4'
# (4£, 4}:, 4fc, 4t, 4Ë, 4h, 4505 ...) followed by the number.
RE_INCNO = re.compile(r"(?:#|4[^\s\d]{0,3})\s*(\d+\s*[a-z]?)")
RE_SUBSEC = re.compile(
    r"^([IVX]+)\s*([ab])?\s*\.\s*(.+?)\(([^)]*?[ABCc]\.?\s*\d[^)]*?)\)\s*:?\s*"
    r"p?\.?\s*([\dxiv/\-–,\s.]*?)\.?\s*$")
# a work abbreviation line: short token (any case, dots/spaces) + ':' + title
RE_WORKLINE = re.compile(r"^([A-Za-zà-ÿ][\w .'’]{0,14}?)\s*:\s*(.+)$")
RE_SUBLABEL = re.compile(r"^[IVX]+\s*[ab]?\s*\.")


SECTION_HEADS = ("BIBLIOGRAPHIE", "INCIPIT", "MANUSCRITS", "EDITIONS",
                 "ÉDITIONS", "MANUELS", "CATALOGUE")
# Tome II puts the range on the work line under a bare subsection label:
#   'I. Première décade.'  /  'hist. I : Ab urbe ... (nos B. 1-C. 21 ; # 1) : p. 4-10.'
RE_BARELABEL = re.compile(r"^([IVX]+)\s*([ab])?\s*\.\s*([^()]{1,60}?)\.?\s*$")
RE_WORKRANGE = re.compile(
    r"\(\s*n[o°0]s?\s*([^)#]*?[ABC]c?\.?\s*\d[^)#]*?)\s*[;)]"
    r"(?:[^)]*\))?\s*:?\s*p\.\s*([\dxiv/\-–,\s.]+?)\.?\s*$")


def clean_ranges(raw):
    """'nos B. 55-B. 59 ; # 7' / '# 1 ; C. 1' -> 'B. 55-B. 59' / 'C. 1'
    (drop the 'nos' label and the incipit number)."""
    parts = [p.strip() for p in raw.split(";")]
    parts = [re.sub(r"^n[o°0]s?\.?\s+", "", p) for p in parts
             if p and not re.match(r"^(?:#|4[^\s\d]{0,3})\s*\d", p)]
    return " ; ".join(parts).strip()


def logical_lines(text):
    """Merge OCR-wrapped physical lines into logical lines. A new logical line
    begins at a subsection label (roman + '.') or a work-abbreviation token
    (<=14-char token + ':'); everything else is a continuation."""
    out = []
    for raw in text.splitlines():
        ln = raw.strip()
        if not ln:
            continue
        starts = (bool(RE_SUBLABEL.match(ln)) or bool(RE_WORKLINE.match(ln))
                  or ln.upper().startswith(SECTION_HEADS))
        if starts or not out:
            out.append(ln)
        else:
            out[-1] += " " + ln
    return out


def clean_title(rest):
    """Return (title, incipit_no). The incipit number sits in a parenthetical
    carrying '#'/'4…' + digits; remove any such parenthetical from the title."""
    minc = RE_INCNO.search(rest)
    inc = minc.group(1).strip().replace(" ", "") if minc else None
    # drop any parenthetical group that contains a '#' or a digit (the marker)
    title = re.split(r"\s*\([^)]*(?:#|\d)[^)]*\)", rest)[0].strip(" .;,")
    if not title:
        title = RE_INCNO.sub("", rest).strip(" .;,()")
    return title, inc


def parse_chapter_opening(text):
    works, subs = {}, []
    pending = None          # a bare Tome II subsection label awaiting its range
    for ln in logical_lines(text):
        up = ln.upper()
        if up.startswith("CHAPITRE") or ":" in ln[:6] and up.startswith(
                HEAD_ABBRS) or (":" in ln and up == ln):
            continue  # skip the chapter heading lines themselves
        if up.startswith(SECTION_HEADS):
            break
        mbare = RE_BARELABEL.match(ln)
        if mbare and not RE_SUBSEC.match(ln):
            pending = mbare
            continue
        msub = RE_SUBSEC.match(ln)
        if msub:
            label = msub.group(1) + (msub.group(2) or "")
            ranges = [(m.group(1), m.group(2))
                      for m in RE_RANGE.finditer(msub.group(4))]
            subs.append({
                "label": label,
                "title": msub.group(3).strip().strip(":«».,- "),
                "ranges_raw": clean_ranges(msub.group(4)),
                "ranges": ranges,
                "pages": msub.group(5).strip(),
            })
            continue
        mw = RE_WORKLINE.match(ln)
        mr = RE_WORKRANGE.search(ln) if mw else None
        if mw and mr and pending:
            subs.append({
                "label": pending.group(1) + (pending.group(2) or ""),
                "title": pending.group(3).strip().strip(":«».,- "),
                "ranges_raw": clean_ranges(mr.group(1)),
                "ranges": [(m.group(1), m.group(2))
                           for m in RE_RANGE.finditer(mr.group(1))],
                "pages": mr.group(2).strip(),
            })
            pending = None
        if mw:
            abbr = mw.group(1).strip()
            title, inc = clean_title(mw.group(2).strip())
            has_marker = ("#" in mw.group(2)) or bool(RE_INCNO.search(mw.group(2)))
            # accept if it carries an incipit marker, or looks like a short
            # Latin work title (starts uppercase, reasonably short)
            looks_work = title[:1].isupper() and 1 < len(title) <= 70
            if abbr and (has_marker or looks_work):
                works[abbr] = {"title": title, "incipit_no": inc}
    return works, subs


def main():
    vol = vols.vol_arg(sys.argv)
    cfg = vols.VOLUMES[vol]
    RAW = vols.raw_dir(vol)
    with open(os.path.join(RAW, "chapters.json"), encoding="utf-8") as fh:
        chapters = json.load(fh)   # abbr/name/roman/idx bound by stage 2
    doc = pymupdf.open(cfg["pdf"])

    meta = {}
    for k, c in enumerate(chapters):
        start = c["pdf_index"]
        # a chapter opening may span 1-2 pages before the first notice
        end = chapters[k + 1]["pdf_index"] if k + 1 < len(chapters) else start + 3
        text = "".join(doc[p].get_text() for p in range(start, min(start + 3, end)))
        works, subs = parse_chapter_opening(text)
        meta[c["abbr"]] = {
            "abbr": c["abbr"],
            "name": c["name"],
            "roman": c["roman"],
            "volume": vol,
            "pdf_index": start,
            "works": works,
            "subsections": subs,
        }

    with open(os.path.join(RAW, "chapter_meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=1)

    print(f"[{cfg['label']}] chapter metadata parsed:")
    for ab, m in meta.items():
        print(f"  {ab:12s} works={len(m['works']):3d} subsections={len(m['subsections'])}")
    first = next(iter(meta))
    print(f"\nsample — {first} works / subsections:")
    for a, w in list(meta[first]["works"].items())[:12]:
        print(f"    {a:10s} -> {w['title']!r}  # {w['incipit_no']}")
    for s in meta[first]["subsections"]:
        print(f"    {s['label']}: {s['title'][:40]!r} ranges={s['ranges']} p.{s['pages']}")


if __name__ == "__main__":
    main()
