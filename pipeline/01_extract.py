#!/usr/bin/env python3
"""
Stage 1 — Extract the text layer of one Munk Olsen volume (Persée digitisation).

For every PDF page we record:
  - pdf_index      : 0-based page index in the PDF
  - printed_page   : the arabic page number taken from the running head (or None)
  - head_range     : the recto running head, e.g. "CATALOGUE : IVV. C. 107-C. 116"
  - text           : the raw extracted text

Output: pipeline/_raw/t<N>/pages.json  (gitignored; derived from the copyrighted PDF)

Usage:
    python3 -I 01_extract.py I      # or II; PDF path from volumes.py
"""
import sys, os, json, re

import pymupdf  # PyMuPDF

HERE = os.path.dirname(os.path.abspath(__file__))
from importlib.machinery import SourceFileLoader
vols = SourceFileLoader("volumes", os.path.join(HERE, "volumes.py")).load_module()

# A running head page number is a bare integer on its own line near the top.
RE_PAGENUM = re.compile(r"^\s*(\d{1,4})\s*$")
# Recto head: "CATALOGUE : <ABBR> <siglum>-<siglum>" (OCR-tolerant).
RE_HEAD = re.compile(r"CATALOGUE\s*:\s*(.+)")


def page_number_from_head(lines, vmax=700):
    """The printed page number is the first bare-integer line among the first
    few lines of the page (verso: number alone; recto: after the CATALOGUE head)."""
    for ln in lines[:6]:
        m = RE_PAGENUM.match(ln)
        if m:
            v = int(m.group(1))
            if 1 <= v <= vmax:
                return v
    return None


def head_range(lines):
    for ln in lines[:4]:
        m = RE_HEAD.search(ln)
        if m:
            return m.group(0).strip()
    return None


def main():
    vol = vols.vol_arg(sys.argv)
    cfg = vols.VOLUMES[vol]
    doc = pymupdf.open(cfg["pdf"])
    pages = []
    for i in range(doc.page_count):
        text = doc[i].get_text()
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        pages.append({
            "pdf_index": i,
            "printed_page": page_number_from_head(lines, cfg["printed_page_max"]),
            "head_range": head_range(lines),
            "text": text,
        })
    # Interpolate printed_page for pages lacking a running-head number, from the
    # nearest numbered page (consecutive pages increment by 1). This tracks the
    # real offset drift (24 vs 26) instead of assuming a constant.
    anchors = [(p["pdf_index"], p["printed_page"]) for p in pages if p["printed_page"]]
    for p in pages:
        if p["printed_page"]:
            p["printed_page_exact"] = True
            continue
        if not anchors:
            continue
        ai, av = min(anchors, key=lambda a: abs(a[0] - p["pdf_index"]))
        p["printed_page"] = av + (p["pdf_index"] - ai)
        p["printed_page_exact"] = False

    with open(os.path.join(vols.raw_dir(vol), "pages.json"), "w", encoding="utf-8") as fh:
        json.dump(pages, fh, ensure_ascii=False, indent=1)

    # quick report
    with_num = sum(1 for p in pages if p["printed_page"])
    with_head = sum(1 for p in pages if p["head_range"])
    print(f"[{cfg['label']}] pages={len(pages)}  with_printed_page={with_num}  with_recto_head={with_head}")
    # show the drift between pdf_index and printed_page
    samples = [p for p in pages if p["printed_page"]]
    for p in samples[::60]:
        print(f"  pdf {p['pdf_index']:3d} -> printed {p['printed_page']:3d} "
              f"(offset {p['pdf_index']-p['printed_page']})  head={p['head_range']!r}")


if __name__ == "__main__":
    main()
