import { useEffect, useRef, useState } from 'react'
import { ArrowRight, CalendarDays, CircleCheck, ClipboardList, Languages, Menu, RefreshCw } from 'lucide-react'
import { ThemePicker } from './ThemePicker'
import { checkConnection } from './connection'
import { loadBakery, request, UnconfirmedWrite } from './bakery'
import type { Bakery, Draft, Order } from './bakery'
import { Review } from './Review'
import { Inventory, OrderActions } from './Inventory'
import { BusinessDay, Payments } from './BusinessDay'
import { OrderVoice } from './OrderVoice'
import { confirmation, Reply } from './Replies'
import { Questions } from './Questions'
import { KitchenSlip, OrderTimeline, Preference } from './Handoffs'
import { Language, languages, savedLanguage, useLocale, useMoney, useText, type Locale } from './language'
import { Reliability } from './Reliability'
import { Brand, currentSection, WorkspaceNavigation } from './WorkspaceNavigation'
import { Catalogue } from './Catalogue'
import { WorkspaceViews } from './WorkspaceViews'
import { Examples } from './Examples'
import type { IntakeExample } from './Examples'
import { WhatsAppInbox } from './WhatsAppInbox'

const orderStages: Order['status'][] = ['confirmed', 'preparing', 'ready', 'fulfilled', 'cancelled']
type LayoutMode = 'balanced' | 'operations' | 'wide-catalogue'

export function App() {
  const [language, setLanguage] = useState(savedLanguage)
  useEffect(() => {
    document.documentElement.lang = language
    localStorage.setItem('vf-language', language)
  }, [language])
  return <Language.Provider value={language}>
    <Workspace language={language} setLanguage={setLanguage} />
  </Language.Provider>
}

function Workspace({ language, setLanguage }: { language: Locale; setLanguage: (language: Locale) => void }) {
  const t = useText()
  const money = useMoney()
  const locale = useLocale()
  const [status, setStatus] = useState<'checking' | 'ready' | 'offline'>('checking')
  const [bakery, setBakery] = useState<Bakery | null>(null)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  useEffect(() => {
    if (!saved) return
    const timeout = setTimeout(() => setSaved(false), 2200)
    return () => clearTimeout(timeout)
  }, [saved])
  const [uncertain, setUncertain] = useState(false)
  const [threadId, setThreadId] = useState('')
  const [customer, setCustomer] = useState('')
  const [reviewAs, setReviewAs] = useState<IntakeExample['reviewAs']>('')
  const [source, setSource] = useState('')
  const [importKey, setImportKey] = useState(() => crypto.randomUUID())
  const [search, setSearch] = useState('')
  const [orderStage, setOrderStage] = useState('')
  const [orderTarget, setOrderTarget] = useState<{ id: string; payment: boolean } | null>(null)
  const [inboxFilter, setInboxFilter] = useState('')
  const [active, setActive] = useState(currentSection)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => localStorage.getItem('vf-sidebar-collapsed') === '1')
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [layoutMode, setLayoutMode] = useState<LayoutMode>(() => {
    const savedLayout = localStorage.getItem('vf-layout')
    return savedLayout === 'operations' || savedLayout === 'wide-catalogue' ? savedLayout : 'balanced'
  })
  const [focusStockIng, setFocusStockIng] = useState<string | undefined>(undefined)

  const hasBakery = !!bakery
  const focused = ['approvals', 'customers', 'payments', 'kitchen', 'settings', 'lab'].includes(active)

  function toggleSidebar() {
    setSidebarCollapsed(prev => {
      const next = !prev
      localStorage.setItem('vf-sidebar-collapsed', next ? '1' : '0')
      return next
    })
  }

  function changeLayout(mode: LayoutMode) {
    setLayoutMode(mode)
    localStorage.setItem('vf-layout', mode)
  }

  useEffect(() => {
    if (!hasBakery) return
    const updateLocation = () => setActive(currentSection())
    updateLocation()
    window.addEventListener('hashchange', updateLocation)
    return () => window.removeEventListener('hashchange', updateLocation)
  }, [hasBakery])

  useEffect(() => {
    if (hasBakery && !orderTarget && !draft && window.location.hash) {
      document.getElementById(active)?.focus()
    }
  }, [hasBakery, active])

  const hadDraft = useRef(false)
  const selected = bakery?.threads.find(thread => thread.id === threadId)
  const searchTerm = search.trim().toLowerCase()
  const matchingOrders = bakery?.orders.filter(order =>
    (!orderStage || order.status === orderStage) &&
    [order.customer, order.product, order.notes, ...order.items.map(item => item.product)]
      .some(value => value.toLowerCase().includes(searchTerm)),
  )

  useEffect(() => {
    if (draft) document.getElementById('proposal-heading')?.focus()
    else if (hadDraft.current) document.getElementById('intake-heading')?.focus()
    hadDraft.current = !!draft
  }, [draft])

  useEffect(() => {
    if (error) document.getElementById('operation-error')?.focus()
  }, [error])

  useEffect(() => {
    if (!orderTarget) return
    const { id, payment } = orderTarget
    const details = document.getElementById('payments-' + id)
    if (payment && details instanceof HTMLDetailsElement) {
      details.open = true
      details.querySelector('summary')?.focus()
    } else {
      document.getElementById('order-' + id)?.focus()
    }
  }, [orderTarget])

  useEffect(() => {
    if (status !== 'checking') return
    const controller = new AbortController()
    const timeout = setTimeout(() => controller.abort(), 8000)
    let isMounted = true
    checkConnection(controller.signal)
      .then(ready => {
        if (!ready) throw new Error()
        return loadBakery()
      })
      .then(data => {
        if (isMounted) {
          setBakery(data)
          setStatus('ready')
        }
      })
      .catch(() => { if (isMounted) setStatus('offline') })
      .finally(() => clearTimeout(timeout))
    return () => {
      isMounted = false
      controller.abort()
      clearTimeout(timeout)
    }
  }, [status])

  async function refreshBakeryNow() {
    const refreshed = await loadBakery()
    if (refreshed) setBakery(refreshed)
  }

  async function run(operation: () => Promise<void | (() => void)>) {
    setError('')
    setSaved(false)
    setUncertain(false)
    setBusy(true)
    let committed = false
    try {
      const afterReload = await operation()
      committed = true
      const refreshed = await loadBakery()
      setBakery(refreshed)
      if (afterReload) afterReload()
      else setDraft(current => current && refreshed?.drafts.some(item => item.id === current.id) ? current : null)
      setSaved(true)
    } catch (problem) {
      setUncertain(committed || problem instanceof UnconfirmedWrite)
      setError(committed ? 'Saved. Reload to see the latest records.' : problem instanceof Error && problem.name === 'Error'
        ? problem.message : t('Connection interrupted. Reload to check whether your changes were saved.'))
    } finally {
      setBusy(false)
    }
  }

  function review(item: Draft) {
    setDraft(item)
    selectThread(item.thread_id)
    markLocation('intake')
  }

  function markLocation(section: 'intake' | 'orders' | 'stock-overview') {
    window.history.replaceState(null, '', '#' + section)
    setActive(section)
  }

  function startProduct(name: string) {
    selectThread('')
    setCustomer('')
    setSource(name)
    markLocation('intake')
  }

  function selectThread(id: string) {
    setThreadId(id)
    setReviewAs('')
    setImportKey(crypto.randomUUID())
  }

  function fillExample(example: IntakeExample) {
    selectThread(example.threadId)
    if (!example.threadId) setCustomer(example.customer)
    setSource(example.source)
    setReviewAs(example.reviewAs)
  }

  function openOrder(id: string, payment: boolean) {
    setSearch('')
    setOrderStage('')
    setOrderTarget({ id, payment })
    markLocation('orders')
  }

  const mainClasses = [
    bakery ? 'with-sidebar' : '',
    bakery && sidebarCollapsed ? 'rail-collapsed' : '',
  ].filter(Boolean).join(' ')

  return (
    <main className={mainClasses}>
      <header>
        {bakery && (
          <button
            type="button"
            className="quiet mobile-menu-btn"
            aria-label={t('Open navigation')}
            aria-expanded={drawerOpen}
            aria-controls="workspace-more"
            onClick={() => setDrawerOpen(open => !open)}
          >
            <Menu size={20} aria-hidden="true" />
          </button>
        )}
        <Brand />
        {bakery && <span className="bakery-name">Whisk &amp; Bloom</span>}
        <div className="language">
          <button className="quiet" onClick={() => setLanguage(language === 'en' ? 'hi' : 'en')}>
            {language === 'en' ? languages.hi : languages.en}
          </button>
          <label className="language-picker" title={t('Interface language')}>
            <Languages size={19} aria-hidden="true" />
            <select aria-label={t('Interface language')} value={language}
              onChange={event => setLanguage(event.target.value as Locale)}>
              {Object.entries(languages).map(([code, name]) => <option key={code} value={code} lang={code}>{name}</option>)}
            </select>
          </label>
        </div>
        <ThemePicker showSwatches={hasBakery} />
      </header>
      {bakery && (
        <WorkspaceNavigation
          active={active}
          bakery={bakery}
          collapsed={sidebarCollapsed}
          onToggleCollapse={toggleSidebar}
          drawerOpen={drawerOpen}
          onSetDrawerOpen={setDrawerOpen}
        />
      )}
      {error && <div id="operation-error" tabIndex={-1} role="alert">
        {t(error)}
        {uncertain && <button onClick={() => window.location.reload()}>{t('Check saved records')}</button>}
      </div>}
      <div className="feedback" aria-live="polite">{saved && !busy && <span><CircleCheck size={16} />{t('Saved')}</span>}</div>
      {busy && <p role="status">{t('Saving…')}</p>}
      {status !== 'ready' || !bakery ? (
        <section className="welcome">
          <img src={new URL('./bakery.webp', import.meta.url).href} alt="" width="900" height="1125" />
          <div className="welcome-body">
            <h2>{t('Your bakery orders, in one place.')}</h2>
            <p className="connection" role="status">
              {status === 'ready' && <CircleCheck size={17} aria-hidden="true" />}
              {status === 'checking' && t('Connecting to your bakery…')}
              {status === 'ready' && t('Bakery database connected.')}
              {status === 'offline' && t('Could not connect to the bakery database.')}
            </p>
            {status === 'ready' && <>
              <p className="hint">{t('Use fictional messages to try a pickup order at Whisk & Bloom.')}</p>
              <div className="welcome-choices">
                <div>
                  <button disabled={busy} aria-describedby="sample-choice" onClick={() => run(async () => {
                    await request('/demo/sessions?sample_week=true', {})
                  })}>{t('Explore a sample week')} <ArrowRight size={20} aria-hidden="true" /></button>
                  <p id="sample-choice">{t('See a week of fictional orders, stock movements and verified mock payments.')}</p>
                </div>
                <div>
                  <button className="quiet" disabled={busy} aria-describedby="fresh-choice"
                    onClick={() => run(async () => { await request('/demo/sessions', {}) })}>
                    {t('Start a fresh workspace')}
                  </button>
                  <p id="fresh-choice">{t('Start with the catalogue and opening stock. Review and approve your first order yourself.')}</p>
                </div>
              </div>
            </>}
            {status === 'offline' && <button onClick={() => setStatus('checking')}>
              <RefreshCw size={18} aria-hidden="true" /> {t('Try again')}
            </button>}
          </div>
        </section>
      ) : (
        <div className="workspace" data-view={active} data-layout={layoutMode}>
          <WorkspaceViews key={active} view={active} bakery={bakery} busy={busy} run={run}
            review={review} openOrder={openOrder} followUp={id => {
              selectThread(id)
              setDraft(null)
              markLocation('intake')
            }} />
          <div className="workbench" hidden={focused}>
            <aside className="overview">
              <BusinessDay
                bakery={bakery}
                busy={busy}
                onReview={review}
                onOpenOrder={openOrder}
                layoutMode={layoutMode}
                onLayoutChange={changeLayout}
              />
            </aside>
            <div className="intake" id="intake" tabIndex={-1}>
              {draft ? (
                <Review key={draft.id + draft.version} draft={draft} products={bakery.catalogue}
                  preference={bakery.history.find(item => item.kind === 'preference' && item.outcome.thread_id === draft.thread_id)?.outcome.note}
                  orders={bakery.orders.filter(order => order.thread_id === draft.thread_id && (order.status === 'confirmed' ||
                    (draft.intent === 'cancel' && ['preparing', 'ready'].includes(order.status))))}
                  busy={busy} run={run} onSave={setDraft} onClose={() => setDraft(null)} />
              ) : (
                <section className="sheet">
                  <h2 id="intake-heading" tabIndex={-1}>{selected ? t('Follow-up message') : t('New order')}</h2>
                  <Examples bakery={bakery} threadId={threadId} onExample={fillExample} disabled={busy} />
                  <form onSubmit={event => {
                    event.preventDefault()
                    const data = new FormData(event.currentTarget)
                    run(async () => {
                      const savedDraft = await request<Draft>(bakery.qumi_enabled && !data.get('review_as') ? '/qumi/messages' : '/messages', {
                        ...Object.fromEntries(data), thread_id: selected?.id, import_key: importKey,
                        review_as: data.get('review_as') || undefined,
                        language: data.get('language') || undefined,
                      })
                      const chosen = bakery.catalogue.find(product => product.name === source.trim())
                      return () => {
                        setDraft(savedDraft.mode === 'manual' && !savedDraft.sku && chosen ? { ...savedDraft, sku: chosen.sku } : savedDraft)
                        setSource('')
                        setCustomer('')
                        selectThread(savedDraft.thread_id)
                        markLocation('intake')
                      }
                    })
                  }}>
                    {bakery.threads.length > 0 && <label>{t('Conversation')}
                      <select value={threadId} onChange={event => selectThread(event.target.value)}>
                        <option value="">{t('New conversation')}</option>
                        {bakery.threads.map(thread => <option key={thread.id} value={thread.id}>
                          {thread.customer} · {thread.messages[0].source.slice(0, 30)}
                        </option>)}
                      </select>
                    </label>}
                    {selected && <label>{t('Review as')}
                      <select name="review_as" value={reviewAs} onChange={event => {
                        setReviewAs(event.target.value as IntakeExample['reviewAs'])
                        setImportKey(crypto.randomUUID())
                      }}>
                        <option value="">{t('Order or other message')}</option>
                        <option value="cancel">{t('Cancellation request')}</option>
                        <option value="claim">{t('Payment claim')}</option>
                      </select>
                    </label>}
                    <label>{t('Customer name')}<input name="customer" required maxLength={80}
                      readOnly={!!selected} value={selected?.customer ?? customer} onChange={event => setCustomer(event.target.value)} /></label>
                    <label>{t('Message language')}
                      <select name="language" onChange={() => setImportKey(crypto.randomUUID())}>
                        <option value="">{t('Detect automatically')}</option>
                        <option value="en">English</option>
                        <option value="hi">हिंदी</option>
                        <option value="hi-Latn">Hinglish</option>
                        <option value="kn">ಕನ್ನಡ</option>
                        <option value="ta">தமிழ்</option>
                        <option value="te">తెలుగు</option>
                        <option value="mr">मराठी</option>
                        <option value="bn">বাংলা</option>
                        <option value="ml">മലയാളം</option>
                        <option value="gu">ગુજરાતી</option>
                        <option value="pa">ਪੰਜਾਬੀ</option>
                        <option value="ur">اردو</option>
                        <option value="or">ଓଡ଼ିଆ</option>
                        <option value="as">অসমীয়া</option>
                      </select>
                    </label>
                    <label>{t('Customer message')}<textarea dir="auto" name="source" rows={5} required maxLength={1600}
                      value={source} onChange={event => setSource(event.target.value)}
                      placeholder={t('One eggless chocolate cake for pickup tomorrow at 5 pm…')} /></label>
                    {!bakery.evaluator && <OrderVoice source={source} key={threadId} disabled={busy} onTranscript={text => setSource(previous => previous ? previous + '\n' + text : text)} />}
                    <p className="hint">{bakery.evaluator
                      ? t('Evaluator workspace. Enter fictional details only. Payments are simulated.')
                      : t('Use fictional details only. AI sends the message to Gemini and may use Groq if enabled.')}</p>
                    {source.length > 1600 && <p role="alert">{t('Shorten the message to 1,600 characters.')}</p>}
                    <button disabled={busy || source.length > 1600}>{t('Review message')} <ArrowRight size={18} aria-hidden="true" /></button>
                  </form>
                </section>
              )}
            </div>
            <section className="ledger">
              <div className="questions-band"><Questions allowVoice={!bakery.evaluator} /></div>
              <div className="orders-band panel">
                {bakery.drafts.length > 0 && <div className="pending-block">
                  <h2>{t('Waiting for review')}</h2>
                  {bakery.drafts.map(item => <button className="pending" key={item.id} disabled={busy || item.id === draft?.id}
                    onClick={() => review(item)}>{item.customer} <ArrowRight size={18} aria-hidden="true" /></button>)}
                </div>}
                <h2 id="orders" tabIndex={-1}>{t('Orders')}</h2>
                {!bakery.orders.length && <div className="empty">
                  <p className="hint"><ClipboardList size={26} aria-hidden="true" />{t('Approved orders will appear here.')}</p>
                  <a className="inline-action" href="#intake">{t('Review your first order')}</a>
                </div>}
                {bakery.orders.length > 0 && <div className="order-filters">
                  <label>{t('Search orders')}
                    <input type="search" value={search} onChange={event => setSearch(event.target.value)}
                      placeholder={t('Customer or item')} />
                  </label>
                  <label>{t('Order status')}
                    <select value={orderStage} onChange={event => setOrderStage(event.target.value)}>
                      <option value="">{t('All statuses')}</option>
                      {orderStages.map(stage => <option key={stage} value={stage}>{t(stage)}</option>)}
                    </select>
                  </label>
                </div>}
                {!!bakery.orders.length && !matchingOrders?.length && <p className="hint">{t('No orders match these filters.')}</p>}
                <div className="orders-list-scroll">
                  {matchingOrders?.map(order => <article className="order-card" key={order.id}>
                    <h3 id={'order-' + order.id} tabIndex={-1}>{order.customer}<strong>{money(order.total_paise)}</strong></h3>
                    {order.order_number && <small>#{order.order_number}</small>}
                    {order.items.length ? order.items.map(item => <p key={item.sku}>{item.quantity} × {item.product}</p>)
                      : <p>{order.quantity} × {order.product}</p>}
                    <p className="pickup-time"><CalendarDays size={16} aria-hidden="true" />{order.pickup.replace('T', ' · ')} IST</p>
                    {order.notes && <p>{order.notes}</p>}
                    <p className="order-meta"><span className="order-state" data-stage={order.status}>{t(order.status)}</span>
                      <span>{t('Revision')} {order.revision}</span></p>
                    <KitchenSlip order={order} history={bakery.history} run={run} busy={busy} />
                    {order.status === 'confirmed' && <Reply key={order.revision} text={confirmation(order)} order={order} />}
                    <OrderActions order={order} busy={busy} run={run} />
                    <Payments order={order} busy={busy} run={run} localLinks={bakery.local_payment_links}
                      claims={bakery.drafts.filter(item => item.intent === 'claim' && item.thread_id === order.thread_id)} />
                    <OrderTimeline orderId={order.id} history={bakery.history} />
                  </article>)}
                </div>
              </div>
              <div className="inbox-band panel">
                <h2 id="inbox" tabIndex={-1}>{t('Inbox')}</h2>
                {!bakery.evaluator && <WhatsAppInbox
                  openByDefault={active === 'inbox'}
                  busy={busy}
                  onRefresh={refreshBakeryNow}
                  onReviewProposal={proposal => review(proposal)}
                />}
                {bakery.threads.length === 0 && <p className="hint">{t('Customer conversations appear here after review.')}</p>}
                {bakery.threads.length > 0 && <>
                  <label className="inbox-filter">{t('Conversation status')}
                    <select value={inboxFilter} onChange={event => setInboxFilter(event.target.value)}>
                      <option value="">{t('All conversations')}</option>
                      <option value="waiting">{t('Needs review')}</option>
                      <option value="reviewed">{t('Reviewed')}</option>
                    </select>
                  </label>
                </>}
                <div className="threads-grid">
                  {bakery.threads.filter(thread => !inboxFilter || thread.waiting === (inboxFilter === 'waiting')).map(thread => <details key={thread.id}>
                    <summary>{thread.customer} · {thread.waiting ? t('Needs review') : t('Reviewed')}</summary>
                    {thread.messages.map(message => <blockquote key={message.id}>
                      {message.source}
                      <p className="hint">{t(message.status)} · {new Date(message.created_at).toLocaleDateString(locale)}</p>
                    </blockquote>)}
                    <Preference thread={thread} history={bakery.history} busy={busy} run={run} />
                    <button className="quiet" disabled={busy || !!draft} onClick={() => {
                      selectThread(thread.id)
                      markLocation('intake')
                      document.getElementById('intake-heading')?.focus()
                    }}>{t('Add follow-up')}</button>
                  </details>)}
                </div>
              </div>
              <Inventory
                bakery={bakery}
                busy={busy}
                run={run}
                focusIngredient={focusStockIng}
                onClearFocusIngredient={() => setFocusStockIng(undefined)}
              />
              <Catalogue
                products={bakery.catalogue}
                busy={busy || !!draft}
                onStart={product => startProduct(product.name)}
                onAdjustStock={ing => {
                  setFocusStockIng(ing)
                  markLocation('stock-overview')
                }}
                onRefresh={refreshBakeryNow}
              />
            </section>
          </div>
        </div>
      )}
      <footer id="lab" tabIndex={-1}><Reliability speechStatus={bakery?.speech_status} /></footer>
    </main>
  )
}
