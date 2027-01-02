import { useText } from './language'
import { useState } from 'react'
import type { Draft, Order, Product } from './bakery'
import { money, request } from './bakery'

export function Reply({ text, order, outstanding }: {
  text: string
  order?: Pick<Order, 'id' | 'revision'>
  outstanding?: number
}) {
  const t = useText()
  const [edited, setEdited] = useState<string>()
  const [checking, setChecking] = useState(false)
  const [message, setMessage] = useState('')
  const [issues, setIssues] = useState<string[]>([])
  const draft = edited ?? t(text)
  return <details>
    <summary>{t('Customer reply')}</summary>
    <label>{t('Draft reply')}
      <textarea dir="auto" rows={3} maxLength={500} value={draft} disabled={checking} onChange={event => {
        setEdited(event.target.value)
        setMessage('')
        setIssues([])
      }} />
    </label>
    <button type="button" className="quiet" disabled={checking || !draft.trim()} onClick={async () => {
      setChecking(true)
      setMessage('')
      setIssues([])
      try {
        const checked = await request<{ issues: string[] }>('/replies/check', {
          text: draft, order_id: order?.id, revision: order?.revision, outstanding_paise: outstanding,
        })
        if (checked.issues.length) {
          setIssues(checked.issues)
          return
        }
        await navigator.clipboard.writeText(draft)
        setMessage('Copied. Send it in your chat when ready.')
      } catch (error) {
        const stale = 'This order or balance changed. Reload to check the latest details.'
        setMessage(error instanceof Error && error.message === stale ? stale
          : 'Could not check or copy this reply. Review the order before using it.')
      } finally {
        setChecking(false)
      }
    }}>{t('Copy reply')}</button>
    {issues.length > 0 && <>
      <p role="status">{t('Check this reply first. Unsupported claims about')} {issues.map(t).join(', ')}.</p>
      <button type="button" className="quiet" onClick={() => {
        setEdited(t('I’ll check the order details and get back to you.'))
        setIssues([])
      }}>{t('Use conditional reply')}</button>
    </>}
    {message && <p role="status">{t(message)}</p>}
  </details>
}

export function draftReply(draft: Draft, catalogue: Product[]) {
  if (draft.duplicate) return 'Is this a separate order or a change to your earlier request?'
  if (draft.question) return draft.question
  if (draft.capacity?.blocked) return 'Could you suggest another pickup time? The requested hour is full.'
  const choice = draft.stock?.alternatives[0]
  if (choice) {
    const product = catalogue.find(item => item.sku === choice.sku)
    if (product) return 'Would ' + choice.quantity + ' × ' + product.name + ' work for you? Please confirm before we change the order.'
  }
  if (draft.stock?.ingredients.some(row => row.shortage)) return 'Some ingredients are short. Can we discuss a different quantity or pickup date?'
  return 'Could you confirm the items and pickup time before we book your order?'
}

export function confirmation(order: Order) {
  const list = order.items.map(item => item.quantity + ' × ' + item.product).join(', ')
  return 'Your order is confirmed for ' + order.pickup.replace('T', ' at ') + ' IST. ' +
    list + '. Total ' + money(order.total_paise) + '.'
}
