// Renders public/og-image.png (1200×630, text only, no logos) with the app's own font.
// Run from web/: node scripts/og-image.mjs  (needs: pnpm exec playwright install chromium)
import { readFileSync } from 'node:fs'
import path from 'node:path'

import { chromium } from '@playwright/test'

const root = path.resolve(import.meta.dirname, '..')
const font = readFileSync(
  path.join(
    root,
    'node_modules/@fontsource-variable/noto-sans/files/noto-sans-latin-wght-normal.woff2',
  ),
).toString('base64')
const mark = readFileSync(path.join(root, 'public/favicon.svg'), 'utf8')

const html = `<!doctype html><html lang="en"><head><style>
@font-face { font-family: 'Noto Sans'; src: url(data:font/woff2;base64,${font}) format('woff2'); font-weight: 100 900; }
* { margin: 0; box-sizing: border-box; }
body { width: 1200px; height: 630px; font-family: 'Noto Sans'; color: #1b1b1b; background: #e7f0ef;
  padding: 72px 80px; display: flex; flex-direction: column; }
.brand { display: flex; align-items: center; gap: 20px; font-size: 30px; font-weight: 650; color: #0f5e5a; }
.brand svg { width: 64px; height: 64px; }
h1 { margin-top: 56px; font-size: 64px; line-height: 1.12; font-weight: 750; letter-spacing: -0.01em; max-width: 1000px; }
.pill { margin-top: auto; align-self: flex-start; font-size: 26px; font-weight: 600; color: #fff;
  background: #0f5e5a; border-radius: 999px; padding: 12px 28px; }
.note { margin-top: 18px; font-size: 24px; color: #5f5f5f; }
</style></head><body>
<div class="brand">${mark}UGC Course Predictor</div>
<h1>Estimate your Sri Lankan university options from your district, stream and A/L Z-score</h1>
<div class="pill">Unofficial estimate · based on past UGC cut-offs</div>
<div class="note">Free · not affiliated with the University Grants Commission</div>
</body></html>`

const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1200, height: 630 } })
await page.setContent(html)
await page.evaluate(() => document.fonts.ready)
await page.screenshot({ path: path.join(root, 'public/og-image.png') })
await browser.close()
