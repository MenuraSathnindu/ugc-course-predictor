import { expect, test, type Page } from '@playwright/test'

// The preview server sends the security headers from vercel.json (vite.config.ts), so the
// production build runs here under the production Content-Security-Policy.

type CspWindow = Window & { cspViolations: string[] }

/** Collect CSP violations (page and worker console, violation events), page errors and failed requests. */
async function watch(page: Page) {
  const problems: string[] = []
  page.on('console', (m) => {
    if (/content security policy|refused to/i.test(m.text())) problems.push(m.text())
  })
  page.on('pageerror', (e) => problems.push(`pageerror: ${e.message}`))
  page.on('requestfailed', (r) => problems.push(`failed: ${r.url()} ${r.failure()?.errorText}`))
  await page.addInitScript(() => {
    const w = window as unknown as CspWindow
    w.cspViolations = []
    document.addEventListener('securitypolicyviolation', (e) =>
      w.cspViolations.push(`${e.effectiveDirective} ${e.blockedURI}`),
    )
  })
  return async () => [
    ...problems,
    ...(await page.evaluate(() => (window as unknown as CspWindow).cspViolations)),
  ]
}

test('the preview sends the vercel.json security headers on pages, scripts and data', async ({
  request,
}) => {
  const home = await request.get('/')
  const html = await home.text()
  const script = html.match(/src="(\/assets\/index-[^"]+\.js)"/)![1]!
  for (const path of ['/', script, '/data/params.json', '/robots.txt']) {
    const h = (await request.get(path)).headers()
    expect(h['content-security-policy'], path).toContain("default-src 'self'")
    expect(h['content-security-policy'], path).toContain("frame-ancestors 'none'")
    expect(h['referrer-policy'], path).toBe('no-referrer')
    expect(h['x-content-type-options'], path).toBe('nosniff')
    expect(h['permissions-policy'], path).toContain('geolocation=()')
  }
  expect(html).not.toContain('__SITE_URL__')
  expect(html).toMatch(/<meta property="og:image" content="[^"]*\/og-image\.png"/)
})

test('the whole app works under the CSP: worker, data, fonts, dialog, drag and drop', async ({
  page,
  baseURL,
}) => {
  const problems = await watch(page)
  const workers: string[] = []
  page.on('worker', (w) => workers.push(w.url()))

  await page.goto('/')
  await page.getByRole('button', { name: 'How is my district decided?' }).click()
  const sheet = page.getByRole('dialog')
  await expect(sheet).toBeVisible()
  await sheet.getByRole('button', { name: 'Close' }).first().click()
  await expect(sheet).toBeHidden()

  await page.getByLabel('District').selectOption('kandy')
  await page.getByLabel('A/L stream').selectOption('PHYS')
  await page.getByLabel('Z-score').fill('1.6')
  await page.getByRole('button', { name: 'See my estimated options' }).click()
  const cards = page.getByRole('list', { name: 'Estimated options' }).getByRole('article')
  await expect(cards.first()).toBeVisible()
  await cards.first().getByRole('button', { name: 'Past cut-offs' }).click()
  await expect(cards.first().getByRole('table')).toBeVisible()
  await cards.nth(0).getByRole('button', { name: 'Add to my list' }).click()
  await cards.nth(1).getByRole('button', { name: 'Add to my list' }).click()

  await page.getByRole('link', { name: /My list \(2\)/ }).click()
  await expect(page.getByText(/No placement:/).first()).toBeVisible()
  const handle = page.getByRole('button', { name: /^Drag to reorder/ }).first()
  await handle.focus()
  await page.keyboard.press('Space')
  await page.keyboard.press('ArrowDown')
  await page.keyboard.press('Space')

  await page.goto('/#/about')
  // All three bundled font families load from this origin (font-src 'self').
  const fonts = await page.evaluate(async () => {
    const faces = [
      ['Noto Sans Variable', 'A'],
      ['Noto Sans Sinhala Variable', 'අ'],
      ['Noto Sans Tamil Variable', 'அ'],
    ] as const
    await Promise.all(faces.map(([f, t]) => document.fonts.load(`16px "${f}"`, t)))
    return faces.map(([f, t]) => document.fonts.check(`16px "${f}"`, t))
  })
  expect(fonts).toEqual([true, true, true])
  await page.waitForLoadState('networkidle')

  // The engine ran in its own same-origin worker file: no blob: or inline worker.
  expect(workers).toHaveLength(1)
  expect(workers[0]).toMatch(new RegExp(`^${baseURL}/assets/engine\\.worker-[\\w-]+\\.js$`))
  expect(await problems()).toEqual([])
})

test('the CSP is enforced: inline scripts, eval and other origins are refused', async ({
  page,
}) => {
  await page.goto('/')
  // Page-side probes: code run by page.evaluate itself is exempt from the eval check, and
  // csp-check.invalid would fail without a CSP too, so assert on the violation events.
  const result = await page.evaluate(async () => {
    const w = window as unknown as { inlineRan?: boolean; evalRan?: boolean }
    const seen: string[] = []
    document.addEventListener('securitypolicyviolation', (e) => seen.push(e.effectiveDirective))
    const script = document.createElement('script')
    script.textContent = 'window.inlineRan = true'
    document.head.append(script)
    setTimeout('window.evalRan = true', 0)
    await fetch('https://csp-check.invalid/').catch(() => undefined)
    await new Promise((r) => setTimeout(r, 300))
    return { inline: !!w.inlineRan, eval: !!w.evalRan, refused: seen.sort() }
  })
  expect(result).toEqual({
    inline: false,
    eval: false,
    refused: ['connect-src', 'script-src', 'script-src-elem'],
  })
})
