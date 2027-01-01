import { useText } from './language'
import { request } from './bakery'
import { useEffect, useRef, useState } from 'react'
import { Mic, Square, AudioLines, LoaderCircle } from 'lucide-react'

type Recognition = {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: (event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void
  onerror: (event: { error: string }) => void
  onend: () => void
  start: () => void
  stop: () => void
  abort: () => void
}
type SpeechWindow = Window & {
  SpeechRecognition?: new () => Recognition
  webkitSpeechRecognition?: new () => Recognition
}
type Capture = { stream?: MediaStream; recorder?: MediaRecorder; timer?: ReturnType<typeof setInterval> }

function AudioLevel({ stream }: { stream: MediaStream }) {
  const meter = useRef<HTMLMeterElement>(null)
  useEffect(() => {
    if (!window.AudioContext || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const context = new AudioContext()
    const source = context.createMediaStreamSource(stream)
    const analyser = context.createAnalyser()
    analyser.fftSize = 512
    source.connect(analyser)
    const samples = new Float32Array(analyser.fftSize)
    const interval = setInterval(() => {
      analyser.getFloatTimeDomainData(samples)
      const rms = Math.sqrt(samples.reduce((sum, value) => sum + value * value, 0) / samples.length)
      if (meter.current) meter.current.value = Math.min(1, rms * 4)
    }, 100)
    return () => {
      clearInterval(interval)
      source.disconnect()
      void context.close()
    }
  }, [stream])
  return <meter className="audio-level" ref={meter} min="0" max="1" value="0" aria-label="Microphone level" />
}

type TranscriptWarning = {
  kind: 'ambiguous_quantity' | 'currency_claim' | 'pickup_timing' | 'verify_fields'
  label: string
  matches: string[]
}

const audioFormats = ['audio/webm', 'audio/ogg', 'audio/wav']

function detectClientWarnings(text: string): TranscriptWarning[] {
  const warnings: TranscriptWarning[] = []
  const ambig = text.match(/\b(?:do\s*ya\s*t[iy]+n[e]?|do\s*yatin[e]?|ek\s*ya\s*do|\d+\s*[-/]\s*\d+|\d+\s*(?:or|ya)\s*\d+|duolingo)\b/gi)
  if (ambig?.length) {
    warnings.push({
      kind: 'ambiguous_quantity',
      label: 'Verify quantity choice — ambiguous or fused speech detected',
      matches: [...new Set(ambig)],
    })
  }
  const currency = text.match(/(?:₹|rs\.?|inr)\s*\d[\d,]*(?:\.\d+)?|\b\d[\d,]*(?:\.\d+)?\s*(?:rupees?|rupaye|रुपये)\b/gi)
  if (currency?.length) {
    warnings.push({
      kind: 'currency_claim',
      label: 'Verify INR currency amount and digits carefully (e.g. ₹500 vs ₹5,000)',
      matches: [...new Set(currency)],
    })
  }
  const timing = text.match(/\b(?:today|tomorrow|aaj|kal|parso|subah|dopahar|shaam|sham|raat|morning|afternoon|evening|night|baje|a\.?m\.?|p\.?m\.?)\b/gi)
  if (timing?.length) {
    warnings.push({
      kind: 'pickup_timing',
      label: 'Verify pickup date and clock hour in IST',
      matches: [...new Set(timing)],
    })
  }
  return warnings
}

export function Voice({ onTranscript, disabled }: { onTranscript: (text: string) => void; disabled: boolean }) {
  const t = useText()
  const browser = window as SpeechWindow
  const Speech = browser.SpeechRecognition ?? browser.webkitSpeechRecognition
  const captureFormat = typeof navigator.mediaDevices?.getUserMedia === 'function' && typeof MediaRecorder !== 'undefined'
    ? audioFormats.find(format => MediaRecorder.isTypeSupported(format)) : undefined
  const current = useRef<Recognition | null>(null)
  const timeout = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const capture = useRef<Capture | null>(null)
  const [recording, setRecording] = useState(false)
  const [capturing, setCapturing] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const [language, setLanguage] = useState(() => localStorage.getItem('vf-speech') ?? 'auto')
  const [original, setOriginal] = useState('')
  const [retry, setRetry] = useState<Blob | null>(null)
  const [notice, setNotice] = useState('')
  const [transcript, setTranscript] = useState<string | null>(null)
  const [serverWarnings, setServerWarnings] = useState<TranscriptWarning[]>([])
  const [transcribing, setTranscribing] = useState(false)
  useEffect(() => () => {
    clearTimeout(timeout.current)
    const session = current.current
    current.current = null
    session?.abort()
    const pending = capture.current
    capture.current = null
    clearInterval(pending?.timer)
    pending?.stream?.getTracks().forEach(track => track.stop())
  }, [])
  function cancelCapture() {
    const pending = capture.current
    capture.current = null
    clearTimeout(timeout.current)
    clearInterval(pending?.timer)
    if (pending?.recorder?.state === 'recording') pending.recorder.stop()
    pending?.stream?.getTracks().forEach(track => track.stop())
    setCapturing(false)
    setNotice('')
  }
  async function transcribe(file: Blob) {
    const mime = file.type.split(';')[0]
    if (!file.size || file.size > 1048576 || !audioFormats.includes(mime)) {
      setNotice('Choose a short supported recording.')
      return
    }
    setTranscript(null)
    setServerWarnings([])
    setRetry(null)
    setTranscribing(true)
    setNotice('Transcribing…')
    try {
      const bytes = new Uint8Array(await file.arrayBuffer())
      const audio = btoa(Array.from(bytes, byte => String.fromCharCode(byte)).join(''))
      const response = await request<{ transcript: string; warnings?: TranscriptWarning[] }>('/voice/transcribe', { mime, audio, language })
      setTranscript(response.transcript)
      setOriginal(response.transcript)
      setServerWarnings(response.warnings ?? [])
      setNotice('Check and edit the transcript before continuing.')
    } catch (error) {
      setRetry(file)
      setNotice(error instanceof Error && error.name === 'Error' ? error.message : 'Speech service unavailable. Enter text instead.')
    } finally {
      setTranscribing(false)
    }
  }

  async function recordClip() {
    if (!captureFormat || capture.current || current.current) return
    const pending: Capture = {}
    capture.current = pending
    setRetry(null)
    setTranscript(null)
    setCapturing(true)
    setNotice('Waiting for microphone permission…')
    const release = () => {
      clearTimeout(timeout.current)
      clearInterval(pending.timer)
      capture.current = null
      pending.stream?.getTracks().forEach(track => track.stop())
      setCapturing(false)
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (capture.current !== pending) {
        stream.getTracks().forEach(track => track.stop())
        return
      }
      pending.stream = stream
      const recorder = new MediaRecorder(stream, { mimeType: captureFormat })
      pending.recorder = recorder
      const chunks: Blob[] = []
      recorder.ondataavailable = event => chunks.push(event.data)
      recorder.onerror = () => {
        if (capture.current !== pending) return
        release()
        setNotice('Voice input could not start. Enter text instead.')
      }
      recorder.onstop = () => {
        if (capture.current !== pending) return
        release()
        void transcribe(new Blob(chunks, { type: recorder.mimeType }))
      }
      recorder.start()
      const start = performance.now()
      setSeconds(0)
      pending.timer = setInterval(() => setSeconds(Math.floor((performance.now() - start) / 1000)), 250)
      setNotice('Recording…')
      timeout.current = setTimeout(() => {
        if (recorder.state === 'recording') recorder.stop()
      }, 15000)
    } catch {
      if (capture.current !== pending) return
      release()
      setNotice('Microphone or speech access was denied. Use text or check browser permissions.')
    }
  }

  function start() {
    if (!Speech || current.current) return
    setTranscript(null)
    const session = new Speech()
    current.current = session
    session.lang = (language === 'auto' || language === 'hinglish') ? navigator.language : language
    session.continuous = false
    session.interimResults = false
    let finished = false
    session.onresult = event => {
      if (current.current !== session) return
      const text = Array.from(event.results, line => line[0]?.transcript ?? '').join(' ').trim()
      if (text) {
        finished = true
        setTranscript(text)
        setOriginal(text)
        setNotice('Check and edit the transcript before continuing.')
      }
    }
    session.onerror = event => {
      if (current.current !== session) return
      finished = true
      setNotice(['not-allowed', 'service-not-allowed'].includes(event.error)
        ? 'Microphone or speech access was denied. Use text or check browser permissions.'
        : 'Speech could not be recognized. Try again or enter text.')
    }
    session.onend = () => {
      if (current.current !== session) return
      clearTimeout(timeout.current)
      current.current = null
      setRecording(false)
      if (!finished) setNotice('No speech detected. Try again or enter text.')
    }
    try {
      setRecording(true)
      setNotice('Listening…')
      timeout.current = setTimeout(() => {
        if (current.current !== session) return
        current.current = null
        session.abort()
        setRecording(false)
        setNotice('Speech could not be recognized. Try again or enter text.')
      }, 25000)
      session.start()
    } catch {
      clearTimeout(timeout.current)
      current.current = null
      setRecording(false)
      setNotice('Voice input could not start. Enter text instead.')
    }
  }

  return <>
    {!Speech && <p className="hint">{t('Browser speech recognition is unavailable here. You can still type or paste the message.')}</p>}
    <details className="voice-panel">
    <summary><AudioLines size={19} aria-hidden="true" />{t('Voice input')}</summary>
    <p className="hint">{t('Your browser may send audio to a speech service. Use fictional details only. Start listening to allow microphone access.')}</p>
    <label>{t('Speech language')}
      <select value={language} disabled={disabled || recording || capturing || transcribing} onChange={event => {
        setLanguage(event.target.value)
        localStorage.setItem('vf-speech', event.target.value)
      }}>
        <option value="auto">{t('Detect automatically')}</option>
        <option value="hinglish">{t('Hinglish (Auto-detect)')}</option>
        <option value="en-IN">{t('English')}</option>
        <option value="hi-IN">{t('Hindi (हिंदी)')}</option>
        <option value="kn-IN">ಕನ್ನಡ</option>
        <option value="ta-IN">தமிழ்</option>
        <option value="te-IN">తెలుగు</option>
        <option value="mr-IN">मराठी</option>
        <option value="bn-IN">বাংলা</option>
      </select>
    </label>
    {Speech && <button type="button" className="quiet" disabled={disabled || capturing || transcribing} onClick={() => recording ? current.current?.stop() : start()}>
      {recording ? <Square size={18} aria-hidden="true" /> : <Mic size={18} aria-hidden="true" />}
      {recording ? t('Stop listening') : t('Start listening')}
    </button>}
    {captureFormat && <>
      <p className="hint">{t('Record up to 15 seconds of fictional speech. Audio goes to Groq Whisper or Gemini.')}</p>
      {capturing && capture.current?.recorder && <div className="capture-time">
        <span>0:{String(seconds).padStart(2, '0')}</span>
        <progress value={seconds} max="15" aria-label={t('Recording duration')} />
        <span>0:15</span>
      </div>}
      {capturing && capture.current?.stream && <AudioLevel stream={capture.current.stream} />}
      <button className="record" type="button" disabled={recording || transcribing || (disabled && !capturing)} onClick={() => {
        if (!capturing) {
          void recordClip()
          return
        }
        const recorder = capture.current?.recorder
        if (recorder?.state === 'recording') recorder.stop()
        if (!recorder) cancelCapture()
      }}>{capturing ? <Square size={18} aria-hidden="true" /> : <Mic size={18} aria-hidden="true" />}
        {capturing ? t('Stop recording') : t('Record audio')}</button>
      {capturing && <button className="quiet" type="button" onClick={cancelCapture}>{t('Cancel recording')}</button>}
    </>}
    <p className="hint">{t('Selecting a fictional recording sends it to Groq Whisper or Gemini for transcription.')}</p>
    <label>{t('Transcribe an audio clip')}
      <input type="file" accept="audio/wav,audio/webm,audio/ogg" disabled={disabled || transcribing || recording || capturing}
        onChange={event => {
          const file = event.target.files?.[0]
          if (file) void transcribe(file)
          event.target.value = ''
        }} />
    </label>
    {notice && <p role="status" className="voice-status">
      {transcribing && <LoaderCircle size={18} aria-hidden="true" />}
      {t(notice)}
    </p>}
    {retry && !recording && !capturing && <button type="button" className="quiet" disabled={disabled || transcribing}
      onClick={() => void transcribe(retry)}>{t('Retry transcription')}</button>}
    {transcript !== null && (() => {
      const liveWarnings = transcript === original && serverWarnings.length
        ? serverWarnings
        : detectClientWarnings(transcript)
      return <div className="transcript">
        {original !== transcript && <details>
          <summary>{t('Original transcript')}</summary>
          <p>{original}</p>
        </details>}
        {liveWarnings.length > 0 && <div className="question" role="note" aria-label={t('Transcript checks')}>
          <strong>{t('Verify before applying')}</strong>
          <ul>
            {liveWarnings.map((warning, idx) => <li key={idx}>
              {t(warning.label)}{warning.matches.length > 0 && <>: <mark>{warning.matches.join(' · ')}</mark></>}
            </li>)}
          </ul>
        </div>}
        <label>{t('Transcript')}
          <textarea rows={2} value={transcript} maxLength={1600} disabled={recording || capturing || transcribing || disabled}
            onChange={event => setTranscript(event.target.value)} />
        </label>
        <button type="button" disabled={recording || capturing || transcribing || disabled || !transcript.trim()} onClick={() => {
          onTranscript(transcript.trim())
          setTranscript(null)
          setServerWarnings([])
          setNotice('')
        }}>{t('Use transcript')}</button>
        <button type="button" className="quiet" disabled={disabled} onClick={() => {
          setTranscript(null)
          setServerWarnings([])
          setNotice('')
        }}>{t('Discard transcript')}</button>
      </div>
    })()}
  </details>
  </>
}
