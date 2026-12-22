---
name: ugc-data-extraction
description: Use when parsing, extracting, mapping or validating UGC Sri Lanka minimum Z-score cut-off PDFs (data/raw), editing pipeline/ extraction code, mappings/course_aliases.csv, or data/processed outputs.
---

# UGC cut-off PDF extraction

Turns UGC "Minimum Z-scores" PDFs into one tidy row per
(academic_year, syllabus, course, university, district). Code lives in
`pipeline/src/ugc_pipeline/`; tests in `pipeline/tests/`.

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

| Printed                                                | `status`      | `z_score`        |
| ------------------------------------------------------ | ------------- | ---------------- |
| `1.2345`                                               | `VALUE`       | `"1.2345"`       |
| `NQC`                                                  | `NQC`         | `null` — NEVER 0 |
| `-`, blank, `N/A`, course not offered in that district | `NOT_OFFERED` | `null`           |

Anything else: raise and list it in `data/reports/`.

## Course name → Uni-Code

Map header text to a Uni-Code with `mappings/course_aliases.csv`
(`alias,uni_code,course_name_en,academic_year_from,academic_year_to,notes`).
Normalise whitespace, case and line breaks before lookup. **An unmapped alias is an
error**: add a row to the CSV (with the PDF page in `notes`); don't fuzzy-match silently.

## Validation checks (pandera schema + tests)

- Exactly 25 districts per (year, syllabus, course, university); ids from districts.csv.
- `status ∈ {VALUE, NQC, NOT_OFFERED}`; `z_score` null iff status ≠ VALUE.
- `z_score` matches `^-?\d\.\d{4}$` and is roughly in [-3, 4].
- `*` courses: all VALUE cells in the block are equal.
- No duplicate keys; `source_pdf` and `page` are non-null.
- Uni-Code exists in the alias table for that year.
- Year-over-year jumps greater than 1.0 for the same course and district are flagged
  in the report (not auto-fixed).

## After extracting

Write `data/processed/cutoffs_<year>.parquet` and a summary report in `data/reports/`,
then run the **data-auditor** agent (30 random cells vs `pdftotext`) and paste its
PASS/FAIL into the PR.
