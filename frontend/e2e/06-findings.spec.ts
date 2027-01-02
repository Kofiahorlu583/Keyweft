import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { ensureDemo, openApp, openFindings, type Project } from './helpers'
import { FindingsPage } from './pages'

let demo: Project
test.beforeEach(async ({ page, request }) => {
  demo = await ensureDemo(request)
  await openApp(page, demo.id, '/app')
})

test('severity filters combine, live in the URL and can be cleared', async ({ page, request }) => {
  const all = await openFindings(request, demo.id)
  const count = (...s: string[]) => all.filter((f) => s.includes(f.severity)).length
  const f = new FindingsPage(page)
  await f.goto()
  await expect(f.rows).toHaveCount(all.length)
  await f.severity('High').click()
  await expect(f.rows).toHaveCount(count('high'))
  await f.severity('Medium').click()
  await expect(f.rows).toHaveCount(count('high', 'medium'))
  await expect(page).toHaveURL(/severity=high(%2C|,)medium/)
  await page.reload()
  await expect(f.rows).toHaveCount(count('high', 'medium'))
  await page.getByRole('button', { name: 'Clear filters' }).click()
  await expect(f.rows).toHaveCount(all.length)
})

test('a search with no match explains itself and can be undone', async ({ page }) => {
  const f = new FindingsPage(page)
  await f.goto()
  await f.search.fill('zzz-no-such-variable')
  await expect(page.getByText('No findings match these filters')).toBeVisible()
  await f.search.fill('')
  await expect(f.rows.first()).toBeVisible()
})

test('a single result is counted in the singular', async ({ page }) => {
  const f = new FindingsPage(page)
  await f.goto('?q=HEALTHCHECK_URL')
  await expect(f.rows).toHaveCount(1)
  await expect(page.getByText('1 finding', { exact: true })).toBeVisible()
})

test('unknown filter values in the URL fall back to the defaults', async ({ page, request }) => {
  const all = await openFindings(request, demo.id)
  const f = new FindingsPage(page)
  await f.goto('?status=bogus&severity=urgent')
  await expect(f.status('Open')).toHaveAttribute('aria-checked', 'true')
  await expect(f.rows).toHaveCount(all.length)
})

for (const format of ['JSON', 'CSV', 'Markdown'] as const) {
  test(`findings export as ${format}`, async ({ page, request }) => {
    const all = await openFindings(request, demo.id)
    const f = new FindingsPage(page)
    await f.goto()
    const d = await f.export(format)
    expect(d.suggestedFilename()).toMatch(new RegExp(`^keyweft-.*\\.${{ JSON: 'json', CSV: 'csv', Markdown: 'md' }[format]}$`))
    const text = readFileSync(await d.path(), 'utf8')
    for (const x of all) expect(text).toContain(x.variable)
    if (format === 'JSON') expect(JSON.parse(text).findings).toHaveLength(all.length)
  })
}

test('the global search opens with the slash key', async ({ page }) => {
  await expect(page.getByRole('heading', { level: 1 })).toContainText(demo.name)
  await page.keyboard.press('/')
  await page.keyboard.type('JWT')
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/status=all&q=JWT/)
  await expect(new FindingsPage(page).search).toHaveValue('JWT')
})
