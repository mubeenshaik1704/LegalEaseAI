import { NavLink, useNavigate } from 'react-router-dom'
import {
  BellRing,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  FileSearch,
  FileText,
  FolderOpen,
  GitCompareArrows,
  LayoutDashboard,
  LogOut,
  MessageSquareText,
  PenLine,
  Scale,
  UserCog,
  X,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext.jsx'

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/dashboard/analysis', label: 'Document Analysis', icon: FileSearch },
  { to: '/dashboard/summarization', label: 'Summarization', icon: FileText },
  { to: '/dashboard/documents', label: 'My Documents', icon: FolderOpen },
  { to: '/dashboard/chatbot', label: 'Legal AI Chatbot', icon: MessageSquareText },
  { to: '/dashboard/compare', label: 'Compare Contracts', icon: GitCompareArrows },
  { to: '/dashboard/drafts', label: 'Legal Draft Assistant', icon: PenLine },
  { to: '/knowledge-base', label: 'Verified Knowledge Base', icon: BookOpen },
  { to: '/dashboard/reminders', label: 'Reminders', icon: BellRing },
  { to: '/dashboard/profile', label: 'Profile & Settings', icon: UserCog },
]

function Sidebar({ collapsed, onToggleCollapse, mobileOpen, onCloseMobile }) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  async function handleLogout() {
    await logout()
    if (onCloseMobile) onCloseMobile()
    navigate('/')
  }

  const linkClass = ({ isActive }) =>
    `flex items-center gap-3 rounded-xl px-3 py-2.5 text-xs font-medium transition ${
      isActive
        ? 'bg-teal-500/15 text-teal-300 border border-teal-400/30'
        : 'text-slate-300 hover:bg-slate-800/70 hover:text-white border border-transparent'
    }`

  const content = (
    <div className="flex h-full flex-col border-r border-teal-500/15 bg-slate-950/90 backdrop-blur-md">
      <div className="flex items-center justify-between border-b border-slate-800/80 px-4 py-4">
        <NavLink to="/" className="flex items-center gap-2.5 overflow-hidden">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-teal-400 to-cyan-600 text-slate-950">
            <Scale className="h-4 w-4" aria-hidden="true" />
          </span>
          {!collapsed && (
            <span className="truncate text-sm font-bold text-white">
              LegalEase <span className="text-teal-400">AI</span>
            </span>
          )}
        </NavLink>

        <button
          type="button"
          onClick={onToggleCollapse}
          className="hidden rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white lg:inline-flex"
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
        </button>

        <button
          type="button"
          onClick={onCloseMobile}
          className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
          aria-label="Close navigation menu"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="Dashboard navigation">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/dashboard'}
            className={linkClass}
            onClick={onCloseMobile}
            title={collapsed ? label : undefined}
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            {!collapsed && <span className="truncate">{label}</span>}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-slate-800/80 p-3">
        {!collapsed && user && (
          <div className="mb-2.5 rounded-lg bg-slate-900/70 px-3 py-2">
            <p className="truncate text-xs font-semibold text-white">{user.name}</p>
            <p className="truncate text-[11px] text-slate-400">{user.email}</p>
          </div>
        )}
        <button
          type="button"
          onClick={handleLogout}
          className="flex w-full items-center gap-3 rounded-xl border border-transparent px-3 py-2 text-xs font-medium text-rose-300 transition hover:border-rose-500/30 hover:bg-rose-500/10"
          title={collapsed ? 'Logout' : undefined}
        >
          <LogOut className="h-4 w-4 shrink-0" aria-hidden="true" />
          {!collapsed && <span>Logout</span>}
        </button>
      </div>
    </div>
  )

  return (
    <>
      <aside
        className={`hidden shrink-0 transition-all duration-200 lg:block ${
          collapsed ? 'w-16' : 'w-64'
        }`}
      >
        <div className="sticky top-0 h-screen">{content}</div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/70 backdrop-blur-sm"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-10 h-full w-64">{content}</div>
        </div>
      )}
    </>
  )
}

export default Sidebar
