import { useEffect, useState } from 'react'
import { request } from './bakery'
import { Voice } from './Voice'

export function OrderVoice({source, disabled, onTranscript}: {source: string; disabled: boolean; onTranscript: (text: string) => void}) {
  const [enabled, setEnabled] = useState(false)
  const [review, setReview] = useState<{recording_id: string; recorded_at: string} | null>(null)
  const [phone, setPhone] = useState('')
  const [sending, setSending] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    void request<{enabled: boolean}>('/voice/qumi').then(result => setEnabled(result.enabled)).catch(() => {})
  }, [])

  function beginReview() {
    setNotice('')
    setError('')
    setReview({recording_id: crypto.randomUUID(), recorded_at: new Date().toISOString()})
  }

  async function send() {
    if (!review || sending) return
    setSending(true)
    setError('')
    setNotice('')
    try {
      const result = await request<{inbox_id: number}>('/voice/qumi', {...review, transcript: source.trim(), phone: phone.trim()})
      setReview(null)
      setPhone('')
      setNotice(`Qumi inbox #${result.inbox_id} · Open Qumi to review and approve.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not send to Qumi.')
    } finally {
      setSending(false)
    }
  }

  return <>
    <Voice disabled={disabled || sending} onTranscript={transcript => {
      onTranscript(transcript)
      setNotice('')
      setError('')
      if (enabled && !review) beginReview()
    }} />
    {enabled && !review && source.trim() && <button type="button" disabled={disabled || sending} onClick={beginReview}>
      {notice ? 'Start a separate Qumi request' : 'Review message for Qumi'}
    </button>}
    {review && <fieldset disabled={disabled || sending}>
      <legend>Send the customer message above to Qumi</legend>
      <label>Customer phone
        <input type="tel" value={phone} maxLength={32} onChange={event => setPhone(event.target.value)} />
      </label>
      <button type="button" disabled={phone.trim().length < 7 || !source.trim() || source.length > 1600} onClick={() => void send()}>
        Send to Qumi inbox
      </button>
    </fieldset>}
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert">{error}</p>}
  </>
}
