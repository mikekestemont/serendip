#!/usr/bin/env python3
"""
Handschriftenportal (HSP, the German manuscript portal) identifiers for
manuscripts in German libraries, with their IIIF manifest where digitised.

One search per manuscript against the portal's JSON search (the endpoint its
own web front end uses), 1 request per second, cached. A hit is accepted only
when the city ('settlement') and a distinctive word of the library agree and
the shelfmark is equal after normalisation (HSP writes Bamberg's 'Class. 35a'
as 'Msc.Class.35a'; the 'Msc.' prefix is folded away, as is a bracketed old
signature on our side, 'Class. 25 (M.V.4)'). Catalogue data: CC0.

Output: data/authorities/ids_hsp.csv (ms_id, id, url, label, method, manifest)
Cache:  pipeline/_raw/hsp/
Run:    python3 -I enrich_ids_hsp.py        (needs site/data from a build)
"""
import csv, hashlib, json, os, re, time, urllib.parse, urllib.request
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "site", "data")
AUTH = os.path.join(HERE, "..", "data", "authorities")
CACHE = os.path.join(HERE, "_raw", "hsp")
API = "https://handschriftenportal.de/api/hspobjects/search"
UA = "serendip-catalogue/1.0 (research finding-aid; polite batch)"
eb = SourceFileLoader("enrich_biblissima", os.path.join(HERE, "enrich_biblissima.py")).load_module()

GERMAN = {
    "AUGSBURG", "BAMBERG", "BERLIN", "BONN", "BREMEN", "DARMSTADT", "DESSAU", "DONAUESCHINGEN",
    "DRESDEN", "DÜSSELDORF", "ERFURT", "ERLANGEN", "FRANKFURT", "FRANKFURT AM MAIN",
    "FREIBURG IM BREISGAU", "FULDA", "GIESSEN", "GOSLAR", "GOTHA", "GÖTTINGEN", "HALBERSTADT",
    "HALLE", "HAMBURG", "HANNOVER", "HEIDELBERG", "HILDESHEIM", "JENA", "KARLSRUHE", "KASSEL",
    "KIEL", "KOBLENZ", "KÖLN", "KUES", "LEIPZIG", "LÜNEBURG", "MAINZ", "MARBURG", "MERSEBURG",
    "MÜNCHEN", "MÜNSTER", "NAUMBURG", "NÜRNBERG", "POMMERSFELDEN", "REGENSBURG", "ROSTOCK",
    "SCHWEINFURT", "SIGMARINGEN", "SPANGENBERG", "STUTTGART", "TRIER", "WEIMAR", "WEINHEIM",
    "WOLFENBÜTTEL", "WÜRZBURG", "ZEITZ", "ZWICKAU", "AACHEN", "BRAUNSCHWEIG", "HALLE AN DER SAALE",
    "DETMOLD", "OLDENBURG", "PADERBORN",
}
# Matches that pass the rules but cannot be confirmed: Munk Olsen's Berlin
# 'Fragm. 14' belongs to the library of the DDR Supreme Court (kept at the
# Deutsche Staatsbibliothek); HSP's 'Fragm. 14' record gives no contents.
EXCLUDE = {"berlin-fragm14"}
CITY_HSP = {"KUES": "Bernkastel-Kues", "FRANKFURT": "Frankfurt am Main", "HALLE": "Halle (Saale)",
            "FREIBURG IM BREISGAU": "Freiburg im Breisgau"}


def search(q):
    path = os.path.join(CACHE, hashlib.md5(q.encode()).hexdigest()[:16] + ".json")
    if not os.path.exists(path):
        url = API + "?" + urllib.parse.urlencode({"q": q, "rows": 20})
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            open(path, "wb").write(r.read())
        time.sleep(1.0)
    return json.load(open(path, encoding="utf-8")).get("payload") or []


def bare(s):
    """Drop a trailing old signature: Bamberg 'Class. 25 (M.V.4)' -> 'Class. 25'."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", s).strip()


def norm(s):
    return re.sub(r"^msc", "", eb.norm_shelf(bare(s)))


def lib_and_shelf(m):
    """Our library and full shelfmark. A fonds the OCR left in the library field
    ('Universitätsbibliothek, Rep. I' + '12') goes back into the shelfmark, so
    that Leipzig 'Rep. I 12' cannot match 'Ms 12'. 'Staatliche Bibliothek' is
    the older name of the Bamberg 'Staatsbibliothek'."""
    lib, sm = m["library"], m["shelfmark"]
    head, _, fonds = lib.rpartition(",")
    fonds = fonds.strip()
    if head and len(fonds) <= 20 and not re.search(r"(?i)bibl|stadt|archiv", fonds):
        lib, sm = head, f"{re.sub(r'^Palat$', 'Pal.', fonds)} {sm}"   # Heidelberg 'Cod. Pal. lat.'

    return re.sub(r"Staatliche Bibliothek", "Staatsbibliothek", lib), sm


def main():
    os.makedirs(CACHE, exist_ok=True)
    MSS = json.load(open(os.path.join(DATA, "manuscripts.json"), encoding="utf-8"))
    todo = [m for m in MSS if m["city"] in GERMAN and re.search(r"\d", m["shelfmark"])
            and m["id"] not in EXCLUDE]
    print(f"{len(todo)} manuscripts in German libraries")
    rows = []
    for i, m in enumerate(todo):
        lib, full = lib_and_shelf(m)
        ours = norm(full)
        cities = {eb._fold(c) for c in eb.city_names(m["city"]) + [CITY_HSP.get(m["city"], m["city"])]}
        found = None
        sm = bare(full)
        qs = [f'"{sm}"', f'{sm} {m["city"].title()}']
        if m["city"] == "BAMBERG":                  # HSP's own form, 'Msc.Class.25'
            qs.append("Msc." + re.sub(r"\s+", "", sm))
        for q in qs:
            for hit in search(q):
                o = hit.get("hspObject") or {}
                if eb._fold(o.get("settlement-display", "")) not in cities:
                    continue
                if norm(o.get("idno-display", "")) != ours:
                    continue
                if not eb.inst_ok(lib, o.get("repository-display", "")):
                    continue
                found = o, hit
                break
            if found:
                break
        if found:
            o, hit = found
            man = next((d.get("manifest-url-display") for d in hit.get("hspDigitizeds") or []
                        if d.get("manifest-url-display")), "")
            rows.append({"ms_id": m["id"], "id": o["id"],
                         "url": o.get("persistent-url-display") or
                                f'https://handschriftenportal.de/search?hspobjectid={o["id"]}',
                         "label": f'{o.get("settlement-display")}, {o.get("repository-display")}, '
                                  f'{o.get("idno-display")}',
                         "method": "city, institution and exact shelfmark agree",
                         "manifest": man})
        if i % 50 == 0:
            print(f"  {i}/{len(todo)}: {len(rows)} ids", flush=True)
    with open(os.path.join(AUTH, "ids_hsp.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["ms_id", "id", "url", "label", "method", "manifest"])
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["ms_id"]))
    print(f"wrote ids_hsp.csv: {len(rows)} of {len(todo)}")


if __name__ == "__main__":
    main()
