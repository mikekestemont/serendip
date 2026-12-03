# Serendip

**A searchable, navigable catalogue of classical Latin manuscripts (IX<sup>th</sup>–XII<sup>th</sup> c.),
in the spirit of [Pinakes](https://pinakes.irht.cnrs.fr/) for Greek manuscripts.**

Serendip turns the standard printed repertory of classical Latin manuscripts —
**Birger Munk Olsen, *L'étude des auteurs classiques latins aux XI<sup>e</sup> et
XII<sup>e</sup> siècles*, Tome I** (Paris: CNRS, 1982) — into a browsable database:
search by shelfmark, library, author, date or origin, and follow any text *into the
very codices that preserve it*. Because it reconstructs composite manuscripts from
Munk Olsen's principal and secondary notices, it surfaces the medieval company a text
kept — the serendipitous findings that give the project its name.

> **Scope.** This covers **Tome I only** — chapters i–xxv, **25 of the 57 authors**
> of the full work (Apicius → Juvénal). Cross-references into Tome II (Livy–Vitruvius,
> the florilegia, the indices) are labelled but not resolved.

| | |
|---|---|
| Manuscripts (reconstructed) | **1,397** |
| Catalogue notices | **1,555** |
| Composite codices (>1 author) | **105** |
| Classical authors | **25** |
| Holding cities | **189** |
| Destroyed / lost | **22** |

## What's here

```
serendip/
├── site/                 ← the static website (this is what GitHub Pages serves)
│   ├── index.html, search.html, about.html, glossary.html, methodology.html
│   ├── author/  place/  manuscript/  browse/   (pre-rendered, citable pages)
│   ├── assets/  (styles.css, search.js)
│   └── data/    (manuscripts.json, notices.json, authors.json, places.json,
│                 search.json, serendip_manuscripts.csv)   ← reusable datasets
├── pipeline/             ← the reproducible extraction pipeline (7 stages)
│   ├── 01_extract.py → 07_site.py   and   run_all.sh
├── data/authorities/     ← authority tables (CSV): *_overrides.csv are curated
│                            and read back each run; places/libraries.csv are
│                            emitted for review (edit the overrides, not these)
├── .github/workflows/    ← GitHub Pages deployment
└── requirements.txt
```

## Rebuild from source

The source PDF is **not** included (see *Rights* below). With a copy of Munk Olsen
Tome I (e.g. the [Persée](https://www.persee.fr/doc/dirht_0073-8212_1982_cat_26_1)
digitisation) and Python 3.9+:

```bash
pip install -r requirements.txt
pipeline/run_all.sh "/path/to/Munk Olsen 1.pdf"
```

This regenerates `site/data/` and all of `site/`. The seven stages are:

1. **extract** the PDF text layer page-by-page, keeping each printed page number;
2. **segment** into notices on the bracketed siglum `[B/C/Ac… n]`, assigning each to
   its author-chapter;
3. **chapters** — parse the chapter openings (work abbreviations, subsection ranges);
4. **parse** each notice (shelfmark, date, origin, folios, source, state, cross-refs);
5. **authority** control for places & libraries — curated `place_overrides.csv` /
   `library_overrides.csv` are read back and applied before fuzzy merging, and every
   mapping made is written to `places.csv` / `libraries.csv` for review;
6. **assemble** manuscripts by shared shelfmark + facets + search index;
7. **site** — render the static HTML.

See **[`site/methodology.html`](site/methodology.html)** for the validation record
(monotonic numbering, 197/197 running-head coverage, 98.7 % date parse) and
**[`site/about.html`](site/about.html)** for the accuracy notes (automated checks
plus a manual spot-check).

## Preview locally

```bash
python3 -m http.server --directory site 8731
# then open http://localhost:8731/
```

(The search page fetches JSON, so it must be served over HTTP, not opened as a `file://`.)

## Deploy to GitHub Pages

The site is **pre-built** into `site/` and uses only relative paths (so it works at a
`/serendip/` base path) with a `.nojekyll` marker. Push to `main` and the included
workflow (`.github/workflows/pages.yml`) publishes `site/` to Pages. Enable
**Settings → Pages → Build and deployment → GitHub Actions** once.

## Rights & attribution

- The **catalogue** is © CNRS 1982 (B. Munk Olsen). Its descriptive notices are
  quoted here for scholarly reference, with the printed page on every record and a
  link to the Persée digitisation.
- The **source PDF is deliberately excluded** from this repository (`.gitignore`).
- Serendip redistributes **structured factual data** (shelfmarks, dates, attributions)
  and the **pipeline code**. The code is offered under the MIT licence (see `LICENSE`);
  the quoted catalogue text is **not** the project's to relicense.
- **Before publishing this site publicly, verify Persée's terms of use and respect the
  rights of the author, the CNRS and Persée.** Building and using it privately for
  research is the intended default.

## How to cite

Cite the **manuscript and the catalogue**, not Serendip — e.g.
“Paris, BnF, lat. 18104 (Munk Olsen, *Catalogue*, I, 1982, Cic. C. 453).”
You may add “consulted via Serendip”.

---

*Built as a research finding aid. It points you to Munk Olsen faster and from more
angles; it does not replace him.*
