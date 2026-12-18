# Serendip → Trismegistos export

Generated 2026-12-18 from the Serendip build (Munk Olsen, *L'étude des auteurs
classiques latins aux XIe et XIIe siècles*, Tomes I–II, 1982–1985, with the
Tome III.2 *Addenda et corrigenda*, 1989, the five *Chroniques des manuscrits
classiques latins* in the *Revue d'histoire des textes*, 1991–2002, the
catalogue of Tome V, 2020, and its supplement *Chronique VII*, 2024). UTF-8, comma-separated, one header row.

## Files

| File | Rows | One row per |
|---|---|---|
| `serendip_tm_witnesses.csv` | 8,161 | manuscript × author × work (× commentary) |
| `serendip_tm_manuscripts.csv` | 3,235 | manuscript |
| `serendip_tm_works.csv` | 283 | Munk Olsen work (crosswalk to TM authorwork) |
| `serendip_tm_authors.csv` | 58 | Munk Olsen author chapter (crosswalk to TM author) |
| `serendip_tm_review.csv` | | every TM link Serendip makes (authors, works, works left unlinked, LDAB books), with columns for TM's verdict (TM's review of 2026-12-08 carried in); written by `make_tm_review.py` |

Coverage of TM identifiers: 57 / 58 authors (the florilegia have
none), 281 / 283 works, 7,735 / 8,161 witness rows carry a
`tm_authorwork_id`, and 3,046 / 3,235 manuscripts carry at least one.

TM reviewed these links on 2026-12-08 (`data/authorities/tm_review.csv`): it
confirmed our matches, gave author 1933 for the Disticha Catonis, and supplied
authorwork ids for most works we had left unlinked, many of them created for the
occasion. Where an authorwork is newer than the TM export Serendip works from
(October 2026), its `tm_author_id` and `tm_title` are empty until the next
export. Several Munk Olsen works can share one TM authorwork (a preface or
prologue filed with its work, e.g. Solinus' praefatio with the Collectanea), so
count distinct `serendip_ms_id` per `tm_authorwork_id`, not rows.

The two crosswalks also carry Wikidata links: 57 authors (through
Wikidata's TM author property P11252, plus VIAF, PHI, Perseus, DLL, CIRIS, GND
and BnF ids taken from the Wikidata item) and 181 works (matched by
title among the Wikidata works of the same author; unique matches only, with
PHI and DLL work ids). Wikidata has no TM authorwork property, so these are
our matches, not TM's.

## Witness rows

- `relation`: `text` (7,350), `commentary` (556: a manuscript of
  accessus or commentary on the work, Munk Olsen's Ac/Bc/Cc), or
  `text (work not identified)` (255: the author is certain, the work was
  not resolved; `tm_author_id` is still given).
- `excerpts`: `yes` when every contents row for the work is marked as excerpts,
  `no` when at least one is not, empty when the notice has no parsed contents
  row for it (1,095 yes, 4,309 no, 1,946 unknown).
- A manuscript with both the text and a commentary on it has two rows.
  `serendip_tm_works.csv` counts distinct manuscripts carrying the work in any
  form (`n_manuscripts`) and those carrying only a commentary on it.
- Excerpts embedded in florilegia are not counted as witnesses of the works
  excerpted (the florilegia appear under author `Floril.`).
- `century_from` / `century_to`: centuries as integers (11 = XIth c.);
  `date_label` keeps Munk Olsen's dating in short form (e.g. `s. XII 1/2`).
- `mo_class`: A = before the IXth c. (listed for memory, cf. *CLA*),
  B = IXth–Xth c., C = XIth–XIIth c.; a trailing `c` marks commentary.
- `mo_notice` / `mo_printed_page` / `mo_persee_url`: Munk Olsen's printed
  siglum (e.g. `Cic. C. 137`), volume and page, and a link to that page on Persée
  (for Chronique VII, which is not on Persée, the article's DOI). One siglum carries a suffix that is Serendip's, not
  printed: `Liv. C. 27.5 bis` (Napoli, Vindob. lat. 33-II), because Munk Olsen
  gave `Liv. C. 27.5` to two manuscripts.

## Identifiers: what is stable

- **Stable:** TM ids; Munk Olsen sigla (`mo_notice`: printed, never change);
  Biblissima QIDs (1,291 manuscripts; 1,485 with a IIIF manifest).
- **Not yet guaranteed stable:** `serendip_ms_id`. It is derived from the
  normalised shelfmark and can change when an OCR correction regroups notices.
  Until Serendip freezes its ids, key manuscripts on the Munk Olsen sigla
  (any one notice in `mo_notices` identifies the manuscript) or the Biblissima QID.
- `tm_ldab_id`: the **TM number of the LDAB book**, for 44 of the 47
  manuscripts with an A-class notice (before the IXth c.). Joined via the CLA
  number Munk Olsen cites (`cla`) and the Earlier Latin Manuscripts database
  (`elmss_id`, CC BY-NC), and confirmed by the holding city. LDAB covers books to
  c. 800, so later manuscripts have no TM book number.
- Other persistent ids (with URLs), each matched on city, institution and exact
  shelfmark: `digivatlib`, `handschriftenportal`, `oxford_mmol`, `ecodices`,
  `gallica_ark`, `fragmentarium`, `arca` (IRHT), `kbr` (KBR permalink) and `library_record` (the holding
  library's own catalogue). `iiif_manifest` falls back to these sources when
  Biblissima has none; several manifests are separated by " ; ". Some Arca
  manifests reproduce only selected pages.

## Licence and credit

Serendip's data, including this export, are offered under **CC BY 4.0**
(https://creativecommons.org/licenses/by/4.0/). Credit: *Serendip, derived from
B. Munk Olsen, L'étude des auteurs classiques latins aux XIe et XIIe siècles
(IRHT / CNRS, 1982–1989), digitised by Persée*. The source volumes are distributed
by Persée under CC BY-NC-ND (Chronique VII, 2024, is © Brepols and not on Persée); this export holds facts about manuscripts with page
references and links, not the catalogue's text. Identifiers from other projects
keep their own terms (ELMSS: CC BY-NC; Fragmentarium: CC BY; Wikidata and the
Handschriftenportal: CC0).

## Caveats

- **Experimental**: extracted automatically and not manually validated by human
  experts. Use at your own risk.

- Derived by an automatic pipeline from the OCR of the printed catalogue; residual
  OCR noise in shelfmarks and library names is possible. The printed page is the
  authority; every row links to it.
- Facts only. Munk Olsen's catalogue is in copyright (CNRS / IRHT); this export
  carries no descriptions, incipits or commentary from it.
- Not yet included: the *Essais de plume* (Tome II, ch. lix) and later supplements.

## Changes since the previous export

- manuscript ids no longer present: 0
- new manuscript ids: 0
