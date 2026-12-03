#!/usr/bin/env python3
"""
e-codices identifiers (Virtual Manuscript Library of Switzerland, and the
foreign collections it hosts) by exact shelfmark.

The IIIF collection lists every manuscript as 'City, Library, Shelfmark'. We
accept a match only when the city agrees, the institution shares a distinctive
word with ours (as for Biblissima), and the shelfmark is equal after the same
normalisation (so 'Cod. Sang. 897' = our '897'). An 'olim' (former) shelfmark
is not matched. The licence of each manuscript's images varies (CC0 to CC BY-NC).

Output: data/authorities/ids_ecodices.csv (ms_id, id, url, label, method)
Cache:  pipeline/_raw/ecodices/ (collection JSON; re-runs are offline)
Run:    python3 -I enrich_ids_ecodices.py       (needs site/data from a build)
"""
import csv, json, os, re, time, urllib.request
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "site", "data")
AUTH = os.path.join(HERE, "..", "data", "authorities")
CACHE = os.path.join(HERE, "_raw", "ecodices")
ROOT = "https://www.e-codices.unifr.ch/metadata/iiif/collection.json"
UA = "serendip-catalogue/1.0 (research finding-aid; polite batch)"
eb = SourceFileLoader("enrich_biblissima", os.path.join(HERE, "enrich_biblissima.py")).load_module()


def get(url, path):
    if not os.path.exists(path):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            open(path, "wb").write(r.read())
        time.sleep(1.0)
    return json.load(open(path, encoding="utf-8"))


def label_of(x):
    lab = x.get("label")
    if isinstance(lab, dict):            # IIIF v3 language map
        lab = next(iter(lab.values()))
    if isinstance(lab, list):
        lab = lab[0] if lab else ""
    return lab or ""


def main():
    os.makedirs(CACHE, exist_ok=True)
    root = get(ROOT, os.path.join(CACHE, "collection.json"))
    entries = []          # (city, library, shelfmark, id, manifest)
    for c in root.get("collections") or root.get("items") or []:
        cid = c.get("@id") or c.get("id")
        sub = get(cid, os.path.join(CACHE, os.path.basename(cid)))
        for m in sub.get("manifests") or sub.get("items") or []:
            lab = label_of(m)
            mid = m.get("@id") or m.get("id")
            parts = [p.strip() for p in lab.split(",")]
            if len(parts) < 3 or not mid:
                continue
            ident = re.search(r"/iiif/([^/]+)/manifest", mid)
            entries.append((parts[0], ", ".join(parts[1:-1]), parts[-1],
                            ident.group(1) if ident else "", mid, lab))
    print(f"e-codices: {len(entries)} manuscripts")

    index = {}
    for city, lib, sm, ident, mid, lab in entries:
        if re.match(r"(?i)olim\b", sm):
            continue
        index.setdefault((eb._fold(city).replace("st. ", "st ").split("/")[0].strip(),
                          eb.norm_shelf(sm)), []).append((lib, ident, mid, lab))

    MSS = json.load(open(os.path.join(DATA, "manuscripts.json"), encoding="utf-8"))
    rows = []
    for m in MSS:
        ours = eb.norm_shelf(m["shelfmark"])
        if not ours:
            continue
        for cn in eb.city_names(m["city"]):
            hits = index.get((eb._fold(cn).replace("st. ", "st "), ours))
            if not hits:
                continue
            hits = [h for h in hits if eb.inst_ok(m["library"], h[0])]
            if len(hits) == 1:
                lib, ident, mid, lab = hits[0]
                rows.append({"ms_id": m["id"], "id": ident,
                             "url": f"https://www.e-codices.unifr.ch/en/list/one/{ident.replace('-', '/', 1)}",
                             "label": lab, "method": "city, institution and exact shelfmark agree"})
            break
    with open(os.path.join(AUTH, "ids_ecodices.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["ms_id", "id", "url", "label", "method"])
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["ms_id"]))
    print(f"wrote ids_ecodices.csv: {len(rows)} matches")


if __name__ == "__main__":
    main()
