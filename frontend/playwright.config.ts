import { mkdtempSync, readdirSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { defineConfig, devices } from '@playwright/test'

// End-to-end tests run against a real Keyweft API and the Vite dev server, on
// their own ports so they never touch a dev instance or your real data.
//
// Each run gets an empty data directory under the system temp folder. It is a
// short path on purpose: the demo workspace is copied into it, and deep paths
// hit the Windows 260-character limit. The config is evaluated again in every
// worker, so the directory is created once and handed down through the
// environment. Leftovers from earlier runs are removed first (the API holds
// files open until it stops, so a run cannot clean up after itself on Windows).
if (!process.env.KEYWEFT_E2E_DATA) {
  for (const d of readdirSync(tmpdir())) {
    if (d.startsWith('kw-e2e-')) rmSync(join(tmpdir(), d), { recursive: true, force: true, maxRetries: 2 })
  }
  process.env.KEYWEFT_E2E_DATA = mkdtempSync(join(tmpdir(), 'kw-e2e-'))
}

const API_PORT = Number(process.env.KEYWEFT_E2E_API_PORT || 8775)
const WEB_PORT = Number(process.env.KEYWEFT_E2E_WEB_PORT || 5183)
const python = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3')

export default defineConfig({
  testDir: './e2e',
  // The tests share one API and one data directory, and some change files in
  // the demo workspace, so they run one at a time in a fixed order.
  workers: 1,
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }], ['junit', { outputFile: 'test-results/junit.xml' }]] : 'list',
  use: {
    baseURL: `http://127.0.0.1:${WEB_PORT}`,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    // PW_CHANNEL=msedge or chrome uses an installed browser instead of
    // Playwright's own Chromium download.
    ...(process.env.PW_CHANNEL ? { channel: process.env.PW_CHANNEL } : {}),
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } }, testIgnore: /mobile\.spec/ },
    { name: 'mobile', use: { ...devices['Pixel 7'] }, testMatch: /mobile\.spec/ },
    // Other browser engines run the read-only journeys, in CI (KEYWEFT_ALL_BROWSERS=1).
    ...(process.env.KEYWEFT_ALL_BROWSERS ? [
      { name: 'firefox', use: { ...devices['Desktop Firefox'] }, testMatch: /(01-landing|04-explore|06-findings)\.spec/ },
      { name: 'webkit', use: { ...devices['Desktop Safari'] }, testMatch: /(01-landing|04-explore|06-findings)\.spec/ },
    ] : []),
  ],
  webServer: [
    {
      command: `${python} run_api.py --port ${API_PORT}`,
      cwd: resolve(import.meta.dirname, '..'),
      url: `http://127.0.0.1:${API_PORT}/api/meta`,
      env: { KEYWEFT_DATA_DIR: process.env.KEYWEFT_E2E_DATA, KEYWEFT_ALLOWED_ROOTS: process.env.KEYWEFT_E2E_DATA },
      reuseExistingServer: false,
      timeout: 60_000,
      stdout: 'ignore',
    },
    {
      // --bypass-lock: Vite refuses a second dev server for the same project,
      // and a normal one may already be running on 5173 while you work.
      command: `npx vite --port ${WEB_PORT} --strictPort --bypass-lock`,
      url: `http://127.0.0.1:${WEB_PORT}`,
      env: { KEYWEFT_API_PORT: String(API_PORT) },
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
})
