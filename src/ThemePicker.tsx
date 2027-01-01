import { useRef, useState } from 'react'
import { Check, Palette, X } from 'lucide-react'
import { useText } from './language'
import { THEMES, type ThemeId } from './themeDefinitions'

export function applyTheme(id: ThemeId) {
  document.documentElement.dataset.theme = id
  const def = THEMES.find(theme => theme.id === id)
  document.querySelector('meta[name="theme-color"]')?.setAttribute(
    'content',
    def?.palette.accent ?? getComputedStyle(document.documentElement).getPropertyValue('--paper').trim(),
  )
}

const stored = localStorage.getItem('vf-theme')
const initial: ThemeId = THEMES.find(theme => theme.id === stored)?.id ?? 'saffron-patisserie'
applyTheme(initial)

export function ThemePicker({ showSwatches = true }: { showSwatches?: boolean }) {
  const t = useText()
  const [active, setActive] = useState<ThemeId>(initial)
  const dialog = useRef<HTMLDialogElement>(null)

  function selectTheme(id: ThemeId) {
    applyTheme(id)
    localStorage.setItem('vf-theme', id)
    setActive(id)
  }

  return <div className="theme-controls">
    <button className="theme-button quiet" aria-label={t('Choose theme')} aria-haspopup="dialog"
      onClick={() => dialog.current?.showModal()}>
      <Palette size={19} aria-hidden="true" /><span>{t('Theme')}</span>
    </button>
    {showSwatches && (
      <div className="header-swatches" role="group" aria-label={t('Quick theme switcher')}>
        {THEMES.map(theme => <button
          key={theme.id}
          type="button"
          className="swatch-dot"
          title={`${theme.name} (${theme.mode})`}
          aria-label={`${theme.name} swatch`}
          aria-pressed={active === theme.id}
          onClick={() => selectTheme(theme.id)}
          style={{
            background: `linear-gradient(135deg, ${theme.palette.accent} 50%, ${theme.palette.secondary} 50%)`,
            borderColor: active === theme.id ? 'var(--ink)' : 'var(--line)',
          }}
        />)}
      </div>
    )}
    <dialog ref={dialog} aria-labelledby="theme-title" className="theme-dialog"
      onClick={event => { if (event.target === dialog.current) dialog.current.close() }}>
      <div>
        <div className="dialog-heading">
          <h2 id="theme-title">{t('Choose theme')}</h2>
          <button className="quiet" aria-label={t('Close')} onClick={() => dialog.current?.close()}>
            <X size={20} aria-hidden="true" />
          </button>
        </div>
        {THEMES.map(theme => <button key={theme.id} className="theme-choice quiet"
          aria-pressed={active === theme.id} onClick={() => selectTheme(theme.id)}>
          <span className={'swatch ' + theme.id} aria-hidden="true">
            <i style={{ background: theme.palette.sidebarBg }} />
            <i style={{ background: theme.palette.accent }} />
            <i style={{ background: theme.palette.secondary }} />
          </span>
          <span>
            {theme.name}
            <small className="theme-mode-tag">{theme.mode}</small>
          </span>
          {active === theme.id && <Check size={19} aria-hidden="true" />}
        </button>)}
      </div>
    </dialog>
  </div>
}
