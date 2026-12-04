#!/usr/bin/env python3
"""
Gallica (BnF) ARK identifiers, derived offline from the Biblissima table: a
Biblissima record whose IIIF manifest or digitised copy is on Gallica carries
the persistent ARK of the digitised manuscript (ark:/12148/btv1b…).

Output: data/authorities/ids_gallica.csv (ms_id, id, url, label, method).
Run:    python3 -I enrich_ids_gallica.py
"""
import csv, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
AUTH = os.path.join(HERE, "..", "data", "authorities")
RE_ARK = re.compile(r"ark:/12148/([a-z0-9]+)")


def main():
    rows = []
    src_rows = []
    for name in ("biblissima_manuscripts.csv", "biblissima_additions.csv"):
        p = os.path.join(AUTH, name)
        if os.path.exists(p):
            src_rows += list(csv.DictReader(open(p, encoding="utf-8")))
    for r in src_rows:
        for src in (r.get("digitized", ""), r.get("manifest", "")):
            if "gallica.bnf.fr" not in src:
                continue
            m = RE_ARK.search(src)
            if m:
                ark = f"ark:/12148/{m.group(1)}"
                rows.append({"ms_id": r["ms_id"], "id": ark,
                             "url": f"https://gallica.bnf.fr/{ark}",
                             "label": r.get("biblissima_label", ""),
                             "method": "from Biblissima record"})
                break
    out = os.path.join(AUTH, "ids_gallica.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["ms_id", "id", "url", "label", "method"])
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["ms_id"]))
    print(f"wrote {out}: {len(rows)} Gallica ARKs")


if __name__ == "__main__":
    main()
