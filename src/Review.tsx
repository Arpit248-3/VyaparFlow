import { useText, useMoney } from './language'
import { useState } from 'react'
import type { Draft, Order, Product } from './bakery'
import { request } from './bakery'
import { Reply, draftReply } from './Replies'
import { OrderActions } from './Inventory'
import { AlertTriangle, ClipboardCheck, MessageSquareText, Sparkles, UserRound } from 'lucide-react'

type Props = {
  draft: Draft
  products: Product[]
  orders: Order[]
  preference?: string
  busy: boolean
  run: (operation: () => Promise<void | (() => void)>) => void
  onSave: (draft: Draft) => void
  onClose: () => void
}

function initialLines(draft: Draft) {
  if (draft.items.length) return draft.items.map(item => ({ sku: item.sku, quantity: String(item.quantity) }))
  return [{ sku: draft.sku ?? '', quantity: draft.quantity?.toString() ?? '' }]
}

export function Review({ draft, products, orders, preference, busy, run, onSave, onClose }: Props) {
  const t = useText()
  const money = useMoney()
  const [lines, setLines] = useState(() => initialLines(draft))
  const [pickup, setPickup] = useState(draft.pickup ?? '')
  const [notes, setNotes] = useState(draft.notes)
  const [target, setTarget] = useState(draft.target_id ?? '')
  const claimOrderOptions = (draft.claim_candidates && draft.claim_candidates.length > 0)
    ? draft.claim_candidates
    : orders.map(order => ({
      id: order.id, customer: order.customer, product: order.product, quantity: order.quantity,
      pickup: order.pickup, notes: order.notes, total_paise: order.total_paise, status: order.status,
      revision: order.revision, items: order.items, verified_paise: order.account.verified_paise,
      refunded_paise: order.account.refunded_paise, outstanding_paise: order.account.outstanding_paise,
      refund_due_paise: order.account.refund_due_paise,
    }))
  const [claimOrderId, setClaimOrderId] = useState(() =>
    draft.target_id || (claimOrderOptions.length === 1 ? claimOrderOptions[0].id : '')
  )
  const [claimAmount, setClaimAmount] = useState(() =>
    draft.claim_amount_paise ? (draft.claim_amount_paise / 100).toFixed(draft.claim_amount_paise % 100 ? 2 : 0) : ''
  )
  const [claimRef, setClaimRef] = useState('')
  const [claimKey, setClaimKey] = useState(() => crypto.randomUUID())
  const needsChoice = draft.duplicate || (!draft.target_id && ['change', 'unclear'].includes(draft.intent))
  const replyOnly = ['claim', 'cancel', 'enquiry'].includes(draft.intent)
  const changed = JSON.stringify(lines) !== JSON.stringify(initialLines(draft)) ||
    pickup !== (draft.pickup ?? '') || notes !== draft.notes || target !== (draft.target_id ?? '')
  const matchedSummary = draft.matched_order ?? claimOrderOptions.find(item => item.id === (target || claimOrderId)) ?? null
  const replyOrder = matchedSummary ? { id: matchedSummary.id, revision: matchedSummary.revision } : undefined
  const path = '/proposals/' + draft.id
  const decide = (action: 'approve' | 'reject') => run(async () => {
    await request(path + '/decision', { action, version: draft.version })
    return () => onClose()
  })
  function chooseTarget(id: string) {
    setTarget(id)
    const order = orders.find(item => item.id === id)
    if (order) {
      setLines(order.items.map(item => ({ sku: item.sku, quantity: String(item.quantity) })))
      setPickup(order.pickup)
      setNotes(order.notes)
    } else {
      setLines(initialLines(draft))
      setPickup(draft.pickup ?? '')
      setNotes(draft.notes)
    }
  }
  const original = orders.find(order => order.id === target)
  const selectedClaim = claimOrderOptions.find(order => order.id === claimOrderId)
  const headingText = draft.intent === 'cancel'
    ? t('Review cancellation request')
    : draft.intent === 'claim'
      ? t('Review payment claim')
      : draft.intent === 'enquiry'
        ? (matchedSummary || draft.target_id ? t('Review confirmation enquiry') : t('Review customer enquiry'))
        : draft.intent === 'unclear'
          ? t('Review ambiguous message')
          : original
            ? t('Review change')
            : t('Review order')
  const shortage = draft.stock?.ingredients.some(row => row.shortage > 0)
  const priorQuantities = new Map(original?.items.map(item => [item.sku, item.quantity]))
  const updatedQuantities = new Map(draft.items.map(item => [item.sku, item.quantity]))
  const changedProducts = products.filter(product =>
    (priorQuantities.get(product.sku) ?? 0) !== (updatedQuantities.get(product.sku) ?? 0)
  )
  return (
    <section className="sheet review-sheet">
      <h2 id="proposal-heading" tabIndex={-1}>{headingText}</h2>
      <p className="customer"><MessageSquareText size={17} aria-hidden="true" />{draft.customer}</p>
      <blockquote className="source-message" dir="auto">{draft.source}</blockquote>
      {draft.summary_en && <div className="request-summary">
        <strong>{t('Original request · for review')}</strong>
        <p lang="en">{draft.summary_en}</p>
        {!replyOnly && draft.items.length > 0 && <div className="review-facts">
          <p>{draft.items.map(item => `${item.quantity} × ${item.product}`).join(' · ')}</p>
          {draft.pickup && <p>{draft.pickup.replace('T', ' · ')} IST</p>}
          {draft.notes && <p dir="auto">{draft.notes}</p>}
          {draft.total_paise !== null && <p>{t('Order total')} <strong>{money(draft.total_paise)}</strong>
            {original && <> · {money(draft.total_paise - original.total_paise)}</>}
          </p>}
        </div>}
      </div>}
      <p className="hint interpretation">{draft.mode === 'manual'
        ? <UserRound size={18} aria-hidden="true" /> : <Sparkles size={18} aria-hidden="true" />}
        {draft.mode === 'manual'
        ? t('Manual entry. Check the request and fill in the details.')
        : t('AI draft. Check every detail against the message.')}</p>
      {draft.mode === 'manual' && draft.ai_diagnostic && draft.ai_diagnostic.status !== 'ok' && (
        <p className="hint">
          {t('Fallback diagnostics')}: {draft.ai_diagnostic.status} ({draft.ai_diagnostic.provider}) — {draft.ai_diagnostic.detail}
        </p>
      )}
      {draft.intent === 'claim' && <p className="question">{t('Record this claim in Mock payments. Only verified receipts reduce the balance.')}</p>}
      {draft.intent === 'enquiry' && matchedSummary && (
        <div className="quote" role="region" aria-label={t('Matched saved order')}>
          <h3><ClipboardCheck size={18} aria-hidden="true" /> {t('Matched saved order')}</h3>
          <p>
            <strong>{matchedSummary.items.map(i => `${i.quantity} × ${i.product}`).join(', ') || `${matchedSummary.quantity} × ${matchedSummary.product}`}</strong>
          </p>
          <p>
            {matchedSummary.pickup.replace('T', ' · ')} IST · <span className="order-state" data-stage={matchedSummary.status}>{t(matchedSummary.status)}</span>
          </p>
          {matchedSummary.notes && <p>{matchedSummary.notes}</p>}
          <p>
            {t('Order total')} <strong>{money(matchedSummary.total_paise)}</strong> · {t('Verified receipts')} {money(matchedSummary.verified_paise)} · {t('Outstanding')} <strong>{money(matchedSummary.outstanding_paise)}</strong>
          </p>
          <p className="hint">{t('Read-only enquiry. No order, stock or payment records will change.')}</p>
        </div>
      )}
      {draft.intent === 'claim' && (
        <form className="panel" onSubmit={event => {
          event.preventDefault()
          if (!claimOrderId) return
          run(async () => {
            await request('/orders/' + claimOrderId + '/claims', {
              amount_paise: Math.round(Number(claimAmount) * 100),
              reference: claimRef.trim(),
              message_id: draft.id,
              request_key: claimKey,
            })
            setClaimKey(crypto.randomUUID())
            return () => onClose()
          })
        }}>
          <h3>{t('Pending payment claim details')}</h3>
          {selectedClaim && <p>{t('Verified receipts')} {money(selectedClaim.verified_paise)} · {t('Outstanding')} {money(selectedClaim.outstanding_paise)}</p>}
          {claimOrderOptions.length > 0 ? (
            <label>{t('Which order?')}
              <select required value={claimOrderId} onChange={event => setClaimOrderId(event.target.value)}>
                <option value="">{t('Choose an order')}</option>
                {claimOrderOptions.map(order => <option key={order.id} value={order.id}>
                  {order.customer} · {order.product} · {order.pickup.replace('T', ' ')} · {t('Outstanding')} {money(order.outstanding_paise)}
                </option>)}
              </select>
            </label>
          ) : (
            <p className="hint">{t('No eligible unpaid active orders found in this conversation yet.')}</p>
          )}
          <label>{t('Amount in rupees')}
            <input type="number" min="0.01" step="0.01" required value={claimAmount}
              onChange={event => setClaimAmount(event.target.value)} />
          </label>
          <label>{t('Fictional payment reference')}
            <input required maxLength={80} value={claimRef} placeholder="UPI-500-ADV"
              onChange={event => setClaimRef(event.target.value)} />
          </label>
          <button disabled={busy || !claimOrderId || !claimAmount || !claimRef.trim()}>
            {t('Record pending payment claim')}
          </button>
        </form>
      )}
      {draft.question && <p className="question">{t(draft.question)}</p>}
      {draft.duplicate && <p className="question">{t('Possible duplicate. Check the earlier request before booking again.')}</p>}
      {draft.guardian_flags && draft.guardian_flags.length > 0 && (
        <div className="guardian-panel" role="region" aria-label={t('AI Quality Guardian')}>
          <h3><AlertTriangle size={16} aria-hidden="true" /> {t('AI Quality Guardian')}</h3>
          <ul>
            {draft.guardian_flags.map(flag => (
              <li key={flag.code} className={flag.severity === 'block' ? 'guardian-block' : 'guardian-warn'}>
                <span className="order-state" data-stage={flag.severity === 'block' ? 'cancelled' : 'preparing'}>
                  {flag.code}
                </span>
                <span>{flag.message}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {(replyOnly || draft.reply_draft || draft.question || draft.duplicate || shortage || draft.capacity?.blocked) &&
        <Reply text={draft.reply_draft ?? draftReply(draft, products)} order={replyOrder} outstanding={matchedSummary?.outstanding_paise} />}
      {Object.keys(draft.evidence).length > 0 && <details>
        <summary>{t('Source details')}</summary>
        {Object.entries(draft.evidence).map(([field, value]) => <p key={field}>
          {products.find(product => 'item:' + product.sku === field)?.name ?? t(field)} · {value.quote ?? (value.owner_edit ? t('Owner edit') : t('Previous revision') + ' ' + value.revision)}
        </p>)}
      </details>}
      {draft.intent === 'cancel' && (orders.length ? <>
        <label>{t('Which order?')}
          <select value={target} onChange={event => setTarget(event.target.value)}>
            <option value="">{t('Choose an order')}</option>
            {orders.map(order => <option key={order.id} value={order.id}>
              {order.product} · {order.pickup.replace('T', ' ')} · {money(order.total_paise)}
            </option>)}
          </select>
        </label>
        {original && <div className="request-summary">
          <p>{original.items.map(item => `${item.quantity} × ${item.product}`).join(' · ')}</p>
          <p>{original.pickup.replace('T', ' · ')} IST · {t('Revision')} {original.revision}</p>
          <p>{t('Verified receipts')} {money(original.account.verified_paise)} · {t('Refunded')} {money(original.account.refunded_paise)}</p>
        </div>}
        {original && <OrderActions key={original.id + ':' + original.revision} order={original} busy={busy}
          run={run} cancellation={{ messageId: draft.id, done: onClose }} />}
      </> : <p>{t('No active orders in this conversation.')}</p>)}
      <form onSubmit={event => {
        event.preventDefault()
        if (replyOnly) return
        run(async () => {
          const items = lines.map(line => ({ sku: line.sku, quantity: Number(line.quantity) }))
          const updated = await request<Draft>(path, {
            version: draft.version, ...items[0], items, pickup, notes,
            target_id: target && target !== 'new' ? target : null,
            separate_order: target === 'new',
          }, 'PATCH')
          return () => onSave(updated)
        })
      }}>
        {needsChoice && !replyOnly && <label>{t('Which order?')}
          <select required value={target} onChange={event => chooseTarget(event.target.value)}>
            <option value="">{t('Choose an order')}</option>
            <option value="new">{t('Separate new order')}</option>
            {orders.map(order => <option key={order.id} value={order.id}>
              {order.product} · {order.pickup.replace('T', ' ')} · {money(order.total_paise)}
            </option>)}
          </select>
        </label>}
        {!replyOnly && (!needsChoice || target) && <>
          {lines.map((line, index) => <fieldset className="product-line" key={index}>
            <label>{t('Product')}
              <select required value={line.sku} onChange={event => setLines(lines.map((item, i) =>
                i === index ? { ...item, sku: event.target.value } : item))}>
                <option value="">{t('Choose an item')}</option>
                {products.map(item => <option key={item.sku} value={item.sku}
                  disabled={lines.some((other, i) => i !== index && other.sku === item.sku)}>
                  {item.name} · {money(item.price_paise)}
                </option>)}
              </select>
            </label>
            <label>{t('Quantity')}
              <input type="number" min="1" max="100" required value={line.quantity}
                onChange={event => setLines(lines.map((item, i) => i === index ? { ...item, quantity: event.target.value } : item))} />
            </label>
            {lines.length > 1 && <button type="button" className="quiet" onClick={() => setLines(lines.filter((_, i) => i !== index))}>
              {t('Remove item')}
            </button>}
          </fieldset>)}
          {lines.length < Math.min(4, products.length) && <button type="button" className="quiet"
            onClick={() => setLines([...lines, { sku: '', quantity: '' }])}>{t('Add item')}</button>}
          <label>{t('Pickup in India (IST)')}
            <input type="datetime-local" required value={pickup} onChange={event => setPickup(event.target.value)} />
          </label>
          <label>{t('Notes and inscription')}
            <textarea rows={2} maxLength={250} value={notes} onChange={event => setNotes(event.target.value)} />
          </label>
          {preference && !notes && <button className="quiet" type="button" onClick={() => setNotes(preference)}>
            {t('Use confirmed preference')} · {preference}
          </button>}
          {!changed && draft.stock && <div className="impact">
            <h3>{t('Ingredient reservations')}</h3>
            {draft.stock.ingredients.map(row => <p key={t(row.ingredient)}>
              {t(row.ingredient)} · {row.before} → {row.after} {t(row.unit)}
              {row.shortage > 0 && <strong> · {t('Short by')} {row.shortage}</strong>}
            </p>)}
            {draft.stock.alternatives.map(option => <p key={option.sku} className="question">
              {t('Available for this order')} · {option.quantity} × {products.find(item => item.sku === option.sku)?.name}.
              {' '}{t('Confirm with the customer before changing the quantity.')}
            </p>)}
          </div>}
          {!changed && draft.capacity && <p className={draft.capacity.blocked ? 'question' : 'hint'}>
            {t('Pickup capacity')} · {draft.capacity.current} → {draft.capacity.used + draft.capacity.requested} / {draft.capacity.limit}
            {draft.capacity.blocked && <> · {t('This pickup hour is full. Choose another time.')}</>}
          </p>}
          {changed || !draft.total_paise || !draft.pickup || draft.question || draft.duplicate ? (
            <button disabled={busy}>{t('Save and review price')}</button>
          ) : (
            <div className="quote">
              <h3>{shortage || draft.capacity?.blocked
                ? <AlertTriangle size={19} aria-hidden="true" /> : <ClipboardCheck size={19} aria-hidden="true" />}
                {t(shortage || draft.capacity?.blocked ? 'Resolve the conflict' : 'Ready for your approval')}</h3>
              <p>{t('Order total')} <strong>{original && money(original.total_paise) + ' → '}{money(draft.total_paise)}</strong></p>
              {original && changedProducts.map(product => <p key={product.sku}>
                {product.name}<strong>{priorQuantities.get(product.sku) ?? 0} → {updatedQuantities.get(product.sku) ?? 0}</strong>
              </p>)}
              {original && <p>
                {t('Outstanding')} <strong>{money(original.account.outstanding_paise)} → {money(Math.max(0,
                  draft.total_paise - original.account.verified_paise + original.account.refunded_paise))}</strong>
              </p>}
              {original && original.pickup !== draft.pickup && <p>
                {t('Pickup')} <strong>{original.pickup.replace('T', ' ')} → {draft.pickup.replace('T', ' ')} IST</strong>
              </p>}
              <button type="button" disabled={busy || shortage || draft.capacity?.blocked} onClick={() => decide('approve')}>{original ? t('Approve change') : t('Approve order')}</button>
            </div>
          )}
        </>}
        <button className="quiet reject" type="button" disabled={busy} onClick={() => decide('reject')}>{t('Reject proposal')}</button>
      </form>
    </section>
  )
}
