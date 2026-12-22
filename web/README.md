# web

React 18 + TypeScript (strict) + Vite single-page app. Run commands from the
repo root (`pnpm dev`, `pnpm test`, `pnpm build`) or from this folder.

| Command          | What it does                                                     |
| ---------------- | ---------------------------------------------------------------- |
| `pnpm dev`       | Dev server at http://localhost:5173                              |
| `pnpm test`      | Vitest unit and component tests                                  |
| `pnpm test:e2e`  | Playwright smoke tests (run `pnpm exec playwright install` once) |
| `pnpm lint`      | oxlint                                                           |
| `pnpm typecheck` | `tsc -b`                                                         |
| `pnpm build`     | Type-check and production build                                  |

UI components come from shadcn/ui (`pnpm dlx shadcn@latest add <name>`).
Pipeline output JSON goes in `public/data/`.
