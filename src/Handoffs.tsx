import { useText, useLocale } from './language'
import { useState } from 'react'
import type { Bakery, Order, Thread } from './bakery'
import { request } from './bakery'

type Controls = {
  history: Bakery['history']
  busy: boolean
  run: (operation: () => Promise<void>) => void
}

export function Preference({ thread, history, busy, run }: Controls & { thread: Thread }) {
  const t = useText()
  const saved = history.find(entry => entry.kind === 'preference' && entry.outcome.thread_id === thread.id)
  const [note, setNote] = useState(saved?.outcome.note ?? '')
  return <form onSubmit={event => {
    event.preventDefault()
    run(async () => {
      await request('/threads/' + thread.id + '/preference', { note, request_key: crypto.randomUUID() })
    })
  }}>
    <label>{t('Customer preference')}
      <input required maxLength={150} value={note} onChange={event => setNote(event.target.value)} />
    </label>
    <button className="quiet" disabled={busy || note === saved?.outcome.note}>{t('Confirm preference')}</button>
  </form>
}

export function KitchenSlip({ order, history, busy, run }: Controls & { order: Order }) {
  const t = useText()
  const events = history.filter(entry => entry.order_id === order.id)
  const snapshots = events.filter(entry => ['approve', 'change'].includes(entry.kind))
    .sort((a, b) => (b.outcome.revision ?? 0) - (a.outcome.revision ?? 0))
  const prior = snapshots[1]?.outcome
  const acknowledged = events.some(event => event.kind === 'acknowledge' && event.outcome.revision === order.revision)
  const change = (field: string, value: string, oldValue?: string) =>
    <p>{t(field)} · {prior && value !== oldValue
      ? <mark>{oldValue || t('None')} → <strong>{value || t('None')}</strong></mark>
      : value || t('None')}</p>
  const describe = (items: Order['items']) => items.map(item => item.quantity + ' × ' + item.product).join(', ')
  if (order.status === 'cancelled' || order.status === 'fulfilled') return null
  return <details open={!!prior}>
    <summary>{t('Kitchen slip')} · {t('Revision')} {order.revision}</summary>
    {change('Items', describe(order.items), describe(prior?.items ?? []))}
    {change('Pickup', order.pickup.replace('T', ' · ') + ' IST',
      prior?.pickup && prior.pickup.replace('T', ' · ') + ' IST')}
    {change('Notes', order.notes, prior?.notes)}
    {order.status !== 'confirmed' && <p className="hint">{t('Preparation has started. Order details are locked.')}</p>}
    {acknowledged ? <p>{t('Revision reviewed')}</p> :
      <button className="quiet" disabled={busy} onClick={() => run(async () => {
        await request('/orders/' + order.id + '/acknowledge', { revision: order.revision, request_key: crypto.randomUUID() })
      })}>{t('Acknowledge revision')}</button>}
  </details>
}

export function OrderTimeline({ orderId, history }: { orderId: string; history: Bakery['history'] }) {
  const t = useText()
  const locale = useLocale()
  const events = history.filter(event => event.order_id === orderId)
  if (!events.length) return null
  const formatter = new Intl.DateTimeFormat(locale, {
    dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata',
  })
  return <details>
    <summary>{t('Order timeline')}</summary>
    <ol className="order-timeline">
      {events.map((event, index) => {
        const timestamp = /(?:Z|[+-]\d\d:\d\d)$/.test(event.at) ? event.at : event.at + 'Z'
        return <li key={index}>
          <strong>{t(event.kind)}</strong>
          {event.outcome.revision && <> · {t('Revision')} {event.outcome.revision}</>}
          <time dateTime={timestamp}>{formatter.format(new Date(timestamp))}</time>
        </li>
      })}
    </ol>
  </details>
}
