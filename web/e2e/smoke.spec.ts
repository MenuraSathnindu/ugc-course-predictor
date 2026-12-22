import { expect, test } from '@playwright/test'

test('home page shows the title and the unofficial-estimate notice', async ({ page }) => {
  await page.goto('/')

  await expect(page.getByRole('heading', { level: 1, name: /ugc course predictor/i })).toBeVisible()
  await expect(page.getByRole('note', { name: /unofficial estimate/i })).toBeVisible()
})
