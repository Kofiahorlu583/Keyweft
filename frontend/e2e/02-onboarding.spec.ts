import { expect, test } from '@playwright/test'
import { trackErrors } from './helpers'

test('onboarding with the demo workspace ends on a real finding', async ({ page }) => {
  const done = trackErrors(page)
  await page.goto('/')
  await page.getByRole('link', { name: 'Analyze a project' }).first().click()
  await expect(page).toHaveURL(/\/welcome$/)
  await expect(page.getByRole('heading', { name: 'Welcome to Keyweft' })).toBeVisible()

  await page.getByRole('button', { name: 'Get started' }).click()
  await page.getByRole('button', { name: /Demo workspace/ }).click()

  await expect(page.getByRole('heading', { name: 'Files to analyse' })).toBeVisible()
  await page.getByRole('button', { name: 'Discover files' }).click()

  await expect(page.getByRole('heading', { name: 'Discovered configuration' })).toBeVisible()
  for (const f of ['.env.example', 'docker-compose.yml', 'Dockerfile', '.github/workflows/deploy.yml']) {
    await expect(page.getByRole('listitem').filter({ hasText: f }).first()).toBeVisible()
  }
  await page.getByRole('button', { name: 'Run first scan' }).click()

  await expect(page.getByRole('heading', { name: 'How your files connect' })).toBeVisible({ timeout: 30_000 })
  await expect(page.getByText(/relationships carry drift/)).toBeVisible()
  await page.getByRole('button', { name: 'Next' }).click()

  await expect(page.getByRole('heading', { name: 'Investigate your first finding' })).toBeVisible()
  await page.getByRole('button', { name: 'Investigate' }).click()

  await expect(page).toHaveURL(/\/app\/findings\/[^/]+$/)
  await expect(page.getByText('Suggested remediation')).toBeVisible()
  await expect(page.getByText('High', { exact: true }).first()).toBeVisible()
  done()
})
