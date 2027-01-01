import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { CreditCard, ShieldCheck, X } from 'lucide-react'
import { request, type Order } from './bakery'
import { useMoney, useText } from './language'

export type RazorpayConfig = {
  mode: 'RAZORPAY_TEST_MODE' | 'LOCAL_SIMULATED_MOCK'
  key_id: string | null
  checkout_enabled: boolean
  razorpay_live_checkout: boolean
  webhook_secret_configured: boolean
  accepted_test_vpas: string[]
  local_simulator_ready: boolean
}

type OrderInit = {
  payment_record_id: string
  razorpay_order_id: string
  amount_paise: number
  currency: string
  key_id: string | null
  mode: 'RAZORPAY_TEST_MODE' | 'LOCAL_SIMULATED_MOCK'
  payment_scope: string
  prefill: { name: string }
}

type RazorpayConstructor = new (options: Record<string, unknown>) => {
  open: () => void
  on: (event: string, cb: (payload: { error?: { description?: string } }) => void) => void
}

declare global {
  interface Window {
    Razorpay?: RazorpayConstructor
  }
}

function loadCheckoutScript(): Promise<RazorpayConstructor> {
  if (window.Razorpay) return Promise.resolve(window.Razorpay)
  return new Promise((resolve, reject) => {
    const existing = document.querySelector<HTMLScriptElement>('script[data-vf-rzp="1"]')
    if (existing) {
      existing.addEventListener('load', () => {
        if (window.Razorpay) resolve(window.Razorpay)
        else reject(new Error('Razorpay checkout script did not initialize.'))
      })
      existing.addEventListener('error', () => reject(new Error('Could not load Razorpay Checkout script.')))
      return
    }
    const script = document.createElement('script')
    script.src = 'https://checkout.razorpay.com/v1/checkout.js'
    script.async = true
    script.dataset.vfRzp = '1'
    script.onload = () => {
      if (window.Razorpay) resolve(window.Razorpay)
      else reject(new Error('Razorpay checkout unavailable.'))
    }
    script.onerror = () => reject(new Error('Could not load https://checkout.razorpay.com/v1/checkout.js.'))
    document.head.appendChild(script)
  })
}

export function RazorpayModal({
  order,
  onClose,
  onCompleted,
}: {
  order: Order
  onClose: () => void
  onCompleted: () => void | Promise<void>
}) {
  const t = useText()
  const money = useMoney()
  const outstanding = order.account.outstanding_paise
  const [config, setConfig] = useState<RazorpayConfig | null>(null)
  const [scope, setScope] = useState<'full' | 'advance' | 'custom'>('full')
  const [customInr, setCustomInr] = useState(() => (outstanding / 100).toFixed(2))
  const [createdOrder, setCreatedOrder] = useState<OrderInit | null>(null)
  const [vpa, setVpa] = useState('success@razorpay')
  const [busy, setBusy] = useState(false)
  const [statusNote, setStatusNote] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    fetch('/api/payments/razorpay/config', { cache: 'no-store' })
      .then(r => (r.ok ? r.json() : Promise.reject(new Error('Could not load Razorpay config'))))
      .then(data => { if (active) setConfig(data) })
      .catch(err => { if (active) setError(err instanceof Error ? err.message : 'Config error') })
    return () => { active = false }
  }, [])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape' && !busy) onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [busy, onClose])

  async function startCheckout() {
    setError('')
    setStatusNote('')
    setBusy(true)
    try {
      const payload = {
        order_id: order.id,
        payment_scope: scope === 'custom' ? 'advance' : scope,
        custom_amount_inr: scope === 'custom' ? customInr : null,
      }
      const created = await request<OrderInit>('/payments/razorpay/orders', payload)
      setCreatedOrder(created)

      if (created.mode === 'RAZORPAY_TEST_MODE' && created.key_id) {
        const Razorpay = await loadCheckoutScript()
        const rzp = new Razorpay({
          key: created.key_id,
          amount: created.amount_paise,
          currency: created.currency,
          name: 'VyaparFlow Bakery',
          description: `${order.customer} · ${order.product}`,
          order_id: created.razorpay_order_id,
          prefill: { name: order.customer },
          notes: { vyaparflow_order_id: order.id },
          handler: async (response: {
            razorpay_order_id: string
            razorpay_payment_id: string
            razorpay_signature: string
          }) => {
            setBusy(true)
            try {
              await request('/payments/razorpay/verify', response)
              await onCompleted()
              onClose()
            } catch (err) {
              setError(err instanceof Error ? err.message : 'Signature verification failed.')
            } finally {
              setBusy(false)
            }
          },
          modal: { ondismiss: () => setBusy(false) },
        })
        rzp.on('payment.failed', ev => {
          setError(ev.error?.description || 'Razorpay Test payment failed.')
          setBusy(false)
        })
        rzp.open()
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not initiate payment.')
    } finally {
      setBusy(false)
    }
  }

  async function runSimulator(outcome: 'success' | 'failure' | 'pending', presetVpa: string) {
    if (!createdOrder) return
    setError('')
    setStatusNote('')
    setBusy(true)
    setVpa(presetVpa)
    try {
      const sim = await request<{
        outcome: string
        razorpay_order_id: string
        razorpay_payment_id: string
        razorpay_signature?: string
      }>('/payments/razorpay/simulator/trigger', {
        razorpay_order_id: createdOrder.razorpay_order_id,
        outcome,
        vpa: presetVpa,
      })

      if (outcome === 'success' && sim.razorpay_signature) {
        await request('/payments/razorpay/verify', {
          razorpay_order_id: sim.razorpay_order_id,
          razorpay_payment_id: sim.razorpay_payment_id,
          razorpay_signature: sim.razorpay_signature,
        })
        setStatusNote(`Verified via Checkout HMAC-SHA256 (${sim.razorpay_payment_id}).`)
        await onCompleted()
        onClose()
      } else if (outcome === 'failure') {
        await onCompleted()
        setError(`Simulated UPI/Card failure (${presetVpa}) signed & processed via webhook — order balance unchanged.`)
      } else {
        await onCompleted()
        setStatusNote(`Simulated payment authorized (${presetVpa}) via webhook — pending capture, order balance unchanged.`)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Payment simulation failed.')
    } finally {
      setBusy(false)
    }
  }

  return createPortal(<div className="modal-backdrop" role="presentation" onClick={e => { if (e.target === e.currentTarget && !busy) onClose() }}>
    <div className="modal-dialog rzp-modal" role="dialog" aria-modal="true" aria-labelledby="rzp-modal-title">
      <div className="rzp-modal-head">
        <div>
          <span className="rzp-badge" data-mode={config?.mode ?? 'LOCAL_SIMULATED_MOCK'}>
            <ShieldCheck size={14} aria-hidden="true" />
            {config?.mode === 'RAZORPAY_TEST_MODE'
              ? 'RAZORPAY TEST MODE — NO REAL MONEY'
              : 'LOCAL SIMULATED MOCK — NO REAL MONEY'}
          </span>
          <h3 id="rzp-modal-title">{t('Collect via Razorpay (Test)')} · {order.customer}</h3>
          <p className="hint">{t('Order total')} {money(order.total_paise)} · {t('Outstanding')} {money(outstanding)}</p>
        </div>
        <button type="button" className="quiet" aria-label={t('Close dialog')} disabled={busy} onClick={onClose}>
          <X size={18} aria-hidden="true" />
        </button>
      </div>

      {!createdOrder ? <div className="rzp-modal-body">
        <fieldset className="rzp-scope-group">
          <legend>{t('Payment scope')}</legend>
          <label><input type="radio" name="rzp_scope" checked={scope === 'full'} onChange={() => setScope('full')} />
            {t('Full balance')} ({money(outstanding)})
          </label>
          <label><input type="radio" name="rzp_scope" checked={scope === 'advance'} onChange={() => setScope('advance')} />
            {t('50% Advance')} ({money(outstanding < 200 ? outstanding : Math.floor(outstanding / 2))})
          </label>
          <label><input type="radio" name="rzp_scope" checked={scope === 'custom'} onChange={() => setScope('custom')} />
            {t('Custom amount (INR)')}
          </label>
        </fieldset>
        {scope === 'custom' && <label>
          {t('Amount in rupees')}
          <input type="number" min="1" step="0.01" value={customInr} onChange={e => setCustomInr(e.target.value)} />
        </label>}
        <div className="rzp-modal-actions">
          <button type="button" disabled={busy || outstanding <= 0} onClick={() => void startCheckout()}>
            <CreditCard size={16} aria-hidden="true" />
            {busy ? t('Preparing order…') : t('Create Razorpay Order')}
          </button>
          <button type="button" className="quiet" disabled={busy} onClick={onClose}>{t('Go back')}</button>
        </div>
      </div> : <div className="rzp-modal-body">
        <p>
          <strong>Razorpay Order:</strong> <code>{createdOrder.razorpay_order_id}</code> ·{' '}
          <strong>{money(createdOrder.amount_paise)}</strong> ({createdOrder.amount_paise} paise INR)
        </p>
        {createdOrder.mode === 'LOCAL_SIMULATED_MOCK' && <>
          <p className="hint">
            Exercises the exact same HMAC-SHA256 <code>/verify</code> and raw-body <code>/webhook</code> verification path locally.
          </p>
          <label>
            {t('Test UPI VPA')}
            <input value={vpa} onChange={e => setVpa(e.target.value)} />
          </label>
          <div className="rzp-vpa-grid">
            <button type="button" disabled={busy} onClick={() => void runSimulator('success', 'success@razorpay')}>
              Pay Success (success@razorpay)
            </button>
            <button type="button" className="quiet" disabled={busy} onClick={() => void runSimulator('failure', 'failure@razorpay')}>
              Simulate Failure (failure@razorpay)
            </button>
            <button type="button" className="quiet" disabled={busy} onClick={() => void runSimulator('pending', 'pending@razorpay')}>
              Simulate Pending (pending@razorpay)
            </button>
          </div>
          <div className="rzp-modal-actions">
            <button type="button" className="quiet" disabled={busy} onClick={() => void runSimulator('success', 'card-4111@razorpay')}>
              Mock Card Success (4111 •••• 1111)
            </button>
            <button type="button" className="quiet" disabled={busy} onClick={() => void runSimulator('failure', 'card-fail@razorpay')}>
              Mock Card Failure
            </button>
            <button type="button" className="quiet" disabled={busy} onClick={onClose}>
              {t('Go back')}
            </button>
          </div>
        </>}
      </div>}

      {statusNote && <p className="hint" role="status">{statusNote}</p>}
      {error && <p className="question" role="alert">{error}</p>}
    </div>
  </div>, document.body)
}
