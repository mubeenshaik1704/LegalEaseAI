import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  BellRing,
  FileCheck2,
  FileSearch,
  FileText,
  FolderOpen,
  GitCompareArrows,
  Loader2,
  MessageSquareText,
  PenLine,
  Sparkles,
  Upload,
} from 'lucide-react'
import DashboardLayout from '../components/DashboardLayout.jsx'
import { useAuth } from '../context/AuthContext.jsx'
import { listDocuments } from '../services/documentService.js'
import { listDrafts, listReminders } from '../services/legalService.js'

function Dashboard() {
  const { user, clearSession } = useAuth()
  const [documents, setDocuments] = useState([])
  const [drafts, setDrafts] = useState([])
  const [remindersCount, setRemindersCount] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    Promise.all([listDocuments(), listDrafts(), listReminders()])
      .then(([docRes, draftRes, remRes]) => {
        if (!active) return
        setDocuments(docRes.documents || [])
        setDrafts(draftRes.drafts || [])
        setRemindersCount(remRes.count ?? (remRes.reminders || []).length)
      })
      .catch((err) => {
        if (err.status === 401) {
          clearSession()
          return
        }
        if (active) setError(err.message || 'Could not load dashboard overview.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const analyzedCount = documents.filter((d) => d.has_summary || d.has_index).length
  const summarizedDocs = documents.filter((d) => d.has_summary)

  const summaryCards = [
    {
      label: 'Total Uploaded Documents',
      value: documents.length,
      icon: FolderOpen,
      tone: 'text-teal-300 bg-teal-500/15',
    },
    {
      label: 'Documents Analyzed',
      value: analyzedCount,
      icon: FileCheck2,
      tone: 'text-cyan-300 bg-cyan-500/15',
    },
    {
      label: 'Saved AI Activities & Drafts',
      value: summarizedDocs.length + drafts.length,
      icon: Sparkles,
      tone: 'text-indigo-300 bg-indigo-500/15',
    },
    {
      label: 'Upcoming Reminders',
      value: remindersCount,
      icon: BellRing,
      tone: 'text-amber-300 bg-amber-500/15',
    },
  ]

  const quickActions = [
    { label: 'Upload & Analyze', to: '/dashboard/analysis', icon: Upload },
    { label: 'Summarize Document', to: '/dashboard/summarization', icon: FileText },
    { label: 'Ask Legal Chatbot', to: '/dashboard/chatbot', icon: MessageSquareText },
    { label: 'Compare Contracts', to: '/dashboard/compare', icon: GitCompareArrows },
    { label: 'Draft Letter / Notice', to: '/dashboard/drafts', icon: PenLine },
  ]

  return (
    <DashboardLayout
      title={`Welcome back, ${user?.name || 'User'}`}
      subtitle="Live overview of your private LegalEase AI workspace"
      actions={
        <Link
          to="/dashboard/analysis"
          className="inline-flex items-center gap-1.5 rounded-lg bg-teal-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-teal-400"
        >
          <Upload className="h-3.5 w-3.5" aria-hidden="true" />
          Upload Document
        </Link>
      }
    >
      {error && (
        <div role="alert" className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
          {error}
        </div>
      )}

      {/* Summary Metric Cards */}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {summaryCards.map(({ label, value, icon: Icon, tone }) => (
          <div key={label} className="glass-card rounded-2xl p-5 shadow-lg shadow-slate-950/30">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-400">{label}</span>
              <span className={`rounded-lg p-2 ${tone}`}>
                <Icon className="h-4 w-4" aria-hidden="true" />
              </span>
            </div>
            <p className="mt-3 text-3xl font-bold text-white">
              {loading ? <Loader2 className="h-6 w-6 animate-spin text-teal-400" /> : value}
            </p>
          </div>
        ))}
      </section>

      {/* Quick Actions */}
      <section className="glass-card rounded-2xl p-6">
        <h2 className="text-sm font-semibold text-white">Quick Actions</h2>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {quickActions.map(({ label, to, icon: Icon }) => (
            <Link
              key={label}
              to={to}
              className="flex items-center gap-2.5 rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-3 text-xs font-medium text-slate-200 transition hover:border-teal-400/40 hover:bg-teal-500/10 hover:text-teal-200"
            >
              <Icon className="h-4 w-4 shrink-0 text-teal-400" aria-hidden="true" />
              <span>{label}</span>
            </Link>
          ))}
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        {/* Recent Documents */}
        <div className="glass-card rounded-2xl p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Recent Uploaded Documents</h2>
            <Link to="/dashboard/documents" className="text-xs font-medium text-teal-300 hover:text-teal-200">
              View All
            </Link>
          </div>

          {loading ? (
            <p className="mt-4 text-xs text-slate-400">Loading documents...</p>
          ) : documents.length === 0 ? (
            <div className="mt-4 rounded-xl border border-dashed border-slate-700 bg-slate-950/50 p-6 text-center text-xs text-slate-400">
              <FileSearch className="mx-auto mb-2 h-6 w-6 text-slate-500" />
              No documents uploaded yet. Upload a PDF, DOCX, TXT, or scanned file to get started.
            </div>
          ) : (
            <ul className="mt-4 space-y-2.5">
              {documents.slice(0, 5).map((doc) => (
                <li
                  key={doc.id}
                  className="flex items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-3"
                >
                  <div className="min-w-0">
                    <p className="truncate text-xs font-semibold text-white">{doc.filename}</p>
                    <p className="mt-0.5 text-[11px] text-slate-400">
                      {doc.doc_type || 'General'} · {doc.extraction_method || 'text'}
                    </p>
                  </div>
                  <Link
                    to={`/dashboard/analysis?doc=${doc.id}`}
                    className="shrink-0 rounded-md border border-teal-400/40 bg-teal-500/10 px-3 py-1 text-[11px] font-medium text-teal-300 hover:bg-teal-500/20"
                  >
                    Open
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Recent Summaries & Drafts */}
        <div className="glass-card rounded-2xl p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Recent Summaries &amp; Drafts</h2>
            <Link to="/dashboard/drafts" className="text-xs font-medium text-teal-300 hover:text-teal-200">
              Manage Drafts
            </Link>
          </div>

          {summarizedDocs.length === 0 && drafts.length === 0 ? (
            <div className="mt-4 rounded-xl border border-dashed border-slate-700 bg-slate-950/50 p-6 text-center text-xs text-slate-400">
              Your generated AI summaries and saved letter drafts will appear here.
            </div>
          ) : (
            <ul className="mt-4 space-y-2.5">
              {summarizedDocs.slice(0, 3).map((doc) => (
                <li
                  key={`sum-${doc.id}`}
                  className="flex items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-3"
                >
                  <div className="min-w-0">
                    <p className="truncate text-xs font-semibold text-white">{doc.filename}</p>
                    <p className="text-[11px] text-teal-300">AI Summary saved</p>
                  </div>
                  <Link
                    to={`/dashboard/summarization?doc=${doc.id}`}
                    className="shrink-0 text-[11px] font-medium text-teal-300 hover:underline"
                  >
                    Read
                  </Link>
                </li>
              ))}
              {drafts.slice(0, 3).map((draft) => (
                <li
                  key={`dr-${draft.id}`}
                  className="flex items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-3"
                >
                  <div className="min-w-0">
                    <p className="truncate text-xs font-semibold text-white">{draft.subject}</p>
                    <p className="text-[11px] text-cyan-300">{draft.template_label}</p>
                  </div>
                  <Link
                    to="/dashboard/drafts"
                    className="shrink-0 text-[11px] font-medium text-cyan-300 hover:underline"
                  >
                    Edit
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </DashboardLayout>
  )
}

export default Dashboard
