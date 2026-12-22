# ugc-pipeline

Python 3.11 package that extracts minimum Z-score cut-offs from UGC Sri Lanka
PDFs, validates them, and writes the processed tables and web JSON.

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run ugc-pipeline
```

See `.claude/skills/ugc-data-extraction/SKILL.md` for extraction rules.

## Reference dataset import

```bash
uv run python ingest_reference.py --fetch   # fetch pinned dataset into data/external/, then import
uv run python ingest_reference.py           # re-import from an existing fetch
```

Writes `data/processed/cutoffs_reference.parquet`, `mappings/course_aliases.csv`,
`mappings/university_aliases.csv` and `data/reports/reference_summary.md`.

## Audit helper

```bash
uv run python -m ugc_pipeline.pdf_cells <pdf> <page> [district]
```

Prints a PDF page's course headers and district rows read from the table grid.

## Official PDF extraction (2017/18 onwards, and every future year)

Put the official PDF in `data/raw/<start>_<end>/` (for example `data/raw/2026_2027/`;
use `2020_2021_old` / `_new` for split syllabus years) and record it in
`data/sources.json` (URL or origin, sha256, download date). Code never writes to
`data/raw/`.

```bash
uv run python extract_pdf.py --year 2025_2026   # or --all
uv run python reconcile.py                      # 2023/24-2025/26 vs the reference
uv run python -m ugc_pipeline.aptitude_check     # # markers per year, read from headers
uv run python -m ugc_pipeline.build_dataset      # data/processed/cutoffs.parquet
```

- `extract_pdf` reads each page with the `pdf_cells` grid. A broken grid falls back to
  camelot lattice (pdfium backend, no Ghostscript), logged in `extraction_<year>.md`.
  The run fails on wrong district order, a cell that isn't a 4-decimal number / NQC /
  blank, values in footer rows, a value in a header-less column, or any course or
  university name missing from `mappings/` (listed in `unmapped_<year>.md`).
- Every cell is then re-read independently (`ugc_pipeline.crosscheck`): camelot, or raw
  word coordinates on pages the extractor read with camelot. Any disagreement fails the
  run (`crosscheck_<year>.md`); cells it can't place go to `manual_review_<year>.md`.
- `reconcile` compares with the reference cell by cell. A mismatch becomes an override
  only when the independent reading confirms our value (`overrides.md`).
- `build_dataset` merges reference rows, our extra years and overrides into
  `cutoffs.parquet`, and writes `coverage.md`.

## UGC Student Handbooks (Uni-Codes, streams, EDDs)

Download the English Handbook from ugc.ac.lk into `data/raw/handbooks/<yyyy_yyyy>/`,
record it in `data/sources.json` (`kind: "handbook"`, URL, sha256, `text_layer`), then:

```bash
uv run python -m ugc_pipeline.handbook --year 2026_2027   # one Handbook, then rebuild
uv run python -m ugc_pipeline.handbook --all              # every Handbook with text
```

This reads the PDF (`data/processed/handbook_<year>.json`, derived fields only), then
writes `data/reference/unicodes.csv`, `data/reference/course_stream.csv` (from the
newest Handbook), `course_id` / `university_id` in `mappings/`, and
`data/reports/handbook_todo.md`, `rename_candidates.md`, `edd_check.md`, and rebuilds
`cutoffs.parquet`. Handbook PDFs are never committed (UGC copyright).

- `course_stream.csv` is derived from the Handbook, except where the maintainer has
  decided a code: `mappings/course_stream_decisions.csv` (`course_code`, space-separated
  `streams`, `has_subject_prerequisite`, `rule_note`, `decided`) replaces that code's rows
  and keeps the Handbook clause and page. Codes still undecided go in
  `mappings/eligibility_uncertain.csv` (`eligibility_uncertain = true`); a code cannot be
  in both files.
- Handbook names are matched to cut-off courses through `mappings/course_aliases.csv`
  by name key. Where two canonical names share a key, an explicit, year-scoped row in
  `mappings/handbook_course_aliases.csv` (`academic_year`, `uni_code`, `course_raw`,
  `course_name_en`, `notes` with pages) decides it; the printed name must match.
- `data/reference/stream_quota_series.csv` (written by `build_dataset`) gives the
  streams of each split series: the members in `stream_quota_members.csv`, where the
  member `*REST*` (used by `OTHER`) means every stream of the course in
  `course_stream.csv` except those of its other series. A rule that leaves no stream, or
  a label without members, stops the build.
- `course_proposed_intake` is the **course-level** total printed in section 2.2 for the
  course code, repeated on every Uni-Code of that course. It is **not** the intake of
  one university. It is empty where a code has no single printed total (e.g. Music 068,
  listed per institute); `intake_source` gives the clause and PDF page.
- `media` is filled only from an explicit course-level statement (`media_source`).
- `has_history` is true when the course has a cut-off at that university in an earlier
  year than the Handbook's; empty when the Handbook names are not in the alias tables.
- Image-only Handbooks (2016/17, 2017/18, 2018/19, 2021/22) are recorded but not read.

Check one cell with all three readers:

```bash
uv run python -m ugc_pipeline.crosscheck <pdf> <page> "<course as printed>" "<university>" "<district>"
```

Test fixtures are synthetic PDFs: regenerate them with
`uv run python tests/fixtures/make_fixtures.py`.

## Back-test and params.json

```bash
uv run python -m ugc_pipeline.backtest
```

Writes `web/public/data/params.json` (estimator, residual pools q1..q99, label
thresholds, P clamp, `data_version` = sha256 of a canonical CSV of `cutoffs.parquet`, and an
`accuracy` block with the held-out numbers the app's About page shows),
`web/src/engine/__fixtures__/golden.json` (20 cases for the TS engine) and
`data/reports/backtest.md`. Rolling origins 2021/22–2024/25 tune the choice; 2025/26 is
held out and only reported. Tuning-set coverage, Brier and labels are leave-one-origin-out.
Rerun it whenever `cutoffs.parquet` changes: `test_backtest.py` checks that the
committed golden fixture and `data_version` match the data.

## Web data export

```bash
uv run python -m ugc_pipeline.export_web
```

Run it after the back-test. Writes, stamped with params.json's `data_version`:

- `web/public/data/courses.json`: the 2025/26 Uni-Codes with course and university
  names, eligible streams and the cut-off series of split courses (resolved from
  `course_stream.csv` and `stream_quota_series.csv`), prerequisites, rule note,
  aptitude test, all-island merit, media, proposed intake, `has_history` and the
  Handbook year and page. A course lists exactly the streams `course_stream.csv` allows
  (split courses: `stream_quota_series.csv`); `OTHER` = "other relevant subject
  combinations" (§2.2.8.2) and is a choice on the form. Exception: a §2.2.8 entry that names
  no stream (`OTHER`-only in `course_stream.csv`) is listed for every stream with
  `open_to_all_streams: true`;
- `web/public/data/series.json`: every cut-off series (old-syllabus 2019/20 dropped),
  one row per line; z per year is a number, `null` (NQC) or `"-"` (not published);
- `web/public/data/{districts,universities,streams}.json`;
- `web/src/engine/__fixtures__/{walks,estimates}.json`: Python reference results the
  TS engine must reproduce.

Size (gzip -9): series 179 KiB, courses 9 KiB, params 9 KiB, the rest under 2 KiB:
199 KiB in all. `test_export_web.py` fails above 1.5 MB and when a committed file differs
from a regeneration.
