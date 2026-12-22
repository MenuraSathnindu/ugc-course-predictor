import { expect, test } from '@playwright/test'

// The Z-score never leaves the device: no request URL or body may contain it, and the app
// talks to its own origin only (no analytics, no font or CDN requests).
const Z = '1.2345'
const forms = [Z, '1,2345', '1%2C2345', '12345']

test('no network request contains the Z-score, and all requests stay on this origin', async ({
  page,
  baseURL,
}) => {
  const seen: { url: string; body: string }[] = []
  page.on('request', (r) => seen.push({ url: r.url(), body: r.postData() ?? '' }))

  await page.goto('/')
  await page.getByLabel('District').selectOption('colombo')
  await page.getByLabel('A/L stream').selectOption('PHYS')
  await page.getByLabel('Z-score').fill('1,2345')
  await page.getByRole('button', { name: 'See my estimated options' }).click()
  const cards = page.getByRole('list', { name: 'Estimated options' }).getByRole('article')
  await expect(cards.first()).toBeVisible()
  await cards.first().getByRole('button', { name: 'Add to my list' }).click()
  await page.getByRole('link', { name: /My list \(1\)/ }).click()
  await expect(page.getByText(/No placement:/).first()).toBeVisible()
  await page.goto('/#/about')
  await page.reload()
  await page.waitForLoadState('networkidle')

  expect(seen.length).toBeGreaterThan(0)
  const origin = new URL(baseURL!).origin
  for (const r of seen) {
    expect(new URL(r.url).origin).toBe(origin)
    for (const f of forms) {
      expect(r.url).not.toContain(f)
      expect(r.body).not.toContain(f)
    }
  }
  expect(page.url()).not.toContain('2345')
})
