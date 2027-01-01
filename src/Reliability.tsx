import { useEffect, useState } from 'react'
import { SpeechEvaluation } from './SpeechEvaluation'
import evidence from './reliability-recovery.json'
import prior from './reliability-recovery-first.json'
import challenge from './reliability-challenge.json'
import masterAudit from './master-audit-summary.json'
import type { SpeechStatusItem } from './bakery'
import { useText } from './language'
import { Download, FlaskConical } from 'lucide-react'

function Measure({ label, value, maximum, display }: {
  label: string; value: number; maximum: number; display?: string
}) {
  return <div className="measure">
    <dt>{label}</dt><dd>{display ?? value + '/' + maximum}</dd>
    <div className="measure-track" aria-hidden="true">
      <i style={{ width: (maximum ? value / maximum * 100 : 0) + '%' }} />
    </div>
  </div>
}

export function Reliability({ speechStatus }: { speechStatus?: SpeechStatusItem[] }) {
  const t = useText()
  const [r5Items, setR5Items] = useState<SpeechStatusItem[]>(speechStatus ?? [])
  const [categoryFilter, setCategoryFilter] = useState<string>('all')

  useEffect(() => {
    if (speechStatus?.length) {
      setR5Items(speechStatus)
      return
    }
    let active = true
    fetch('/api/speech/status', { cache: 'no-store' })
      .then(res => res.ok ? res.json() : null)
      .then(data => {
        if (active && data?.items) setR5Items(data.items)
      })
      .catch(() => {})
    return () => { active = false }
  }, [speechStatus])

  const passed = evidence.summaries.reduce((total, group) => total + group.passed, 0)
  const raw = new URL('./reliability-recovery.json', import.meta.url).href
  const repeated = new URL('./reliability-challenge.json', import.meta.url).href
  const masterUrl = new URL('./master-audit-summary.json', import.meta.url).href
  const repeatedPasses = challenge.summaries.reduce((total, group) => total + group.passed, 0)
  const models = [...new Set(challenge.cases.flatMap(row => row.calls.map(call => call.model)))]
  const names: Record<string, string> = {
    gemini: 'Gemini',
    groq: 'Groq',
    conversation: 'Conversation routing',
  }
  const peakLatency = Math.max(...evidence.summaries.map(group => group.p95_ms))

  const auditRows = masterAudit.categories.filter(
    row => categoryFilter === 'all' || row.id === categoryFilter,
  )
  const csvContent = [
    'id,category,mode,passed,total,pending,scope,summary',
    ...masterAudit.categories.map(row =>
      [
        row.id,
        row.category,
        row.mode,
        row.passed,
        row.total,
        row.pending,
        row.scope,
        row.summary,
      ]
        .map(v => `"${String(v).replaceAll('"', '""')}"`)
        .join(','),
    ),
  ].join('\n')
  const csvHref = 'data:text/csv;charset=utf-8,' + encodeURIComponent(csvContent)

  return <details className="reliability">
    <summary><FlaskConical size={19} aria-hidden="true" />{t('AI Reliability Lab')}</summary>
    <p>{t('Live checks passed')} · <strong>{passed}/{evidence.cases.length}</strong></p>
    <p>{t('The owner reviews every proposed order and decides what to approve.')}</p>
    {r5Items.length > 0 && <section aria-label={t('Speech verification status')}>
      <h3>{t('Speech & voice status (R5)')}</h3>
      <ul className="r5-status-list">
        {r5Items.map(item => <li key={item.key}>
          <strong>{t(item.label)}</strong> · <span>{item.status}</span>
          <p className="hint">{t(item.detail)}</p>
        </li>)}
      </ul>
    </section>}
    <SpeechEvaluation />
    <section aria-label={t('Verification coverage matrix')}>
      <h3>{t('Verification coverage matrix')}</h3>
      <p className="hint">{t('Separates live provider checks, isolated regression runs, simulated mocks and pending external prerequisites.')}</p>
      <div className="audit-filter-row" role="group" aria-label={t('Filter audit category')}>
        <button type="button" className="chip-btn quiet" aria-pressed={categoryFilter === 'all'}
          onClick={() => setCategoryFilter('all')}>{t('All')}</button>
        {masterAudit.categories.map(cat => (
          <button key={cat.id} type="button" className="chip-btn quiet" aria-pressed={categoryFilter === cat.id}
            onClick={() => setCategoryFilter(cat.id)}>{cat.category}</button>
        ))}
      </div>
      <div className="audit-table-wrap">
        <table className="audit-table">
          <thead>
            <tr>
              <th>{t('Audit category')}</th>
              <th>{t('Execution mode')}</th>
              <th>{t('Verified count')}</th>
              <th>{t('Scope and findings')}</th>
            </tr>
          </thead>
          <tbody>
            {auditRows.map(row => (
              <tr key={row.id}>
                <td><strong>{row.category}</strong></td>
                <td><span className="order-state" data-stage={row.mode === 'PENDING' ? 'preparing' : 'fulfilled'}>{row.mode}</span></td>
                <td>{row.passed}/{row.total}{row.pending > 0 ? ` (${row.pending} PENDING)` : ''}</td>
                <td>{row.summary}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex gap-2">
        <a href={masterUrl} download="vyaparflow-master-audit.json">
          <Download size={16} aria-hidden="true" />{t('Download master audit JSON')}
        </a>
        <a href={csvHref} download="vyaparflow-master-audit.csv">
          <Download size={16} aria-hidden="true" />{t('Download master audit CSV')}
        </a>
      </div>
    </section>
    <details>
      <summary>{t('Technical evidence')}</summary>
      <p>{t('The live run uses fixed fictional messages. These results cover those inputs only.')} </p>
      <p>{t('Measured on')} · {evidence.measured_at.slice(0, 10)} UTC</p>
      <p>{t('Earlier run')} · {prior.cases.filter(row => row.status === 'passed').length}/{prior.cases.length}</p>
      <a href={new URL('./reliability-recovery-first.json', import.meta.url).href}
        download="vyaparflow-first-run.json">{t('Download earlier results')}</a>
      <p className="hint">{t('Regional speech accuracy pending')}</p>
      <div className="evidence-grid">
      {evidence.summaries.map(group => <section key={group.group}>
        <h3>{t(names[group.group])}</h3>
        <dl>
          <Measure label={t('Exact intent')} value={group.intent[0]} maximum={group.intent[1]} />
          <Measure label={t('Exact required fields')} value={group.fields[0]} maximum={group.fields[1]} />
          <Measure label={t('Schema-valid provider calls')} value={group.valid_schema_calls} maximum={group.calls} />
          {group.invalid_actions_blocked[1] > 0 &&
            <Measure label={t('Invalid approvals blocked')} value={group.invalid_actions_blocked[0]} maximum={group.invalid_actions_blocked[1]} />}
          <Measure label={t('Latency median / p95')} value={group.p95_ms} maximum={peakLatency}
            display={group.median_ms + ' / ' + group.p95_ms + ' ms'} />
          <dt>{t('Correct clarification or manual review')}</dt><dd>{group.clarification.join('/')}</dd>
          <dt>{t('Provider call failures')}</dt><dd>{group.failed_calls}/{group.calls}</dd>
          <dt>{t('Additional retry or fallback calls')}</dt><dd>{group.additional_calls}</dd>
          {group.invalid_actions_blocked[1] > 0 && <>
            <dt>{t('Unsafe writes observed')}</dt><dd>{group.unsafe_writes.join('/')}</dd>
          </>}
        </dl>
      </section>)}
      </div>
      <a href={raw} download="vyaparflow-reliability.json"><Download size={17} aria-hidden="true" />{t('Download labelled results')}</a>
      <section>
        <h3>{t('Repeated challenge checks')} · {repeatedPasses}/{challenge.cases.length}</h3>
        <p className="hint">{t('Seven cases from the full run, repeated three times.')}</p>
        <p>{models.join(' · ')}</p>
        <p>{t('Measured on')} · {challenge.measured_at.slice(0, 10)} UTC</p>
        <dl>{challenge.summaries.map(group => <div key={group.group} className="ledger-row">
          <dt>{t(names[group.group])}</dt><dd>{group.passed}/{group.cases} · {group.reported_tokens} {t('Provider-reported tokens')}</dd>
        </div>)}</dl>
        <p>{t('Observed billing cost unavailable.')}</p>
        <a href={repeated} download="vyaparflow-reliability-challenge.json">{t('Download challenge results')}</a>
      </section>
    </details>
  </details>
}
