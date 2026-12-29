import { expect, test } from '@playwright/test'
import { ensureDemo, noHorizontalOverflow, openApp, openFindings } from './helpers'

test('landing page fits a phone screen', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await noHorizontalOverflow(page)
})

test('app pages fit a phone screen and the drawer navigates', async ({ page, request }) => {
  const demo = await ensureDemo(request)
  await openApp(page, demo.id, '/app')
  await expect(page.getByRole('heading', { level: 1 })).toContainText(demo.name)
  await noHorizontalOverflow(page)

  await page.getByRole('button', { name: 'Open navigation' }).click()
  await page.getByRole('link', { name: /^Findings( \d+)?$/ }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Findings' })).toBeVisible()
  await noHorizontalOverflow(page)

  const f = (await openFindings(request, demo.id))[0]
  await page.goto(`/app/findings/${f.id}`)
  await expect(page.getByText('Suggested remediation')).toBeVisible()
  await noHorizontalOverflow(page)
})
