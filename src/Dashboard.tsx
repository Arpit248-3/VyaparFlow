import { useEffect, useRef, useState } from 'react'
import type { PointerEvent } from 'react'
import {
  ArrowUpRight,
  BookOpen,
  CalendarCheck,
  Inbox,
  ReceiptIndianRupee,
} from 'lucide-react'
import type { Bakery, Day } from './bakery'
import { useLocale, useMoney, useText } from './language'

function Value({ value, currency }: { value: number; currency: boolean }) {
  const money = useMoney()
  const [shown, setShown] = useState(value)
  const previous = useRef(value)
  useEffect(() => {
    const start = previous.current
    previous.current = value
    if (start === value || matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setShown(value)
      return
    }
    const time = performance.now()
    let frame = 0
    function step(now: number) {
      const progress = Math.min(1, (now - time) / 280)
      const nextVal = start + (value - start) * (1 - (1 - progress) ** 3)
      const rounded = currency && start % 100 === 0 && value % 100 === 0
        ? Math.round(nextVal / 100) * 100
        : Math.round(nextVal)
      setShown(progress >= 1 ? value : rounded)
      if (progress < 1) frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [value])
  return <dd>
    <span className="sr-only">{currency ? money(value) : value}</span>
    <span aria-hidden="true">{currency ? money(shown) : shown}</span>
  </dd>
}

const tiltAllowed = '(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)'
function tilt(event: PointerEvent<HTMLElement>) {
  if (event.pointerType !== 'mouse' || !matchMedia(tiltAllowed).matches) return
  const card = event.currentTarget
  const box = card.getBoundingClientRect()
  card.style.setProperty('--rx', (0.5 - (event.clientY - box.top) / box.height) * 5 + 'deg')
  card.style.setProperty('--ry', ((event.clientX - box.left) / box.width - 0.5) * 6 + 'deg')
}

export function Metrics({
  bakery,
  onJump,
}: {
  bakery: Bakery
  onJump: (target: string) => void
}) {
  const t = useText()
  const money = useMoney()
  const { day } = bakery
  const waitingInbox = bakery.threads.filter(th => th.waiting).length
  const summary = bakery.catalogue_summary ?? {
    active_skus: bakery.catalogue.length,
    total_skus: bakery.catalogue.length,
    makeable_now: bakery.catalogue.filter(p => (p.available_units ?? 0) > 0).length,
    low_or_blocked_skus: bakery.catalogue.filter(p => (p.available_units ?? 0) === 0).length,
    average_price_paise: bakery.catalogue.length
      ? Math.round(bakery.catalogue.reduce((sum, p) => sum + p.price_paise, 0) / bakery.catalogue.length)
      : 0,
  }

  const cards = [
    {
      name: 'Scheduled Pickup Value',
      value: day.due_paise,
      currency: true,
      icon: CalendarCheck,
      tone: 'kpi-primary',
      target: 'reconciliation',
      detail: `${day.due_order_ids.length} ${t('Today’s orders')}`,
      badge: null as string | null,
    },
    {
      name: 'Verified Receipts vs. Outstanding',
      value: day.verified_paise,
      currency: true,
      icon: ReceiptIndianRupee,
      tone: 'kpi-secondary',
      target: 'weekly',
      detail: `${t('Currently unpaid on today’s pickups')}: ${money(day.outstanding_paise)}`,
      badge: day.refund_due_paise > 0 ? `${t('Refund due')}: ${money(day.refund_due_paise)}` : null,
    },
    {
      name: 'Pending Approvals & Inbox',
      value: bakery.drafts.length + waitingInbox,
      currency: false,
      icon: Inbox,
      tone: 'kpi-warn',
      target: 'attention',
      detail: `${bakery.drafts.length} ${t('Approvals')} · ${waitingInbox} ${t('Inbox')}`,
      badge: day.tasks.length > 0 ? `${day.tasks.length} ${t('action items')}` : null,
    },
    {
      name: 'Catalogue Readiness',
      value: summary.makeable_now,
      currency: false,
      icon: BookOpen,
      tone: 'kpi-catalogue',
      target: 'catalogue',
      detail: `${summary.active_skus} SKUs · ${t('Avg')} ${money(summary.average_price_paise)}`,
      badge: summary.low_or_blocked_skus > 0
        ? `${summary.low_or_blocked_skus} low/blocked`
        : `${summary.makeable_now}/${summary.active_skus} ready`,
    },
  ]

  return <dl className="metrics">
    {cards.map(({ name, value, currency, icon: Icon, tone, target, detail, badge }) =>
      <div className={'metric ' + tone} key={name} onPointerMove={tilt} onPointerLeave={event => {
        event.currentTarget.style.removeProperty('--rx')
        event.currentTarget.style.removeProperty('--ry')
      }}>
        <dt><button type="button" className="quiet" onClick={() => onJump(target)}>
          <span className="metric-icon"><Icon size={20} aria-hidden="true" /></span>
          <span>{t(name)}</span>
          <ArrowUpRight size={16} className="metric-link" aria-hidden="true" />
        </button></dt>
        <Value value={value} currency={currency} />
        <dd className="metric-sub">
          <span>{detail}</span>
          {badge && <span className="metric-pill">{badge}</span>}
        </dd>
      </div>)}
  </dl>
}

export function weekScale(days: Day[]) {
  const peak = Math.max(0, ...days.flatMap(row => [row.due_paise, row.verified_paise]))
  if (!peak) return 0
  const unit = 10 ** Math.floor(Math.log10(peak / 4))
  return Math.ceil(peak / (4 * unit)) * unit * 4
}

export function StatusChart({ counts }: { counts: Day['order_counts'] }) {
  const t = useText()
  const stages = ['confirmed', 'preparing', 'ready', 'fulfilled', 'cancelled'] as const
  const total = stages.reduce((sum, stage) => sum + (counts[stage] ?? 0), 0)
  let offset = 0
  return <div className="stage-chart">
    {total > 0 && <svg viewBox="0 0 100 100" aria-hidden="true">
      {stages.map(stage => {
        const size = (counts[stage] ?? 0) * 100 / total
        const start = offset
        offset += size
        return size > 0 && <circle key={stage} className={stage} cx="50" cy="50" r="41" pathLength="100"
          fill="none" strokeWidth="11" strokeDasharray={size + ' ' + (100 - size)} strokeDashoffset={-start} />
      })}
      <text x="50" y="50" textAnchor="middle" dominantBaseline="central">{total}</text>
    </svg>}
    <dl>{stages.map(stage => <div className="ledger-row" key={stage}>
      <dt className={stage}>{t(stage)}</dt><dd>{counts[stage] ?? 0}</dd>
    </div>)}</dl>
  </div>
}

export function WeekChart({ days }: { days: Day[] }) {
  const t = useText()
  const money = useMoney()
  const locale = useLocale()
  const [active, setActive] = useState<number | null>(null)
  const top = weekScale(days)
  if (!top) return <p className="chart-empty">{t('No pickups or verified receipts this week.')}</p>
  return <div className="chart">
    <div className="legend"><span>{t('Pickup value')}</span><span>{t('Received')}</span></div>
    <div className="plot">
      <div className="axis" aria-hidden="true">
        {[4, 3, 2, 1, 0].map(n => <span key={n}>{money(n * top / 4)}</span>)}
      </div>
      <div className="bars" onPointerLeave={event => { if (event.pointerType === 'mouse') setActive(null) }}
        onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setActive(null) }}>
        {days.map((day, i) => {
          const label = new Date(day.date + 'T12:00:00Z').toLocaleDateString(locale, { day: 'numeric', month: 'short', timeZone: 'UTC' })
          return <button key={day.date} className="bar-day" type="button"
            aria-label={label + ' · ' + t('Pickup value') + ' ' + money(day.due_paise) + ' · ' + t('Received') + ' ' + money(day.verified_paise)}
            onFocus={() => setActive(i)} onPointerEnter={() => setActive(i)} onClick={() => setActive(i)}
            onKeyDown={event => { if (event.key === 'Escape') setActive(null) }}>
            <span className="columns" aria-hidden="true">
              <i style={{ height: day.due_paise / top * 100 + '%' }} />
              <i style={{ height: day.verified_paise / top * 100 + '%' }} />
            </span>
            <span className="day-label">{label}</span>
            {active === i && <span className={'tooltip ' + (i < 2 ? 'start' : i > 4 ? 'end' : '')} aria-hidden="true">
              <b>{label}</b>{t('Pickup value')} {money(day.due_paise)}<br />{t('Received')} {money(day.verified_paise)}
            </span>}
          </button>
        })}
      </div>
    </div>
  </div>
}
