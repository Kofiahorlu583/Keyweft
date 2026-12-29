import { expect, test } from '@playwright/test'
import { ensureDemo, openApp, trackErrors } from './helpers'

test('overview shows the scan results', async ({ page, request }) => {
  const done = trackErrors(page)
  const demo = await ensureDemo(request)
  await openApp(page, demo.id, '/app')
  await expect(page.getByRole('heading', { level: 1 })).toContainText(demo.name)
  await expect(page.getByText('Demo data').first()).toBeVisible()
  await expect(page.getByText(/health/i).first()).toBeVisible()
  done()
})

test('findings can be filtered by severity and text', async ({ page, request }) => {
  const demo = await ensureDemo(request)
  await openApp(page, demo.id, '/app/findings')
  const rows = page.locator('table tbody tr')
  await expect(rows.first()).toBeVisible()
  const all = await rows.count()
  expect(all).toBeGreaterThan(5)

  await page.getByRole('textbox', { name: 'Filter findings' }).fill('JWT')
  await expect.poll(() => rows.count()).toBeLessThan(all)
  for (const t of await rows.allInnerTexts()) expect(t).toMatch(/JWT/i)
})

test('the configuration map selects files and switches to the matrix', async ({ page, request }) => {
  const done = trackErrors(page)
  const demo = await ensureDemo(request)
  await openApp(page, demo.id, '/app/map')
  await expect(page.getByRole('heading', { level: 1, name: 'Configuration Map' })).toBeVisible()

  const nodes = page.locator('[data-node]')
  await expect(nodes.first()).toBeVisible()
  expect(await nodes.count()).toBeGreaterThanOrEqual(4)

  const compose = page.getByRole('button', { name: /^docker-compose\.yml:/ })
  await compose.click()
  await expect(compose).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('complementary', { name: 'Selection details' })).toContainText('docker-compose.yml')

  await page.getByRole('button', { name: 'Zoom in' }).click()
  await page.getByRole('button', { name: 'Fit to screen' }).click()

  await page.getByRole('radio', { name: 'Variable matrix' }).click()
  await expect(page).toHaveURL(/view=matrix/)
  await expect(page.getByRole('cell', { name: 'JWT_SECRET' }).first()).toBeVisible()
  done()
})

test('every page in the sidebar renders without errors', async ({ page, request }) => {
  const done = trackErrors(page)
  const demo = await ensureDemo(request)
  await openApp(page, demo.id, '/app')
  const nav = page.getByRole('navigation', { name: 'Primary' })
  for (const [link, heading] of [['Projects', 'Projects'], ['Findings', 'Findings'], ['Scan History', 'Scan history'], ['Integrations', 'Integrations'], ['Settings', 'Settings']]) {
    await nav.getByRole('link', { name: new RegExp(`^${link}( \\d+)?$`) }).click()
    await expect(page.getByRole('heading', { level: 1, name: heading })).toBeVisible()
  }
  await nav.getByRole('link', { name: 'Overview', exact: true }).click()
  await expect(page.getByRole('heading', { level: 1 })).toContainText(demo.name)
  done()
})
