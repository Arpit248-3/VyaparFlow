export async function checkConnection(signal: AbortSignal) {
  const response = await fetch('/api/ready', { signal, cache: 'no-store' })
  if (!response.ok) return false
  const body = await response.json()
  return body?.status === 'ready'
}
