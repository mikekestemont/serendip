#!/usr/bin/env python3
"""
One-time enrichment: match Serendip manuscripts to Biblissima authority entities
via its OpenRefine reconciliation service, and record the Biblissima id + IIIF
manifest for confident matches.

Precision over recall. The reconciliation service's own match=True flag is NOT
trusted — it yields cross-shelfmark false positives (Leiden "B.P.L. 137" -> "VLF
74", Firenze "Plut. 16.5" -> "Plut.5.16"). We accept a candidate only when BOTH
hold:
  * its holding city equals ours (via a source->English city map), and
  * its shelfmark, normalised, equals ours.

Output: data/authorities/biblissima_manuscripts.csv (committed, reviewable).
Raw reconciliation + entity responses are cached under _raw/biblissima/ so a
re-run makes no network calls. Stage 06 reads only the CSV; the build is offline.

Run:  python3 -I enrich_biblissima.py          (uses cache where present)
      python3 -I enrich_biblissima.py --fresh   (ignore cache, re-query)
"""
import os, re, sys, json, time, csv, urllib.request, urllib.parse, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "site", "data")
AUTH = os.path.join(HERE, "..", "data", "authorities")
CACHE = os.path.join(HERE, "_raw", "biblissima")
os.makedirs(CACHE, exist_ok=True)
RECONCILE = "https://data.biblissima.fr/reconcile/en/api"
WB = "https://data.biblissima.fr/w/api.php"
FRESH = "--fresh" in sys.argv
UA = "serendip-catalogue/1.0 (research finding-aid; polite batch)"

# ---- source (Munk Olsen) city -> Biblissima English city label ---------------
CITY = {
    "PARIS": "Paris", "VATICAN": "Vatican", "MÜNCHEN": "Munich", "LONDON": "London",
    "LEIDEN": "Leiden", "FIRENZE": "Florence", "BERN": "Bern", "OXFORD": "Oxford",
    "BRUXELLES": "Brussels", "WIEN": "Vienna", "MILANO": "Milan",
    "SANKT GALLEN": "St. Gallen", "BAMBERG": "Bamberg", "BERLIN": "Berlin",
    "MONTPELLIER": "Montpellier", "CAMBRIDGE": "Cambridge", "WOLFENBÜTTEL": "Wolfenbüttel",
    "DOUAI": "Douai", "VALENCIENNES": "Valenciennes", "CHARTRES": "Chartres",
    "KÖLN": "Cologne", "TRIER": "Trier", "NAPOLI": "Naples", "ROMA": "Rome",
    "TORINO": "Turin", "VENEZIA": "Venice", "FIRENZE ": "Florence",
    "EL ESCORIAL": "El Escorial", "MADRID": "Madrid", "ANTWERPEN": "Antwerp",
    "DEN HAAG": "The Hague", "KØBENHAVN": "Copenhagen", "STOCKHOLM": "Stockholm",
    "UPPSALA": "Uppsala", "ZÜRICH": "Zurich", "GENÈVE": "Geneva", "BASEL": "Basel",
    "SANKT PETERSBURG": "St. Petersburg", "LENINGRAD": "St. Petersburg",
    "PRAHA": "Prague", "BUDAPEST": "Budapest", "KRAKÓW": "Kraków",
    "NÜRNBERG": "Nuremberg", "AUGSBURG": "Augsburg", "LEIPZIG": "Leipzig",
    "DRESDEN": "Dresden", "GOTHA": "Gotha", "KASSEL": "Kassel", "FULDA": "Fulda",
    "HEIDELBERG": "Heidelberg", "STUTTGART": "Stuttgart", "DARMSTADT": "Darmstadt",
    "FRANKFURT": "Frankfurt", "HAMBURG": "Hamburg", "BARCELONA": "Barcelona",
    "LISBOA": "Lisbon", "MANCHESTER": "Manchester", "DUBLIN": "Dublin",
    "EDINBURGH": "Edinburgh", "GLASGOW": "Glasgow", "NEW YORK": "New York",
    "BRUGGE": "Bruges", "GENT": "Ghent", "LIÈGE": "Liège", "NAMUR": "Namur",
    "TOURNAI": "Tournai", "ADMONT": "Admont", "MELK": "Melk", "GRAZ": "Graz",
    "KLAGENFURT": "Klagenfurt", "SALZBURG": "Salzburg", "INNSBRUCK": "Innsbruck",
    "REIMS": "Reims", "ROUEN": "Rouen", "TOURS": "Tours", "ORLÉANS": "Orléans",
    "LYON": "Lyon", "AVRANCHES": "Avranches", "CAMBRAI": "Cambrai", "LAON": "Laon",
    "AMIENS": "Amiens", "ARRAS": "Arras", "BOULOGNE-SUR-MER": "Boulogne-sur-Mer",
    "METZ": "Metz", "BESANÇON": "Besançon", "DIJON": "Dijon", "TROYES": "Troyes",
    "CESENA": "Cesena", "MODENA": "Modena", "BOLOGNA": "Bologna", "PADOVA": "Padua",
    "VERONA": "Verona", "MONTECASSINO": "Montecassino", "PISA": "Pisa",
    "LUCCA": "Lucca", "VERCELLI": "Vercelli", "IVREA": "Ivrea", "NOVARA": "Novara",
}

# tokens Biblissima prepends to a shelfmark that our side omits
_PREFIX = re.compile(
    r"^(?:ms+|cod(?:ex)?|cod\.?\s*sang\.?|hs|clm\b)?\s*", re.I)  # 'clm' kept below


def city_en(src):
    return CITY.get(src.strip(), None)


def norm_shelf(s):
    """Aggressive fold for an EXACT shelfmark comparison, so that the same
    manuscript written two ways compares equal while different shelfmarks do not.
    Folds: 'Latin'=='lat.' (Paris), the 'Voss. lat. Q/F/O'=='VLQ/VLF/VLO' aliases
    (Leiden), and the generic container words 'Ms.'/'Cod.'/'Cod. Sang.'/'MS'
    (the last often an infix, as in the British Library's 'Harley MS 2724').
    'Clm' is a real part of the Munich shelfmark, so it is never stripped."""
    s = s.strip().lower()
    s = s.replace("latin", "lat")
    s = re.sub(r"voss\.?\s*lat\.?\s*([qfo])\b", r"vl\1", s)      # Leiden Vossiani
    # container words anywhere (prefix or infix), but never 'clm'
    s = re.sub(r"\b(?:ms|mss|cod\.?\s*sang|codex|cod|hs)\b\.?", "", s)
    s = re.sub(r"[^a-z0-9]", "", s)
    return s


def http_json(url, data=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def cache_path(tag, key):
    h = hashlib.md5(key.encode()).hexdigest()[:16]
    return os.path.join(CACHE, f"{tag}_{h}.json")


def reconcile_batch(queries):
    """queries: {qid: query_string}. Returns the raw reconciliation response."""
    key = json.dumps(queries, sort_keys=True, ensure_ascii=False)
    cp = cache_path("rec", key)
    if os.path.exists(cp) and not FRESH:
        return json.load(open(cp, encoding="utf-8"))
    payload = {k: {"query": q, "type": "Q32810"} for k, q in queries.items()}
    url = RECONCILE + "?" + urllib.parse.urlencode(
        {"queries": json.dumps(payload, ensure_ascii=False)})
    r = http_json(url)
    json.dump(r, open(cp, "w", encoding="utf-8"), ensure_ascii=False)
    time.sleep(0.6)
    return r


def entities(ids):
    """wbgetentities for up to 50 ids -> {qid: {P129,P196,P197,P195,P194}}."""
    out = {}
    ids = list(ids)
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        key = "|".join(sorted(chunk))
        cp = cache_path("ent", key)
        if os.path.exists(cp) and not FRESH:
            e = json.load(open(cp, encoding="utf-8"))
        else:
            url = WB + "?" + urllib.parse.urlencode(
                {"action": "wbgetentities", "ids": "|".join(chunk),
                 "props": "claims", "format": "json"})
            e = http_json(url)
            json.dump(e, open(cp, "w", encoding="utf-8"), ensure_ascii=False)
            time.sleep(0.5)
        for qid, ent in e.get("entities", {}).items():
            cl = ent.get("claims", {})

            def v(p):
                if p not in cl:
                    return ""
                dv = cl[p][0]["mainsnak"].get("datavalue", {}).get("value")
                return dv.get("id") if isinstance(dv, dict) and "id" in dv else (dv or "")
            out[qid] = {"P129": v("P129"), "P196": v("P196"), "P197": v("P197"),
                        "P195": v("P195"), "P194": v("P194")}
    return out


def build_query(m):
    """Best-effort reconciliation query. English city where known (else source),
    the library string as-is (fuzzy handles minor wording), and the shelfmark
    lightly de-abbreviated for the big collections."""
    ce = city_en(m["city"]) or m["city"].title()
    lib = m["library"]
    sm = m["shelfmark"]
    if m["city"] == "PARIS":
        sm = re.sub(r"\blat\.?\b", "Latin", sm)
        lib = "Bibliothèque nationale de France, Département des manuscrits"
    return f"{ce}. {lib}, {sm}"


def city_ok(name, ce):
    """The candidate label is 'City. Institution, Shelfmark'; the city may itself
    contain a period ('St. Gallen'), so match it as a prefix with a boundary
    rather than splitting on the first dot."""
    n = name.lower()
    ce = ce.lower()
    return n.startswith(ce) and (len(n) == len(ce) or n[len(ce)] in ".,  ")


def cand_shelf(name):
    return name.rsplit(",", 1)[-1].strip() if "," in name else ""


def main():
    MSS = json.load(open(os.path.join(DATA, "manuscripts.json"), encoding="utf-8"))
    todo = [m for m in MSS
            if m.get("state") not in ("lost", "destroyed")
            and m["shelfmark"].strip().lower() not in ("s. c", "s.c", "")]
    print(f"{len(MSS)} manuscripts; {len(todo)} eligible (not lost/destroyed, real shelfmark)")

    # phase 1: reconcile (batched), keep candidates that pass city+shelfmark guard
    accepted = {}        # ms_id -> (qid, candidate_name)
    BATCH = 25
    for i in range(0, len(todo), BATCH):
        chunk = todo[i:i + BATCH]
        qs = {f"q{j}": build_query(m) for j, m in enumerate(chunk)}
        r = reconcile_batch(qs)
        for j, m in enumerate(chunk):
            res = r.get(f"q{j}", {}).get("result", [])
            ce = city_en(m["city"]) or m["city"].title()
            ours = norm_shelf(m["shelfmark"])
            for h in res[:5]:                      # scan a few, not just top-1
                nm = h.get("name", "")
                if not city_ok(nm, ce):
                    continue
                if norm_shelf(cand_shelf(nm)) != ours:
                    continue
                accepted[m["id"]] = (h["id"], nm)
                break
        if (i // BATCH) % 5 == 0:
            print(f"  reconciled {min(i+BATCH,len(todo))}/{len(todo)}; accepted {len(accepted)}")

    print(f"accepted {len(accepted)} / {len(todo)} on city+exact-shelfmark")

    # phase 2: fetch claims for accepted entities; keep those with an id
    ent = entities({qid for qid, _ in accepted.values()})
    rows = []
    for mid, (qid, nm) in sorted(accepted.items()):
        e = ent.get(qid, {})
        rows.append({
            "ms_id": mid, "qid": qid, "bbma_id": e.get("P129", ""),
            "manifest": e.get("P196", ""), "digitized": e.get("P197", ""),
            "holding_qid": e.get("P194", ""), "biblissima_label": nm,
        })
    n_manifest = sum(1 for r in rows if r["manifest"])
    print(f"with IIIF manifest: {n_manifest} / {len(rows)}")

    out = os.path.join(AUTH, "biblissima_manuscripts.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["ms_id", "qid", "bbma_id", "manifest",
                                          "digitized", "holding_qid", "biblissima_label"])
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
