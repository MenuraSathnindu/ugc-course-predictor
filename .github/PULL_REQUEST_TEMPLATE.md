## Summary

<!-- What does this PR change, and why? -->

Closes #

## Type of change

- [ ] `feat` — new feature
- [ ] `fix` — bug fix
- [ ] `data` — data extraction / mapping / correction
- [ ] `chore` / `docs` / `refactor` / `test`

## How was this tested?

<!-- Commands you ran, screenshots for UI changes. -->

- [ ] Tests were written and committed **before** the implementation
- [ ] `cd pipeline && uv run pytest && uv run ruff check .` passes (if the pipeline changed)
- [ ] `pnpm lint && pnpm typecheck && pnpm test && pnpm build` passes (if the web app changed)

## Data checklist (skip if no data changed)

- [ ] No cut-off number was typed in by hand or invented
- [ ] Every new or changed row keeps `source_pdf` and `page`
- [ ] NQC stays null with status `NQC` (never `0`); Z-scores keep 4 decimals
- [ ] Nothing in `data/raw/` was edited
- [ ] The data-auditor spot-check ran and its PASS/FAIL result is pasted below

## UI checklist (skip if no UI changed)

- [ ] Every results view still renders `<EstimateNotice/>`
- [ ] Nothing suggests the result is official
