const KEY = 'claimdesk.opsKey'

export function getOpsKey() {
  return sessionStorage.getItem(KEY)
}

export function setOpsKey(value) {
  sessionStorage.setItem(KEY, value)
}

export function clearOpsKey() {
  sessionStorage.removeItem(KEY)
}

export async function ops(path, { method = 'GET', body } = {}) {
  const headers = { 'X-Ops-Key': getOpsKey() || '' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await fetch(path, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  const text = await response.text()
  let data = {}
  try {
    data = text ? JSON.parse(text) : {}
  } catch {
    data = {}
  }
  if (!response.ok) {
    const detail = data.detail
    const message =
      typeof detail === 'string' ? detail : 'Something went wrong. Please try again.'
    const error = new Error(message)
    error.status = response.status
    if (response.status === 401) clearOpsKey()
    throw error
  }
  return data
}

export function money(value) {
  return `₹${Number(value || 0).toLocaleString('en-IN')}`
}

export function formatDate(value) {
  if (!value) return '—'
  const date = new Date(`${String(value).slice(0, 10)}T00:00:00`)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })
}

export function formatDateTime(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    hour: 'numeric',
    minute: '2-digit',
  })
}

export function ageLabel(value) {
  if (!value) return '—'
  const then = new Date(value)
  if (Number.isNaN(then.getTime())) return '—'
  const days = Math.floor((Date.now() - then.getTime()) / 86400000)
  if (days <= 0) return 'Today'
  if (days === 1) return '1 day'
  return `${days} days`
}
