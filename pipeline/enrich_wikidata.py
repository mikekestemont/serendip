#!/usr/bin/env python3
"""
Wikidata authority links for authors and works, keyed on Trismegistos ids.

Authors: the Wikidata item carrying our TM author id (P11252), or a manual
override (data/authorities/wikidata_overrides.csv). From it: VIAF (linked via
Wikidata's own VIAF source key, which always resolves to the right cluster),
PHI Latin Texts (P6941), Perseus (P7041), Digital Latin Library (P8122),
CIRIS (P8065), GND (P227), BnF (P268) and English Wikipedia.

Works: Wikidata has no TM authorwork property, so a work is matched by title
among the works whose author (P50) is our author's item: the normalised
English or Latin label or an alias must equal our title, TM title or one of our
aliases, and only a unique match is accepted. From it: PHI work (P8311), DLL
work (P8123), English Wikipedia.

Output: data/authorities/wikidata_authors.csv, data/authorities/wikidata_works.csv
        pipeline/_raw/wikidata/review.json (works left unmatched)
Cache:  pipeline/_raw/wikidata/ (SPARQL responses; re-runs are offline)
Run:    python3 -I enrich_wikidata.py
"""
import csv, hashlib, json, os, re, time, unicodedata, urllib.parse, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
AUTH = os.path.join(HERE, "..", "data", "authorities")
CACHE = os.path.join(HERE, "_raw", "wikidata")
WDQS = "https://query.wikidata.org/sparql"
UA = "serendip-catalogue/1.0 (research finding-aid; polite batch)"


def sparql(q):
    path = os.path.join(CACHE, hashlib.md5(q.encode()).hexdigest()[:16] + ".json")
    if not os.path.exists(path):
        data = urllib.parse.urlencode({"query": q}).encode()
        for i in range(6):
            try:
                req = urllib.request.Request(WDQS, data=data, headers={
                    "User-Agent": UA, "Accept": "application/sparql-results+json"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    open(path, "wb").write(r.read())
                break
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504):
                    raise
                time.sleep(int(e.headers.get("Retry-After") or 10 * (i + 1)))
        time.sleep(2)
    rows = []
    for b in json.load(open(path, encoding="utf-8"))["results"]["bindings"]:
        rows.append({k: v["value"] for k, v in b.items()})
    return rows


def qid(uri):
    return uri.rsplit("/", 1)[-1]


def fold(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"\([^)]*\)", " ", s)                       # '(Ps.-Apuleius)'
    return re.sub(r"[^a-z0-9]+", "", s.replace("v", "u").replace("j", "i"))


AUTHOR_PROPS = {"viaf": "P214", "phi": "P6941", "perseus": "P7041", "dll": "P8122",
                "ciris": "P8065", "gnd": "P227", "bnf": "P268"}
WORK_PROPS = {"phi_work": "P8311", "dll_work": "P8123"}


def main():
    os.makedirs(CACHE, exist_ok=True)
    tm_rows = list(csv.DictReader(open(os.path.join(AUTH, "tm_authors.csv"), encoding="utf-8")))
    over = {r["key"]: r["qid"] for r in csv.DictReader(
        open(os.path.join(AUTH, "wikidata_overrides.csv"), encoding="utf-8"))}

    # ---- authors: by TM author id ----
    tm_ids = [r["tm_id"] for r in tm_rows if r["tm_id"]]
    rows = sparql("SELECT ?tm ?item WHERE { VALUES ?tm { %s } ?item wdt:P11252 ?tm . }"
                  % " ".join(f'"{t}"' for t in tm_ids))
    by_tm = {}
    for r in rows:
        by_tm.setdefault(r["tm"], set()).add(qid(r["item"]))
    author_q = {}
    for r in tm_rows:
        q = over.get(r["abbr"]) or (sorted(by_tm[r["tm_id"]])[0]
                                    if len(by_tm.get(r["tm_id"], ())) == 1 else None)
        if q:
            author_q[r["abbr"]] = (q, "override" if r["abbr"] in over else "TM author id (P11252)")
    qs = sorted({q for q, _ in author_q.values()})
    opt = " ".join(f"OPTIONAL {{ ?item wdt:{p} ?{k} }}" for k, p in AUTHOR_PROPS.items())
    rows = sparql("SELECT ?item ?label ?enwiki %s WHERE { VALUES ?item { %s } %s "
                  "OPTIONAL { ?item rdfs:label ?label FILTER(lang(?label)='en') } "
                  "OPTIONAL { ?enwiki schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> } }"
                  % (" ".join("?" + k for k in AUTHOR_PROPS), " ".join("wd:" + q for q in qs), opt))
    props = {}
    for r in rows:
        d = props.setdefault(qid(r["item"]), {})
        for k, v in r.items():
            if k != "item":
                d.setdefault(k, set()).add(v)
    out_a = []
    for abbr, (q, how) in sorted(author_q.items()):
        d = props.get(q, {})
        one = lambda k: sorted(d.get(k, []))[0] if d.get(k) else ""
        out_a.append({"author_mo": abbr, "qid": q, "label": one("label"), "method": how,
                      "viaf_url": f"https://viaf.org/viaf/sourceID/WKP%7C{q}" if d.get("viaf") else "",
                      **{k: one(k) for k in AUTHOR_PROPS if k != "viaf"},
                      "enwiki": one("enwiki")})
    write("wikidata_authors.csv", out_a)

    # ---- works: by title among each author's works ----
    works = list(csv.DictReader(open(os.path.join(AUTH, "works.csv"), encoding="utf-8")))
    opt = " ".join(f"OPTIONAL {{ ?w wdt:{p} ?{k} }}" for k, p in WORK_PROPS.items())
    rows = sparql("SELECT ?a ?w ?name ?enwiki %s WHERE { VALUES ?a { %s } ?w wdt:P50 ?a . "
                  "{ ?w rdfs:label ?name } UNION { ?w skos:altLabel ?name } "
                  "FILTER(lang(?name) IN ('en','la')) %s "
                  "OPTIONAL { ?enwiki schema:about ?w ; schema:isPartOf <https://en.wikipedia.org/> } }"
                  % (" ".join("?" + k for k in WORK_PROPS), " ".join("wd:" + q for q in qs), opt))
    cand = {}          # (author qid, folded name) -> {work qid}
    wprops = {}
    for r in rows:
        cand.setdefault((qid(r["a"]), fold(r["name"])), set()).add(qid(r["w"]))
        d = wprops.setdefault(qid(r["w"]), {})
        d.setdefault("names", set()).add(r["name"])
        for k in list(WORK_PROPS) + ["enwiki"]:
            if r.get(k):
                d.setdefault(k, set()).add(r[k])
    out_w, review = [], []
    for w in works:
        aq = author_q.get(w["author_abbr"], (None,))[0]
        if not aq:
            continue
        names = [w["title"], w["tm_title"]] + [a for a in (w.get("aliases") or "").split("|")]
        hits = set()
        for n in names:
            if n and fold(n):
                hits |= cand.get((aq, fold(n)), set())
        wid = slug(f'{w["author_abbr"]}-{w["key"]}')
        how = "title among the author's works (P50)"
        if len(hits) > 1:
            # editions and translations also carry P50; the work itself is the
            # one PHI catalogues, failing that the one with a Wikipedia article
            for k in ("phi_work", "enwiki"):
                sel = {q for q in hits if wprops.get(q, {}).get(k)}
                if len(sel) == 1:
                    hits, how = sel, how + f"; tie broken by {k}"
                    break
        if len(hits) == 1:
            q = hits.pop()
            d = wprops.get(q, {})
            one = lambda k: sorted(d.get(k, []))[0] if d.get(k) else ""
            out_w.append({"serendip_work_id": wid, "qid": q, "title": w["title"],
                          "wikidata_names": " | ".join(sorted(d.get("names", [])))[:200],
                          "method": how,
                          **{k: one(k) for k in WORK_PROPS}, "enwiki": one("enwiki")})
        else:
            review.append({"work": wid, "title": w["title"], "candidates": sorted(hits)})
    write("wikidata_works.csv", out_w)
    json.dump(review, open(os.path.join(CACHE, "review.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"works unmatched or ambiguous: {len(review)} (see _raw/wikidata/review.json)")


def slug(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def write(name, rows):
    with open(os.path.join(AUTH, name), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {name}: {len(rows)} rows")


if __name__ == "__main__":
    main()
