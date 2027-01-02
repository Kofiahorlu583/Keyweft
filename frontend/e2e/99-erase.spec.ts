import { expect, test } from '@playwright/test'
import { ensureDemo, openApp } from './helpers'
import { SettingsPage } from './pages'

// Destructive, so the file name puts it last. Later projects recreate what they need.
test('erasing all data needs the exact word and then leaves nothing', async ({ page, request }) => {
  const demo = await ensureDemo(request)
  await openApp(page, demo.id, '/app')
  const s = new SettingsPage(page)
  await s.goto()
  await page.getByRole('button', { name: 'Erase all Keyweft data' }).click()
  const erase = page.getByRole('button', { name: 'Erase everything' })
  const box = page.getByLabel('Type DELETE to confirm')
  await box.fill('delete')
  await expect(erase).toBeDisabled()
  await box.fill('')
  await page.keyboard.type('DELETE')
  await expect(box).toHaveValue('DELETE')
  await erase.click()
  await expect(page.getByText('All Keyweft data erased')).toBeVisible()
  expect(await (await request.get('/api/projects')).json()).toEqual([])
})
