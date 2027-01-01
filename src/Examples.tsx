import { useState } from 'react'
import type { Bakery } from './bakery'
import { useText } from './language'

export type IntakeExample = { customer: string; source: string; threadId: string; reviewAs: '' | 'claim' | 'cancel' }

const examples = [
  ['cake', 'Cake order'], ['multiple', 'Two products'], ['missing', 'Missing pickup time'],
  ['regional', 'Tamil order'],
  ['hinglish', 'Hinglish order'], ['change', 'Change an existing pickup'], ['duplicate', 'Possible duplicate'],
  ['shortage', 'Ingredient shortage'], ['claim', 'Unverified payment claim'], ['cancel', 'Cancellation request'],
] as const
type ExampleId = (typeof examples)[number][0]

export function Examples({ bakery, threadId, onExample, disabled }: {
  bakery: Bakery; threadId: string; onExample: (example: IntakeExample) => void; disabled: boolean
}) {
  const t = useText()
  const [hint, setHint] = useState('')
  function choose(id: ExampleId) {
    const tomorrow = new Date(bakery.day.date + 'T12:00:00Z')
    tomorrow.setUTCDate(tomorrow.getUTCDate() + 1)
    const date = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(tomorrow)
    const pickup = `for pickup on ${date} at 5 pm`
    const newRequests = {
      cake: ['Ananya', `Please book one 1 kg eggless chocolate cake ${pickup}. Write Happy Birthday Aarav.`],
      multiple: ['Meenal', `Can I get two classic brownies and two chocolate cupcakes ${pickup}?`],
      missing: ['Priya', 'Please book one 1 kg eggless chocolate cake. Write Happy Birthday Tara.'],
      regional: ['Kavya', 'நாளை மாலை ௫ மணிக்கு ௩ கப் கேக் வேண்டும்.'],
      hinglish: ['Nila', `Teen classic brownies chahiye. ${date} ko 6 pm pickup karungi.`],
      shortage: ['Sanjana', `Please book six chocolate cupcakes ${pickup}.`],
    }
    if (id === 'change' || id === 'duplicate' || id === 'claim' || id === 'cancel') {
      const eligible = bakery.orders.filter(order => {
        if (id === 'cancel') return ['confirmed', 'preparing', 'ready'].includes(order.status)
        if (id === 'claim') return order.status !== 'cancelled' && order.account.outstanding_paise > 0
        return order.status === 'confirmed'
      })
      const order = eligible.find(order => order.thread_id === threadId) ?? eligible[0]
      const thread = bakery.threads.find(thread => thread.id === order?.thread_id)
      if (!order || !thread) {
        setHint('Approve a first order before trying this example.')
        return
      }
      const previous = thread.messages.slice(0, 5).find(message => message.intent === 'order' && message.status === 'approved')
      if (id === 'duplicate' && !previous) {
        setHint('Choose a conversation with a recent approved order message to try a duplicate.')
        return
      }
      const source = id === 'change' ? `Please move my pickup to ${date} at 6 pm. Keep the same items and notes.`
        : id === 'claim' ? `I sent ₹${Math.min(order.account.outstanding_paise, 10000) / 100} for this order.`
        : id === 'cancel' ? 'Please cancel my pickup order.' : previous!.source
      onExample({ customer: thread.customer, threadId: thread.id, source, reviewAs: id === 'claim' || id === 'cancel' ? id : '' })
    } else {
      const [customer, source] = newRequests[id]
      onExample({ customer, source, threadId: '', reviewAs: '' })
    }
    setHint('Check the details, then choose Review message.')
  }

  return <details className="examples">
    <summary>{t('Try an example message')}</summary>
    <label>{t('Example message')}
      <select disabled={disabled} value="" onChange={event => choose(event.target.value as ExampleId)}>
        <option value="" disabled>{t('Choose an example to replace the message')}</option>
        {examples.map(([id, label]) => <option key={id} value={id}>{t(label)}</option>)}
      </select>
    </label>
    {hint && <p className="hint" role="status">{t(hint)}</p>}
  </details>
}
