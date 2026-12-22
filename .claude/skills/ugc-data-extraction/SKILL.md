---
name: ugc-data-extraction
description: Use when parsing, extracting, mapping or validating UGC Sri Lanka minimum Z-score cut-off PDFs (data/raw), editing pipeline/ extraction code, mappings/course_aliases.csv, or data/processed outputs.
---

# UGC cut-off PDF extraction

Turns UGC "Minimum Z-scores" PDFs into one tidy row per
(academic_year, syllabus, course, university, district). Code lives in
`pipeline/src/ugc_pipeline/`; tests in `pipeline/tests/`.

## Cutoffs schema (shared with the reference import)

`academic_year, exam_year, syllabus (combined|old|new), uni_code, course, university,
district_id, z, status, all_island_merit, aptitude_test, source, source_pdf, page,
course_name_raw, university_raw`. The pandera schema is `CUTOFF_SCHEMA` in
`ugc_pipeline/ingest_reference.py`; reuse it rather than writing a second one.

- **`uni_code`** is the column name for the UGC Uni-Code everywhere (never `unicode`).
  Extraction leaves it null; `build_dataset` fills it from `data/reference/unicodes.csv`
  (the Handbook Uni-Code list, `ugc_pipeline.handbook`) on (academic_year, course_id,
  university_id), and adds `course_id`, `university_id` and `stream_quota`. Extracted
  rows stay keyed on **(course, university)**.
- `z` is a float rounded to 4 decimals and parsed from the printed text; `district_id`
  is the slug from districts.csv.
- `data/processed/cutoffs_reference.parquet` is imported from a third-party dataset
  (see DATA_NOTICE.md). It doesn't cover 2017/18, and 2020/21 is new-syllabus only.

## Hard rules

- **Never modify `data/raw/`**; code never writes there. Fix problems in code or in
  `mappings/`. Record every PDF in `data/sources.json` (URL or origin, sha256, date).
- **Never invent or hand-type a number.** If a cell can't be read, fail validation and
  report it; do not guess.
- Every output row carries `source_pdf` (file name) and `page` (1-based PDF page).
- Z-scores are strings in the PDF: parse with exactly 4 decimals
  (`Decimal`, or a regex `^-?\d\.\d{4}$`), never through float formatting that could
  change digits.
- Write the failing test (usually a small fixture table) before changing the parser.

## How the PDFs are laid out

- Each table block = **course columns** across the top, **25 district rows** down the
  side, in the order of `data/reference/districts.csv` (`ugc_order`). That order is read
  from real PDFs by `pipeline/tests/test_district_order.py`; never hand-edit it. (It
  starts Colombo, Gampaha, Kalutara, **Matale, Kandy**: not alphabetical, not by province.)
- Column header = course name + university, sometimes with the Uni-Code, plus markers:
  - `*` → selection on all-island merit. Store `all_island_merit = true`. The printed
    cut-off can still differ by district (district floor rule: ARTS `*` did in
    2016/17–2020/21; since 2021/22 every `*` block repeats one value). Keep all 25
    per-district values; never collapse a `*` block.
  - `#` → aptitude/practical test required. Store `aptitude_test = true`.
  - Strip markers from the name _after_ recording them.
- **Multi-page blocks:** wide tables continue across pages. Header columns on page N+1
  continue the block from page N. Track page per cell, not per block.
- 2019/20 has separate **old** and **new** syllabus tables. Set `syllabus` to
  `'old'`/`'new'` (otherwise `'combined'`) and never merge them. The year folder name
  says which: `data/raw/2019_2020_old/`.
- Below the 25 district rows come merged footer rows (legend text); separate 1-column
  legend boxes can sit above or below the table. Some pages are notices with no table.
- Older PDFs (2016/17 and probably 2017/18) are stored portrait with `/Rotate 90`;
  pdfplumber and camelot both normalise them to an upright landscape page.
- Header text is `COURSE [*] [#] (University)`: split at the last `(...)` group.

## Extraction strategy (`ugc_pipeline.extract_pdf`)

1. **pdfplumber first**, via `ugc_pipeline.pdf_cells.read_page_table` (the table with
   the most cells, so legend boxes are skipped). It must give 25 district rows in
   districts.csv order (else `DistrictOrderError`) with one cell per header.
2. **camelot lattice fallback** for pages where the grid is broken:
   `camelot.read_pdf(path, pages=str(n), flavor="lattice", backend="pdfium")`. The
   pdfium backend needs no Ghostscript. Each fallback page is logged in
   `data/reports/extraction_<year>.md` and `.json`.
3. **Independent cross-check** of every cell (`ugc_pipeline.crosscheck`): camelot, or
   raw word coordinates (no grid) on pages the extractor read with camelot. A
   disagreement fails the run; unplaceable cells go to `manual_review_<year>.md`.
   Find rotated glyphs by their text matrix: pdfminer's `upright` flag is wrong for the
   UGC headers (float noise in the matrix).
4. Mark tests that need real PDFs with `@pytest.mark.needs_pdf` (skipped when absent).
   Unit tests use the synthetic PDFs from `tests/fixtures/make_fixtures.py`.

## Cell values → status

| Printed                                                | `status`      | `z`              |
| ------------------------------------------------------ | ------------- | ---------------- |
| `1.2345`                                               | `VALUE`       | `"1.2345"`       |
| `NQC`                                                  | `NQC`         | `null` — NEVER 0 |
| `-`, blank, `N/A`, course not offered in that district | `NOT_OFFERED` | `null`           |

Anything else: raise and list it in `data/reports/`.

## UGC Student Handbook (`ugc_pipeline.handbook`)

- Never commit Handbook PDFs, page crops or long passages (UGC copyright); commit only
  derived tables with year and page. PDFs live in `data/raw/handbooks/<yyyy_yyyy>/`
  (CI fetches 2025/26 into `data/external/ugc-handbooks/`).
- The Uni-Code list is the 4-column table headed COURSE OF STUDY | UNIVERSITY |
  UNI - CODE; its count must equal "In total, there are N Uni-Codes" (section 3.1).
  Other tables with codes (O/L requirements, special provisions, examples) are ignored.
- Section 2.2 gives course codes, proposed intakes, medium statements and eligibility.
  Only explicit, course-level statements are used; anything per-university, per-subject
  or ambiguous goes to `handbook_todo.md`.
- Handbook names reach cut-off names only through the alias tables (case, spaces and
  punctuation ignored; `&` ≠ `AND`). Course renames: `course_identity.py` rules (a)/(b);
  never merge on name similarity alone.
- `stream_quota` for stream-split columns comes from `mappings/stream_quota.csv`, which
  cites the cut-off PDF header and the Handbook clause for each letter (A/B).

## Course name → canonical course (→ `uni_code`)

Map header text with `mappings/course_aliases.csv`
(`alias,uni_code,course_name_en,academic_year_from,academic_year_to,notes`). `alias` is
the printed name with `*`/`#` stripped and whitespace collapsed. The `uni_code` column is
empty until the Handbook phase fills it. University names map through
`mappings/university_aliases.csv`. Normalise whitespace, case and line breaks before
lookup. **An unmapped alias is an error**: add a row to the CSV (with the PDF page in
`notes`); don't fuzzy-match silently.

## Validation checks (pandera schema + tests)

- Exactly 25 districts per (year, syllabus, course, university); ids from districts.csv.
- `status ∈ {VALUE, NQC, NOT_OFFERED}`; `z` null iff status ≠ VALUE.
- `z` was printed as `^-?\d\.\d{4}$` and is in [-3.5, 3.5].
- `all_island_merit` / `aptitude_test` agree with the `*` / `#` in `course_name_raw`.
- `*` courses keep 25 per-district rows; their values may differ (never collapse).
- No duplicate keys; `source_pdf` and `page` are non-null.
- Once `uni_code` is filled, it exists in the alias table for that year.
- Year-over-year jumps greater than 1.0 for the same course and district are flagged
  in the report (not auto-fixed).

## Reading PDFs for checks

Never trust `pdftotext -layout` for cell positions: it misplaces rows in 2016/17 and
can't read the rotated headers. Use `ugc_pipeline.pdf_cells` (pdfplumber table grid):
`uv run python -m ugc_pipeline.pdf_cells <pdf> <page> [district]`.
To read one cell with all three readers (grid, camelot, words):
`uv run python -m ugc_pipeline.crosscheck <pdf> <page> "<course as printed>" "<university>" "<district>"`.

## After extracting

`uv run python extract_pdf.py --year <yyyy_yyyy>` writes
`data/processed/cutoffs_extracted_<year>.parquet` and the reports. For years the
reference also covers, run `reconcile.py` (mismatch must stay below 0.5%; overrides
only when the second reader confirms our value). Then `python -m
ugc_pipeline.build_dataset` rebuilds `cutoffs.parquet` and `coverage.md`. Finally run
the **data-auditor** agent (random cells read with pdfplumber and camelot) and paste its
PASS/FAIL into the PR. New course names (renames like "&" vs "AND") are listed in the
PR, not merged, until the uni_code phase.
