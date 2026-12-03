#!/usr/bin/env python3
"""
DigiVatLib identifiers (Biblioteca Apostolica Vaticana) for the Vatican manuscripts.

1. Offline: a Biblissima record whose IIIF manifest is on digi.vatlib.it gives
   the DigiVatLib id directly (MSS_Vat.lat.3256).
2. Otherwise the id is built from our shelfmark (fonds prefix + number) and
   accepted only if its IIIF manifest exists (HTTP 200). DigiVatLib asks for a
   crawl delay of 10 s; results are cached, so re-runs are offline.

Output: data/authorities/ids_digivatlib.csv (ms_id, id, url, label, method)
Cache:  pipeline/_raw/digivatlib/status.json
Run:    python3 -I enrich_ids_digivatlib.py      (needs site/data from a build)
"""
import csv, json, os, re, time, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "site", "data")
AUTH = os.path.join(HERE, "..", "data", "authorities")
CACHE = os.path.join(HERE, "_raw", "digivatlib")
UA = "serendip-catalogue/1.0 (research finding-aid; polite batch)"
MANIFEST = "https://digi.vatlib.it/iiif/{}/manifest.json"
VIEW = "https://digi.vatlib.it/view/{}"
DELAY = 10.0

# our (OCR) fonds names -> DigiVatLib fonds; 'lat' marks a '<fonds>.lat.<n>' id
FONDS = [
    (r"^(?:Vat|Vatic)\.?\s*lat", "Vat.lat"), (r"^[RBE]\s?eg\.?\s*lat", "Reg.lat"),
    (r"^Pal(?:at)?\.?\s*lat", "Pal.lat"), (r"^Ott(?:ob|oboni)?\.?\s*lat", "Ott.lat"),
    (r"^Barb\.?\s*lat", "Barb.lat"), (r"^Urb(?:in|inate)?\.?\s*lat", "Urb.lat"),
    (r"^Borgia\s*lat", "Borg.lat"), (r"^Borghese", "Borgh"), (r"^Ross(?:i)?\.?", "Ross"),
]


def build_id(sm):
    sm = sm.strip()
    m = re.match(r"^Chigi\s*([A-Z])\.?\s*([IVX]+)\.?\s*(\d+)", sm)
    if m:
        return f"MSS_Chig.{m.group(1)}.{m.group(2)}.{m.group(3)}"
    m = re.match(r"^Archivio di San Pietro\s*([A-Z])\.?\s*(\d+)", sm)
    if m:
        return f"MSS_Arch.Cap.S.Pietro.{m.group(1)}.{m.group(2)}"
    for pat, fonds in FONDS:
        mm = re.match(pat, sm, re.I)
        if mm:
            n = re.match(r"[\s.]*(\d+)", sm[mm.end():])
            return f"MSS_{fonds}.{n.group(1)}" if n else None
    return None


def exists(vid, status):
    if vid in status:
        return status[vid]
    req = urllib.request.Request(MANIFEST.format(vid), headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            ok = r.status == 200
    except urllib.error.HTTPError as e:
        ok = False if e.code == 404 else None
    time.sleep(DELAY)
    if ok is not None:
        status[vid] = ok
    return ok


def main():
    os.makedirs(CACHE, exist_ok=True)
    sp = os.path.join(CACHE, "status.json")
    status = json.load(open(sp)) if os.path.exists(sp) else {}
    MSS = json.load(open(os.path.join(DATA, "manuscripts.json"), encoding="utf-8"))
    rows, miss = [], []
    vat = [m for m in MSS if m["city"] == "VATICAN"]
    for i, m in enumerate(vat):
        man = (m.get("biblissima") or {}).get("manifest", "")
        mm = re.search(r"digi\.vatlib\.it/iiif/(MSS_[^/]+)/manifest", man)
        if mm:
            vid, how = mm.group(1), "from Biblissima record"
        else:
            vid = build_id(m["shelfmark"])
            if not vid:
                miss.append((m["id"], m["shelfmark"], "no id pattern"))
                continue
            ok = exists(vid, status)
            json.dump(status, open(sp, "w"), indent=0)
            if not ok:
                miss.append((m["id"], m["shelfmark"], f"{vid}: {'not found' if ok is False else 'error'}"))
                continue
            how = "built from shelfmark; IIIF manifest exists"
        rows.append({"ms_id": m["id"], "id": vid, "url": VIEW.format(vid),
                     "label": f'Vatican, BAV, {vid[4:].replace(".", " ", 1)}', "method": how})
        if i % 20 == 0:
            print(f"  {i}/{len(vat)}: {len(rows)} ids", flush=True)
    with open(os.path.join(AUTH, "ids_digivatlib.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["ms_id", "id", "url", "label", "method"])
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["ms_id"]))
    print(f"wrote ids_digivatlib.csv: {len(rows)} of {len(vat)} Vatican manuscripts")
    for x in miss:
        print("   no id:", x)


if __name__ == "__main__":
    main()
