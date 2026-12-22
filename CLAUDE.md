# CLAUDE.md

## Purpose

Static web app that **estimates** which Sri Lankan state-university course (Uni-Code) a
student is likely to be selected for, from district, A/L stream and Z-score, using
historical UGC minimum Z-score cut-offs. It is an ESTIMATE tool and must **never** claim
to be official or affiliated with the UGC.

## Layout

```
pipeline/            Python 3.11 (uv): PDF extraction → validated tables → web JSON
  src/ugc_pipeline/  package code       tests/  pytest
web/                 React 18 + TS strict + Vite, Tailwind v4, shadcn/ui, Zustand,
                     Recharts, i18next. Tests: Vitest + Testing Library, Playwright (e2e/)
  src/components/    app components; src/components/ui = shadcn (generated)
  src/i18n/          i18next setup + locales/<lang>/common.json
  public/data/       pipeline output loaded by the app (incl. params.json)
data/raw/            original UGC PDFs, one folder per year (git-ignored, NEVER modified)
data/sources.json    provenance of every PDF in data/raw (URL/origin, sha256, date)
data/processed/      validated tables; cutoffs.parquet = merged dataset the app uses
data/reference/      hand-checked tables (districts.csv: 25 districts, 16 EDDs;
                     ugc_order = row order in UGC PDFs, checked by test_district_order.py)
data/reports/        extraction / audit reports
mappings/            course_aliases.csv and other alias tables
.claude/             skills (ugc-data-extraction, prediction-engine), agents (data-auditor), hooks
```

## Commands

```bash
# repo root (web)
pnpm install
pnpm dev | pnpm test | pnpm lint | pnpm typecheck | pnpm build
pnpm test:e2e            # Playwright; needs `pnpm --filter web exec playwright install`
pnpm format:check        # Prettier (CI runs this)

# pipeline/
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

A PostToolUse hook formats edited files automatically (Prettier / ruff format).

## Domain rules (must follow)

- **NQC** (no qualified candidates) = `null` value with status `'NQC'`. NEVER `0`.
- Z-scores have exactly **4 decimals**. Keep them as printed; never round differently.
- `*` after a course = selection on all-island merit, but the published cut-off can still
  differ by district (district floor rule; ARTS `*` did in 2016/17–2020/21). Always use the
  per-district value; never collapse `*` courses to one value.
- `#` after a course = aptitude/practical test required.
- 2019/20 has separate **'old'** and **'new'** syllabus rows. Never mix them in one series.
- Allocation = the **highest preference** in the student's ordered list whose cut-off
  they clear.
- Every results view renders `<EstimateNotice/>`.
- Never invent cut-off numbers. Every row keeps `source_pdf` + `page`.
- Never modify `data/raw/`; nothing in it is ever written by code. Record every PDF
  added there in `data/sources.json`.
- Cell statuses: `VALUE`, `NQC`, `NOT_OFFERED`.
- The Uni-Code column is always named `uni_code` (never `unicode`). It is filled from
  `data/reference/unicodes.csv` for years with a readable Handbook (2019/20, 2020/21,
  2022/23–2025/26) and null otherwise. Key a cut-off series on
  `(uni_code, stream_quota, district)` (plus syllabus); where `uni_code` is null use
  `(course_id, university_id)`. `stream_quota` is set only on stream-split columns
  (e.g. ARTS (SAB) - A/B, see `mappings/stream_quota.csv`).
- UGC Student Handbooks: the UGC holds sole publishing rights. Never commit Handbook
  PDFs, page renders/crops or long passages; commit only derived tables with year and
  page. New Handbook: record it in `data/sources.json`, then
  `uv run python -m ugc_pipeline.handbook --year <yyyy_yyyy>`. Open questions go to
  `data/reports/handbook_todo.md`; course renames are merged only with evidence
  (`data/reports/rename_candidates.md`, approvals in `mappings/course_merges.csv`).
- Cutoffs schema: `CUTOFF_SCHEMA` in `pipeline/src/ugc_pipeline/ingest_reference.py`.
  Reference data (2016/17–2025/26, no 2017/18; 2020/21 new syllabus only) is in
  `data/processed/cutoffs_reference.parquet`; credit is in DATA_NOTICE.md.
- Check PDF cells with `ugc_pipeline.pdf_cells` (pdfplumber grid), never `pdftotext -layout`.
  `python -m ugc_pipeline.crosscheck` reads one cell with pdfplumber, camelot and words.
- New year: PDF in `data/raw/<yyyy>_<yyyy>/`, then `extract_pdf --year`, `build_dataset`
  (see pipeline/README.md). Merged data: `data/processed/cutoffs.parquet`.

See `.claude/skills/ugc-data-extraction/SKILL.md` and
`.claude/skills/prediction-engine/SKILL.md` before touching those areas. Use the
`data-auditor` agent to spot-check extracted data against the PDFs.

## Workflow

- Plan first for any multi-file change; get approval before writing code.
- Write tests first and **commit them** before the implementation.
- Every bug fix starts with a failing test.
- Keep the prediction engine pure (no I/O, no React, no store access).
- Put user-facing strings in i18n locale files, not inline.

## Git

- One branch per phase: `feat/*`, `data/*`, `chore/*` (also `fix/*`, `docs/*`).
- Conventional Commits (`feat:`, `fix:`, `data:`, `chore:`, `docs:`, `test:`, `refactor:`).
- Small, focused commits.
- Open a PR to `main` with `gh pr create`, filling in `.github/PULL_REQUEST_TEMPLATE.md`.
- Never force-push `main`.
- **Ask before any `git push`.**

## Notes

- Windows dev machine: shell commands should work in Git Bash and on Ubuntu CI.
- shadcn components import `cn` from the `cn` package (official shadcn replacement
  for clsx + tailwind-merge).
- Licence: MIT for code only; UGC data attribution lives in DATA_NOTICE.md.
