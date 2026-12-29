import { expect, type APIRequestContext, type Page } from '@playwright/test'

// State-changing API calls need this header; the server rejects them without it.
export const CLIENT = { 'X-Keyweft-Client': 'test' }

export interface Project { id: string; name: string; is_demo: boolean; last_scan_id: string | null }
export interface Finding {
  id: string; title: string; variable: string; severity: string; status: string
  fix: { file: string; summary: string } | null; affected_files: string[]
}

export async function waitForScan(request: APIRequestContext, pid: string, sid: string) {
  await expect.poll(async () => {
    const r = await request.get(`/api/projects/${pid}/scans/${sid}`)
    return (await r.json()).status
  }, { timeout: 30_000, message: 'scan did not finish' }).toBe('completed')
}

/** The demo project, created and scanned through the API if the UI tests have not made one. */
export async function ensureDemo(request: APIRequestContext): Promise<Project> {
  const projects: Project[] = await (await request.get('/api/projects')).json()
  let demo = projects.find((p) => p.is_demo)
  if (!demo) {
    const r = await request.post('/api/projects/demo', { headers: CLIENT })
    expect(r.ok(), await r.text()).toBeTruthy()
    demo = await r.json() as Project
  }
  if (!demo.last_scan_id) {
    const r = await request.post(`/api/projects/${demo.id}/scans`, { headers: CLIENT })
    expect(r.ok(), await r.text()).toBeTruthy()
    await waitForScan(request, demo.id, (await r.json()).id)
  }
  return demo
}

export async function openFindings(request: APIRequestContext, pid: string): Promise<Finding[]> {
  return (await request.get(`/api/projects/${pid}/findings?status=open&sort=severity`)).json()
}

/**
 * Open a page of the app with onboarding marked done and, if given, a project
 * selected. The init script runs on every navigation, so it only picks the
 * project when none is stored yet and later choices made in the UI survive.
 */
export async function openApp(page: Page, pid: string | null, path = '/app') {
  await page.addInitScript((id) => {
    localStorage.setItem('keyweft.onboarded', '1')
    if (id && !localStorage.getItem('keyweft.project')) localStorage.setItem('keyweft.project', id)
  }, pid)
  await page.goto(path)
}

/** Fail the test on any uncaught page error or console error. */
export function trackErrors(page: Page) {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`))
  page.on('console', (m) => { if (m.type() === 'error') errors.push(`console: ${m.text()}`) })
  return () => expect(errors, errors.join('\n')).toEqual([])
}

export async function noHorizontalOverflow(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(overflow, 'page scrolls sideways').toBeLessThanOrEqual(1)
}
