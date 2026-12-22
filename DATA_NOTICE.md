# Data notice

## Licence scope

The [MIT licence](LICENSE) covers **this project's source code only**. It does
not grant any rights over the data the application displays.

## University Grants Commission (UGC), Sri Lanka

Minimum Z-score cut-off data used by this project comes from publications of the
**University Grants Commission (UGC), Sri Lanka** — <https://www.ugc.ac.lk>. That
data is attributed to the UGC, and all rights in it remain with the UGC.

This project is **not affiliated with, sponsored by, or endorsed by the UGC** or
any Sri Lankan state university. Values may contain extraction errors. Always
verify against the official UGC publications and the official selection results
before making any decision.

Every extracted row records the source PDF and page number it came from, so any
value shown in the app can be traced back to the original document. If you find
a mismatch, please open a
[data error issue](.github/ISSUE_TEMPLATE/data_error.yml).

Original UGC PDFs are not redistributed in this repository (`data/raw/**/*.pdf`
is git-ignored); download them from ugc.ac.lk.

## Third-party datasets

<!-- List any additional datasets here: name, source URL, licence, how it is used. -->

### Sri Lanka UGC cut-offs dataset

- **Source:** <https://github.com/madukamalruk/sri-lanka-ugc-cutoffs-dataset>, pinned
  at commit `578ee9d008129163714862b3f319cf50465b5a78`
- **Licence:** MIT. Copyright (c) 2026 Geeganage Maduka Malruk. The full licence text,
  including the dataset's provenance notice, is kept in
  [`data/external/LICENSES/sri-lanka-ugc-cutoffs-dataset.LICENSE`](data/external/LICENSES/sri-lanka-ugc-cutoffs-dataset.LICENSE).
- **Provenance (from the dataset's notice):** the MIT licence covers that repository's
  extraction code, tests, schemas, mapping files and documentation. The Z-score values
  originate from official UGC Sri Lanka publications; the original PDFs remain subject
  to UGC copyright.
- **How we use it:** `pipeline/ingest_reference.py` maps its long-format table into
  `data/processed/cutoffs_reference.parquet` (2016/17 to 2025/26), and its course and
  university name mappings into `mappings/course_aliases.csv` and
  `mappings/university_aliases.csv`. Every row keeps the dataset's `source_pdf` and
  `page`, and `source` records the dataset and commit.
- **Coverage gaps:** 2017/18 is not in the dataset. 2020/21 is new-syllabus only in the
  dataset (unverified against UGC). See
  [`data/reports/reference_summary.md`](data/reports/reference_summary.md).
