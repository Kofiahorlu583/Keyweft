import { expect, test } from '@playwright/test'
import { trackErrors } from './helpers'

test.describe('landing page', () => {
  test('shows the product promise and both calls to action', async ({ page }) => {
    const done = trackErrors(page)
    await page.goto('/')
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Your configurations should never fall out of sync.')
    await expect(page.getByText('Keyweft maps the relationships between your environment variables, Docker configurations, and CI pipelines to catch configuration drift before it breaks your deployments.')).toBeVisible()
    await expect(page.getByRole('link', { name: 'Analyze a project' }).first()).toBeVisible()
    await expect(page.getByRole('link', { name: 'See how it works' }).first()).toBeVisible()
    done()
  })

  test('has every section and the anchors scroll to them', async ({ page }) => {
    await page.goto('/')
    for (const id of ['how', 'sources', 'drift', 'examples', 'ci', 'security', 'workflow', 'faq']) {
      await expect(page.locator(`section#${id}`), `section #${id}`).toHaveCount(1)
    }
    await page.getByRole('link', { name: 'See how it works' }).first().click()
    await expect(page).toHaveURL(/#how$/)
    await expect(page.locator('section#how')).toBeInViewport()
  })

  test('the security section makes no certification claims', async ({ page }) => {
    await page.goto('/')
    const text = await page.locator('section#security').innerText()
    expect(text).not.toMatch(/SOC ?2 (certified|compliant)|ISO ?27001 (certified|compliant)/i)
  })

  test('FAQ answers open one at a time', async ({ page }) => {
    await page.goto('/')
    const buttons = page.locator('#faq button[aria-expanded]')
    await expect(buttons.first()).toHaveAttribute('aria-expanded', 'true')
    await buttons.nth(1).click()
    await expect(buttons.nth(1)).toHaveAttribute('aria-expanded', 'true')
    await expect(buttons.first()).toHaveAttribute('aria-expanded', 'false')
    await expect(page.locator('#faq-1')).toBeVisible()
    await expect(page.locator('#faq-0')).toBeHidden()
  })

  test('theme toggle switches and persists', async ({ page }) => {
    await page.goto('/')
    const html = page.locator('html')
    await expect(html).toHaveAttribute('data-theme', 'dark')
    await page.getByRole('button', { name: 'Switch to light theme' }).click()
    await expect(html).toHaveAttribute('data-theme', 'light')
    await page.reload()
    await expect(html).toHaveAttribute('data-theme', 'light')
  })

  test('makes no requests to other hosts', async ({ page }) => {
    const foreign: string[] = []
    page.on('request', (r) => { if (new URL(r.url()).hostname !== '127.0.0.1') foreign.push(r.url()) })
    await page.goto('/')
    await page.waitForLoadState('networkidle')
    expect(foreign).toEqual([])
  })
})
