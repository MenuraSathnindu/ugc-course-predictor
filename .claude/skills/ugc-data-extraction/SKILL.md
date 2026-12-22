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
  It stays **null** until it's filled from the Handbook Uni-Code list (eligibility
  phase). Until then, rows are keyed on **(course, university)**.
- `z` is a float rounded to 4 decimals and parsed from the printed text; `district_id`
  is the slug from districts.csv.
- `data/processed/cutoffs_reference.parquet` is imported from a third-party dataset
  (see DATA_NOTICE.md). It doesn't cover 2017/18, and 2020/21 is new-syllabus only.

## Hard rules

- **Never edit `data/raw/`.** Fix problems in code or in `mappings/`.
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
  - `*` → 100% all-island merit. Store `merit_basis = 'ALL_ISLAND'`; the district is
    ignored when predicting (all 25 cells normally repeat one value).
  - `#` → aptitude/practical test required. Store `requires_aptitude = true`.
  - Strip markers from the name _after_ recording them.
- **Multi-page blocks:** wide tables continue across pages. Header columns on page N+1
  continue the block from page N. Track page per cell, not per block.
- 2019/20 has separate **old** and **new** syllabus tables. Set `syllabus` to
  `'old'`/`'new'` (otherwise `null`) and never merge them.

## Extraction strategy

1. **pdfplumber first:** `page.extract_tables()` with explicit
   `table_settings` (`vertical_strategy="lines"`, `horizontal_strategy="lines"`).
   Check that you got 25 district rows plus the header row.
2. **camelot lattice fallback** when pdfplumber gives merged or missing cells:
   `camelot.read_pdf(path, pages=str(n), flavor="lattice")`. Lattice needs
   Ghostscript. Mark tests that need it with `@pytest.mark.needs_ghostscript` and those
   that need real PDFs with `@pytest.mark.needs_pdf` (skipped when the file is absent).
3. Record which extractor produced each page (`extractor` column) for the report.

## Cell values → status

| Printed                                                | `status`      | `z`              |
| ------------------------------------------------------ | ------------- | ---------------- |
| `1.2345`                                               | `VALUE`       | `"1.2345"`       |
| `NQC`                                                  | `NQC`         | `null` — NEVER 0 |
| `-`, blank, `N/A`, course not offered in that district | `NOT_OFFERED` | `null`           |

Anything else: raise and list it in `data/reports/`.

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
- `*` courses: all VALUE cells in the block are normally equal (report exceptions).
- No duplicate keys; `source_pdf` and `page` are non-null.
- Once `uni_code` is filled, it exists in the alias table for that year.
- Year-over-year jumps greater than 1.0 for the same course and district are flagged
  in the report (not auto-fixed).

## Reading PDFs for checks

Never trust `pdftotext -layout` for cell positions: it misplaces rows in 2016/17 and
can't read the rotated headers. Use `ugc_pipeline.pdf_cells` (pdfplumber table grid):
`uv run python -m ugc_pipeline.pdf_cells <pdf> <page> [district]`.

## After extracting

Write `data/processed/cutoffs_<year>.parquet` and a summary report in `data/reports/`,
then run the **data-auditor** agent (30 random cells read from the PDF grid) and paste
its PASS/FAIL into the PR.
