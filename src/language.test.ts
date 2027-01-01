import fs from 'node:fs'
import path from 'node:path'
import { describe, expect, test } from 'vitest'
import { hindi } from './language'
import { regional } from './regional'

const SKIP_UNIVERSAL = new Set(['English', 'Hindi (हिंदी)'])

describe('Multilingual UI completeness', () => {
  test('every t() key across all React components has translations in hi, kn, ta and te', () => {
    const srcDir = path.resolve(import.meta.dirname)
    const tsxFiles = fs.readdirSync(srcDir).filter(f => f.endsWith('.tsx'))
    const regex = /\bt\(\s*'([^'\\]+(?:\\.[^'\\]*)*)'\s*\)/g
    const keys = new Set<string>([
      'Scheduled Pickup Value',
      'Verified Receipts vs. Outstanding',
      'Pending Approvals & Inbox',
      'Catalogue Readiness',
      'Balanced 2-Column',
      'Operations Focus',
      'Wide Catalogue & Stock',
      'All',
      'Cakes',
      'Cupcakes',
      'Brownies',
      'Cookies',
      'Breads & Gift Boxes',
    ])
    for (const file of tsxFiles) {
      const text = fs.readFileSync(path.join(srcDir, file), 'utf8')
      for (const match of text.matchAll(regex)) {
        keys.add(match[1].replace(/\\'/g, "'"))
      }
    }

    expect(keys.size).toBeGreaterThan(200)
    const missingHi: string[] = []
    const missingKn: string[] = []
    const missingTa: string[] = []
    const missingTe: string[] = []

    for (const key of keys) {
      if (SKIP_UNIVERSAL.has(key)) continue
      if (!hindi[key]) missingHi.push(key)
      if (!regional[key]?.kn) missingKn.push(key)
      if (!regional[key]?.ta) missingTa.push(key)
      if (!regional[key]?.te) missingTe.push(key)
    }

    expect(missingHi, 'Missing Hindi keys').toEqual([])
    expect(missingKn, 'Missing Kannada keys').toEqual([])
    expect(missingTa, 'Missing Tamil keys').toEqual([])
    expect(missingTe, 'Missing Telugu keys').toEqual([])
  })
})
