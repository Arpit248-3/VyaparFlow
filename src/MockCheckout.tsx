import { useRef, useState } from 'react'
import { request, type Order } from './bakery'
import { useMoney, useText } from './language'

const base = '/payments/mock/'
type Props = { order: Order; busy: boolean; localLinks?: boolean; run: (operation: () => Promise<void>) => void }
type Ticket = { razorpay_order_id: string; amount_paise: number }
type Signed = Ticket & { razorpay_payment_id: string; razorpay_signature: string }

export function MockCheckout({ order, busy, run, localLinks }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const money = useMoney()
  const t = useText()
  const [advance, setAdvance] = useState(false)
  const [ticket, setTicket] = useState<Ticket>()
  const [result, setResult] = useState('')
  const [refund, setRefund] = useState('')
  const [error, setError] = useState('')
  const [working, setWorking] = useState(false)
  const claims = order.account.claims.filter(c => c.provider === 'LOCAL_SIMULATED_MOCK')
  async function submit(outcome?: 'failure' | 'pending' | 'success') {
    setWorking(true)
    setError('')
    try {
      if (!ticket) {
        setTicket(await request<Ticket>(base + 'orders', {
          order_id: order.id, payment_scope: advance ? 'advance' : 'full',
        }))
        return
      }
      const signed = await request<Signed>(base + 'simulator/trigger', {
        razorpay_order_id: ticket.razorpay_order_id, outcome,
      })
      if (outcome === 'success') {
        const { razorpay_order_id, razorpay_payment_id, razorpay_signature } = signed
        await request(base + 'verify', { razorpay_order_id, razorpay_payment_id, razorpay_signature })
        dialog.current?.close()
      } else {
        setResult(outcome === 'failure' ? 'Simulation failed, order balance unchanged.' : 'Simulation pending capture.')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to verify. Reload to check the balance.')
    } finally {
      setWorking(false)
    }
  }
  return <>
    {claims.filter(c => c.reference.startsWith('plink_sim_')).map(c =>
      <p key={c.id}>LOCAL SIMULATED LINK · {c.reference}</p>)}
    {order.status !== 'cancelled' && order.account.outstanding_paise > 0 && <>
      {localLinks && <button type="button" className="quiet" disabled={busy} onClick={() => run(async () => {
        await request(base + 'payment-links', { order_id: order.id })
      })}>{t('Create Test Payment Link')}</button>}
      <button type="button" disabled={busy} onClick={() => {
        setTicket(undefined)
        setAdvance(false)
        setResult('')
        setError('')
        dialog.current?.showModal()
      }}>{t('Simulate payment')}</button>
    </>}
    <dialog className="theme-dialog" aria-label="Mock checkout" ref={dialog}
      onCancel={event => { if (working) event.preventDefault() }}
      onClose={() => { if (ticket) run(() => Promise.resolve()) }}>
      <div>
        <h4>Mock checkout</h4>
        <p>Simulation only. No money moves.</p>
        {!ticket ? <>
          <label><input type="checkbox" checked={advance} disabled={working}
            onChange={event => setAdvance(event.target.checked)} />50% Advance</label>
          <button type="button" disabled={working} onClick={() => submit()}>{t('Create mock payment')}</button>
        </> : result ? <p role={result.includes('failed') ? 'alert' : 'status'}>{result}</p> : <>
          <p>{money(ticket.amount_paise)} · {order.customer}</p>
          <button disabled={working} onClick={() => submit('success')}>{t('Confirm simulated receipt')}</button>
          <button className="quiet" disabled={working} onClick={() => submit('pending')}>{t('Simulate pending')}</button>
          <button className="quiet" disabled={working} onClick={() => submit('failure')}>{t('Simulate Failure')}</button>
        </>}
        {error && <p role="alert">{error}</p>}
        <button type="button" className="quiet" disabled={working} onClick={() => dialog.current?.close()}>Go back</button>
      </div>
    </dialog>
    {claims.filter(c => ['captured', 'partially_refunded'].includes(c.payment_status ?? '')).map(c =>
      refund === c.id ? <form key={c.id} onSubmit={event => {
        event.preventDefault()
        const amount = Number(new FormData(event.currentTarget).get('refund'))
        run(async () => {
          await request(base + 'refunds', { payment_id: c.id, amount_paise: Math.round(amount * 100) })
          setRefund('')
        })
      }}>
        <label>Refund amount in rupees<input name="refund" type="number" min="1" step="0.01" max={c.amount_paise / 100} required /></label>
        <button disabled={busy}>{t('Confirm Test Refund')}</button>
        <button type="button" className="quiet" onClick={() => setRefund('')}>Go back</button>
      </form> : <button key={c.id} type="button" disabled={busy} onClick={() => setRefund(c.id)}>
        {t('Issue Test Refund')} · {money(c.amount_paise)}
      </button>)}
  </>
}
