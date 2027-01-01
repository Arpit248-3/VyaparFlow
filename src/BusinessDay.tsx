import { useText, useMoney, useLocale } from './language'
import { useEffect, useState } from 'react'
import type { Bakery, Day, Draft, Order } from './bakery'
import { request } from './bakery'
import { Reply } from './Replies'
import { Metrics, WeekChart, StatusChart } from './Dashboard'
import { ArrowRight, CircleAlert, Clock3, Copy, CreditCard, Link2, RotateCcw, SquarePen } from 'lucide-react'
import { RazorpayModal } from './RazorpayModal'

type PaymentProps = {
  order: Order
  claims: Draft[]
  busy: boolean
  run: (operation: () => Promise<void>) => void
}

export function Payments({ order, claims, busy, run }: PaymentProps) {
  const t = useText()
  const money = useMoney()
  const { account } = order
  const [key, setKey] = useState(() => crypto.randomUUID())
  const [pending, setPending] = useState<{ path: string; label: string; data: object; revision: number } | null>(null)
  const [rzpOpen, setRzpOpen] = useState(false)
  const [linkResult, setLinkResult] = useState<{ short_url: string; amount_paise: number; mode: string } | null>(null)
  const [refundTarget, setRefundTarget] = useState<{ paymentId: string; maxPaise: number; amountInr: string } | null>(null)
  const [rzpError, setRzpError] = useState('')
  const path = '/orders/' + order.id
  const outstanding = account.outstanding_paise
  const stale = pending !== null && pending.revision !== order.revision
  function confirm() {
    if (!pending || stale) return
    run(async () => {
      await request(pending.path, { ...pending.data, revision: pending.revision, request_key: key })
      setKey(crypto.randomUUID())
      setPending(null)
    })
  }
  const net = account.verified_paise - account.refunded_paise
  async function createPaymentLink() {
    setRzpError('')
    await run(async () => {
      const created = await request<{ short_url: string; amount_paise: number; mode: string }>(
        '/payments/razorpay/payment-links',
        { order_id: order.id, payment_scope: 'full' },
      )
      setLinkResult(created)
    })
  }
  return <details className="payments" id={'payments-' + order.id}>
    <summary>{t('Mock payments')} · {outstanding ? money(outstanding) + ' ' + t('due') : t('No balance due')}</summary>
    <p>{t('Verified receipts')} {money(account.verified_paise)}</p>
    {order.status !== 'cancelled' && order.total_paise > 0 && net >= 0 && net + outstanding === order.total_paise &&
      <div className="payment-breakdown">
        <div className="stock-bar" aria-hidden="true">
          <span style={{ width: net / order.total_paise * 100 + '%' }} />
          <span style={{ width: outstanding / order.total_paise * 100 + '%' }} />
        </div>
        <div className="legend"><span>{t('Net received')} {money(net)}</span><span>{t('Outstanding')} {money(outstanding)}</span></div>
      </div>}
    {account.refunded_paise > 0 && <p>{t('Refunded')} {money(account.refunded_paise)}</p>}
    {order.status !== 'cancelled' && outstanding > 0 && <div className="rzp-actions">
      <button type="button" disabled={busy} onClick={() => setRzpOpen(true)}>
        <CreditCard size={16} aria-hidden="true" />{t('Collect via Razorpay (Test)')}
      </button>
      <button type="button" className="quiet" disabled={busy} onClick={() => void createPaymentLink()}>
        <Link2 size={16} aria-hidden="true" />{t('Create Test Payment Link')}
      </button>
    </div>}
    {linkResult && <div className="question" role="status">
      <p>
        <span className="rzp-badge" data-mode={linkResult.mode}>
          {linkResult.mode === 'RAZORPAY_TEST_MODE' ? 'RAZORPAY TEST LINK' : 'LOCAL SIMULATED LINK'}
        </span>{' '}
        {money(linkResult.amount_paise)}: <code>{linkResult.short_url}</code>
      </p>
      <button type="button" className="quiet" onClick={() => void navigator.clipboard?.writeText(linkResult.short_url)}>
        <Copy size={14} aria-hidden="true" />{t('Copy')}
      </button>
    </div>}
    {rzpError && <p className="question" role="alert">{rzpError}</p>}
    {rzpOpen && <RazorpayModal
      order={order}
      onClose={() => setRzpOpen(false)}
      onCompleted={() => run(async () => {})}
    />}
    {refundTarget && <div className="question">
      <p>{t('Issue Test Refund')} ({t('Max')} {money(refundTarget.maxPaise)})</p>
      <label>{t('Refund amount in rupees')}
        <input
          type="number"
          min="1"
          max={(refundTarget.maxPaise / 100).toFixed(2)}
          step="0.01"
          value={refundTarget.amountInr}
          onChange={e => setRefundTarget({ ...refundTarget, amountInr: e.target.value })}
        />
      </label>
      <button type="button" disabled={busy} onClick={() => {
        setRzpError('')
        run(async () => {
          await request('/payments/razorpay/refunds', {
            payment_id: refundTarget.paymentId,
            amount_paise: Math.round(Number(refundTarget.amountInr) * 100),
            reason: 'Owner issued Test Mode refund',
          })
          setRefundTarget(null)
        })
      }}>{t('Confirm Test Refund')}</button>
      <button type="button" className="quiet" onClick={() => setRefundTarget(null)}>{t('Go back')}</button>
    </div>}
    {pending ? <div className="question">
      <p>{pending.label}</p>
      {stale && <p>{t('The order changed. Open this confirmation again.')}</p>}
      <button disabled={busy || stale} onClick={confirm}>{t('Confirm')}</button>
      <button type="button" className="quiet" onClick={() => setPending(null)}>{t('Go back')}</button>
    </div> : <>
      {account.claims.map(claim => {
        const provider = claim.provider ?? 'OWNER_MANUAL_RECEIPT'
        const isManual = provider === 'OWNER_MANUAL_RECEIPT'
        const canRefund = !isManual && claim.status === 'verified' &&
          ['captured', 'partially_refunded'].includes(claim.payment_status ?? '')
        return <div key={claim.id} className="claim-row">
          <p className={'claim ' + claim.status}>
            {money(claim.amount_paise)} · {t(claim.status)} · {claim.reference}
            <span className="rzp-badge" data-mode={provider}>
              {provider === 'RAZORPAY_TEST_MODE'
                ? 'RAZORPAY TEST MODE — NO REAL MONEY'
                : provider === 'LOCAL_SIMULATED_MOCK'
                  ? 'LOCAL SIMULATED MOCK'
                  : 'MANUAL OWNER RECEIPT'}
            </span>
            {claim.payment_status && !isManual && <span className="order-state">{claim.payment_status}</span>}
          </p>
          {isManual && claim.status === 'reported' && <div className="flex gap-2">
            {(['verify', 'reject'] as const).map(action => <button key={action} className="quiet" disabled={busy}
              onClick={() => setPending({
                path: path + '/claims/' + claim.id + '/decision', data: { action }, revision: order.revision,
                label: action === 'verify'
                  ? t('Confirm simulated receipt of') + ' ' + money(claim.amount_paise) + '?'
                  : t('Reject this payment claim?'),
              })}>{action === 'verify' ? t('Verify receipt') : t('Reject claim')}</button>)}
          </div>}
          {canRefund && <div className="flex gap-2">
            <button type="button" className="quiet" disabled={busy} onClick={() => setRefundTarget({
              paymentId: claim.id,
              maxPaise: claim.amount_paise,
              amountInr: (claim.amount_paise / 100).toFixed(2),
            })}>
              <RotateCcw size={15} aria-hidden="true" />{t('Issue Test Refund')}
            </button>
          </div>}
        </div>
      })}
      {account.refund_due_paise > 0 && <button disabled={busy} onClick={() => setPending({
        path: path + '/refunds', label: t('Record a simulated refund of') + ' ' + money(account.refund_due_paise) + '?',
        data: { amount_paise: account.refund_due_paise }, revision: order.revision,
      })}>{t('Record refund')} · {money(account.refund_due_paise)}</button>}
      {account.verified_paise > 0 && <a className="inline-action" download="vyaparflow-mock-receipt.txt"
        href={'data:text/plain;charset=utf-8,' + encodeURIComponent([
          t('Simulated payment receipt'),
          order.customer + ' · ' + t('Revision') + ' ' + order.revision,
          t('Order total') + ' ' + money(order.total_paise),
          t('Verified receipts') + ' ' + money(account.verified_paise),
          t('Refunded') + ' ' + money(account.refunded_paise),
          t('Outstanding') + ' ' + money(outstanding),
        ].join('\n'))}>{t('Download mock receipt')}</a>}
      {order.status !== 'cancelled' && <form onSubmit={event => {
        event.preventDefault()
        const form = event.currentTarget
        const data = new FormData(form)
        run(async () => {
          await request(path + '/claims', {
            amount_paise: Math.round(Number(data.get('amount')) * 100),
            reference: data.get('reference'), message_id: data.get('message_id') || null, request_key: key,
          })
          form.reset()
          setKey(crypto.randomUUID())
        })
      }}>
        {claims.length > 0 && <label>{t('Claim message')}
          <select name="message_id">
            <option value="">{t('Enter manually')}</option>
            {claims.map(claim => <option key={claim.id} value={claim.id}>{claim.source}</option>)}
          </select>
        </label>}
        <label>{t('Amount in rupees')}<input name="amount" type="number" min="0.01" step="0.01" required /></label>
        <label>{t('Fictional payment reference')}<input name="reference" required maxLength={80} /></label>
        <button disabled={busy}>{t('Record payment claim')}</button>
      </form>}
      {outstanding > 0 && <details>
        <summary>{t('Payment reminder')}</summary>
        <Reply key={order.revision + ':' + outstanding} order={order} outstanding={outstanding}
          text={`Hi ${order.customer}, your balance for ${order.pickup.slice(0, 10)} is ${money(outstanding)}. Please let us know if you have already sent it.`} />
      </details>}
    </>}
  </details>
}

export function BusinessDay({ bakery, busy, onReview, onOpenOrder, layoutMode, onLayoutChange }: {
  bakery: Bakery
  busy: boolean
  onReview: (draft: Draft) => void
  onOpenOrder: (orderId: string, payment: boolean) => void
  layoutMode: 'balanced' | 'operations' | 'wide-catalogue'
  onLayoutChange: (mode: 'balanced' | 'operations' | 'wide-catalogue') => void
}) {
  const t = useText()
  const money = useMoney()
  const locale = useLocale()
  const [attempt, setAttempt] = useState(0)
  const [tourOpen, setTourOpen] = useState(false)
  const [tourStep, setTourStep] = useState(0)
  const tourSteps = [
    { href: '#intake', title: 'Intake', hint: 'Try a sample customer message, voice recording, or WhatsApp import.' },
    { href: '#approvals', title: 'Approvals', hint: 'Check AI Quality Guardian flags, confirm IST pickup & DB price, and approve manually.' },
    { href: '#catalogue', title: 'Catalogue', hint: 'Inspect any product card to check BOM recipe stock & allergen matrix.' },
    { href: '#kitchen', title: 'Kitchen', hint: 'Track batch ingredient rollups, hourly capacity limits, and stage preparation.' },
    { href: '#payments', title: 'Payments', hint: 'Collect via Razorpay Test Mode / Local Simulator or record manual owner receipts.' },
  ] as const
  const [report, setReport] = useState<{ bakery: Bakery; attempt: number; days: Day[] | null }>()
  useEffect(() => {
    let active = true
    request<Day[]>('/week').then(days => {
      if (active) setReport({ bakery, attempt, days })
    }).catch(() => {
      if (active) setReport({ bakery, attempt, days: null })
    })
    return () => { active = false }
  }, [bakery, attempt])
  const day = bakery.day
  const week = report?.bakery === bakery && report.attempt === attempt ? report.days : undefined
  function jump(id: string) {
    if (id === 'catalogue') {
      window.location.hash = '#catalogue'
      setTimeout(() => document.getElementById('catalogue')?.focus(), 40)
      return
    }
    const details = document.getElementById(id)
    if (details instanceof HTMLDetailsElement) {
      details.open = true
      details.querySelector('summary')?.focus()
    }
  }
  const pickups = bakery.orders.filter(order =>
    ['confirmed', 'preparing', 'ready'].includes(order.status) && order.pickup >= day.date
  ).sort((a, b) => a.pickup.localeCompare(b.pickup)).slice(0, 3)
  return <section className="daily" id="today-overview" tabIndex={-1}>
    <div className="overview-title">
      <div>
        <h2>{t('Today')}</h2>
        <time dateTime={day.date}>{new Date(day.date + 'T12:00:00Z').toLocaleDateString(locale, {
          day: 'numeric', month: 'long', year: 'numeric', weekday: 'long', timeZone: 'UTC',
        })} · IST</time>
      </div>
      <div className="overview-controls">
        <div className="layout-switcher" role="group" aria-label={t('Workspace layout')}>
          {([
            ['balanced', 'Balanced 2-Column'],
            ['operations', 'Operations Focus'],
            ['wide-catalogue', 'Wide Catalogue & Stock'],
          ] as const).map(([id, label]) => (
            <button
              key={id}
              type="button"
              className="quiet layout-pill"
              aria-pressed={layoutMode === id}
              onClick={() => onLayoutChange(id)}
            >
              {t(label)}
            </button>
          ))}
        </div>
        <a className="intake-link" href="#intake"><SquarePen size={18} aria-hidden="true" />{t('Open intake')}</a>
      </div>
    </div>
    <Metrics bakery={bakery} onJump={jump} />
    <details className="panel first-order" onToggle={event => setTourOpen(event.currentTarget.open)}>
      <summary>{t('Workspace tour')}</summary>
      {tourOpen && <div className="tour-guided">
        <div className="tour-step-card">
          <span className="order-state">{t('Step')} {tourStep + 1} / {tourSteps.length}</span>
          <strong>{t(tourSteps[tourStep].title)}</strong>
          <p className="hint">{tourSteps[tourStep].hint}</p>
          <div className="drawer-actions">
            <button type="button" className="quiet" disabled={tourStep === 0} onClick={() => setTourStep(s => Math.max(0, s - 1))}>{t('Previous')}</button>
            <button type="button" className="quiet" disabled={tourStep === tourSteps.length - 1} onClick={() => setTourStep(s => Math.min(tourSteps.length - 1, s + 1))}>{t('Next')}</button>
            <a className="inline-action" href={tourSteps[tourStep].href}>{t('Open')} {t(tourSteps[tourStep].title)}</a>
          </div>
        </div>
        <ol className="tour-steps">
          <li><a href="#intake">{t('Intake')}</a> · {t('Example message')}</li>
          <li><a href="#approvals">{t('Approvals')}</a> · {t('Save and review price')} · {t('Approve order')}</li>
          <li><a href="#kitchen">{t('Kitchen')}</a> · {t('Start preparation')} · {t('Mark ready')}</li>
          <li><a href="#payments">{t('Mock payments')}</a> · {t('Verify receipt')}</li>
          <li><a href="#reports">{t('Reports')}</a> · {t('Day reconciliation')}</li>
        </ol>
      </div>}
    </details>
    {!bakery.orders.length && !bakery.threads.length && <div className="panel first-order">
      <p>{t('Start in Intake with an example message or your own fictional request.')}</p>
      <details>
        <summary>{t('Explore sample data')}</summary>
        <p>{t('Open this app in a separate private browser session and choose Explore a sample week. Keep this window to return to your workspace.')}</p>
      </details>
    </div>}
    <div className="dashboard-grid">
    <section className="panel weekly-panel" aria-labelledby="reports">
      <h3 id="reports" tabIndex={-1}>{t('Weekly activity')}</h3>
      <p className="hint">{t('Mock payments · Last 7 days')}</p>
      {week === undefined ? <div className="chart-loading" role="status">{t('Checking records…')}</div>
        : week === null ? <div>
          <p role="alert">{t('Could not load this week.')}</p>
          <button className="quiet" type="button" onClick={() => {
            document.getElementById('reports')?.focus()
            setAttempt(current => current + 1)
          }}>{t('Try again')}</button>
        </div>
        : <WeekChart days={week} />}
      <details id="weekly">
        <summary>{t('Seven-day report')}</summary>
        {week && <a className="inline-action" download="vyaparflow-week.csv" href={'data:text/csv;charset=utf-8,' +
          encodeURIComponent(['date,pickup_value_paise,verified_paise,outstanding_paise,refund_due_paise,refunded_paise',
            ...week.map(row => [row.date, row.due_paise, row.verified_paise, row.outstanding_paise,
              row.refund_due_paise, row.refunded_paise].join(','))].join('\r\n'))}>{t('Download weekly report')}</a>}
        <span className="hint">{t('Pickup value uses current orders. Received shows payments verified on each date.')}</span>
        {week && <div className="week-report">
          <div><span>{t('Date')}</span><span>{t('Pickup value')}</span><span>{t('Received')}</span></div>
          {week.map(row => <p key={row.date}>
            <time dateTime={row.date}>{row.date}</time>
            <span>{money(row.due_paise)}</span><span>{money(row.verified_paise)}</span>
          </p>)}
        </div>}
      </details>
      <div className="report-shortcuts">
        <button className="quiet" type="button" onClick={() => jump('reconciliation')}>{t('Open daily report')}</button>
        <button className="quiet" type="button" onClick={() => jump('attention')}>{t('Open payment exceptions')}</button>
      </div>
    </section>
    <section className="panel priority-panel">
    <details id="attention">
      <summary>{t('Needs attention')} · {day.tasks.length}</summary>
      <ul className="task-list">{day.tasks.map((task, index) => {
        const draft = bakery.drafts.find(item => item.id === task.message_id)
        const order = bakery.orders.find(item => item.id === task.order_id)
        const payment = ['verify', 'outstanding_paise', 'refund_due_paise'].includes(task.reason)
        const label = draft?.duplicate ? 'Check for a duplicate before booking'
          : draft?.capacity?.blocked ? 'Pickup hour full. Review the time'
          : draft?.stock?.ingredients.some(row => row.shortage) ? 'Stock shortage. Review available quantities'
          : task.reason === 'outstanding_paise' ? (
              order && order.pickup.slice(0, 10) < day.date ? 'Payment overdue' : 'Payment outstanding'
            )
          : task.reason === 'refund_due_paise' ? 'Review refund'
          : task.reason === 'pickup' ? 'Ready for pickup'
          : task.reason === 'verify' ? 'Verify claim'
          : task.reason === 'prepare' ? 'Check preparation'
          : task.reason === 'review' && draft?.mode === 'manual' && !draft.total_paise
            ? 'Check the message and complete the missing details'
            : task.reason === 'review' ? 'Review proposal' : task.reason
        return <li key={index}>
          <span className="task-icon">{task.reason === 'prepare' || task.reason === 'pickup'
            ? <Clock3 size={18} aria-hidden="true" /> : <CircleAlert size={18} aria-hidden="true" />}</span>
          <p><strong>{task.customer ?? order?.customer}</strong>
            {task.amount_paise ? ' · ' + money(task.amount_paise) : ''}<span>{t(label)}</span></p>
          {draft && <button className="quiet task-action" disabled={busy}
            onClick={() => onReview(draft)}>{t('Open proposal')}<ArrowRight size={15} aria-hidden="true" /></button>}
          {order && <button className="quiet task-action" disabled={busy}
            onClick={() => onOpenOrder(order.id, payment)}>{t(payment ? 'Open payments' : 'Open order')}<ArrowRight size={15} aria-hidden="true" /></button>}
        </li>
      })}</ul>
      {!day.tasks.length && <p>{t('No pending tasks for today.')}</p>}
    </details>
    {pickups.length > 0 && <div className="upcoming">
      <h3>{t('Upcoming pickups')}</h3>
      <ul>{pickups.map(order => <li key={order.id}>
        <button className="quiet task-action" type="button" onClick={() => onOpenOrder(order.id, false)}>
          {order.customer}<time dateTime={order.pickup}>{order.pickup.replace('T', ' · ')}</time>
        </button>
      </li>)}</ul>
    </div>}
    <details id="reconciliation">
      <summary>{t('Day reconciliation')}</summary>
      <dl className="refunds">
        <dt>{t('Refunds to review now')}</dt><dd>{money(day.refund_due_paise)}</dd>
        <dt>{t('Refunds recorded')}</dt><dd>{money(day.refunded_paise)}</dd>
        {day.verified_by_provider && <>
          <dt>RAZORPAY TEST MODE</dt><dd>{money(day.verified_by_provider.RAZORPAY_TEST_MODE ?? 0)}</dd>
          <dt>LOCAL SIMULATED MOCK</dt><dd>{money(day.verified_by_provider.LOCAL_SIMULATED_MOCK ?? 0)}</dd>
          <dt>MANUAL OWNER RECEIPT</dt><dd>{money(day.verified_by_provider.OWNER_MANUAL_RECEIPT ?? 0)}</dd>
        </>}
      </dl>
      <span className="hint">{t('Current order stages for today’s pickups')}</span>
      <StatusChart counts={day.order_counts} />
      <h3>{t('Ingredient consumption recorded today')}</h3>
      {day.consumed.map(item => <p key={item.ingredient}>{t(item.ingredient)} · {item.amount} {t(item.unit)}</p>)}
      {!day.consumed.length && <p>{t('No consumption entries recorded today.')}</p>}
      <h3>{t('Current reservations')}</h3>
      {bakery.stock.filter(item => item.reserved).map(item =>
        <p key={item.name}>{t(item.name)} · {item.reserved} {t(item.unit)}</p>)}
      {!bakery.stock.some(item => item.reserved) && <p>{t('No active reservations.')}</p>}
    </details>
    </section>
    </div>
  </section>
}
