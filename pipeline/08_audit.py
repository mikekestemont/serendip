#!/usr/bin/env python3
"""
Stage 7 — Sample notices, render their pages to PNG, and print the parsed
fields next to each so a human can verify field-by-field against the image.

Usage:  python3 -I 08_audit.py [VOLUME] [N]      # VOLUME: I, II … (default: all)
"""
import os, sys, json, random
import pymupdf
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
vols = SourceFileLoader("volumes", os.path.join(HERE, "volumes.py")).load_module()
RAW = os.path.join(HERE, "_raw")
OUTDIR = "/private/tmp/claude-501/-Users-mikekestemont--claude-spares-spare-uxrSXW/dad82d7f-e6ad-4d68-a5a8-deb5e24c80b5/scratchpad/audit"


def main():
    only = vols.vol_arg(sys.argv) if len(sys.argv) > 1 else None
    N = int(sys.argv[2]) if len(sys.argv) > 2 else 24
    notices = json.load(open(os.path.join(RAW, "notices_auth.json"), encoding="utf-8"))
    if only:
        notices = [n for n in notices if n["volume"] == only]
    random.seed(42)

    # stratified: at least one per chapter, then fill at random
    by_ch = {}
    for n in notices:
        by_ch.setdefault(n["author_abbr"], []).append(n)
    sample = []
    for ab, nn in by_ch.items():
        sample.append(random.choice(nn))
    pool = [n for n in notices if n not in sample]
    sample += random.sample(pool, max(0, N - len(sample)))
    sample = sample[:N]
    sample.sort(key=lambda n: (vols.ORDER.index(n["volume"]), n["pdf_index"]))

    os.makedirs(OUTDIR, exist_ok=True)
    docs = {v: pymupdf.open(vols.VOLUMES[v]["pdf"]) for v in vols.ORDER}
    man = []
    for i, n in enumerate(sample):
        pg = docs[n["volume"]][n["pdf_index"]]
        pix = pg.get_pixmap(matrix=pymupdf.Matrix(2, 2))
        fn = os.path.join(OUTDIR, f"{i:02d}_{n['ref'].replace(' ','_').replace('.','')}_p{n['printed_page']}.png")
        pix.save(fn)
        man.append({
            "img": fn, "ref": n["ref"], "printed_page": n["printed_page"],
            "city": n["city"], "library": n["library"], "shelfmark": n["shelfmark"],
            "element": n["shelf_element"], "date_raw": n["date_raw"],
            "century": [n["century_low"], n["century_high"]],
            "origin": n["origin_raw"], "folios": n["folios_raw"], "state": n["state"],
        })
    json.dump(man, open(os.path.join(OUTDIR, "manifest.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"rendered {len(man)} pages to {OUTDIR}")
    for m in man:
        print(f"\n[{m['ref']}]  p.{m['printed_page']}  {os.path.basename(m['img'])}")
        print(f"   city={m['city']!r} library={m['library']!r} cote={m['shelfmark']!r} elem={m['element']}")
        print(f"   date_raw={m['date_raw']!r} cent={m['century']} origin={m['origin']!r} folios={m['folios']} state={m['state']}")


if __name__ == "__main__":
    main()
