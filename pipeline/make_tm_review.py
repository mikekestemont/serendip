#!/usr/bin/env python3
"""
Review sheet for Trismegistos: every link Serendip makes to a TM id, one row
each, with columns for TM's verdict. Rows are grouped by kind and, within
a kind, ordered by the number of manuscripts concerned, so the links that
matter most come first.

  author        Munk Olsen author chapter -> TM author
  work          Munk Olsen work -> TM authorwork
  work_unlinked Munk Olsen work without a TM authorwork
  book          manuscript -> TM number of the LDAB book (via CLA and ELMSS)

TM's answers (data/authorities/tm_review.csv, 2026-12-08) are
carried into the verdict columns and named in how_matched.

Output: exports/trismegistos/serendip_tm_review.csv
Run:    python3 -I make_tm_review.py      (after 06_assemble.py)
"""
import csv, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "site", "data")
AUTH = os.path.join(HERE, "..", "data", "authorities")
OUT = os.path.join(HERE, "..", "exports", "trismegistos", "serendip_tm_review.csv")
SITE = os.environ.get("SERENDIP_SITE_URL", "https://mikekestemont.github.io/serendip").rstrip("/")
COLS = ["kind", "serendip_id", "author", "serendip_label", "tm_id", "tm_label", "tm_url",
        "n_manuscripts", "how_matched", "serendip_url",
        "tm_verdict (ok / wrong / unsure)", "tm_correct_id", "tm_comment"]


def load(name):
    return json.load(open(os.path.join(DATA, name), encoding="utf-8"))


def main():
    authors, works, mss = load("authors.json"), load("works.json"), load("manuscripts.json")
    note = {r["abbr"]: r["note"] for r in csv.DictReader(open(os.path.join(AUTH, "tm_authors.csv"), encoding="utf-8"))}
    review = {r["serendip_id"]: r for r in csv.DictReader(open(os.path.join(AUTH, "tm_review.csv"), encoding="utf-8"))}
    rows = []
    for a in sorted(authors, key=lambda a: -a["n_manuscripts"]):
        rows.append({"kind": "author", "serendip_id": a["abbr"], "author": a["common"],
                     "serendip_label": a["name"], "tm_id": a.get("tm_id") or "",
                     "tm_label": a.get("tm_name") or "",
                     "tm_url": f'https://www.trismegistos.org/author/{a["tm_id"]}' if a.get("tm_id") else "",
                     "n_manuscripts": a["n_manuscripts"],
                     "how_matched": note.get(a["abbr"]) or ("matched by hand" if a.get("tm_id") else "no TM author (florilegia)"),
                     "serendip_url": f'{SITE}/author/{re.sub(r"[^a-z0-9]+", "-", a["abbr"].lower()).strip("-")}.html'})
    for kind, sel in (("work", lambda w: w.get("tm_work_id")), ("work_unlinked", lambda w: not w.get("tm_work_id"))):
        for w in sorted(filter(sel, works), key=lambda w: (-w["n_ms"], w["id"])):
            rows.append({"kind": kind, "serendip_id": w["id"], "author": w["author_common"],
                         "serendip_label": f'{w["title"]} ({w["key"]})',
                         "tm_id": w.get("tm_work_id") or "", "tm_label": w.get("tm_title") or "",
                         "tm_url": f'https://www.trismegistos.org/authorwork/{w["tm_work_id"]}' if w.get("tm_work_id") else "",
                         "n_manuscripts": w["n_ms"],
                         "how_matched": ("Latin title within the author's TM works, checked by hand"
                                         + (f' (TM author {w["tm_author_id"]})' if w.get("tm_author_id") else "")
                                         if w.get("tm_work_id") else "no confident TM authorwork found"),
                         "serendip_url": f'{SITE}/search.html?work={w["id"]}'})
    ms = {m["id"]: m for m in mss}
    for r in sorted(csv.DictReader(open(os.path.join(AUTH, "ids_ldab.csv"), encoding="utf-8")),
                    key=lambda r: r["ms_id"]):
        m = ms.get(r["ms_id"])
        if not m:
            continue
        rows.append({"kind": "book", "serendip_id": m["id"],
                     "author": ", ".join(a for a in m.get("authors", []) if isinstance(a, str)),
                     "serendip_label": f'{m["city"].title()}, {m["library"]}, {m["shelfmark"]}',
                     "tm_id": r["id"], "tm_label": r["label"], "tm_url": r["url"], "n_manuscripts": 1,
                     "how_matched": r["method"], "serendip_url": f'{SITE}/manuscript/{m["id"]}.html'})
    for r in rows:
        t = review.get(r["serendip_id"])
        if not t or r["kind"] == "book":
            continue
        who = f'{t["reviewer"]}, {t["date"]}'
        r["how_matched"] = {
            "supplied": f"authorwork supplied by TM ({who})",
            "corrected": f"corrected by TM ({who})",
            "confirmed": f"confirmed by TM ({who})",
            "no_tm_entry": f"no TM entry, by TM's choice ({who})",
            "queried": f"TM's id queried, not applied ({who})",
        }[t["decision"]]
        if t["decision"] in ("supplied", "corrected") and r["tm_id"] and not r["tm_label"]:
            r["how_matched"] += "; TM title and author pending TM's next export"
        r["tm_correct_id"] = t["tm_id"] or ("0" if t["decision"] == "no_tm_entry" else "")
        r["tm_comment"] = t["note"]
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    from collections import Counter
    print(f"wrote {os.path.basename(OUT)}: {len(rows)} rows", dict(Counter(r["kind"] for r in rows)))


if __name__ == "__main__":
    main()
