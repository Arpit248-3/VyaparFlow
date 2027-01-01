import { afterEach, expect, it, vi } from 'vitest'
import { checkConnection } from './connection'

afterEach(() => vi.unstubAllGlobals())

it.each([
  [200, 'ready', true],
  [503, 'unavailable', false],
  [200, 'unexpected', false],
] as const)('interprets %i and %s', async (status, value, expected) => {
  vi.stubGlobal('fetch', async () => Response.json({ status: value }, { status }))
  expect(await checkConnection(new AbortController().signal)).toBe(expected)
})
