import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, Check, Copy, MessageCircle, RefreshCw, ShieldCheck, Sparkles, Upload } from 'lucide-react'
import { request, type Draft } from './bakery'
import { useText } from './language'

type WhatsAppStatus = {
  qumi_voice_bridge?: boolean
  meta_configured: boolean
  meta_access_token_configured: boolean
  waha_bridge_enabled: boolean
  waha_secret_configured: boolean
  bound_to_this_workspace: boolean
  meta_phone_number_id: string | null
  meta_callback_path: string
  waha_callback_path: string
  cloudflared_command: string
  total_events: number
  by_provider: Record<string, number>
  by_status: Record<string, number>
}

export type WhatsAppEvent = {
  id: string
  provider: 'meta_cloud_api' | 'chat_export' | 'waha_dev_bridge'
  external_message_id: string
  sender_phone_normalized: string | null
  sender_external_id: string | null
  sender_display_name: string
  message_type: string
  raw_text: string
  transcript_text: string | null
  media_mime_type: string | null
  received_at_ist: string
  processing_status: string
  linked_customer_id: string | null
  linked_thread_id: string | null
  linked_proposal_id: string | null
}

export function WhatsAppInbox({
  openByDefault,
  busy,
  onRefresh,
  onReviewProposal,
}: {
  openByDefault: boolean
  busy: boolean
  onRefresh: () => Promise<void>
  onReviewProposal: (proposal: Draft) => void
}) {
  const t = useText()
  const [open, setOpen] = useState(openByDefault)
  useEffect(() => {
    if (openByDefault) setOpen(true)
  }, [openByDefault])
  const [status, setStatus] = useState<WhatsAppStatus | null>(null)
  const [events, setEvents] = useState<WhatsAppEvent[]>([])
  const [loading, setLoading] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [voiceReview, setVoiceReview] = useState<{ id: string; transcript: string } | null>(null)
  const [copied, setCopied] = useState('')
  const [testCustomer, setTestCustomer] = useState('Meera (Local Dev Test)')
  const [testPhone, setTestPhone] = useState('919880012345')
  const [testText, setTestText] = useState('1 kg eggless chocolate cake aaj evening 5 baje chahiye')

  const loadIntegration = useCallback(async () => {
    setLoading(true)
    try {
      const [st, ev] = await Promise.all([
        request<WhatsAppStatus>('/integrations/whatsapp/status'),
        request<WhatsAppEvent[]>('/integrations/whatsapp/events'),
      ])
      setStatus(st)
      setEvents(ev)
    } catch {
      setError('Could not load WhatsApp integration status.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (open) void loadIntegration()
  }, [open, loadIntegration])

  async function copyText(label: string, value: string) {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(label)
      setTimeout(() => setCopied(''), 1800)
    } catch {
      setError('Clipboard permission unavailable.')
    }
  }

  async function uploadExport(file: File) {
    setError('')
    setNotice('')
    setLoading(true)
    try {
      const form = new FormData()
      form.append('file', file)
      const response = await fetch('/api/integrations/whatsapp/import-chat', {
        method: 'POST',
        headers: { 'X-VyaparFlow': '1' },
        body: form,
        signal: AbortSignal.timeout(25000),
      })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.detail || 'Import failed.')
      setNotice(
        `Imported ${payload.imported_count} messages (${payload.duplicates_ignored} duplicate(s) ignored). Select a message below and click Analyze with AI.`
      )
      await Promise.all([loadIntegration(), onRefresh()])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Chat import failed.')
    } finally {
      setLoading(false)
    }
  }

  async function queueQumiVoice(id: string, transcript: string) {
    setError('')
    setNotice('')
    setLoading(true)
    try {
      const result = await request<{ inbox_id: number; replayed: boolean }>(
        `/integrations/whatsapp/events/${id}/qumi`, { transcript },
      )
      setVoiceReview(null)
      setNotice(`Qumi inbox #${result.inbox_id} · Open Qumi to review and approve.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not send the transcript to Qumi.')
    } finally {
      setLoading(false)
    }
  }

  async function analyzeEvent(eventId: string) {
    setError('')
    setNotice('')
    setLoading(true)
    try {
      const res = await request<{ event: WhatsAppEvent; proposal: Draft | null }>(
        `/integrations/whatsapp/events/${eventId}/analyze`,
        {},
      )
      await Promise.all([loadIntegration(), onRefresh()])
      if (res.proposal) {
        onReviewProposal(res.proposal)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not analyze message.')
    } finally {
      setLoading(false)
    }
  }

  async function bindWorkspace() {
    setError('')
    setNotice('')
    setLoading(true)
    try {
      const updated = await request<WhatsAppStatus>('/integrations/whatsapp/bind', {})
      setStatus(updated)
      setNotice('This bakery workspace is now bound for local WhatsApp webhooks.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Binding failed.')
    } finally {
      setLoading(false)
    }
  }

  async function runSignedLocalWebhookTest() {
    setError('')
    setNotice('')
    setLoading(true)
    try {
      const res = await request<{ ingested_count: number; events: WhatsAppEvent[] }>(
        '/integrations/whatsapp/test-webhook',
        { customer_name: testCustomer, sender_phone: testPhone, message_text: testText },
      )
      setNotice(`LOCAL DEV TEST passed HMAC-SHA256 verification and ingested ${res.ingested_count} message(s).`)
      await Promise.all([loadIntegration(), onRefresh()])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Local webhook test failed.')
    } finally {
      setLoading(false)
    }
  }

  const origin = typeof window !== 'undefined' ? window.location.origin : 'http://127.0.0.1:8000'
  const callbackUrl = origin + (status?.meta_callback_path ?? '/api/integrations/whatsapp/meta/webhook')

  return <details className="whatsapp-panel panel" open={open} onToggle={e => setOpen(e.currentTarget.open)}>
    <summary><MessageCircle size={19} aria-hidden="true" />{t('WhatsApp Connections & Import')}</summary>
    {open && <div className="wa-body">
      <div className="wa-status-grid">
        <div className="wa-badge-row">
          <span className="order-state" data-stage={status?.meta_configured ? 'fulfilled' : 'preparing'}>
            Meta Cloud API: {status?.meta_configured ? 'Configured' : 'Sandbox keys unset'}
          </span>
          <span className="order-state" data-stage={status?.bound_to_this_workspace ? 'fulfilled' : 'confirmed'}>
            {status?.bound_to_this_workspace ? 'Workspace bound' : 'Not bound to webhooks'}
          </span>
          <span className="order-state" data-stage={status?.waha_bridge_enabled ? 'preparing' : 'cancelled'}>
            WAHA Dev Bridge: {status?.waha_bridge_enabled ? 'Enabled (Dev)' : 'Disabled by default'}
          </span>
          <button type="button" className="quiet" disabled={busy || loading} onClick={() => void bindWorkspace()}>
            <ShieldCheck size={16} aria-hidden="true" />{t('Bind workspace')}
          </button>
          <button type="button" className="quiet" disabled={loading} onClick={() => void loadIntegration()}>
            <RefreshCw size={16} aria-hidden="true" />{t('Refresh')}
          </button>
        </div>

        <div className="wa-copy-rows">
          <p className="hint">
            <strong>Meta Callback URL:</strong> <code>{callbackUrl}</code>{' '}
            <button type="button" className="quiet wa-copy-btn" onClick={() => void copyText('url', callbackUrl)}>
              {copied === 'url' ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
              {copied === 'url' ? t('Copied') : t('Copy')}
            </button>
          </p>
          <p className="hint">
            <strong>Cloudflare Quick Tunnel:</strong> <code>{status?.cloudflared_command ?? 'cloudflared tunnel --url http://127.0.0.1:8000'}</code>{' '}
            <button type="button" className="quiet wa-copy-btn" onClick={() => void copyText('tunnel', status?.cloudflared_command ?? 'cloudflared tunnel --url http://127.0.0.1:8000')}>
              {copied === 'tunnel' ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
              {copied === 'tunnel' ? t('Copied') : t('Copy')}
            </button>
          </p>
        </div>
      </div>

      <div className="question wa-tos-warning" role="note">
        <AlertTriangle size={18} aria-hidden="true" />
        <div>
          <strong>WhatsApp Terms of Service & Ban-Risk Warning:</strong> Never link your personal or real business WhatsApp number to unofficial QR scrapers (such as WAHA). Use the free official Meta Cloud API sandbox or offline <code>.txt</code> / <code>.zip</code> chat exports; keep the WAHA dev bridge strictly for throwaway test SIMs.
        </div>
      </div>

      <div
        className={'wa-dropzone' + (dragging ? ' active' : '')}
        onDragOver={event => { event.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={event => {
          event.preventDefault()
          setDragging(false)
          const dropped = event.dataTransfer.files?.[0]
          if (dropped) void uploadExport(dropped)
        }}
      >
        <Upload size={20} aria-hidden="true" />
        <div>
          <strong>{t('Import WhatsApp Chat (.txt / .zip)')}</strong>
          <p className="hint">{t('Supports Android & iOS Indian date formats and attached .opus voice notes. Bulk imports never auto-book orders.')}</p>
        </div>
        <label className="wa-file-label">
          <span>{t('Choose chat export')}</span>
          <input
            type="file"
            accept=".txt,.zip,text/plain,application/zip"
            disabled={busy || loading}
            onChange={event => {
              const selected = event.target.files?.[0]
              if (selected) void uploadExport(selected)
              event.target.value = ''
            }}
          />
        </label>
      </div>

      <details className="wa-dev-test">
        <summary>
          <span className="order-state" data-stage="preparing">LOCAL DEV TEST</span>{' '}
          {t('Signed Meta Webhook Self-Test (HMAC-SHA256)')}
        </summary>
        <div className="wa-test-form">
          <label>{t('Test webhook customer')}
            <input value={testCustomer} onChange={e => setTestCustomer(e.target.value)} maxLength={80} />
          </label>
          <label>{t('Test sender phone or BSUID')}
            <input value={testPhone} onChange={e => setTestPhone(e.target.value)} maxLength={40} />
          </label>
          <label>{t('Test message payload')}
            <textarea rows={2} value={testText} onChange={e => setTestText(e.target.value)} maxLength={1200} />
          </label>
          <button type="button" className="quiet" disabled={busy || loading} onClick={() => void runSignedLocalWebhookTest()}>
            <Sparkles size={16} aria-hidden="true" />{t('Send signed local test webhook')}
          </button>
        </div>
      </details>

      {notice && <p className="hint" role="status">{notice}</p>}
      {error && <p className="question" role="alert">{error}</p>}

      <div className="wa-events">
        <h3>{t('Inbound WhatsApp Queue')} ({events.length})</h3>
        {!events.length && <p className="hint">{t('No imported or webhook WhatsApp messages yet.')}</p>}
        {events.map(ev => <div className="wa-event-card" key={ev.id}>
          <div className="wa-event-head">
            <strong>{ev.sender_display_name}</strong>
            <span className="order-state">{ev.provider}</span>
            <span className="order-state" data-stage={ev.processing_status === 'proposal_ready' ? 'fulfilled' : 'preparing'}>
              {ev.processing_status}
            </span>
          </div>
          <p className="hint">
            {ev.sender_phone_normalized ? `+${ev.sender_phone_normalized}` : (ev.sender_external_id ?? 'External sender')} · {ev.received_at_ist}
          </p>
          <blockquote>{ev.transcript_text || ev.raw_text}</blockquote>
          {status?.qumi_voice_bridge && ev.sender_phone_normalized && ((ev.message_type === 'audio' && ev.transcript_text) || (ev.message_type === 'text' && ev.raw_text)) &&
            (voiceReview?.id === ev.id ? <>
              <label>Review message for Qumi
                <textarea value={voiceReview.transcript} maxLength={1600} disabled={loading}
                  onChange={event => setVoiceReview({ id: ev.id, transcript: event.target.value })} />
              </label>
              <button type="button" disabled={busy || loading || !voiceReview.transcript.trim()}
                onClick={() => void queueQumiVoice(ev.id, voiceReview.transcript)}>Send reviewed message to Qumi</button>
              <button type="button" className="quiet" disabled={loading} onClick={() => setVoiceReview(null)}>Back</button>
            </> : <button type="button" className="quiet" disabled={busy || loading}
              onClick={() => setVoiceReview({ id: ev.id, transcript: ev.transcript_text || ev.raw_text })}>{ev.message_type === 'audio' ? 'Review voice note for Qumi' : 'Review text for Qumi'}</button>)}
          <div className="flex gap-2">
            <button
              type="button"
              className="quiet"
              disabled={busy || loading}
              onClick={() => void analyzeEvent(ev.id)}
            >
              <Sparkles size={16} aria-hidden="true" />
              {ev.linked_proposal_id ? t('Open proposal') : t('Analyze with AI')}
            </button>
          </div>
        </div>)}
      </div>
    </div>}
  </details>
}
