import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Eye, EyeOff, Loader2, LogIn } from 'lucide-react'
import Navbar from '../components/Navbar.jsx'
import Footer from '../components/Footer.jsx'
import Disclaimer from '../components/Disclaimer.jsx'
import { useAuth } from '../context/AuthContext.jsx'

function Login() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const redirectPath = location.state?.from?.pathname || '/dashboard'

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [showForgotInfo, setShowForgotInfo] = useState(false)
  const [loading, setLoading] = useState(false)
  const [slowNotice, setSlowNotice] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!loading) {
      setSlowNotice(false)
      return undefined
    }
    const timer = setTimeout(() => setSlowNotice(true), 4000)
    return () => clearTimeout(timer)
  }, [loading])

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    if (!email.trim() || !password) {
      setError('Please enter both your email address and password.')
      return
    }

    setLoading(true)
    try {
      await login({ email: email.trim(), password })
      navigate(redirectPath, { replace: true })
    } catch (err) {
      setError(err.message || 'Sign in failed. Please check your credentials.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex min-h-screen flex-col navy-grid-bg text-slate-100">
      <Navbar />

      <main className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center px-4 py-12">
        <div className="glass-card rounded-2xl p-8 shadow-2xl shadow-slate-950/60">
          <div className="text-center">
            <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-teal-500/15 text-teal-300">
              <LogIn className="h-5 w-5" aria-hidden="true" />
            </div>
            <h1 className="text-2xl font-bold text-white">Welcome Back</h1>
            <p className="mt-1 text-xs text-slate-400">
              Sign in to access your private documents, AI summaries, and drafts.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label htmlFor="login-email" className="mb-1.5 block text-xs font-medium text-slate-200">
                Email Address
              </label>
              <input
                id="login-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3.5 py-2.5 text-xs text-slate-100 placeholder-slate-500 focus:border-teal-400 focus:outline-none"
              />
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <label htmlFor="login-password" className="text-xs font-medium text-slate-200">
                  Password
                </label>
                <button
                  type="button"
                  onClick={() => setShowForgotInfo((prev) => !prev)}
                  className="text-[11px] font-medium text-teal-300 hover:text-teal-200"
                >
                  Forgot Password?
                </button>
              </div>
              <div className="relative">
                <input
                  id="login-password"
                  type={showPassword ? 'text' : 'password'}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3.5 py-2.5 pr-10 text-xs text-slate-100 placeholder-slate-500 focus:border-teal-400 focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {showForgotInfo && (
              <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3.5 py-2.5 text-[11px] text-amber-200">
                Email-based password reset is not yet configured on the backend. Please contact your project administrator or create a new account.
              </div>
            )}

            {error && (
              <div role="alert" className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-teal-500 py-2.5 text-xs font-semibold text-slate-950 transition hover:bg-teal-400 disabled:opacity-50"
            >
              {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
              {loading ? 'Signing In...' : 'Sign In'}
            </button>

            {slowNotice && (
              <p role="status" className="text-center text-[11px] text-teal-300/90">
                Server is waking up on free hosting (first request can take 30–60s). Please wait...
              </p>
            )}
          </form>

          <p className="mt-6 text-center text-xs text-slate-400">
            Don&apos;t have an account?{' '}
            <Link to="/register" className="font-semibold text-teal-300 hover:text-teal-200">
              Create Account
            </Link>
          </p>
        </div>

        <Disclaimer compact className="mt-6" />
      </main>

      <Footer />
    </div>
  )
}

export default Login
