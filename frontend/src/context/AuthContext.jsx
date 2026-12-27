import { createContext, useContext, useEffect, useState } from 'react'
import { getStoredToken, setStoredToken } from '../services/api.js'
import {
  fetchCurrentUser,
  loginUser,
  logoutUser,
  registerUser,
} from '../services/authService.js'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [checking, setChecking] = useState(() => Boolean(getStoredToken()))

  useEffect(() => {
    function handleSessionExpired() {
      setStoredToken('')
      setUser(null)
    }
    window.addEventListener('legalease:session-expired', handleSessionExpired)
    return () => window.removeEventListener('legalease:session-expired', handleSessionExpired)
  }, [])

  useEffect(() => {
    const token = getStoredToken()
    if (!token) {
      setChecking(false)
      return
    }
    fetchCurrentUser()
      .then((profile) => setUser(profile))
      .catch(() => {
        setStoredToken('')
        setUser(null)
      })
      .finally(() => setChecking(false))
  }, [])

  async function login(credentials) {
    const data = await loginUser(credentials)
    setUser(data.user)
    return data
  }

  async function register(details) {
    const data = await registerUser(details)
    setUser(data.user)
    return data
  }

  async function logout() {
    await logoutUser()
    setUser(null)
  }

  function clearSession() {
    setStoredToken('')
    setUser(null)
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated: Boolean(user),
        checking,
        login,
        register,
        logout,
        clearSession,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used inside an AuthProvider.')
  }
  return ctx
}
