import { describe, expect, test } from 'vitest'
import { contrastRatio, THEMES } from './themeDefinitions'

describe('Phase 4 five themes WCAG AA contrast verification', () => {
  test('all 5 themes have 55 semantic foreground/background pairs at >= 4.5:1 contrast', () => {
    expect(THEMES).toHaveLength(5)
    for (const theme of THEMES) {
      const p = theme.palette
      const pairs: [string, string, string][] = [
        ['ink vs canvas', p.ink, p.canvas],
        ['ink vs paper', p.ink, p.paper],
        ['muted vs paper', p.muted, p.paper],
        ['ink vs panel', p.ink, p.panel],
        ['sidebarInk vs sidebarBg', p.sidebarInk, p.sidebarBg],
        ['sidebarActiveInk vs sidebarActiveBg', p.sidebarActiveInk, p.sidebarActiveBg],
        ['onAccent vs accent', p.onAccent, p.accent],
        ['onSecondary vs secondary', p.onSecondary, p.secondary],
        ['successInk vs successBg', p.successInk, p.successBg],
        ['warnInk vs warnBg', p.warnInk, p.warnBg],
        ['dangerInk vs dangerBg', p.dangerInk, p.dangerBg],
      ]
      for (const [label, fg, bg] of pairs) {
        expect(
          contrastRatio(fg, bg),
          `${theme.name} (${label}: ${fg} on ${bg})`,
        ).toBeGreaterThanOrEqual(4.5)
      }
      expect(p.charts).toHaveLength(5)
    }
  })
})
