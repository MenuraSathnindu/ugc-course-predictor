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
