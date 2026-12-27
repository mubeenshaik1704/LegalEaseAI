// In local dev, relative '/api' routes cleanly through Vite's proxy to
// http://127.0.0.1:8000 (avoiding CORS and localhost vs 127.0.0.1 mismatches).
// In production on Vercel, set VITE_API_BASE_URL (or VITE_API_URL) to the
// deployed Render backend URL (no trailing slash).
export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ||
  import.meta.env.VITE_API_URL ||
  ''
).replace(/\/$/, '')

export const TOKEN_STORAGE_KEY = 'legalease_auth_token'

export function getStoredToken() {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY) || ''
  } catch {
    return ''
  }
}

export function setStoredToken(token) {
  try {
    if (token) {
      localStorage.setItem(TOKEN_STORAGE_KEY, token)
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY)
    }
  } catch {
    // Ignore storage errors in restricted environments
  }
}

export function authHeaders(extra = {}) {
  const token = getStoredToken()
  return token ? { ...extra, Authorization: `Bearer ${token}` } : { ...extra }
}

function extractErrorMessage(payload, status) {
  if (payload && typeof payload.detail === 'string' && payload.detail.trim()) {
    return status >= 500 && status !== 503
      ? 'Something went wrong. Please try again later.'
      : payload.detail.trim()
  }

  if (payload && Array.isArray(payload.detail) && payload.detail.length > 0) {
    const messages = payload.detail
      .map((item) => (item && typeof item.msg === 'string' ? item.msg.trim() : ''))
      .filter(Boolean)
    if (messages.length > 0) {
      return messages.join(' ')
    }
  }

  if (status === 502 || status === 503 || status === 504 || (status === 500 && !payload)) {
    return 'Unable to connect to the server. Please try again.'
  }

  if (status >= 500) {
    return 'Something went wrong. Please try again later.'
  }

  return `Request failed with status ${status}.`
}

export async function handleResponse(response) {
  let payload = null
  try {
    payload = await response.json()
  } catch {
    payload = null
  }

  if (!response.ok) {
    const message = extractErrorMessage(payload, response.status)
    const error = new Error(message)
    error.status = response.status
    throw error
  }

  return payload
}

export async function apiRequest(path, options = {}) {
  const hadToken = Boolean(getStoredToken())
  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers: authHeaders(options.headers || {}),
    })
  } catch {
    const error = new Error('Unable to connect to the server. Please try again.')
    error.status = 0
    throw error
  }

  if (
    response.status === 401 &&
    hadToken &&
    !path.startsWith('/api/auth/login') &&
    !path.startsWith('/api/auth/register')
  ) {
    setStoredToken('')
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent('legalease:session-expired'))
    }
  }

  return handleResponse(response)
}
