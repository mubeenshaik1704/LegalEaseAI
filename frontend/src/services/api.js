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

export async function handleResponse(response) {
  let payload = null
  try {
    payload = await response.json()
  } catch {
    payload = null
  }

  if (!response.ok) {
    const message =
      (payload && payload.detail) || `Request failed with status ${response.status}.`
    const error = new Error(message)
    error.status = response.status
    throw error
  }

  return payload
}

export async function apiRequest(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: authHeaders(options.headers || {}),
  })
  return handleResponse(response)
}
