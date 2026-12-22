# Contributing

Thanks for helping. This project shows students **estimates**, so getting the
data right matters more than adding features.

By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Ways to help

- **Report a data error.** Open _Issues → New issue → Data error_
  ([direct link](../../issues/new?template=data_error.yml)). Include the UGC
  PDF page so we can check it.
- **Report a bug or suggest a feature.** Use the matching issue template.
- **Send a pull request.** Read the steps below first.

## Development setup

Prerequisites: Node 22.12+ with [pnpm](https://pnpm.io), Python tooling via
[uv](https://docs.astral.sh/uv/) (uv installs Python 3.11 for you), and
`pdftotext` (poppler) if you work on data extraction.

```bash
# Web app
pnpm install
pnpm dev                     # http://localhost:5173
pnpm test                    # Vitest
pnpm lint && pnpm typecheck && pnpm build

# Data pipeline
cd pipeline
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

## Workflow

1. **Open an issue first** for anything bigger than a typo, so we can agree on
   the approach.
2. **Branch from `main`** using a prefix: `feat/…`, `fix/…`, `data/…`,
   `chore/…`, `docs/…`.
3. **Write the tests first** and commit them, then write the code that makes
   them pass. Every bug fix starts with a failing test.
4. **Keep commits small** and use
   [Conventional Commits](https://www.conventionalcommits.org/)
   (`feat:`, `fix:`, `data:`, `chore:`, `docs:`, `test:`, `refactor:`).
5. **Open a PR to `main`** and fill in the template. CI (pipeline and web) must
   pass.

## Data rules (non-negotiable)

- Never invent or hand-"fix" a cut-off number. Every value must trace back to a
  UGC PDF with `source_pdf` and `page`.
- Never edit files in `data/raw/`. Corrections go in the pipeline or in
  `mappings/`.
- `NQC` (no qualified candidates) is stored as null with status `NQC`, **never 0**.
- Z-scores keep 4 decimal places.
- Every results view must show the `<EstimateNotice/>` disclaimer.

## Licensing

Contributions are licensed under the project's [MIT licence](LICENSE). Data
belongs to its original publishers; see [DATA_NOTICE.md](DATA_NOTICE.md).
