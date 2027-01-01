import { normalizeUpload, openVoiceStream, streamSeconds, type StreamReply } from './voiceAudio'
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
type Capture = {
  stream?: MediaStream
  recorder?: MediaRecorder
  live?: Awaited<ReturnType<typeof openVoiceStream>>
  timer?: ReturnType<typeof setInterval>
}

function AudioLevel({ stream }: { stream: MediaStream }) {
  const meter = useRef<HTMLMeterElement>(null)
  const waveform = useRef<HTMLCanvasElement>(null)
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
      const canvas = waveform.current
      const drawing = canvas?.getContext('2d')
      if (canvas && drawing) {
        drawing.clearRect(0, 0, canvas.width, canvas.height)
        drawing.strokeStyle = getComputedStyle(canvas).color
        drawing.beginPath()
        samples.forEach((sample, i) => {
          const x = i * canvas.width / (samples.length - 1)
          const y = (1 - sample) * canvas.height / 2
          if (i === 0) drawing.moveTo(x, y)
          else drawing.lineTo(x, y)
        })
        drawing.stroke()
      }
    }, 100)
    return () => {
      clearInterval(interval)
      source.disconnect()
      void context.close()
    }
  }, [stream])
  return <><canvas className="audio-waveform" ref={waveform} width={480} height={52} aria-hidden="true" />
    <meter className="audio-level" ref={meter} min="0" max="1" value="0" aria-label="Microphone level" /></>
}

type TranscriptWarning = {
  kind: string
  label: string
  matches: string[]
  choices?: number[]
}

const audioFormats = ['audio/webm', 'audio/ogg', 'audio/wav']

function detectClientWarnings(text: string): TranscriptWarning[] {
  const warnings: TranscriptWarning[] = []
  const currency = text.match(/(?:₹|rs\.?|inr)\s*\d[\d,]*(?:\.\d+)?|\b\d[\d,]*(?:\.\d+)?\s*(?:rupees?|rupaye|रुपये)\b/gi)
  if (currency?.length || /rupees?|rupaye|रुपये|₹|advance|UPI/i.test(text)) {
    warnings.push({
      kind: 'currency_claim',
      label: 'Verify INR currency amount and digits carefully (e.g. ₹500 vs ₹5,000)',
      matches: [...new Set(currency ?? [])],
    })
  }
  if (/(?:\bkg\b|kilo|किलो|ಕೆಜಿ|கிலோ|கெஜி|కిలో|కేజీ|কেজি)/i.test(text)) {
    warnings.push({kind: 'weight', label: 'Verify the spoken cake weight and variant', matches: []})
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
  const [speech, setSpeech] = useState<{provider?: string; streaming?: boolean}>({})
  const [partial, setPartial] = useState('')
  const [customLanguage, setCustomLanguage] = useState('')
  const [quantityChoice, setQuantityChoice] = useState('')
  const timedLimit = speech.streaming ? streamSeconds : 15
  useEffect(() => {
    void request<{provider?: string; streaming?: boolean}>('/speech/status').then(setSpeech).catch(() => {})
  }, [])
  const hint = language === 'other' ? customLanguage.trim() : language
  const validHint = /^(?:auto|hinglish|[a-z]{2}(?:-[A-Z]{2})?)$/.test(hint)
  const [original, setOriginal] = useState('')
  const [retry, setRetry] = useState<Blob | null>(null)
  const [notice, setNotice] = useState('')
  const [transcript, setTranscript] = useState<string | null>(null)
  const [serverWarnings, setServerWarnings] = useState<TranscriptWarning[]>([])
  const [checked, setChecked] = useState<{text: string; warnings: TranscriptWarning[]} | null>(null)
  useEffect(() => {
    if (!transcript?.trim() || (transcript === original && serverWarnings.some(w => w.choices))) return
    let current = true
    const timer = setTimeout(() => {
      void request<TranscriptWarning[]>('/voice/check', {transcript}).then(warnings => {
        if (current) setChecked({text: transcript, warnings})
      }).catch(() => { /* Keep local warnings. Submission repeats the server checks. */ })
    }, 200)
    return () => { current = false; clearTimeout(timer) }
  }, [transcript, original, serverWarnings])
  const [transcribing, setTranscribing] = useState(false)
  useEffect(() => () => {
    clearTimeout(timeout.current)
    const session = current.current
    current.current = null
    session?.abort()
    const pending = capture.current
    capture.current = null
    clearInterval(pending?.timer)
    pending?.live?.close()
    pending?.stream?.getTracks().forEach(track => track.stop())
  }, [])
  function cancelCapture() {
    const pending = capture.current
    capture.current = null
    clearTimeout(timeout.current)
    clearInterval(pending?.timer)
    pending?.live?.close()
    if (pending?.recorder?.state === 'recording') pending.recorder.stop()
    pending?.stream?.getTracks().forEach(track => track.stop())
    setCapturing(false)
    setTranscribing(false)
    setPartial('')
    setNotice('')
  }
  async function transcribe(file: Blob) {
    let mime = file.type.split(';')[0]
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
      const audioFile = speech.provider === 'Wispr Flow' ? await normalizeUpload(file) : file
      mime = audioFile.type.split(';')[0]
      const bytes = new Uint8Array(await audioFile.arrayBuffer())
      const audio = btoa(Array.from(bytes, byte => String.fromCharCode(byte)).join(''))
      const response = await request<{ transcript: string; warnings?: TranscriptWarning[] }>('/voice/transcribe', { mime, audio, language: hint })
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
    if ((!captureFormat && !speech.streaming) || !validHint || capture.current || current.current) return
    const pending: Capture = {}
    capture.current = pending
    setRetry(null)
    setPartial('')
    setTranscript(null)
    setCapturing(true)
    setNotice('Waiting for microphone permission…')
    const release = () => {
      clearTimeout(timeout.current)
      clearInterval(pending.timer)
      capture.current = null
      pending.stream?.getTracks().forEach(track => track.stop())
      setCapturing(false)
      pending.live?.close()
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (capture.current !== pending) {
        stream.getTracks().forEach(track => track.stop())
        return
      }
      pending.stream = stream
      if (speech.streaming) {
        const handleReply = (reply: StreamReply) => {
          if (capture.current !== pending) return
          if (reply.type === 'ready') {
            const start = performance.now()
            setSeconds(0)
            pending.timer = setInterval(() => setSeconds(Math.floor((performance.now() - start) / 1000)), 250)
            setNotice('Recording…')
            clearTimeout(timeout.current)
            timeout.current = setTimeout(() => stopLive(pending), streamSeconds * 1000)
          } else if (reply.type === 'partial') {
            setPartial(reply.transcript ?? '')
          } else {
            const clip = pending.live?.retryClip()
            release()
            setTranscribing(false)
            setPartial('')
            const text = reply.transcript
            if (reply.type === 'final' && text?.trim()) {
              setOriginal(text)
              setTranscript(text)
              setServerWarnings(reply.warnings ?? [])
              setNotice('Check and edit the transcript before continuing.')
            } else {
              setRetry(clip ?? null)
              setNotice(reply.message ?? 'Stream unavailable. Retry transcription or record again.')
            }
          }
        }
        setNotice('Connecting to Wispr Flow…')
        const live = await openVoiceStream(stream, hint, handleReply)
        if (capture.current !== pending) { live.close(); return }
        pending.live = live
        timeout.current = setTimeout(() => handleReply({type: 'error'}), 12000)
        return
      }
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
      setNotice(pending.stream ? 'Voice input could not start. Enter text instead.' : 'Microphone or speech access was denied. Use text or check browser permissions.')
    }
  }

  function stopLive(pending: Capture) {
    clearTimeout(timeout.current)
    clearInterval(pending.timer)
    setTranscribing(true)
    setNotice('Transcribing…')
    pending.live?.finish()
    pending.stream?.getTracks().forEach(track => track.stop())
    pending.stream = undefined
  }

  function start() {
    if (!Speech || current.current) return
    setTranscript(null)
    const session = new Speech()
    current.current = session
    session.lang = (hint === 'auto' || hint === 'hinglish') ? navigator.language : hint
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
        <option value="gu-IN">ગુજરાતી</option>
        <option value="ml-IN">മലയാളം</option>
        <option value="pa-IN">ਪੰਜਾਬੀ</option>
        <option value="ur-IN">اردو</option>
        <option value="or-IN">ଓଡ଼ିଆ</option>
        <option value="as-IN">অসমীয়া</option>
        <option value="other">Other ISO language code</option>
      </select>
    </label>
    {language === 'other' && <label>ISO language hint
      <input value={customLanguage} maxLength={5} placeholder="e.g. fr or pt-BR"
        disabled={recording || capturing || transcribing} onChange={event => setCustomLanguage(event.target.value)} />
    </label>}
    {Speech && <button type="button" className="quiet" disabled={disabled || capturing || transcribing || !validHint} onClick={() => recording ? current.current?.stop() : start()}>
      {recording ? <Square size={18} aria-hidden="true" /> : <Mic size={18} aria-hidden="true" />}
      {recording ? t('Stop listening') : t('Start listening')}
    </button>}
    {(captureFormat || speech.streaming) && <>
      <p className="hint">Record up to {timedLimit} seconds of fictional speech. Provider · {speech.provider ?? 'Server default'}</p>
      {capturing && (capture.current?.recorder || capture.current?.live) && <div className="capture-time">
        <span>0:{String(seconds).padStart(2, '0')}</span>
        <progress value={seconds} max={timedLimit} aria-label={t('Recording duration')} />
        <span>0:{timedLimit}</span>
      </div>}
      {capturing && capture.current?.stream && <AudioLevel stream={capture.current.stream} />}
      <button className="record" type="button" disabled={recording || transcribing || !validHint || (disabled && !capturing)} onClick={() => {
        if (!capturing) {
          void recordClip()
          return
        }
        if (capture.current?.live) { stopLive(capture.current); return }
        const recorder = capture.current?.recorder
        if (recorder?.state === 'recording') recorder.stop()
        if (!recorder) cancelCapture()
      }}>{capturing ? <Square size={18} aria-hidden="true" /> : <Mic size={18} aria-hidden="true" />}
        {capturing ? t('Stop recording') : t('Record audio')}</button>
      {capturing && <button className="quiet" type="button" onClick={cancelCapture}>{t('Cancel recording')}</button>}
    </>}
    <p className="hint">Uploaded clips use the configured speech provider.</p>
    <label>{t('Transcribe an audio clip')}
      <input type="file" accept="audio/wav,audio/webm,audio/ogg" disabled={disabled || transcribing || recording || capturing || !validHint}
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
    {partial && <p className="hint" aria-live="polite">Interim transcript · {partial}</p>}
    {transcript !== null && (() => {
      const liveWarnings = checked?.text === transcript ? checked.warnings : transcript === original && serverWarnings.length
        ? serverWarnings
        : detectClientWarnings(transcript)
      const ambiguous = liveWarnings.find(warning => warning.kind === 'ambiguous_quantity')
      const span = ambiguous?.matches[0]
      const chooseQuantity = (value: string) => {
        if (span && /^[1-9]\d{0,2}$/.test(value)) {
          setTranscript(transcript.replace(span, value))
          setQuantityChoice('')
        }
      }
      return <div className="transcript">
        {ambiguous && <div className="question">
          <strong>Quantity clarification required</strong>
          {span && <>
            <p>{span}</p>
            {ambiguous.choices?.map(n => <button key={n} type="button" onClick={() => chooseQuantity(String(n))}>{n}</button>)}
            <label>Enter another quantity
              <input inputMode="numeric" value={quantityChoice} maxLength={3} onChange={event => setQuantityChoice(event.target.value)} />
            </label>
            <button type="button" onClick={() => chooseQuantity(quantityChoice)}>Apply quantity</button>
          </>}
          <p>Confirm the quantity with the customer and edit the transcript before using it.</p>
        </div>}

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
