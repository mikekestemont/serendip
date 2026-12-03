#!/usr/bin/env python3
"""
Trismegistos (LDAB) numbers for the pre-800 books, via their CLA number.

Munk Olsen's A-class notices cite Lowe's Codices Latini Antiquiores
('CLA V 593'). The Earlier Latin Manuscripts database (ELMSS, University of
Galway; CC BY-NC 4.0) publishes every CLA item with its TM number, which is
the Trismegistos id of the LDAB book. We join on the CLA number and confirm
each match by the holding city in the ELMSS item record, so an OCR misreading
of a CLA number cannot attach the wrong book.

Output: data/authorities/ids_ldab.csv   (TM number of the LDAB book)
        data/authorities/ids_elmss.csv  (the ELMSS / e-CLA record)
        pipeline/_raw/elmss/review.json (unconfirmed or missing matches)
Cache:  pipeline/_raw/elmss/ (the CSV export and item JSON; re-runs are offline)
Run:    python3 -I enrich_ids_ldab.py          (needs site/data from a build)
"""
import csv, json, os, re, time, unicodedata, urllib.request
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "site", "data")
AUTH = os.path.join(HERE, "..", "data", "authorities")
CACHE = os.path.join(HERE, "_raw", "elmss")
BASE = "https://elmss.universityofgalway.ie"
UA = "serendip-catalogue/1.0 (research finding-aid; polite batch)"
eb = SourceFileLoader("enrich_biblissima", os.path.join(HERE, "enrich_biblissima.py")).load_module()

ROMAN = {"I": "1", "II": "2", "III": "3", "IV": "4", "V": "5", "VI": "6", "VII": "7",
         "VIII": "8", "IX": "9", "X": "10", "XI": "11"}
# ELMSS spellings of holding cities that differ from ours / Biblissima's
CITY_EXTRA = {"LENINGRAD": ["St Petersburg"], "SANKT PETERSBURG": ["St Petersburg"],
              "VATICAN": ["Vatican City"]}


def fetch(url, path):
    if not os.path.exists(path):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        open(path, "wb").write(data)
        time.sleep(1.0)
    return open(path, encoding="utf-8").read()


def fold(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower().strip()


def tm_digits(s):
    m = re.search(r"(\d{3,})", s or "")
    return m.group(1) if m else ""


def confirm(m, ref, r, out_tm, out_el, review):
    """Accept the ELMSS item r for manuscript m only if the holding city agrees
    (or, for a fragment that has moved, ELMSS's shelfmark names our city)."""
    item = json.loads(fetch(r["data_url"], os.path.join(CACHE, f'item_{r["id"]}.json')))["item"]
    ours = {fold(c) for c in eb.city_names(m["city"]) + CITY_EXTRA.get(m["city"], [])}
    theirs = [(fold(s["library"]["city"]), s["shelfmark"]) for s in item.get("shelfmarks") or []]
    city_ok = any(c == o or c.startswith(o + ",") for c, _ in theirs for o in ours)
    moved = not city_ok and any(fold(m["city"]) in fold(s) for _, s in theirs)
    if not (city_ok or moved):
        review.append({"ms_id": m["id"], "cla": ref, "why": "city differs",
                       "ours": f'{m["city"]}, {m["shelfmark"]}',
                       "elmss": " ; ".join(f"{c}, {s}" for c, s in theirs)})
        return
    digits = set(re.findall(r"\d+", m["shelfmark"]))
    same_shelf = any(digits & set(re.findall(r"\d+", s)) for _, s in theirs)
    how = ("CLA number, city" + (" and shelfmark number" if same_shelf else "") + " agree"
           if city_ok else "CLA number agrees; ELMSS shelfmark names our city (now elsewhere)")
    label = f'{ref} = ELMSS {r["id"]}: ' + " ; ".join(s for _, s in theirs)
    out_el.append({"ms_id": m["id"], "id": r["id"], "url": r["public_url"],
                   "label": label, "method": how})
    tm = tm_digits(r["tm_number"])
    if tm:
        out_tm.append({"ms_id": m["id"], "id": tm,
                       "url": f"https://www.trismegistos.org/text/{tm}",
                       "label": label, "method": how + " (TM number from ELMSS)"})
    else:
        review.append({"ms_id": m["id"], "cla": ref, "why": "ELMSS row has no TM number"})


def main():
    os.makedirs(CACHE, exist_ok=True)
    text = fetch(f"{BASE}/catalogue/export/csv", os.path.join(CACHE, "cla-full-export.csv"))
    rows = list(csv.DictReader(text.splitlines()))
    by_vol_no, by_no = {}, {}
    for r in rows:
        vol = r["cla_volume"].strip().upper()
        vol = "S" if vol.startswith("S") else vol
        no = r["cla_number"].strip().lstrip("*").replace(" ", "").lower()
        by_vol_no.setdefault((vol, no), []).append(r)
        by_no.setdefault(no, []).append(r)
    print(f"ELMSS: {len(rows)} CLA items")

    MSS = json.load(open(os.path.join(DATA, "manuscripts.json"), encoding="utf-8"))
    out_tm, out_el, review = [], [], []
    for m in MSS:
        for ref in m.get("cla") or []:
            _, vol, no = ref.split(" ", 2)
            vol = "S" if vol.startswith("Suppl") else ROMAN.get(vol, vol)
            no = no.lower()
            cands = by_vol_no.get((vol, no)) or [r for r in by_no.get(no, [])
                                                 if len(by_no.get(no, [])) == 1]
            if not cands and no.isdigit():
                # a range cited as one item ('297 a-b') is stored per part in ELMSS
                cands = [r for k, rs in by_vol_no.items()
                         if k[0] == vol and re.fullmatch(no + r"[a-z]", k[1]) for r in rs]
            if not cands:
                review.append({"ms_id": m["id"], "cla": ref, "why": "CLA number not in ELMSS"})
                continue
            for r in cands:
                confirm(m, ref, r, out_tm, out_el, review)

    def write(name, rs):
        rs = sorted({(r["ms_id"], r["id"]): r for r in rs}.values(), key=lambda r: r["ms_id"])
        with open(os.path.join(AUTH, name), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["ms_id", "id", "url", "label", "method"])
            w.writeheader()
            w.writerows(rs)
        print(f"wrote {name}: {len(rs)} rows")
    write("ids_ldab.csv", out_tm)
    write("ids_elmss.csv", out_el)
    json.dump(review, open(os.path.join(CACHE, "review.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"review: {len(review)}")
    for x in review:
        print("  ", x)


if __name__ == "__main__":
    main()
