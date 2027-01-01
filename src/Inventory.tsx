import { useEffect, useRef, useState } from 'react'
import { useText, useMoney, useLocale } from './language'
import type { Bakery, Order } from './bakery'
import { request } from './bakery'

type Controls = { busy: boolean; run: (operation: () => Promise<void>) => void }
type StageAction = 'prepare' | 'cancel' | 'ready' | 'fulfil'

export function OrderActions({ order, busy, run, cancellation }: Controls & {
  order: Order
  cancellation?: { messageId: string; done: () => void }
}) {
  const t = useText()
  const money = useMoney()
  const [pending, setPending] = useState<{ action: StageAction; key: string; revision: number } | null>(null)
  if (order.status === 'cancelled' || order.status === 'fulfilled') return null
  const preparing = order.status !== 'confirmed'
  const next = order.status === 'confirmed' ? 'prepare' : order.status === 'preparing' ? 'ready' : 'fulfil'
  const labels = { prepare: 'Start preparation', ready: 'Mark ready', fulfil: 'Mark picked up', cancel: 'Cancel order' }
  function review(action: keyof typeof labels) {
    setPending({ action, key: crypto.randomUUID(), revision: order.revision })
  }
  if (!pending) return <div className="flex gap-2">
    {!cancellation && <button type="button" disabled={busy} className="quiet" onClick={() => review(next)}>{t(labels[next])}</button>}
    <button type="button" disabled={busy} className="quiet" onClick={() => review('cancel')}>{t('Cancel order')}</button>
  </div>
  const { action } = pending
  const stale = pending.revision !== order.revision
  const netReceipts = order.account.verified_paise - order.account.refunded_paise
  return <div className="question">
    {action === 'prepare' && <p>{t('Review the kitchen slip before confirming')} · {t('Revision')} {pending.revision}</p>}
    <p>{action === 'prepare' ? t('Starting preparation consumes the reserved ingredients.')
      : action !== 'cancel' ? t(labels[action]) + ' · ' + order.customer
      : preparing ? t('Cancel this order? Used ingredients will stay consumed.')
      : t('Cancel this order and release all unused reservations?')}</p>
    {action === 'cancel' && <p>
      {t('Order total')} {money(order.total_paise)} → {money(0)}
      {netReceipts > 0 && <> · {t('Refunds to review')} {money(netReceipts)}</>}
    </p>}
    {stale && <p>{t('The order changed. Open this confirmation again.')}</p>}
    <button type="button" disabled={busy || stale} onClick={() => run(async () => {
      await request('/orders/' + order.id + '/stage', {
        action, revision: pending.revision, request_key: pending.key, acknowledge_consumption: preparing,
        message_id: cancellation?.messageId,
      })
      setPending(null)
      cancellation?.done()
    })}>{action === 'prepare' ? t('Confirm preparation') : action === 'cancel' ? t('Confirm cancellation') : t('Confirm')}</button>
    <button type="button" className="quiet" disabled={busy} onClick={() => setPending(null)}>{t('Go back')}</button>
  </div>
}

export function Inventory({
  bakery,
  busy,
  run,
  focusIngredient,
  onClearFocusIngredient,
}: Controls & {
  bakery: Bakery
  focusIngredient?: string
  onClearFocusIngredient?: () => void
}) {
  const t = useText()
  const locale = useLocale()
  const [key, setKey] = useState(() => crypto.randomUUID())
  const [selectedIngredient, setSelectedIngredient] = useState(bakery.stock[0]?.name ?? '')
  const [adjustOpen, setAdjustOpen] = useState(false)
  const adjustmentInput = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (!focusIngredient) return
    setSelectedIngredient(focusIngredient)
    setAdjustOpen(true)
    setTimeout(() => adjustmentInput.current?.focus(), 60)
    onClearFocusIngredient?.()
  }, [focusIngredient, onClearFocusIngredient])

  return <section className="panel inventory">
    <div className="inventory-head">
      <div>
        <h2 id="stock-overview" tabIndex={-1}>{t('Stock')}</h2>
        <p className="hint">{t('Live available vs. reserved stock across every bakery recipe.')}</p>
      </div>
      <div className="legend"><span>{t('available')}</span><span>{t('reserved')}</span></div>
    </div>
    <div className="stock-grid">
      {bakery.stock.map(row => {
        const impacted = bakery.catalogue
          .filter(prod => prod.ingredients.some(ing => ing.name === row.name))
          .slice(0, 4)
        return <div className="stock-row" key={row.name}>
          <p>
            <strong>{t(row.name)}</strong> · {row.available} {t(row.unit)} {t('available')} · {row.reserved} {t('reserved')}
            {row.low_stock && <span className="stock-warning"> · {t(row.available === 0 ? 'Out of stock' : 'Low stock')}</span>}
          </p>
          <div className="stock-bar" aria-hidden="true">
            <span style={{ width: (row.on_hand ? row.available / row.on_hand * 100 : 0) + '%' }} />
            <span style={{ width: (row.on_hand ? row.reserved / row.on_hand * 100 : 0) + '%' }} />
          </div>
          {impacted.length > 0 && (
            <p className="hint stock-impacts">
              {t('Used by')}: {impacted.map(p => p.name.split(' · ')[0]).join(', ')}
            </p>
          )}
        </div>
      })}
    </div>
    <details open={adjustOpen} onToggle={e => setAdjustOpen(e.currentTarget.open)}>
      <summary>{t('Adjust stock')}</summary>
      <form onSubmit={event => {
        event.preventDefault()
        const form = event.currentTarget
        const data = new FormData(form)
        run(async () => {
          await request('/stock/movements', {
            ingredient: data.get('ingredient'), adjustment: Number(data.get('adjustment')),
            reason: data.get('reason'), request_key: key,
          })
          form.reset()
          setKey(crypto.randomUUID())
        })
      }}>
        <label>{t('Ingredient')}
          <select
            name="ingredient"
            value={selectedIngredient || bakery.stock[0]?.name || ''}
            onChange={e => setSelectedIngredient(e.target.value)}
          >
            {bakery.stock.map(row => (
              <option key={row.name} value={row.name}>{t(row.name)} ({t(row.unit)})</option>
            ))}
          </select>
        </label>
        <label>{t('Stock change (positive to add, negative to remove)')}
          <input ref={adjustmentInput} name="adjustment" type="number" required />
        </label>
        <label>{t('Reason')}<input name="reason" maxLength={150} required /></label>
        <button disabled={busy}>{t('Record adjustment')}</button>
      </form>
    </details>
    {bakery.history.length > 0 && <details>
      <summary>{t('Action history')}</summary>
      {bakery.history.map((entry, index) => <p key={index}>
        {t(entry.kind)} · {entry.outcome.customer ?? entry.outcome.name} · {new Date(entry.at).toLocaleDateString(locale)}
      </p>)}
    </details>}
  </section>
}
