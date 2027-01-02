import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { expect, test } from '@playwright/test'
import { CLIENT, ensureDemo, openApp, type Project } from './helpers'
import { ProjectsPage, SettingsPage } from './pages'

function folder(name: string) {
  const dir = join(process.env.KEYWEFT_E2E_DATA!, 'fixtures', name)
  mkdirSync(dir, { recursive: true })
  writeFileSync(join(dir, '.env.example'), 'PORT=3000\nAPI_URL=\n')
  return dir
}

test('a project can be renamed and then deleted by typing its name', async ({ page }) => {
  await openApp(page, null, '/app/projects')
  const p = new ProjectsPage(page)
  await p.create('rename-me', folder('rename-me'))
  await expect(p.dialog.getByRole('cell', { name: '.env.example' })).toBeVisible()
  await p.dialog.getByRole('button', { name: 'Later' }).click()

  await page.getByRole('button', { name: 'Settings for rename-me' }).click()
  await p.dialog.getByLabel('Name').fill('renamed')
  await p.dialog.getByRole('button', { name: 'Save' }).click()
  await expect(p.row('renamed')).toBeVisible()

  await page.getByRole('button', { name: 'Delete renamed' }).click()
  const confirm = p.dialog.getByRole('button', { name: 'Delete permanently' })
  await expect(confirm).toBeDisabled()
  const box = p.dialog.getByLabel(/to confirm/)
  await expect(box).toBeFocused()
  // Typed without pauses: focus used to jump out of the box after each letter.
  await page.keyboard.type('renamed')
  await expect(box).toHaveValue('renamed')
  await confirm.click()
  await expect(p.row('renamed')).toHaveCount(0)
})

test('a name made of spaces cannot be submitted', async ({ page }) => {
  await openApp(page, null, '/app/projects')
  const p = new ProjectsPage(page)
  await p.openNew()
  await p.dialog.getByLabel('Project name').fill('   ')
  await p.dialog.getByLabel('Folder path').fill(folder('blank'))
  await expect(p.dialog.getByRole('button', { name: 'Create & discover' })).toBeDisabled()
})

test('a failed upload shows the reason and leaves no empty project', async ({ page, request }) => {
  const count = async () => ((await (await request.get('/api/projects')).json()) as Project[]).length
  const before = await count()
  await page.route('**/upload', (r) => r.fulfill({ status: 413, json: { error: 'Upload exceeds the total size limit.' } }))
  await openApp(page, null, '/app/projects')
  const p = new ProjectsPage(page)
  await p.openNew()
  await p.dialog.getByLabel('Project name').fill('orphan')
  await p.dialog.getByRole('radio', { name: 'Upload folder' }).click()
  await p.dialog.locator('input[type=file]').setInputFiles(folder('orphan'))
  await expect(p.dialog.getByText('1 configuration file selected')).toBeVisible()
  await p.dialog.getByRole('button', { name: 'Create & discover' }).click()
  await expect(p.dialog.getByRole('alert')).toContainText('exceeds the total size limit')
  await expect.poll(count).toBe(before)
})

test('exclusions can be added and removed, but not one that hides everything', async ({ page, request }) => {
  const demo = await ensureDemo(request)
  await openApp(page, demo.id, '/app')
  const s = new SettingsPage(page)
  await s.goto()
  await s.addExclusion('*')
  await expect(page.getByText('This would hide every finding', { exact: false })).toBeVisible()
  await s.addExclusion('LEGACY_*', 'retired service')
  await expect(page.getByText('Exclusion added')).toBeVisible()
  await expect(page.getByRole('cell', { name: 'retired service' })).toBeVisible()
  await page.getByRole('button', { name: 'Remove exclusion' }).click()
  await expect(page.getByText('No exclusions.')).toBeVisible()
})

test('extra secret names are saved, and invalid ones are refused', async ({ page, request }) => {
  const demo = await ensureDemo(request)
  await openApp(page, demo.id, '/app')
  const s = new SettingsPage(page)
  await s.goto()
  const box = page.getByLabel('Additional sensitive name tokens')
  await box.fill('not valid!')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Invalid tokens')).toBeVisible()
  await box.fill('vault')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Secret detection updated')).toBeVisible()
  await page.reload()
  await expect(box).toHaveValue('VAULT')
  await request.put('/api/settings', { headers: CLIENT, data: {} })
})
