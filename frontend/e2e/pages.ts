import { expect, type Locator, type Page } from '@playwright/test'

// Page objects: one place to change when a screen's markup changes.

export class FindingsPage {
  readonly rows: Locator
  readonly search: Locator
  constructor(readonly page: Page) {
    this.rows = page.locator('table tbody tr')
    this.search = page.getByRole('textbox', { name: 'Filter findings' })
  }
  async goto(query = '') {
    await this.page.goto(`/app/findings${query}`)
    await expect(this.page.getByRole('heading', { level: 1, name: 'Findings' })).toBeVisible()
  }
  severity(name: string) { return this.page.getByRole('button', { name, exact: true }) }
  status(name: string) { return this.page.getByRole('radio', { name: new RegExp(`^${name}`) }) }
  async export(format: 'JSON' | 'CSV' | 'Markdown') {
    await this.page.getByRole('button', { name: 'Export' }).click()
    const download = this.page.waitForEvent('download')
    await this.page.getByRole('menuitem', { name: new RegExp(`^${format}`) }).click()
    return download
  }
}

export class ProjectsPage {
  readonly dialog: Locator
  constructor(readonly page: Page) { this.dialog = page.getByRole('dialog') }
  row(name: string) { return this.page.locator('table tbody tr', { has: this.page.getByRole('button', { name, exact: true }) }) }
  async openNew() { await this.page.getByRole('button', { name: 'New project', exact: true }).click() }
  async create(name: string, path: string) {
    await this.openNew()
    await this.dialog.getByLabel('Project name').fill(name)
    await this.dialog.getByLabel('Folder path').fill(path)
    await this.dialog.getByRole('button', { name: 'Create & discover' }).click()
  }
}

export class SettingsPage {
  constructor(readonly page: Page) {}
  async goto() {
    await this.page.goto('/app/settings')
    await expect(this.page.getByRole('heading', { level: 1, name: 'Settings' })).toBeVisible()
  }
  async addExclusion(variable: string, reason = '') {
    await this.page.getByLabel('Variable glob').fill(variable)
    await this.page.getByLabel('Reason').fill(reason)
    await this.page.getByRole('button', { name: 'Add', exact: true }).click()
  }
}
