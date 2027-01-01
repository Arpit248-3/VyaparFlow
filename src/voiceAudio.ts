export const streamSeconds = 45
const rate = 16000

function wav(packets: Int16Array[]) {
  const samples = packets.reduce((count, packet) => count + packet.length, 0)
  const bytes = new ArrayBuffer(44 + samples * 2)
  const view = new DataView(bytes)
  const tag = (offset: number, text: string) => [...text].forEach((char, i) => view.setUint8(offset + i, char.charCodeAt(0)))
  tag(0, 'RIFF')
  view.setUint32(4, bytes.byteLength - 8, true)
  tag(8, 'WAVE')
  tag(12, 'fmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)
  view.setUint16(22, 1, true)
  view.setUint32(24, rate, true)
  view.setUint32(28, rate * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  tag(36, 'data')
  view.setUint32(40, samples * 2, true)
  let offset = 44
  for (const packet of packets) for (const value of packet) {
    view.setInt16(offset, value, true)
    offset += 2
  }
  return new Blob([bytes], {type: 'audio/wav'})
}

const pcm = (value: number) => Math.round(Math.max(-1, Math.min(1, value)) * 32767)

export async function normalizeUpload(file: Blob) {
  const decoder = new OfflineAudioContext(1, rate, rate)
  const decoded = await decoder.decodeAudioData(await file.arrayBuffer())
  if (decoded.duration > 15) throw new Error('Choose an audio clip no longer than 15 seconds.')
  const mix = new OfflineAudioContext(1, Math.ceil(decoded.duration * rate), rate)
  const source = mix.createBufferSource()
  source.buffer = decoded
  source.connect(mix.destination)
  source.start()
  return wav([Int16Array.from((await mix.startRendering()).getChannelData(0), pcm)])
}

export type StreamReply = {
  type: 'ready' | 'partial' | 'final' | 'error'
  transcript?: string
  message?: string
  warnings?: {kind: string; label: string; matches: string[]}[]
}

export async function openVoiceStream(stream: MediaStream, language: string, onReply: (reply: StreamReply) => void) {
  const context = new AudioContext({sampleRate: rate})
  try {
    if (context.sampleRate !== rate) throw new Error('16 kHz microphone capture is unavailable.')
    await context.audioWorklet.addModule('/voice-pcm.js')
    await context.resume()
  } catch (error) {
    void context.close()
    throw error
  }
  const source = context.createMediaStreamSource(stream)
  const node = new AudioWorkletNode(context, 'voice-pcm', {numberOfOutputs: 0})
  const url = new URL('/api/voice/stream', location.href)
  url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
  url.searchParams.set('language', language)
  const socket = new WebSocket(url)
  const packets: Int16Array[] = []
  let pending = new Int16Array(rate)
  let length = 0
  let closed = false
  let final = false
  let committed = false
  let connected = false
  const stopCapture = () => {
    source.disconnect()
    if (context.state !== 'closed') void context.close()
  }
  const close = () => {
    if (closed) return
    closed = true
    if (context.state !== 'closed') stopCapture()
    socket.close()
  }
  const retryClip = () => {
    const total = packets.length * rate + length
    return total && total <= rate * 15
      ? wav([...packets, pending.subarray(0, length)]) : null
  }
  socket.onmessage = event => {
    const reply = JSON.parse(event.data) as StreamReply
    if (reply.type === 'ready') {
      connected = true
      source.connect(node)
    }
    if (reply.type === 'final') final = true
    onReply(reply)
  }
  socket.onclose = () => {
    if (!closed && !final) onReply({type: 'error'})
    close()
  }
  const send = (packet: Int16Array) => {
    if (socket.readyState !== WebSocket.OPEN || packets.length >= streamSeconds) return
    packets.push(packet)
    socket.send(packet)
  }
  node.port.onmessage = ({data}: MessageEvent<Float32Array>) => {
    if (committed || closed) return
    for (const value of data) {
      pending[length++] = pcm(value)
      if (length === rate) {
        send(pending)
        pending = new Int16Array(rate)
        length = 0
      }
    }
  }
  return {
    close, retryClip,
    finish() {
      if (committed || closed) return
      if (!connected) {
        close()
        onReply({type: 'error'})
        return
      }
      committed = true
      stopCapture()
      if (length && packets.length < streamSeconds && socket.readyState === WebSocket.OPEN) {
        socket.send(pending)
        packets.push(pending.subarray(0,length))
        length = 0
      }
      if (packets.length && socket.readyState === WebSocket.OPEN) socket.send('commit')
      else onReply({type: 'error', message:'No speech detected. Try again or enter text.'})
    },
  }
}
