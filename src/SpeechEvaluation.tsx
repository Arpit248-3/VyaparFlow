import { useEffect, useState } from 'react'

const priorities = [
  ['P0', ['English', 'Hindi', 'Hinglish', 'Kannada', 'Tamil', 'Telugu']],
  ['P1', ['Bengali', 'Marathi', 'Gujarati', 'Malayalam', 'Punjabi']],
  ['P2', ['Urdu', 'Odia', 'Assamese']],
  ['P3', ['Other provider-supported languages']],
] as const

type Metric = {count: number; total: number}
type Score = { provider: string; language: string; clips: number; transcribed: number;
  median_ms: number | null; wer: number | null; metrics: Record<string, Metric | null> }

export function SpeechEvaluation() {
  const [expanded, setExpanded] = useState(false)
  const [scores, setScores] = useState<Score[]>([])
  useEffect(() => {
    let active = true
    fetch('/api/speech/status', {cache: 'no-store'}).then(response => response.ok ? response.json() : null)
      .then(data => {
        if (active && Array.isArray(data?.comparison?.results)) setScores(data.comparison.results)
      }).catch(() => {})
    return () => { active = false }
  }, [])
  return <details onToggle={event => setExpanded(event.currentTarget.open)}>
    <summary>Multilingual voice evaluation</summary>
    {expanded && <div className="table-scroll">
      <table>
        <thead><tr><th>Priority</th><th>Language</th><th>Recording evidence</th></tr></thead>
        <tbody>
          {priorities.flatMap(([priority, languages]) => languages.map(language => {
            const rows = scores.filter(row => row.language.toLowerCase() === language.toLowerCase())
            return <tr key={language}><td>{priority}</td><th scope="row">{language}</th>
              <td>{rows.length ? rows.map(row => row.provider + ' · ' + row.transcribed + '/' + row.clips + ' transcribed').join(', ') : 'Pending authorized recordings'}</td></tr>
          }))}
        </tbody>
      </table>
    </div>}
    {scores.map((row, index) => <section key={index}>
      <h4>{row.language} · {row.provider}</h4>
      <p>Median latency {row.median_ms == null ? 'pending' : row.median_ms + ' ms'} · Word error rate {row.wer == null ? 'pending' : (row.wer * 100).toFixed(1) + '%'}</p>
      <dl>{Object.entries(row.metrics).map(([metric, value]) => <div key={metric}>
        <dt>{metric.replaceAll('_', ' ')}</dt><dd>{value ? value.count + '/' + value.total : 'Pending review'}</dd>
      </div>)}</dl>
    </section>)}
  </details>
}
