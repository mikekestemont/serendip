#!/usr/bin/env python3
"""
Fragmentarium identifiers (fragmentarium.ms, Laboratory for Medieval
Manuscript Fragments) by exact shelfmark.

Fragmentarium has no bulk API, but its IIIF tree lists one collection per
holding institution ('St. Gallen, Stiftsbibliothek St. Gallen') whose
manifests are labelled '<collection label>, <shelfmark>'. A record's shelfmark
may name several items ('Cod. Sang. 1394 with additional material from Cod.
Sang. 63 and Cod. Sang. 275'); each is matched. Rules as for Biblissima: city,
a distinctive institution word, and the normalised shelfmark must agree.
Metadata licence: CC BY (cite Fragmentarium and the F-number).

Output: data/authorities/ids_fragmentarium.csv (ms_id, id, url, label, method)
Cache:  pipeline/_raw/fragmentarium/ (collection JSON; re-runs are offline)
Run:    python3 -I enrich_ids_fragmentarium.py   (needs site/data from a build)
"""
import csv, json, os, re, time, urllib.request, urllib.error
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "site", "data")
AUTH = os.path.join(HERE, "..", "data", "authorities")
CACHE = os.path.join(HERE, "_raw", "fragmentarium")
ROOT = "https://fragmentarium.ms/metadata/iiif/collection.json"
UA = "serendip-catalogue/1.0 (research finding-aid; polite batch)"
eb = SourceFileLoader("enrich_biblissima", os.path.join(HERE, "enrich_biblissima.py")).load_module()


def get(url, path, tries=4):
    if not os.path.exists(path):
        for i in range(tries):            # the server answers 404 now and then under load
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=60) as r:
                    open(path, "wb").write(r.read())
                break
            except urllib.error.HTTPError:
                time.sleep(3 * (i + 1))
        time.sleep(1.5)
    return json.load(open(path, encoding="utf-8"))


def items(shelf):
    """'Cod. Sang. 1394 with additional material from Cod. Sang. 63 and …' ->
    ['Cod. Sang. 1394', 'Cod. Sang. 63', …]"""
    parts = re.split(r"\s+(?:with additional material from|and|\+|;)\s+", shelf)
    return [p.strip(" ,") for p in parts if p.strip(" ,")]


def main():
    os.makedirs(os.path.join(CACHE, "colls"), exist_ok=True)
    root = get(ROOT, os.path.join(CACHE, "collection.json"))
    index = {}
    n = 0
    for c in root.get("collections") or []:
        cid = c["@id"]
        sub = get(cid, os.path.join(CACHE, "colls", os.path.basename(cid)))
        clab = sub.get("label", "")
        city, _, lib = clab.partition(",")
        for m in sub.get("manifests") or []:
            n += 1
            fid = re.search(r"/(F-[a-z0-9]+)/manifest", m["@id"])
            if not fid or not m["label"].startswith(clab):
                continue
            shelf = m["label"][len(clab):].lstrip(" ,")
            for it in items(shelf):
                key = (eb._fold(city).replace("st. ", "st ").strip(), eb.norm_shelf(it))
                index.setdefault(key, []).append((lib.strip(), fid.group(1), m["label"]))
    print(f"Fragmentarium: {n} records")

    MSS = json.load(open(os.path.join(DATA, "manuscripts.json"), encoding="utf-8"))
    rows = []
    for m in MSS:
        ours = eb.norm_shelf(m["shelfmark"])
        if not ours or not re.search(r"\d", ours):
            continue                       # unnumbered fragments cannot be matched safely
        for cn in eb.city_names(m["city"]):
            hits = index.get((eb._fold(cn).replace("st. ", "st "), ours))
            if not hits:
                continue
            for lib, fid, lab in hits:
                if eb.inst_ok(m["library"], lib):
                    rows.append({"ms_id": m["id"], "id": fid,
                                 "url": f"https://fragmentarium.ms/overview/{fid}",
                                 "label": lab, "method": "city, institution and exact shelfmark agree"})
            break
    rows = sorted({(r["ms_id"], r["id"]): r for r in rows}.values(), key=lambda r: r["ms_id"])
    with open(os.path.join(AUTH, "ids_fragmentarium.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["ms_id", "id", "url", "label", "method"])
        w.writeheader()
        w.writerows(rows)
    print(f"wrote ids_fragmentarium.csv: {len(rows)} matches")


if __name__ == "__main__":
    main()
