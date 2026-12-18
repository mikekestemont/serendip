# Serendip

**A searchable, navigable catalogue of classical Latin manuscripts (IX<sup>th</sup>–XII<sup>th</sup> c.),
in the spirit of [Pinakes](https://pinakes.irht.cnrs.fr/) for Greek manuscripts.**

Site: <https://mikekestemont.github.io/serendip/>

> **Experimental.** Serendip was extracted automatically from the printed
> catalogue and has **not been manually validated by human experts**. Use it at
> your own risk and check every record against Munk Olsen's printed page.
> Serendip's identifiers and page addresses are **not yet frozen** and may change.

Serendip turns the standard repertory of classical Latin manuscripts, **Birger
Munk Olsen, *L'étude des auteurs classiques latins aux XI<sup>e</sup> et
XII<sup>e</sup> siècles*** (IRHT / CNRS), into a browsable finding aid: search by
shelfmark, library, author, work, date or origin, and follow a text into the
codices that preserve it. Because it reconstructs manuscripts from Munk Olsen's
principal and secondary notices, it shows the company a text kept in the same
volume.

**Scope:** Tome I (1982, Apicius–Juvenal), Tome II (1985, Livy–Vitruvius and the
florilegia), the *Addenda et corrigenda* of Tome III.2 (1989), and Munk
Olsen's five *Chroniques des manuscrits classiques latins* in the *Revue
d'histoire des textes* (1991–2002), which add 152 manuscripts and 1,096 updates
to known notices (among them books that moved to a new shelfmark); Tome V
(2020, *Études et découvertes de 1987 à 2017*), Munk Olsen's thirty-year update:
its catalogue (part 1), which adds 150 further notices and revises some 2,200
more, its record of books lost, found again or moved (part 3, pp. 503–505), and
its plates (linked, not copied); *Chronique VII* (2024), the supplement to Tome V,
which adds 17 notices (13 on 12 manuscripts new to the catalogue, 4 on known ones)
and 184 updates; and from Tome III.1 (1987, *Les classiques dans
les bibliothèques médiévales*) chapter iii, the medieval libraries of churches
and religious houses, as revisited in Tome V part 2, chapter II. Not yet
included: the *Essais de plume* (Tome II, ch. lix), chapters iv–v and part 2 of
Tome III.1 (undetermined houses, individuals, destroyed and lost manuscripts),
and Tome V part 2 ch. III–IV and part 4 (addenda to Tome IV).

**Two kinds of evidence, kept apart.** For each medieval library Serendip shows
(a) the **surviving manuscripts** Munk Olsen traces there, joined to Serendip's
records through his sigla, with the kind of evidence (ex-libris, copied there,
later provenance…), and (b) the classical **entries in its medieval
inventories**: a line in a medieval book list, quoted briefly in the list's
own Latin, which records that the library owned such a book but is not a
manuscript. Inventory entries are shown as distinct "slips" everywhere, are
never counted as manuscripts, and are not in the Trismegistos export.

| | |
|---|---|
| Manuscripts (reconstructed) | **3,235** |
| Catalogue notices | **4,649** |
| Composite codices (more than one author) | **532** |
| Chapters (57 authors + florilegia) | **58** |
| Holding cities | **270** |
| Destroyed / lost | **39** |

## What Serendip publishes

**Facts, with page references and links.** For each notice: shelfmark, date,
origin, codicology, contents (folios, work, short incipit), sigla, and Munk
Olsen's volume and printed page, linked to that page on
[Persée](https://www.persee.fr/collection/dirht). Munk Olsen's descriptive text
is **not** republished; read it on Persée.

**Linked data.** Authors and works are linked to
[Trismegistos](https://www.trismegistos.org/) and Wikidata (and from there to
VIAF, PHI Latin Texts, Perseus, the Digital Latin Library and others).
Manuscripts are linked to [Biblissima](https://data.biblissima.fr/), with a IIIF
manifest where one exists, and to Trismegistos/LDAB, DigiVatLib, the
Handschriftenportal, Oxford's Medieval Manuscripts, e-codices, Gallica,
Fragmentarium, KBR, manuscripta.at, the IRHT's [Arca](https://arca.irht.cnrs.fr/)
(some Arca reproductions cover only selected pages, and are marked so) and the
holding library's own catalogue (Leiden, Milan Ambrosiana, Antwerp, Siena,
Deventer, Wolfenbüttel): 1,485 manuscripts have a IIIF manifest. Every match is kept in a reviewable table in `data/authorities/`
and was accepted only on city, institution and exact shelfmark.

**Hand corrections.** Reviewable tables in `data/authorities/`:
`place_overrides.csv` and `library_overrides.csv` (OCR'd names),
`shelfmark_overrides.csv` (city, library and shelfmark split into the wrong
fields), and `library_additions.csv` (provenances and inventory entries
reported outside Munk Olsen, shown apart from his data with their source).

**Known gaps.** `data/lacunae.csv` lists what Serendip does not (yet) cover:
authors outside Munk Olsen's scope with candidate manuscript censuses,
reviewers' corrections, provenances to add and known data errors, for future
campaigns.

**Trismegistos export.** `exports/trismegistos/` holds a CSV export (witnesses,
manuscripts, works, authors) keyed on TM ids, with its own README. TM's own
verdicts on Serendip's TM links are kept in `data/authorities/tm_review.csv`
and applied by `pipeline/build_works_crosswalk.py`;
`exports/trismegistos/serendip_authors_not_covered.csv` lists the authors Munk
Olsen is known to leave out, with their TM author ids.

## Repository layout

```
serendip/
├── site/                 the static website (GitHub Pages serves this folder)
│   ├── *.html, author/ place/ manuscript/ library/ browse/   pre-rendered pages
│   ├── assets/           styles.css, search.js
│   └── data/             manuscripts.json, notices.json, works.json, libraries.json, … (reusable)
├── exports/trismegistos/ CSV export for Trismegistos
├── data/authorities/     reviewable authority and identifier tables (CSV)
├── pipeline/             the extraction pipeline
└── .github/workflows/    GitHub Pages deployment
```

## Rebuild from source

The source PDFs are **not** included. Download the volumes from Persée and save
them in `pipeline/_raw/` under the names listed in `pipeline/volumes.py`
(`munk-olsen-tome1.pdf`, `munk-olsen-tome2.pdf`,
`munk-olsen-tome3-2-addenda.pdf`), Tome III.1 as
`pipeline/_raw/munk-olsen-tome3-1-bibliotheques.pdf`, and the five chronicles
from the *Revue d'histoire des textes* as `munk-olsen-chronique-1.pdf` …
`munk-olsen-chronique-5.pdf`, and Tome V (the catalogue volume, not the
*Planches*) as `munk-olsen-tome5.pdf` (Persée links in `pipeline/volumes.py`).
Chronique VII is not on Persée; save the publisher's PDF
(<https://doi.org/10.1484/J.RHT.5.137112>) as `munk-olsen-chronique-7.pdf`, or leave
it out and the build skips it.
Then, with Python 3.9+:

```bash
pip install -r requirements.txt
pipeline/run_all.sh
```

This rebuilds `site/` and the Trismegistos export. Stages: extract the text
layer page by page; segment it into notices; read the chapter openings; attach
the Addenda; sort the chronicles' entries into new notices and updates to
known ones (`03c_chroniques.py`, with a review file in `pipeline/_raw/chroniques/`);
do the same for Tome V's catalogue, and apply its lost/found/moved statements from
the hand-checked table `pipeline/tome5_part3.csv`, which every build verifies
against the printed page (`03d_tome5.py`, review file in `pipeline/_raw/tome5/`); add its supplement,
Chronique VII (`03e_chronique7.py`, review file in `pipeline/_raw/chronique7/`);
parse each notice; authority control for places and libraries
(curated `*_overrides.csv` are read back each run); assemble manuscripts; read
the medieval libraries of Tome III.1 (`06b_libraries.py`, which writes an audit
of unresolved sigla to `pipeline/_raw/t3/`) and join Tome V's revisions of them
(`06c_tome5_libraries.py`, review file `pipeline/_raw/tome5/libraries_qa.json`);
render the site; write the export.

The identifier matchers (`pipeline/enrich_*.py`) need network access and are
run by hand; their results are cached in `pipeline/_raw/` and written to
`data/authorities/`, which the build reads.

## Preview locally

```bash
python3 -m http.server --directory site 8731
```

Then open <http://localhost:8731/>. The search page fetches JSON, so it must be
served over HTTP, not opened as a file.

## Deploy

The site is pre-built into `site/` with relative links only, so it works under
`/serendip/`. Pushing to `main` runs `.github/workflows/pages.yml`, which
publishes `site/`. Enable **Settings → Pages → Build and deployment → GitHub
Actions** once.

For now every page carries `<meta name="robots" content="noindex, nofollow">`,
which keeps the site out of search engines. Build with `SERENDIP_INDEX=1` to
leave the tag out.

## Licence and rights

- **Data** (`site/data/`, `data/authorities/`, `exports/`):
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit
  Serendip, Munk Olsen and Persée.
- **Code**: MIT (see `LICENSE`).
- **The source**: Munk Olsen's catalogue (IRHT / CNRS) and his chronicles in
  the *Revue d'histoire des textes* are in copyright; Persée distributes the
  digitisation under CC BY-NC-ND. Serendip publishes facts with page references
  and links, not the catalogue's text, and does not include the PDFs. From Tome
  III.1 it gives the classical entries of medieval book lists in their own
  Latin, cut to at most 90 characters, not Munk Olsen's commentary.
- Identifiers from other projects keep their own terms (ELMSS CC BY-NC,
  Fragmentarium CC BY, Wikidata and Handschriftenportal CC0).

## How to cite

Cite the **manuscript and the catalogue**, e.g. "Paris, BnF, lat. 18104 (Munk
Olsen, *Catalogue*, I, 1982, Cic. C. 453)". You may add "consulted via
Serendip".

---

*A research finding aid: it points you to Munk Olsen faster and from more
angles; it does not replace him.*
