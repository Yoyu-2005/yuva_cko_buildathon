const TOKEN_KEY = 'claimdesk.token'
const POLICY_KEY = 'claimdesk.policy'

export function getToken() {
  return sessionStorage.getItem(TOKEN_KEY)
}

export function saveSession(token, policy) {
  sessionStorage.setItem(TOKEN_KEY, token)
  sessionStorage.setItem(POLICY_KEY, JSON.stringify(policy))
}

export function getPolicy() {
  try {
    return JSON.parse(sessionStorage.getItem(POLICY_KEY) || 'null')
  } catch {
    return null
  }
}

export function clearSession() {
  sessionStorage.removeItem(TOKEN_KEY)
  sessionStorage.removeItem(POLICY_KEY)
}

export async function api(path, { method = 'GET', body, form, headers = {} } = {}) {
  const finalHeaders = { ...headers }
  const token = getToken()
  if (token) finalHeaders.Authorization = `Bearer ${token}`
  if (body !== undefined) finalHeaders['Content-Type'] = 'application/json'

  const response = await fetch(path, {
    method,
    headers: finalHeaders,
    body: body !== undefined ? JSON.stringify(body) : form,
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
      typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? detail.map((item) => item.msg).join(', ')
          : 'Something went wrong. Please try again.'
    const error = new Error(message)
    error.status = response.status
    if (response.status === 401) clearSession()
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
  return date.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}

export function formatDateTime(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('en-IN', {
    day: 'numeric',
    month: 'short',
    hour: 'numeric',
    minute: '2-digit',
  })
}
