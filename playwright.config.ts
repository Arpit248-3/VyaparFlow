import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests/browser',
  timeout: 60_000,
  workers: 1,
  use: { baseURL: process.env.VYAPARFLOW_TEST_ORIGIN ?? 'http://127.0.0.1:5173' },
})
