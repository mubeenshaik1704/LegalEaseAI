import { useState } from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { Menu, Scale, X } from 'lucide-react'
import { useAuth } from '../context/AuthContext.jsx'

function Navbar() {
  const [mobileOpen, setMobileOpen] = useState(false)
  const { isAuthenticated, user, logout } = useAuth()
  const navigate = useNavigate()

  async function handleLogout() {
    await logout()
    setMobileOpen(false)
    navigate('/')
  }

  const navLinkClass = ({ isActive }) =>
    `text-sm font-medium transition ${
      isActive ? 'text-teal-300' : 'text-slate-300 hover:text-teal-200'
    }`

  return (
    <header className="sticky top-0 z-40 border-b border-teal-500/15 bg-slate-950/80 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3.5 sm:px-6 lg:px-8">
        <Link
          to="/"
          className="flex items-center gap-2.5 text-lg font-bold tracking-tight text-white"
        >
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-teal-400 to-cyan-600 text-slate-950 shadow-lg shadow-teal-500/20">
            <Scale className="h-5 w-5" aria-hidden="true" />
          </span>
          <span>
            LegalEase <span className="text-teal-400">AI</span>
          </span>
        </Link>

        <nav className="hidden items-center gap-6 md:flex" aria-label="Primary navigation">
          <NavLink to="/" className={navLinkClass} end>
            Home
          </NavLink>
          <a href="/#features" className="text-sm font-medium text-slate-300 transition hover:text-teal-200">
            Features
          </a>
          <NavLink to="/knowledge-base" className={navLinkClass}>
            Verified Knowledge Base
          </NavLink>
          <a href="/#about" className="text-sm font-medium text-slate-300 transition hover:text-teal-200">
            About Us
          </a>
        </nav>

        <div className="hidden items-center gap-3 md:flex">
          {isAuthenticated ? (
            <>
              <Link
                to="/dashboard"
                className="rounded-lg bg-teal-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-teal-400"
              >
                Dashboard ({user?.name?.split(' ')[0] || 'User'})
              </Link>
              <button
                type="button"
                onClick={handleLogout}
                className="rounded-lg border border-slate-700 px-3.5 py-2 text-xs font-medium text-slate-200 transition hover:border-rose-400/50 hover:text-rose-200"
              >
                Logout
              </button>
            </>
          ) : (
            <>
              <Link
                to="/login"
                className="rounded-lg border border-slate-700 px-4 py-2 text-xs font-semibold text-slate-200 transition hover:border-teal-400/50 hover:text-teal-200"
              >
                Login
              </Link>
              <Link
                to="/register"
                className="rounded-lg bg-teal-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-teal-400"
              >
                Get Started
              </Link>
            </>
          )}
        </div>

        <button
          type="button"
          className="rounded-lg border border-slate-800 p-2 text-slate-300 md:hidden"
          onClick={() => setMobileOpen((prev) => !prev)}
          aria-label="Toggle menu"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {mobileOpen && (
        <div className="border-t border-slate-800/80 bg-slate-950/95 px-4 py-4 md:hidden">
          <div className="flex flex-col gap-3">
            <NavLink to="/" end className={navLinkClass} onClick={() => setMobileOpen(false)}>
              Home
            </NavLink>
            <a
              href="/#features"
              className="text-sm font-medium text-slate-300 hover:text-teal-200"
              onClick={() => setMobileOpen(false)}
            >
              Features
            </a>
            <NavLink
              to="/knowledge-base"
              className={navLinkClass}
              onClick={() => setMobileOpen(false)}
            >
              Verified Knowledge Base
            </NavLink>
            <a
              href="/#about"
              className="text-sm font-medium text-slate-300 hover:text-teal-200"
              onClick={() => setMobileOpen(false)}
            >
              About Us
            </a>
            <div className="mt-2 flex flex-col gap-2 border-t border-slate-800 pt-3">
              {isAuthenticated ? (
                <>
                  <Link
                    to="/dashboard"
                    onClick={() => setMobileOpen(false)}
                    className="rounded-lg bg-teal-500 px-4 py-2 text-center text-xs font-semibold text-slate-950"
                  >
                    Go to Dashboard
                  </Link>
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="rounded-lg border border-slate-700 px-4 py-2 text-xs font-medium text-slate-200"
                  >
                    Logout
                  </button>
                </>
              ) : (
                <>
                  <Link
                    to="/login"
                    onClick={() => setMobileOpen(false)}
                    className="rounded-lg border border-slate-700 px-4 py-2 text-center text-xs font-semibold text-slate-200"
                  >
                    Login
                  </Link>
                  <Link
                    to="/register"
                    onClick={() => setMobileOpen(false)}
                    className="rounded-lg bg-teal-500 px-4 py-2 text-center text-xs font-semibold text-slate-950"
                  >
                    Get Started
                  </Link>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </header>
  )
}

export default Navbar
