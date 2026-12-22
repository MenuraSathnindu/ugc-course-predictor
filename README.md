# UGC Course Predictor (unofficial)

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Estimate which Sri Lankan state-university course (Uni-Code) you are likely to
be selected for, based on your **district**, **A/L subject stream** and
**Z-score**. The estimate uses historical minimum Z-score cut-offs published by
the University Grants Commission (UGC).

**Live site:** _coming soon_ (the link is added after the first deploy).

> [!WARNING]
> **This is an unofficial estimate tool.** It is not affiliated with, endorsed
> by, or connected to the University Grants Commission (UGC) or any university.
> Cut-offs change every year, and past cut-offs do not guarantee future
> selection. Official selections are made **only** by the UGC. Always check the
> official UGC handbook and results at <https://www.ugc.ac.lk>.

## What it does

- Looks up past minimum Z-score cut-offs for every course, district and
  academic year.
- Estimates how likely you are to clear each course's cut-off, labelled
  _Safe_, _Likely_, _Borderline_, _Reach_ or _Unlikely_.
- Walks through your ordered preference list the same way allocation does: you
  get the highest preference whose cut-off you clear.
- Links every number back to the UGC PDF and page it came from.

## Tech stack

| Area          | Tools                                                                                    |
| ------------- | ---------------------------------------------------------------------------------------- |
| Web app       | React 18, TypeScript (strict), Vite, Tailwind CSS, shadcn/ui, Zustand, Recharts, i18next |
| Web tests     | Vitest, Testing Library, Playwright                                                      |
| Data pipeline | Python 3.11, uv, pdfplumber, camelot-py, pandas, pyarrow, pandera                        |
| Quality       | ruff, pytest, oxlint, Prettier, GitHub Actions                                           |

The site is fully static. The pipeline turns UGC PDFs into JSON files that the
web app loads from `web/public/data/`.

## Repository layout

```
pipeline/         Python package that extracts and validates UGC cut-off data
web/              React single-page app
data/raw/         Original UGC PDFs (git-ignored, never edited)
data/processed/   Clean, validated tables produced by the pipeline
data/reference/   Hand-checked reference tables (e.g. districts.csv)
data/reports/     Extraction and validation reports
mappings/         Alias tables (e.g. course name → Uni-Code)
```

## Local setup

Prerequisites: Node 22.12+ with [pnpm](https://pnpm.io) and
[uv](https://docs.astral.sh/uv/). uv downloads Python 3.11 automatically.

```bash
git clone <this repo> && cd ugc-course-predictor

# Web app
pnpm install
pnpm dev            # starts the web app at http://localhost:5173
pnpm test           # unit tests
pnpm build          # production build in web/dist

# Data pipeline
cd pipeline
uv sync
uv run pytest
```

## Deploy

The site is static. `pnpm build` turns the committed data in `web/public/data/` into
`web/dist`; the pipeline does not run at deploy time, so the build needs no Python.
Vercel project settings:

- **Root Directory:** `web`. Keep "Include files outside the root directory in the
  Build Step" on: the pnpm workspace and lockfile are at the repository root.
- **Framework Preset:** Vite
- **Install Command:** `pnpm install --frozen-lockfile`
- **Build Command:** `pnpm build`
- **Output Directory:** `dist`
- **Node.js Version:** 24.x
- **Environment variable:** `ENABLE_EXPERIMENTAL_COREPACK=1`, so Vercel uses the pnpm
  version pinned in `package.json` (`packageManager`) instead of its default.

[`web/vercel.json`](web/vercel.json) repeats the preset and the commands, so they live in
code, and sets the security headers (a strict Content-Security-Policy) and caching:
hashed `assets/` are immutable, `data/*.json` and `index.html` are revalidated on every
visit, so a data update shows up as soon as it is deployed. `pnpm preview` and the e2e
tests serve the build with the same security headers. Link previews use absolute URLs from
Vercel's production domain; set `SITE_URL` to override. The preview image is
`web/public/og-image.png` (`node scripts/og-image.mjs` in `web/` redraws it).

To publish new data: run the pipeline, commit `web/public/data/`, and push.

Free tool, no ads, Vercel Hobby plan (non-commercial). If this ever gets ads or
sponsorship, move to Cloudflare Pages or a paid plan.

## Data sources

Cut-off data: **University Grants Commission (UGC), Sri Lanka**,
<https://www.ugc.ac.lk>, from the annual "Minimum Z-score" publications. All
rights in the data remain with the UGC. See [DATA_NOTICE.md](DATA_NOTICE.md).

If a number in the app doesn't match the UGC PDF, please open a
[data error issue](../../issues/new?template=data_error.yml).

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) and
the [Code of Conduct](CODE_OF_CONDUCT.md).

## Licence

Source code: [MIT](LICENSE) © 2026 Menura Sathnindu Gunasiri. The MIT licence
covers the code only, not the UGC data. See [DATA_NOTICE.md](DATA_NOTICE.md).
