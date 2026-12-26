import { apiRequest, getStoredToken, setStoredToken } from './api.js'

export async function registerUser({ name, email, password }) {
  const data = await apiRequest('/api/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, email, password }),
  })
  setStoredToken(data.token)
  return data
}

export async function loginUser({ email, password }) {
  const data = await apiRequest('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
  setStoredToken(data.token)
  return data
}

export async function fetchCurrentUser() {
  return apiRequest('/api/auth/me')
}

export async function changePassword({ currentPassword, newPassword }) {
  return apiRequest('/api/auth/change-password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
  })
}

export async function logoutUser() {
  try {
    if (getStoredToken()) {
      await apiRequest('/api/auth/logout', { method: 'POST' })
    }
  } finally {
    setStoredToken('')
  }
}
