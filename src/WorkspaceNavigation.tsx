import { useLayoutEffect, useRef } from 'react'
import {
  BookOpen,
  CalendarDays,
  ChartNoAxesColumn,
  ChefHat,
  ClipboardCheck,
  ClipboardList,
  Croissant,
  Ellipsis,
  FlaskConical,
  Inbox,
  Package,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  SquarePen,
  Users,
  Wallet,
  X,
} from 'lucide-react'
import type { Bakery } from './bakery'
import { useText } from './language'

const primary = [
  ['today-overview', 'Today', CalendarDays],
  ['intake', 'Intake', SquarePen],
  ['inbox', 'Inbox', Inbox],
  ['orders', 'Orders', ClipboardList],
  ['stock-overview', 'Stock', Package],
] as const

const secondary = [
  ['approvals', 'Approvals', ClipboardCheck],
  ['catalogue', 'Catalogue', BookOpen],
  ['kitchen', 'Kitchen', ChefHat],
  ['customers', 'Customers', Users],
  ['payments', 'Payments', Wallet],
  ['reports', 'Reports', ChartNoAxesColumn],
  ['lab', 'Reliability Lab', FlaskConical],
  ['settings', 'Settings', Settings],
] as const

const sections = [...primary, ...secondary]
export type WorkspaceSection = (typeof sections)[number][0]

export function currentSection(): WorkspaceSection {
  const id = window.location.hash.slice(1)
  return sections.find(([section]) => section === id)?.[0] ?? 'today-overview'
}

export function Brand({ compact = false }: { compact?: boolean }) {
  return <div className="brand">
    <div className="brand-mark"><Croissant size={22} aria-hidden="true" /></div>
    {!compact && <h1>VyaparFlow</h1>}
  </div>
}

export function WorkspaceNavigation({
  active,
  bakery,
  collapsed,
  onToggleCollapse,
  drawerOpen,
  onSetDrawerOpen,
}: {
  active: WorkspaceSection
  bakery?: Bakery | null
  collapsed: boolean
  onToggleCollapse: () => void
  drawerOpen: boolean
  onSetDrawerOpen: (open: boolean) => void
}) {
  const t = useText()
  const more = useRef<HTMLButtonElement>(null)

  useLayoutEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && drawerOpen) {
        onSetDrawerOpen(false)
        more.current?.focus()
        return
      }
      if (event.key === '[' && !event.ctrlKey && !event.metaKey && !event.altKey) {
        const tag = (document.activeElement?.tagName || '').toLowerCase()
        if (['input', 'textarea', 'select'].includes(tag) || (document.activeElement as HTMLElement)?.isContentEditable) {
          return
        }
        onToggleCollapse()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [drawerOpen, onSetDrawerOpen, onToggleCollapse])

  const counts: Partial<Record<WorkspaceSection, number>> = bakery
    ? {
        approvals: bakery.drafts.length,
        inbox: bakery.threads.filter(th => th.waiting).length,
        orders: bakery.orders.filter(o => !['cancelled', 'fulfilled'].includes(o.status)).length,
        'stock-overview': bakery.stock.filter(s => s.low_stock).length,
      }
    : {}

  function link([id, label, Icon]: (typeof sections)[number]) {
    const badge = counts[id]
    const translated = t(label)
    return <a
      key={id}
      href={'#' + id}
      title={collapsed ? translated : undefined}
      aria-label={collapsed ? translated : undefined}
      aria-current={active === id ? 'location' : undefined}
      onClick={() => {
        onSetDrawerOpen(false)
        if (currentSection() === id && window.location.hash) document.getElementById(id)?.focus()
      }}
    >
      <Icon size={20} aria-hidden="true" />
      <span className={collapsed ? 'nav-label sr-only' : 'nav-label'}>{translated}</span>
      {badge !== undefined && badge > 0 && (
        <span className="nav-badge" aria-hidden="true">{badge}</span>
      )}
    </a>
  }

  return <>
    {drawerOpen && (
      <div
        className="drawer-backdrop"
        role="presentation"
        onClick={() => onSetDrawerOpen(false)}
      />
    )}
    <nav className={'workspace-nav' + (collapsed ? ' collapsed' : '')} aria-label={t('Bakery workspace')}>
      <div className="sidebar-brand">
        <Brand compact={collapsed} />
        <button
          type="button"
          className="quiet collapse-toggle"
          aria-expanded={!collapsed}
          aria-label={collapsed ? t('Expand sidebar ([)') : t('Collapse sidebar ([)')}
          title={collapsed ? t('Expand sidebar ([)') : t('Collapse sidebar ([)')}
          onClick={onToggleCollapse}
        >
          {collapsed ? <PanelLeftOpen size={18} aria-hidden="true" /> : <PanelLeftClose size={18} aria-hidden="true" />}
        </button>
      </div>
      {primary.map(link)}
      <button
        ref={more}
        className="quiet nav-more"
        type="button"
        aria-expanded={drawerOpen}
        aria-controls="workspace-more"
        data-current={secondary.some(([id]) => id === active)}
        onClick={() => onSetDrawerOpen(!drawerOpen)}
      >
        <Ellipsis size={20} aria-hidden="true" />{t('More')}
      </button>
      <div id="workspace-more" className="secondary-links" data-expanded={drawerOpen}>
        <div className="drawer-head">
          <Brand />
          <button
            type="button"
            className="quiet"
            aria-label={t('Close')}
            onClick={() => onSetDrawerOpen(false)}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>
        {secondary.map(link)}
      </div>
      <div className="sidebar-shop">
        <span>WB</span>
        {!collapsed && <div>Whisk &amp; Bloom<small>{t('Sample bakery')}</small></div>}
      </div>
    </nav>
  </>
}
