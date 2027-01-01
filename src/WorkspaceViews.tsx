import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertTriangle, Plus, ShieldCheck, UserPlus, UtensilsCrossed } from 'lucide-react'
import { request, type Bakery, type CustomerProfile, type Draft, type Order } from './bakery'
import { KitchenSlip } from './Handoffs'
import { OrderActions } from './Inventory'
import { Payments } from './BusinessDay'
import type { RazorpayConfig } from './RazorpayModal'
import { useMoney, useText } from './language'

type Props = {
  view: string
  bakery: Bakery
  busy: boolean
  run: (operation: () => Promise<void>) => void
  review: (draft: Draft) => void
  openOrder: (id: string, payment: boolean) => void
  followUp: (id: string) => void
}

export function WorkspaceViews({ view, bakery, busy, run, review, openOrder, followUp }: Props) {
  const t = useText()
  const money = useMoney()
  const [date, setDate] = useState(bakery.day.date)
  const [query, setQuery] = useState('')
  const [rzpConfig, setRzpConfig] = useState<RazorpayConfig | null>(null)
  const [crmProfiles, setCrmProfiles] = useState<CustomerProfile[]>([])
  const [addCustOpen, setAddCustOpen] = useState(false)
  const [custName, setCustName] = useState('')
  const [custPhone, setCustPhone] = useState('')
  const [custDiet, setCustDiet] = useState('')
  const [custAllergen, setCustAllergen] = useState('')
  const [custError, setCustError] = useState('')
  const [resetInput, setResetInput] = useState('')
  const [resetNotice, setResetNotice] = useState('')

  useEffect(() => {
    if (view !== 'payments') return
    let active = true
    fetch('/api/payments/razorpay/config', { cache: 'no-store' })
      .then(r => (r.ok ? r.json() : null))
      .then(data => { if (active && data) setRzpConfig(data) })
      .catch(() => {})
    return () => { active = false }
  }, [view, bakery])

  const loadCustomers = useCallback(async () => {
    try {
      const res = await fetch('/api/customers', { cache: 'no-store' })
      if (res.ok) {
        const data = await res.json()
        setCrmProfiles(data.items ?? [])
      }
    } catch {
      // Keep UI functional using bakery.threads fallback if transient offline
    }
  }, [])

  useEffect(() => {
    if (view === 'customers') void loadCustomers()
  }, [view, bakery, loadCustomers])

  const active = (order: Order) => !['cancelled', 'fulfilled'].includes(order.status)
  const daily = bakery.orders.filter(order => order.pickup.startsWith(date) && order.status !== 'cancelled')
  const hours = [...new Set(daily.map(order => order.pickup.slice(0, 13)))]
  const open = (order: Order) => <button type="button" className="quiet" onClick={() => openOrder(order.id, false)}>
    {order.pickup.replace('T', ' · ')} · {order.product} · {t(order.status)} · {money(order.total_paise)}
  </button>

  const batchIngredients = useMemo(() => {
    const totals = new Map<string, { amount: number; unit: string }>()
    for (const order of daily) {
      if (!active(order)) continue
      const lines = order.items.length ? order.items : [{ sku: '', product: order.product, quantity: order.quantity }]
      for (const line of lines) {
        const prod = bakery.catalogue.find(p => (line.sku && p.sku === line.sku) || p.name === line.product)
        if (!prod) continue
        for (const ing of prod.ingredients) {
          const prev = totals.get(ing.name) ?? { amount: 0, unit: ing.unit }
          totals.set(ing.name, { amount: prev.amount + ing.amount * line.quantity, unit: ing.unit })
        }
      }
    }
    return [...totals.entries()].map(([name, info]) => ({ name, ...info })).sort((a, b) => a.name.localeCompare(b.name))
  }, [daily, bakery.catalogue])

  async function saveNewCustomer(event: React.FormEvent) {
    event.preventDefault()
    setCustError('')
    try {
      await request('/customers', {
        name: custName.trim(),
        phone: custPhone.trim() || null,
        dietary_notes: custDiet.trim(),
        allergen_notes: custAllergen.trim(),
      })
      setCustName('')
      setCustPhone('')
      setCustDiet('')
      setCustAllergen('')
      setAddCustOpen(false)
      await loadCustomers()
    } catch (err) {
      setCustError(err instanceof Error ? err.message : 'Could not create customer profile.')
    }
  }

  if (view === 'customers') {
    const filterTerm = query.trim().toLowerCase()
    const visibleThreads = bakery.threads.filter(thread => thread.customer.toLowerCase().includes(filterTerm))
    return <section className="panel module">
      <div className="module-head">
        <h2 id="customers" tabIndex={-1}>{t('Customers')}</h2>
        <button type="button" className="quiet" onClick={() => setAddCustOpen(v => !v)}>
          <UserPlus size={16} aria-hidden="true" />{t('Add customer')}
        </button>
      </div>
      {addCustOpen && <form className="panel add-product-form" onSubmit={e => void saveNewCustomer(e)}>
        <h3>{t('Create customer profile')}</h3>
        {custError && <p className="question" role="alert">{custError}</p>}
        <div className="drawer-two-col">
          <label>{t('Full name')}<input required maxLength={120} value={custName} onChange={e => setCustName(e.target.value)} /></label>
          <label>{t('Phone (+91)')}<input maxLength={24} value={custPhone} onChange={e => setCustPhone(e.target.value)} placeholder="9880012345" /></label>
          <label>{t('Dietary preference')}<input maxLength={250} value={custDiet} onChange={e => setCustDiet(e.target.value)} /></label>
          <label>{t('Allergen notes')}<input maxLength={250} value={custAllergen} onChange={e => setCustAllergen(e.target.value)} /></label>
        </div>
        <div className="drawer-actions">
          <button type="submit">{t('Save customer')}</button>
          <button type="button" className="quiet" onClick={() => setAddCustOpen(false)}>{t('Go back')}</button>
        </div>
      </form>}
      <label>{t('Customer name')}<input type="search" value={query} onChange={event => setQuery(event.target.value)} /></label>
      {crmProfiles.filter(c => c.name.toLowerCase().includes(filterTerm) && c.persisted_profile).length > 0 && (
        <div className="crm-profiles-grid">
          {crmProfiles
            .filter(c => c.name.toLowerCase().includes(filterTerm) && c.persisted_profile)
            .map(c => (
              <div key={c.id} className="order-card crm-card">
                <div className="wa-event-head">
                  <strong>{c.name}</strong>
                  {c.phone_normalized && <span className="order-state">+{c.phone_normalized}</span>}
                </div>
                <p className="hint">
                  {c.orders_count} {t('Orders')} · {t('Spend')} {money(c.lifetime_spend_paise)} · {money(c.outstanding_paise)} {t('outstanding')}
                </p>
                {c.dietary_notes && <p className="hint">Diet: {c.dietary_notes}</p>}
                {c.allergen_notes && <p className="stock-warning">Allergens: {c.allergen_notes}</p>}
              </div>
            ))}
        </div>
      )}
      {visibleThreads.map(thread => {
        const orders = bakery.orders.filter(order => order.thread_id === thread.id)
        const balance = orders.reduce((sum, order) => sum + order.account.outstanding_paise, 0)
        const crm = crmProfiles.find(c => c.name.toLowerCase() === thread.customer.toLowerCase())
        return <details key={thread.id}>
          <summary>
            {thread.customer} · {orders.filter(active).length} {t('Orders')} · {money(balance)} {t('outstanding')}
            {crm?.phone_normalized ? ` · +${crm.phone_normalized}` : ''}
          </summary>
          {crm && <p className="hint">
            Lifetime orders: {crm.orders_count} · Spend: {money(crm.lifetime_spend_paise)}
            {crm.dietary_notes ? ` · ${crm.dietary_notes}` : ''}
          </p>}
          {orders.map(order => <div key={order.id}>{open(order)}</div>)}
          {thread.messages.slice(0, 3).map(message => <blockquote key={message.id}>{message.source}</blockquote>)}
          <button disabled={busy || !!bakery.drafts.find(draft => draft.thread_id === thread.id)}
            onClick={() => followUp(thread.id)}>{t('Add follow-up')}</button>
        </details>
      })}
      {!bakery.threads.length && !crmProfiles.length && <p>{t('Customer conversations appear here after review.')}</p>}
    </section>
  }

  if (view === 'kitchen') return <section className="panel module">
    <h2 id="kitchen" tabIndex={-1}>{t('Kitchen')}</h2>
    <div className="kitchen-toolbar">
      <label>{t('Date')}<input type="date" value={date} onChange={event => setDate(event.target.value)} /></label>
      <div className="kitchen-batch-summary panel">
        <h3><UtensilsCrossed size={17} aria-hidden="true" /> {t('Batch ingredient rollup (active pickups)')}</h3>
        {batchIngredients.length ? (
          <div className="chip-row">
            {batchIngredients.map(row => (
              <span key={row.name} className="order-state">{t(row.name)}: {row.amount} {t(row.unit)}</span>
            ))}
          </div>
        ) : <p className="hint">{t('No active ingredients queued for this date.')}</p>}
      </div>
    </div>
    {hours.map(hour => {
      const hourLoad = bakery.pickup_load?.[hour] ?? 0
      return <section key={hour} className="kitchen-slot">
        <h3>{hour.slice(-2)}:00 IST · {hourLoad} / {bakery.pickup_limit} {t('Pickup capacity')}</h3>
        <progress aria-label={hour.slice(-2) + ':00 · ' + t('Pickup capacity')}
          value={hourLoad} max={bakery.pickup_limit} />
        {hourLoad >= bakery.pickup_limit && <p className="question">{t('Pickup hour is full. Review the schedule.')}</p>}
        {daily.filter(order => order.pickup.startsWith(hour)).map(order => <div className="order-card" key={order.id}>
          <h3>{order.customer}</h3>
          {open(order)}
          {active(order) && <>
            <KitchenSlip order={order} history={bakery.history} busy={busy} run={run} />
            <OrderActions order={order} busy={busy} run={run} />
          </>}
        </div>)}
      </section>
    })}
    {!daily.length && <p>{t('No pending orders.')}</p>}
  </section>

  if (view === 'approvals') return <section className="panel module">
    <h2 id="approvals" tabIndex={-1}>{t('Approvals')}</h2>
    <p className="hint">{t('AI drafts are advisory only. Every order requires explicit owner review and approval.')}</p>
    {bakery.drafts.map(draft => {
      const hasWarnings = Boolean(
        draft.question || draft.clarification_required || draft.duplicate ||
        draft.capacity?.blocked || draft.stock?.ingredients.some(item => item.shortage),
      )
      return <div className="order-card" key={draft.id}>
        <div className="wa-event-head">
          <h3>{draft.customer}</h3>
          {draft.total_paise !== null && <strong>{money(draft.total_paise)}</strong>}
          <span className="order-state" data-stage={hasWarnings ? 'preparing' : 'fulfilled'}>
            {hasWarnings ? t('Guardian checks flagged') : t('Ready for review')}
          </span>
        </div>
        <blockquote>{draft.source}</blockquote>
        {draft.question && <p className="question"><AlertTriangle size={15} aria-hidden="true" /> {t(draft.question)}</p>}
        {draft.duplicate && <p className="question"><AlertTriangle size={15} aria-hidden="true" /> {t('Possible duplicate')}</p>}
        {draft.capacity?.blocked && <p className="question"><AlertTriangle size={15} aria-hidden="true" /> {t('Pickup hour full. Review the time')}</p>}
        {draft.stock?.ingredients.some(item => item.shortage) && (
          <p className="question"><AlertTriangle size={15} aria-hidden="true" /> {t('Ingredient shortage')}</p>
        )}
        <button disabled={busy} onClick={() => review(draft)}>
          <ShieldCheck size={16} aria-hidden="true" />{t('Open proposal')}
        </button>
      </div>
    })}
    {!bakery.drafts.length && <p>{t('No pending tasks for today.')}</p>}
  </section>

  if (view === 'payments') return <section className="panel module">
    <h2 id="payments" tabIndex={-1}>{t('Payments')}</h2>
    <div className="rzp-status-banner">
      <span className="rzp-badge" data-mode={rzpConfig?.mode ?? 'LOCAL_SIMULATED_MOCK'}>
        {rzpConfig?.mode === 'RAZORPAY_TEST_MODE'
          ? 'RAZORPAY TEST MODE — NO REAL MONEY'
          : 'LOCAL SIMULATED MOCK — NO REAL MONEY'}
      </span>
      <span className="order-state" data-stage={rzpConfig?.webhook_secret_configured ? 'fulfilled' : 'preparing'}>
        {rzpConfig?.webhook_secret_configured ? 'Webhook secret configured' : 'Local simulator webhook HMAC active'}
      </span>
    </div>
    <details className="rzp-guide">
      <summary>{t('Razorpay Test Mode Setup & Test Credentials')}</summary>
      <p className="hint">
        Configure <code>RAZORPAY_KEY_ID</code> (Test Key only — live keys are rejected), <code>RAZORPAY_KEY_SECRET</code>, and a separate{' '}
        <code>RAZORPAY_WEBHOOK_SECRET</code> in <code>.env</code>. When unset, VyaparFlow runs the Local Deterministic Simulator using the exact same{' '}
        HMAC-SHA256 verification and raw-body webhook pipeline. Test UPI VPAs: <code>success@razorpay</code>, <code>failure@razorpay</code>, <code>pending@razorpay</code>.
      </p>
    </details>
    {bakery.orders.map(order => <div key={order.id} className="order-card">
      <h3>{order.customer} · {order.pickup.slice(0, 10)}</h3>
      <Payments order={order} busy={busy} run={run}
        claims={bakery.drafts.filter(draft => draft.intent === 'claim' && draft.thread_id === order.thread_id)} />
    </div>)}
    {!bakery.orders.length && <p>{t('Approved orders will appear here.')}</p>}
  </section>

  if (view === 'settings') return <section className="panel module">
    <h2 id="settings" tabIndex={-1}>{t('Settings')}</h2>
    <div className="settings-grid">
      <div className="order-card">
        <h3>{t('Bakery limits & environment')}</h3>
        <p>{t('Pickup capacity')}: <strong>{bakery.pickup_limit} / 60 min IST</strong></p>
        <p>{t('Minimum notice')}: <strong>{bakery.minimum_notice} min</strong></p>
        <p>{t('Voice input')}: <strong>{bakery.speech_provider ?? t('None')}</strong></p>
      </div>
      <div className="order-card">
        <h3>{t('Appearance & language')}</h3>
        <p className="hint">{t('All five colour palettes meet WCAG AA contrast requirements.')}</p>
        <div className="drawer-actions">
          <button type="button" onClick={() => document.querySelector<HTMLButtonElement>('.theme-button')?.click()}>{t('Choose theme')}</button>
          <button type="button" className="quiet" onClick={() => document.querySelector<HTMLSelectElement>('.language-picker select')?.focus()}>{t('Interface language')}</button>
        </div>
      </div>
      <div className="order-card">
        <h3>{t('Reset Demo Workspace')}</h3>
        <p className="hint">{t('Reseed this demo session with the realistic populated Bengaluru bakery dataset. Requires typing RESET to confirm.')}</p>
        <label>{t('Type RESET to confirm')}
          <input value={resetInput} onChange={e => setResetInput(e.target.value)} placeholder="RESET" />
        </label>
        <div className="drawer-actions">
          <button
            type="button"
            disabled={busy || resetInput.trim().toUpperCase() !== 'RESET'}
            onClick={() => {
              setResetNotice('')
              run(async () => {
                await request('/demo/reset', { confirm: 'RESET_DEMO_WORKSPACE', sample_week: true })
                setResetInput('')
                setResetNotice('Demo workspace reseeded cleanly with sample Bengaluru bakery records.')
              })
            }}
          >
            {t('Reset Demo Workspace')}
          </button>
        </div>
        {resetNotice && <p className="hint" role="status">{resetNotice}</p>}
      </div>
    </div>
    <button type="button" className="quiet hidden-keep-compat" style={{ display: 'none' }} aria-hidden="true">
      <Plus size={14} />
    </button>
  </section>
  return null
}
