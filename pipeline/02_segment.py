#!/usr/bin/env python3
"""
Stage 2 — Segment the catalogue body into individual manuscript notices.

Reads pipeline/_raw/pages.json (stage 1) and produces
pipeline/_raw/notices.json : one record per bracketed siglum notice, with

  - author_abbr   : chapter author abbreviation (e.g. "Cic.", "Hor.")
  - author_name   : full author name from the chapter heading
  - chapter_roman : chapter number (roman, as printed)
  - letter        : A | B | C                (date class of the siglum)
  - is_commentary : True for the lowercase-c series (Ac/Bc/Cc)
  - number        : the running number within the chapter (float-safe string)
  - siglum        : canonical "<letter>[c]. <number>"  e.g. "C. 137", "Cc. 42"
  - ref           : citable id "<author_abbr> <siglum>"  e.g. "Cic. C. 137"
  - printed_page  : printed page where the notice starts
  - pdf_index     : pdf page where the notice starts
  - text          : verbatim notice text (running heads/page numbers stripped)

Also emits pipeline/_raw/chapters.json and a completeness report.

Usage:  python3 -I 02_segment.py I      # or II
"""
import os, re, json, sys

HERE = os.path.dirname(os.path.abspath(__file__))
from importlib.machinery import SourceFileLoader
vols = SourceFileLoader("volumes", os.path.join(HERE, "volumes.py")).load_module()

# ---- siglum token that STARTS a notice: must be bracketed -------------------
# e.g. [B. 39] [C. 137] [Ac. 1] [Cc. 42] [C. 61.5] [A. 1]
RE_SIGLUM = re.compile(r"\[\s*([ABC])\s*(c)?\s*\.\s*(\d+(?:\.\d+)?)\s*\]")

# OCR-damaged notice starts: '[Ce. 11]' (Cc.), '[G. 21]' (C.), 'fC. 118]',
# '(C. 527]', '[C. 16J', '[B. Ill]' (111), '[C, 458]'. Because such a loose
# token also looks like a bibliography reference '(B. 10).', it only counts
# at line start AND when followed by an upper-case CITY (the shelfmark line).
_CITY = r"(?=(?:[’']s-)?[A-ZÀ-ÝØ0-9'’][A-ZÀ-ÝØ0-9'’\- ]{2,}\s*[,.(])"
_NUM = r"([\dlIO]+(?:[.,]\s?[\dlIO]+)?)(J?)\s*[\])|}J]\s*"
RE_SIGLUM_LOOSE = re.compile(
    r"^\s*(?:[\[f(|{£T]|t|I(?=C))?\s*([ABCG])\s*([ce])?\s*[.,]?\s*" + _NUM + _CITY)
# '[C' read as 'te' / 'tc': 'te. 251] VATICAN, ...'
RE_SIGLUM_TE = re.compile(r"^\s*t[ec]\s*[.,]\s*" + _NUM + _CITY)


def match_siglum(ln):
    """-> (letter, is_commentary, number, end) for a notice-start line, else
    None. `end` is where an OCR-damaged (loose) token stops, so the caller can
    rewrite it to the canonical '[C. 16]' form; None for a clean token."""
    m = RE_SIGLUM.match(ln.strip()[:16]) or (
        RE_SIGLUM.search(ln) if ln.strip().startswith("[") else None)
    if m:
        return m.group(1), bool(m.group(2)), m.group(3), None
    m = RE_SIGLUM_LOOSE.match(ln)
    if m:
        letter, comm, raw, j = m.groups()
    else:
        m = RE_SIGLUM_TE.match(ln)
        if not m:
            return None
        letter, comm, (raw, j) = "C", None, m.groups()
    letter = "C" if letter == "G" else letter
    num = re.sub(r"\s", "", raw).replace(",", ".")
    num = num.translate(str.maketrans("lIO", "110"))
    if j:                       # '[B. 16J]' : the J before the bracket is a 1
        num += "1"
    return letter, bool(comm), num, m.end()

RE_CHAPITRE = re.compile(r"^\s*CHAPITRE\b", re.I)
# chapter heading line "CIC. : M. TVLLIVS CICERO" / "APIC. : APICIVS."
RE_CHAPHEAD = re.compile(r"^\s*([A-Z][A-Za-z.]*(?:\s+[A-Z][A-Za-z.]*){0,2})\s*:\s*(.+?)\s*$")

ROMAN = {"i":1,"ii":2,"iii":3,"iv":4,"v":5,"vi":6,"vii":7,"viii":8,"ix":9,"x":10,
         "xi":11,"xii":12,"xiii":13,"xiv":14,"xv":15,"xvi":16,"xvii":17,"xviii":18,
         "xix":19,"xx":20,"xxi":21,"xxii":22,"xxiii":23,"xxiv":24,"xxv":25}

def strip_running_head(text):
    """Remove the first line(s) that are the page number / CATALOGUE head."""
    lines = text.splitlines()
    out = []
    skip = True
    for i, ln in enumerate(lines):
        s = ln.strip()
        if skip and i < 4:
            if re.fullmatch(r"\d{1,4}", s):
                continue
            if s.upper().startswith("CATALOGUE"):
                continue
            # a lone author running head (all caps, few words) on a verso page
            if s and s.upper() == s and len(s) <= 24 and not RE_SIGLUM.search(s) \
               and not any(ch.isdigit() for ch in s):
                continue
        skip = False
        out.append(ln)
    return "\n".join(out)


def detect_chapters(pages):
    """Find each chapter opening -> (printed_page, pdf_index, abbr, name)."""
    chapters = []
    for p in pages:
        lines = [l for l in p["text"].splitlines()]
        for i, ln in enumerate(lines):
            if RE_CHAPITRE.match(ln):
                # next non-empty line is the "ABBR : NAME" heading
                for j in range(i + 1, min(i + 4, len(lines))):
                    nxt = lines[j].strip()
                    if ":" in nxt and nxt.upper() == nxt:
                        m = RE_CHAPHEAD.match(nxt)
                        if m:
                            chapters.append({
                                "pdf_index": p["pdf_index"],
                                "printed_page": p["printed_page"],
                                "roman": None,
                                "ocr_heading": nxt,
                            })
                        break
    return chapters


def main():
    vol = vols.vol_arg(sys.argv)
    cfg = vols.VOLUMES[vol]
    RAW = vols.raw_dir(vol)
    CHAPTERS = cfg["chapters"]
    off = cfg["chapter_offset"]
    body_end = cfg["body_end_pdf"]
    with open(os.path.join(RAW, "pages.json"), encoding="utf-8") as fh:
        pages = json.load(fh)
    if body_end is not None:
        pages = [p for p in pages if p["pdf_index"] < body_end]

    chapters = detect_chapters(pages)
    # The chapter openings come out in exact order; bind each to the
    # canonical (abbr, name) by ordinal. This is the author authority.
    # idx is GLOBAL across volumes (Tome II starts at chapter xxvi).
    assert len(chapters) == len(CHAPTERS), \
        f"expected {len(CHAPTERS)} chapters, found {len(chapters)}"
    for k, c in enumerate(chapters):
        c["idx"] = off + k
        c["abbr"], c["name"] = CHAPTERS[k]
        c["roman"] = off + k + 1
        c["volume"] = vol

    # author index for a given pdf page = greatest chapter opening <= page
    starts = [(c["pdf_index"], c["idx"]) for c in chapters]

    def author_idx_for(pdf_index):
        a = None
        for sp, idx in starts:
            if sp <= pdf_index:
                a = idx
            else:
                break
        return a

    filled = {p["pdf_index"]: author_idx_for(p["pdf_index"]) for p in pages}

    # Build a single stream over the catalogue body (first chapter opening on).
    first_body_pdf = min((c["pdf_index"] for c in chapters), default=27)

    notices = []
    cur = None

    def flush():
        if cur is not None:
            cur["text"] = strip_running_head("\n".join(cur["_lines"])).strip()
            del cur["_lines"]
            notices.append(cur)

    opening_pages = {c["pdf_index"] for c in chapters}
    for p in pages:
        if p["pdf_index"] < first_body_pdf:
            continue
        if p["pdf_index"] in opening_pages:
            # a chapter opening (work list, bibliography, incipits) is not
            # part of the previous chapter's last notice
            flush()
            cur = None
        body = strip_running_head(p["text"])
        author_idx = filled.get(p["pdf_index"])
        for ln in body.splitlines():
            m = match_siglum(ln)
            if m:
                flush()
                letter, is_comm, number, end = m
                sig = f"{letter}{'c' if is_comm else ''}. {number}"
                if end is not None:     # normalise a damaged token in place
                    ln = f"[{sig}] " + ln[end:]
                ab, nm = (CHAPTERS[author_idx - off] if author_idx is not None
                          else ("?", "?"))
                cur = {
                    "volume": vol,
                    "author_idx": author_idx,
                    "author_abbr": ab,
                    "author_name": nm,
                    "letter": letter,
                    "is_commentary": is_comm,
                    "number": number,
                    "siglum": sig,
                    "ref": f"{ab} {sig}",
                    "printed_page": p["printed_page"],
                    "pdf_index": p["pdf_index"],
                    "_lines": [ln],
                }
            else:
                if cur is not None:
                    cur["_lines"].append(ln)
    flush()

    with open(os.path.join(RAW, "notices.json"), "w", encoding="utf-8") as fh:
        json.dump(notices, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(RAW, "chapters.json"), "w", encoding="utf-8") as fh:
        json.dump(chapters, fh, ensure_ascii=False, indent=1)

    # ---- report ----
    print(f"[{cfg['label']}] notices found: {len(notices)}")
    from collections import Counter, defaultdict
    by_auth = Counter(n["author_abbr"] for n in notices)
    print("\nnotices per chapter:")
    for ab, nm in CHAPTERS:
        print(f"  {ab:14s} {by_auth.get(ab,0):4d}  {nm}")
    unknown = [n for n in notices if n["author_abbr"] == "?"]
    print(f"\nunassigned author: {len(unknown)}")
    letters = Counter((n['letter'] + ('c' if n['is_commentary'] else '')) for n in notices)
    print("letter classes:", dict(letters))

    # ---- QA: running heads vs captured sigla -----------------------------
    # A recto head 'CATALOGUE : LIV. B. 1-C. 5' names the first and last
    # siglum on its page; a sound segmentation captures a notice in that range
    # on the page (starting on it, or continuing onto it).
    RE_HEADRANGE = re.compile(r"[ABC]c?\s*\.?\s*(\d+(?:\.\d+)?)\s*[-–]\s*[ABC]c?\s*\.?\s*(\d+(?:\.\d+)?)")
    head_ok = head_n = 0
    head_bad = []
    for p in pages:
        hr = p.get("head_range") or ""
        mh = RE_HEADRANGE.search(hr.split(":", 1)[-1])
        if not mh:
            continue
        lo, hi = float(mh.group(1)), float(mh.group(2))
        if lo > hi:
            continue
        on = [float(n["number"]) for n in notices if n["pdf_index"] == p["pdf_index"]]
        prev = [n for n in notices if n["pdf_index"] < p["pdf_index"]]
        if prev:
            on.append(float(prev[-1]["number"]))
        head_n += 1
        if any(lo <= x <= hi for x in on):
            head_ok += 1
        else:
            head_bad.append((p["printed_page"], hr))
    qa = {"volume": vol, "n_chapters": len(chapters), "n_notices": len(notices),
          "head_ranges_checked": head_n, "head_ranges_ok": head_ok}
    print(f"running-head ranges overlapping captured sigla: {head_ok}/{head_n}",
          head_bad[:8])

    # completeness: numbers ascend within each series.
    # Series key: A is its own series; B and C SHARE one continuous series;
    # commentary (Ac/Bc/Cc) is a separate series.
    def series_key(n):
        if n["is_commentary"]:
            return (n["author_abbr"], "Ac" if n["letter"] == "A" else "c")
        if n["letter"] == "A":
            return (n["author_abbr"], "A")
        return (n["author_abbr"], "BC")

    print("\nnon-ascending number jumps within a series (first 25):")
    seen = defaultdict(list)
    for n in notices:
        try:
            seen[series_key(n)].append((float(n["number"]), n["ref"], n["printed_page"]))
        except ValueError:
            pass
    shown = 0
    for key, seq in seen.items():
        prev = None
        for val, ref, pg in seq:
            if prev is not None and val < prev:
                if shown < 25:
                    print(f"  {key}: {ref} (p.{pg}) after {prev}")
                shown += 1
            prev = val if prev is None else max(prev, val)
    qa["n_series"] = len(seen)
    qa["n_non_ascending"] = shown
    with open(os.path.join(RAW, "qa.json"), "w", encoding="utf-8") as fh:
        json.dump(qa, fh, indent=1)


if __name__ == "__main__":
    main()
