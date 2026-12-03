#!/usr/bin/env python3
"""
Medieval Manuscripts in Oxford Libraries (Bodleian + colleges) identifiers,
offline from the catalogue's TEI (github.com/bodleian/medieval-mss).

Each TEI record carries its id (manuscript_NNNN), repository and shelfmark.
Accepted when the repository shares a distinctive word with our library and
the normalised shelfmark is equal. Two repairs on our side: a fonds the OCR
pushed into the library field ('Bodleian Library, Canon. Class' + 'Lat. 50')
is moved back to the shelfmark; OCR 'Anet.'/'Auet.' and 'Mise.' are read as
'Auct.' and 'Misc.'; 'Rawlinson'/'Bodley' take the catalogue's 'Rawl.'/'Bodl.'.

Setup:  git clone --depth 1 --filter=blob:none --sparse \
            https://github.com/bodleian/medieval-mss.git pipeline/_raw/bodleian-mss
        (cd pipeline/_raw/bodleian-mss && git sparse-checkout set collections)
Output: data/authorities/ids_bodleian.csv (ms_id, id, url, label, method)
Run:    python3 -I enrich_ids_bodleian.py     (needs site/data from a build)
"""
import csv, glob, json, os, re
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "site", "data")
AUTH = os.path.join(HERE, "..", "data", "authorities")
TEI = os.path.join(HERE, "_raw", "bodleian-mss", "collections")
eb = SourceFileLoader("enrich_biblissima", os.path.join(HERE, "enrich_biblissima.py")).load_module()

RE_ID = re.compile(r'<TEI[^>]*xml:id="(manuscript_\d+)"')
RE_REPO = re.compile(r"<repository>([^<]+)</repository>")
RE_SHELF = re.compile(r'<idno type="shelfmark">([^<]+)</idno>')


def main():
    index = {}
    for path in glob.glob(os.path.join(TEI, "**", "*.xml"), recursive=True):
        head = open(path, encoding="utf-8").read(6000)    # msIdentifier sits near the top
        mid, repo, shelf = RE_ID.search(head), RE_REPO.search(head), RE_SHELF.search(head)
        if not (mid and repo and shelf):
            continue
        r, sh = repo.group(1).strip(), shelf.group(1).strip()
        bare = sh[len(r):].strip() if sh.startswith(r) else sh   # 'Merton College MS. 307'
        index.setdefault(eb.norm_shelf(bare), []).append((r, mid.group(1), f"{r}, {sh}"))
    print(f"Oxford TEI: {sum(len(v) for v in index.values())} records")

    MSS = json.load(open(os.path.join(DATA, "manuscripts.json"), encoding="utf-8"))
    rows = []
    for m in MSS:
        if m["city"] != "OXFORD" or m["shelfmark"].startswith("(pr)"):
            continue                                   # '(pr)': printed book, not in MMOL
        lib, sm = m["library"], m["shelfmark"]
        if lib.startswith("Bodleian Library,"):        # fonds pushed into the library field
            sm = lib.split(",", 1)[1].strip() + " " + sm
            lib = "Bodleian Library"
        sm = re.sub(r"^A[nu]et\.", "Auct.", sm)                   # OCR 'Anet.' / 'Auet.'
        sm = re.sub(r"\bMise\.", "Misc.", sm)                      # OCR 'Mise.'
        sm = re.sub(r"^Rawlinson\b", "Rawl.", sm)                   # Bodleian form
        sm = re.sub(r"^Bodley\b", "Bodl.", sm)
        hits = [h for h in index.get(eb.norm_shelf(sm), []) if eb.inst_ok(lib, h[0])]
        if len(hits) == 1:
            repo, mid, lab = hits[0]
            rows.append({"ms_id": m["id"], "id": mid,
                         "url": f"https://medieval.bodleian.ox.ac.uk/catalog/{mid}",
                         "label": lab, "method": "institution and exact shelfmark agree"})
    with open(os.path.join(AUTH, "ids_bodleian.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["ms_id", "id", "url", "label", "method"])
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["ms_id"]))
    print(f"wrote ids_bodleian.csv: {len(rows)} of "
          f"{sum(1 for m in MSS if m['city'] == 'OXFORD')} Oxford manuscripts")


if __name__ == "__main__":
    main()
