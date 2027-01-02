import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { ensureDemo, openApp, openFindings } from './helpers'

// Automated rules catch only part of WCAG. The manual checks are in qa/CHECKLISTS.md.
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']

const SCREENS: [string, string][] = [
  ['landing', '/'], ['onboarding', '/welcome'], ['overview', '/app'], ['projects', '/app/projects'],
  ['new project dialog', '/app/projects?new=1'], ['map', '/app/map'], ['matrix', '/app/map?view=matrix'],
  ['findings', '/app/findings'], ['finding detail', ':finding'], ['scan history', '/app/scans'],
  ['integrations', '/app/integrations'], ['settings', '/app/settings'], ['not found', '/app/nope'],
]

for (const theme of ['dark', 'light']) {
  for (const [name, path] of SCREENS) {
    test(`${name} has no WCAG A or AA violations (${theme})`, async ({ page, request }) => {
      const demo = await ensureDemo(request)
      const url = path === ':finding' ? `/app/findings/${(await openFindings(request, demo.id))[0].id}` : path
      await page.emulateMedia({ reducedMotion: 'reduce' })
      await page.addInitScript((t) => localStorage.setItem('keyweft.theme', t), theme)
      await openApp(page, demo.id, url)
      await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible()
      await expect(page.getByText(/^Loading/)).toHaveCount(0)
      await page.waitForTimeout(300) // entry animations fade text in, which would read as low contrast
      const { violations } = await new AxeBuilder({ page }).withTags(TAGS).analyze()
      expect(violations.map((v) => `${v.id}: ${v.nodes.slice(0, 3).map((n) => `${n.target} (${n.any[0]?.message ?? ''})`).join(' | ')}`)).toEqual([])
    })
  }
}

test('dialogs take focus, keep it inside, and give it back', async ({ page }) => {
  await openApp(page, null, '/app/projects')
  const opener = page.getByRole('button', { name: 'New project', exact: true })
  await opener.click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByLabel('Project name')).toBeFocused()
  for (let i = 0; i < 15; i++) {
    await page.keyboard.press('Tab')
    expect(await dialog.evaluate((d) => d.contains(document.activeElement))).toBe(true)
  }
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(opener).toBeFocused()
})

test('menus and option groups work from the keyboard', async ({ page, request }) => {
  const demo = await ensureDemo(request)
  await openApp(page, demo.id, '/app/findings')
  const button = page.getByRole('button', { name: 'Export' })
  await button.focus()
  await page.keyboard.press('Enter')
  await page.keyboard.press('ArrowDown')
  await expect(page.getByRole('menuitem').first()).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('menuitem')).toHaveCount(0)
  await expect(button).toBeFocused()

  await page.getByRole('radio', { name: /^Open/ }).focus()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByRole('radio', { name: /^Resolved/ })).toBeFocused()
  await expect(page).toHaveURL(/status=resolved/)
})

test('each page has its own title', async ({ page, request }) => {
  const demo = await ensureDemo(request)
  await openApp(page, demo.id, '/app')
  const seen = new Set<string>()
  const paths = ['/', '/app', '/app/projects', '/app/map', '/app/findings', '/app/scans', '/app/integrations', '/app/settings', '/app/nope']
  for (const path of paths) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible()
    seen.add(await page.title())
  }
  expect(seen.size).toBe(paths.length)
})
