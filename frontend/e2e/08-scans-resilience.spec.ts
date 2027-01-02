import { expect, test } from '@playwright/test'
import { ensureDemo, openApp, openFindings } from './helpers'

test('a new scan joins the history and its details open from the keyboard', async ({ page, request }) => {
  const demo = await ensureDemo(request)
  await openApp(page, demo.id, '/app/scans')
  const rows = page.locator('table tbody tr')
  await expect(rows.first()).toBeVisible()
  const before = await rows.count()
  await page.getByRole('button', { name: 'Run scan' }).click()
  await expect(rows).toHaveCount(before + 1)

  const open = page.getByRole('button', { name: /^Scan details/ }).first()
  await open.focus()
  await page.keyboard.press('Enter')
  const details = page.getByRole('complementary', { name: 'Scan details' })
  await expect(details).toContainText('docker-compose.yml')
  await details.getByRole('button', { name: 'Close scan details' }).click()
  await expect(details).toHaveCount(0)
})

test('the app says so when the API is down, and recovers', async ({ page, request }) => {
  const demo = await ensureDemo(request)
  await page.route('**/api/**', (r) => r.abort())
  await openApp(page, demo.id, '/app')
  await expect(page.getByText('The Keyweft API is not reachable')).toBeVisible()
  await page.unroute('**/api/**')
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toContainText(demo.name)
})

test('a server error while loading findings offers a retry', async ({ page, request }) => {
  const demo = await ensureDemo(request)
  await page.route('**/findings?*', (r) => r.fulfill({ status: 500, json: { error: 'Internal error.' } }))
  await openApp(page, demo.id, '/app/findings')
  await expect(page.getByRole('alert')).toContainText('Internal error.')
  await page.unroute('**/findings?*')
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.locator('table tbody tr').first()).toBeVisible()
})

test('a slow API shows a loading state, not an empty list', async ({ page, request }) => {
  const demo = await ensureDemo(request)
  let release = () => {}
  const held = new Promise<void>((ok) => { release = ok })
  await page.route('**/findings?*', async (r) => { await held; await r.continue() })
  await openApp(page, demo.id, '/app/findings')
  await expect(page.getByText('Loading findings…')).toBeVisible()
  await expect(page.getByText('No open findings')).toHaveCount(0)
  release()
  await expect(page.locator('table tbody tr').first()).toBeVisible()
})

test('text from a scanned project is shown as text, never run as markup', async ({ page, request }) => {
  const demo = await ensureDemo(request)
  const [first] = await openFindings(request, demo.id)
  const evil = '<img src=x onerror="window.__xss=1">'
  await page.route('**/findings?*', (r) => r.fulfill({ json: [{ ...first, title: evil, variable: evil }] }))
  await openApp(page, demo.id, '/app/findings')
  await expect(page.getByText(evil).first()).toBeVisible()
  expect(await page.evaluate(() => (window as unknown as { __xss?: number }).__xss)).toBeUndefined()
})

test('unknown addresses get a not-found page', async ({ page, request }) => {
  const demo = await ensureDemo(request)
  await openApp(page, demo.id, '/app/nope')
  await expect(page.getByRole('heading', { name: 'Page not found' })).toBeVisible()
  await page.getByRole('link', { name: 'Go to the overview' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toContainText(demo.name)
  await page.goto('/app/findings/nope')
  await expect(page.getByRole('alert')).toContainText('Finding not found')
})
