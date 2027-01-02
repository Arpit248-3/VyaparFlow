import { useText, useMoney } from './language'
import { useState } from 'react'
import { request } from './bakery'
import type { Day } from './bakery'
import { Voice } from './Voice'

type Answer =
  | { kind: 'pending'; rows: { customer: string; pickup: string; stage: string }[] }
  | { kind: 'day'; day: Day }
  | { kind: 'unknown' }

export function Questions({ allowVoice }: { allowVoice: boolean }) {
  const t = useText()
  const money = useMoney()
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<Answer | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  return <details>
    <summary>{t('Ask about your bakery')}</summary>
    <form onSubmit={async event => {
      event.preventDefault()
      setBusy(true)
      setError('')
      setAnswer(null)
      try {
        setAnswer(await request<Answer>('/questions', { text: question }))
      } catch {
        setError(t('Could not load business records. Try again.'))
      } finally {
        setBusy(false)
      }
    }}>
      <label>{t('Business question')}
        <input value={question} onChange={event => setQuestion(event.target.value)}
          placeholder={t('Which orders are pending?')} required maxLength={500} />
      </label>
      {allowVoice && <Voice onTranscript={setQuestion} disabled={busy} />}
      {question.length > 500 && <p role="alert">{t('Shorten the question to 500 characters.')}</p>}
      <button disabled={busy || question.length > 500}>{t('Ask')}</button>
    </form>
    <div role="status">
      {t(error)}
      {busy && t('Checking records…')}
      {answer?.kind === 'unknown' && t('Ask about pending orders or today’s summary.')}
      {answer?.kind === 'day' && <p>{answer.day.date} · {money(answer.day.verified_paise)} {t('verified')} · {money(answer.day.outstanding_paise)} {t('outstanding')} {t('on today’s pickups')} · {money(answer.day.refund_due_paise)} {t('Refunds to review now')}</p>}
      {answer?.kind === 'pending' && (answer.rows.length ? answer.rows.map((row, index) =>
        <p key={index}>{row.customer} · {row.pickup.replace('T', ' ')} · {t(row.stage)}</p>) : t('No pending orders.'))}
    </div>
  </details>
}
