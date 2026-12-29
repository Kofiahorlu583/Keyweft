import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { expect, test, type Page } from '@playwright/test'
import { openApp, waitForScan, type Project } from './helpers'

// Fake secrets, assembled at run time so no secret-shaped literal sits in the
// repository for secret scanners to flag. They only ever exist in a temp folder.
const TOKEN = 'ghp_' + 'Q7x2'.repeat(9)
const TOKEN2 = 'ghp_' + 'Lm4R'.repeat(9)
const PASSWORD = 'pw-' + Math.random().toString(36).slice(2, 12) + 'Zk9'

function makeProject(name: string) {
  const dir = join(process.env.KEYWEFT_E2E_DATA!, 'fixtures', name)
  mkdirSync(join(dir, 'src'), { recursive: true })
  // Declared twice with different values: the duplicate finding compares the
  // two values, which is exactly where a careless engine would print them.
  writeFileSync(join(dir, '.env.production'),
    `DATABASE_URL=postgres://app:${PASSWORD}@db:5432/payments\nDEPLOY_TOKEN=${TOKEN}\nPORT=3000\nDEPLOY_TOKEN=${TOKEN2}\n`)
  writeFileSync(join(dir, '.env.example'), 'DATABASE_URL=\nPORT=3000\n')
  writeFileSync(join(dir, 'docker-compose.yml'),
    'services:\n  api:\n    build: .\n    environment:\n      DATABASE_URL: ${DATABASE_URL}\n      PAYMENTS_API_KEY: ${PAYMENTS_API_KEY}\n')
  writeFileSync(join(dir, 'notes.txt'), 'not a configuration file\n')
  writeFileSync(join(dir, 'src', 'index.js'), 'console.log(process.env.PORT)\n')
  return dir
}

/** Record every API response body so the test can prove a secret never left the server. */
function recordApi(page: Page) {
  const bodies: Promise<string>[] = []
  page.on('response', (r) => { if (r.url().includes('/api/')) bodies.push(r.text().catch(() => '')) })
  return async () => (await Promise.all(bodies)).join('\n')
}

async function latestScan(page: Page, pid: string) {
  let sid = ''
  await expect.poll(async () => {
    const scans = await (await page.request.get(`/api/projects/${pid}/scans`)).json()
    sid = scans[0]?.id ?? ''
    return sid
  }).not.toBe('')
  await waitForScan(page.request, pid, sid)
}

test('an uploaded folder is scanned without ever showing its secret values', async ({ page }) => {
  const dir = makeProject('payments-upload')
  const apiText = recordApi(page)

  await openApp(page, null, '/app/projects?new=1')
  const dialog = page.getByRole('dialog', { name: 'New project' })
  await dialog.getByLabel('Project name').fill('payments-upload')
  await dialog.getByRole('radio', { name: 'Upload folder' }).click()
  await dialog.locator('input[type=file]').setInputFiles(dir)
  await expect(dialog.getByText('3 configuration files selected')).toBeVisible()
  // Only configuration files are sent; notes.txt and source code stay behind.
  await expect(dialog.getByText('3 other files stay on your machine', { exact: false })).toHaveCount(0)
  await expect(dialog.getByText(/other files? stays? on your machine/)).toBeVisible()
  await dialog.getByRole('button', { name: 'Create & discover' }).click()

  const disc = page.getByRole('dialog', { name: 'Discovered configuration' })
  await expect(disc.getByRole('cell', { name: '.env.production', exact: true })).toBeVisible()
  await expect(disc.getByRole('cell', { name: 'notes.txt' })).toHaveCount(0)
  await disc.getByRole('button', { name: 'Run scan' }).click()

  await expect(page).toHaveURL(/\/app$/)
  const projects: Project[] = await (await page.request.get('/api/projects')).json()
  const project = projects.find((p) => p.name === 'payments-upload')!
  await latestScan(page, project.id)

  // Walk the screens that show values and evidence.
  await page.reload()
  await expect(page.getByRole('heading', { level: 1 })).toContainText('payments-upload')
  await page.goto('/app/findings?status=all')
  const row = page.locator('table tbody tr', { hasText: 'DEPLOY_TOKEN' }).first()
  await expect(row).toBeVisible()
  await row.click()
  await expect(page.getByText('Suggested remediation')).toBeVisible()
  await expect(page.getByText(/DEPLOY_TOKEN/).first()).toBeVisible()
  const detailHtml = await page.content()

  await page.goto('/app/map?view=matrix')
  await expect(page.getByRole('cell', { name: 'DEPLOY_TOKEN' }).first()).toBeVisible()
  const mapHtml = await page.content()

  const everything = detailHtml + mapHtml + (await apiText())
  expect(everything).toContain('DEPLOY_TOKEN')
  expect(everything, 'the token value reached the browser').not.toContain(TOKEN)
  expect(everything, 'the second token value reached the browser').not.toContain(TOKEN2)
  expect(everything, 'the password reached the browser').not.toContain(PASSWORD)

  // The file viewer is the riskiest place; check it directly as well.
  const view = await (await page.request.get(`/api/projects/${project.id}/files/view?path=.env.production`)).json()
  expect(view.lines.join('\n')).toContain('DEPLOY_TOKEN')
  expect(view.lines.join('\n')).not.toContain(TOKEN)
  expect(view.lines.join('\n')).not.toContain(TOKEN2)
  expect(view.lines.join('\n')).not.toContain(PASSWORD)
})

test('a local folder outside the allowed roots is refused', async ({ page }) => {
  await openApp(page, null, '/app/projects?new=1')
  const dialog = page.getByRole('dialog', { name: 'New project' })
  await dialog.getByLabel('Project name').fill('outside')
  await dialog.getByLabel('Folder path').fill(process.cwd())
  await dialog.getByRole('button', { name: 'Create & discover' }).click()
  await expect(dialog.getByText(/outside KEYWEFT_ALLOWED_ROOTS/)).toBeVisible()
})

test('a local folder inside the allowed roots is discovered and scanned', async ({ page }) => {
  const dir = makeProject('payments-local')
  await openApp(page, null, '/app/projects?new=1')
  const dialog = page.getByRole('dialog', { name: 'New project' })
  await dialog.getByLabel('Project name').fill('payments-local')
  await dialog.getByLabel('Folder path').fill(dir)
  await dialog.getByRole('button', { name: 'Create & discover' }).click()
  const disc = page.getByRole('dialog', { name: 'Discovered configuration' })
  await expect(disc.getByRole('cell', { name: 'docker-compose.yml' })).toBeVisible()
  await disc.getByRole('button', { name: 'Run scan' }).click()
  await expect(page).toHaveURL(/\/app$/)
  await expect(page.getByRole('heading', { level: 1 })).toContainText('payments-local')
  await expect(page.getByText('PAYMENTS_API_KEY').first()).toBeVisible({ timeout: 30_000 })
})

test('the API refuses state changes without the client header', async ({ request }) => {
  const r = await request.post('/api/projects/demo')
  expect(r.status()).toBe(403)
  const cross = await request.post('/api/projects/demo', { headers: { 'X-Keyweft-Client': 'test', Origin: 'https://evil.example' } })
  expect(cross.status()).toBe(403)
})
