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
