import { expect, test } from '@playwright/test'
import { ensureDemo, openApp, openFindings, trackErrors, type Finding } from './helpers'

test('a fix is previewed, needs approval, is applied with a rescan, and can be undone', async ({ page, request }) => {
  const done = trackErrors(page)
  const demo = await ensureDemo(request)
  const target = (await openFindings(request, demo.id)).find((f: Finding) => f.fix)
  expect(target, 'the demo should offer at least one automatic fix').toBeTruthy()
  const file = target!.fix!.file
  const view = async () => (await (await request.get(`/api/projects/${demo.id}/files/view?path=${encodeURIComponent(file)}`)).json()).lines as string[]
  const before = await view()

  await openApp(page, demo.id, `/app/findings/${target!.id}`)
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await page.getByRole('button', { name: 'Preview change' }).click()

  const dialog = page.getByRole('dialog', { name: 'Review proposed change' })
  await expect(dialog).toBeVisible()
  await expect(dialog.getByText(file).first()).toBeVisible()
  await expect(dialog.getByText(/sha256 [0-9a-f]+/)).toBeVisible()

  // Nothing is written until the reviewer ticks the approval box.
  const apply = dialog.getByRole('button', { name: 'Approve and apply' })
  await expect(apply).toBeDisabled()
  expect(await view()).toEqual(before)
  await dialog.getByRole('checkbox').check()
  await expect(apply).toBeEnabled()
  await apply.click()

  await expect(page.getByText('Change applied')).toBeVisible()
  await expect(dialog).toBeHidden()
  // The rescan runs on its own and closes the finding.
  await expect(page.getByText('Fixed', { exact: true })).toBeVisible({ timeout: 30_000 })
  expect(await view()).not.toEqual(before)

  await page.getByRole('button', { name: 'Undo' }).click()
  await expect(page.getByText('Change undone')).toBeVisible()
  await expect(page.getByText(/^(Open|Regressed)$/).first()).toBeVisible({ timeout: 30_000 })
  expect(await view()).toEqual(before)
  done()
})

test('a finding can be ignored and reopened', async ({ page, request }) => {
  const demo = await ensureDemo(request)
  const target = (await openFindings(request, demo.id)).at(-1)!
  await openApp(page, demo.id, `/app/findings/${target.id}`)
  await page.getByRole('button', { name: 'Ignore' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Ignore' }).click()
  await expect(page.getByText('Finding ignored')).toBeVisible()
  await expect(page.getByText('Ignored', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Reopen' }).click()
  await expect(page.getByText('Open', { exact: true })).toBeVisible()
})
