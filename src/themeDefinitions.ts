export type ThemeId =
  | 'saffron-patisserie'
  | 'berry-velvet'
  | 'emerald-bazaar'
  | 'royal-peacock'
  | 'midnight-ganache'

export type ThemeDefinition = {
  id: ThemeId
  name: string
  mode: 'Light' | 'Dark'
  palette: {
    canvas: string
    paper: string
    panel: string
    sidebarBg: string
    sidebarInk: string
    sidebarActiveBg: string
    sidebarActiveInk: string
    ink: string
    muted: string
    line: string
    accent: string
    onAccent: string
    secondary: string
    onSecondary: string
    successInk: string
    successBg: string
    warnInk: string
    warnBg: string
    dangerInk: string
    dangerBg: string
    charts: [string, string, string, string, string]
  }
}

export const THEMES: ThemeDefinition[] = [
  {
    id: 'saffron-patisserie',
    name: 'Saffron Patisserie',
    mode: 'Light',
    palette: {
      canvas: '#FFF7ED',
      paper: '#FFFFFF',
      panel: '#FFEDD5',
      sidebarBg: '#431407',
      sidebarInk: '#FFEDD5',
      sidebarActiveBg: '#FDBA74',
      sidebarActiveInk: '#431407',
      ink: '#29150A',
      muted: '#6B4226',
      line: '#FDBA74',
      accent: '#C2410C',
      onAccent: '#FFFFFF',
      secondary: '#0F766E',
      onSecondary: '#FFFFFF',
      successInk: '#166534',
      successBg: '#DCFCE7',
      warnInk: '#92400E',
      warnBg: '#FEF3C7',
      dangerInk: '#9F1239',
      dangerBg: '#FFE4E6',
      charts: ['#EA580C', '#0D9488', '#D97706', '#9333EA', '#E11D48'],
    },
  },
  {
    id: 'berry-velvet',
    name: 'Berry Velvet',
    mode: 'Light',
    palette: {
      canvas: '#FDF2F8',
      paper: '#FFFFFF',
      panel: '#FCE7F3',
      sidebarBg: '#500724',
      sidebarInk: '#FCE7F3',
      sidebarActiveBg: '#F9A8D4',
      sidebarActiveInk: '#500724',
      ink: '#3B0722',
      muted: '#7C2D52',
      line: '#F472B6',
      accent: '#BE185D',
      onAccent: '#FFFFFF',
      secondary: '#6D28D9',
      onSecondary: '#FFFFFF',
      successInk: '#065F46',
      successBg: '#D1FAE5',
      warnInk: '#92400E',
      warnBg: '#FEF3C7',
      dangerInk: '#991B1B',
      dangerBg: '#FEE2E2',
      charts: ['#DB2777', '#7C3AED', '#F59E0B', '#0891B2', '#16A34A'],
    },
  },
  {
    id: 'emerald-bazaar',
    name: 'Emerald Bazaar',
    mode: 'Light',
    palette: {
      canvas: '#ECFDF5',
      paper: '#FFFFFF',
      panel: '#D1FAE5',
      sidebarBg: '#064E3B',
      sidebarInk: '#D1FAE5',
      sidebarActiveBg: '#34D399',
      sidebarActiveInk: '#022C22',
      ink: '#052E16',
      muted: '#166534',
      line: '#6EE7B7',
      accent: '#047857',
      onAccent: '#FFFFFF',
      secondary: '#B45309',
      onSecondary: '#FFFFFF',
      successInk: '#14532D',
      successBg: '#BBF7D0',
      warnInk: '#92400E',
      warnBg: '#FEF3C7',
      dangerInk: '#9F1239',
      dangerBg: '#FFE4E6',
      charts: ['#059669', '#D97706', '#0284C7', '#E11D48', '#7C3AED'],
    },
  },
  {
    id: 'royal-peacock',
    name: 'Royal Peacock',
    mode: 'Light',
    palette: {
      canvas: '#EEF2FF',
      paper: '#FFFFFF',
      panel: '#E0E7FF',
      sidebarBg: '#1E1B4B',
      sidebarInk: '#E0E7FF',
      sidebarActiveBg: '#38BDF8',
      sidebarActiveInk: '#082F49',
      ink: '#1E1B4B',
      muted: '#3730A3',
      line: '#A5B4FC',
      accent: '#4338CA',
      onAccent: '#FFFFFF',
      secondary: '#0E7490',
      onSecondary: '#FFFFFF',
      successInk: '#115E59',
      successBg: '#CCFBF1',
      warnInk: '#92400E',
      warnBg: '#FEF3C7',
      dangerInk: '#9F1239',
      dangerBg: '#FFE4E6',
      charts: ['#4F46E5', '#06B6D4', '#EC4899', '#F59E0B', '#10B981'],
    },
  },
  {
    id: 'midnight-ganache',
    name: 'Midnight Ganache',
    mode: 'Dark',
    palette: {
      canvas: '#140E0C',
      paper: '#221815',
      panel: '#33241F',
      sidebarBg: '#0D0908',
      sidebarInk: '#FDE68A',
      sidebarActiveBg: '#F59E0B',
      sidebarActiveInk: '#140E0C',
      ink: '#FFF7ED',
      muted: '#FDBA74',
      line: '#573B30',
      accent: '#F59E0B',
      onAccent: '#140E0C',
      secondary: '#2DD4BF',
      onSecondary: '#042F2E',
      successInk: '#A7F3D0',
      successBg: '#064E3B',
      warnInk: '#FDE68A',
      warnBg: '#78350F',
      dangerInk: '#FECDD3',
      dangerBg: '#881337',
      charts: ['#F59E0B', '#2DD4BF', '#F472B6', '#A78BFA', '#34D399'],
    },
  },
]

function relativeLuminance(hex: string): number {
  const clean = hex.replace('#', '')
  const channels = [0, 2, 4].map(i => {
    const val = parseInt(clean.slice(i, i + 2), 16) / 255
    return val <= 0.03928 ? val / 12.92 : ((val + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
}

export function contrastRatio(foregroundHex: string, backgroundHex: string): number {
  const l1 = relativeLuminance(foregroundHex)
  const l2 = relativeLuminance(backgroundHex)
  const [light, dark] = l1 > l2 ? [l1, l2] : [l2, l1]
  return (light + 0.05) / (dark + 0.05)
}
