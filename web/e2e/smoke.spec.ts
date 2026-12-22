import { expect, test } from '@playwright/test'

test('home page shows the question and the unofficial-estimate notice', async ({ page }) => {
  await page.goto('/')

  await expect(
    page.getByRole('heading', { level: 1, name: 'Estimate your 2026/27 university options' }),
  ).toBeVisible()
  await expect(page.getByRole('note', { name: /unofficial estimate/i })).toBeVisible()
})

test('a student gets estimated options and builds a list', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('District').selectOption('kandy')
  await page.getByLabel('A/L stream').selectOption('PHYS')
  await page.getByLabel('Z-score').fill('1.6')
  await page.getByRole('button', { name: 'See my estimated options' }).click()

  await expect(
    page.getByRole('heading', { level: 1, name: 'Your estimated options' }),
  ).toBeVisible()
  const cards = page.getByRole('list', { name: 'Estimated options' }).getByRole('article')
  await expect(cards.first()).toBeVisible()
  await cards.first().getByRole('button', { name: 'Add to my list' }).click()
  await page.getByRole('link', { name: /My list \(1\)/ }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'My preference list' })).toBeVisible()
  await expect(page.getByText(/No placement:/).first()).toBeVisible()
})
