import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Download,
  FileSearch,
  FileText,
  GitCompareArrows,
  Loader2,
  Search,
  Trash2,
  Upload,
} from 'lucide-react'
import DashboardLayout from '../components/DashboardLayout.jsx'
import {
  deleteDocument,
  downloadDocument,
  listDocuments,
} from '../services/documentService.js'

function formatDate(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString()
}

function MyDocuments() {
  const [documents, setDocuments] = useState([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [typeFilter, setTypeFilter] = useState('all')
  const [sortBy, setSortBy] = useState('newest')
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')

  async function refresh() {
    setLoading(true)
    setError('')
    try {
      const data = await listDocuments()
      setDocuments(data.documents || [])
    } catch (err) {
      setError(err.message || 'Could not load documents.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refresh()
  }, [])

  const docTypes = useMemo(() => {
    const unique = new Set(documents.map((d) => d.doc_type).filter(Boolean))
    return Array.from(unique).sort()
  }, [documents])

  const filtered = useMemo(() => {
    let list = [...documents]
    if (search.trim()) {
      const q = search.trim().toLowerCase()
      list = list.filter(
        (d) =>
          (d.filename || '').toLowerCase().includes(q) ||
          (d.doc_type || '').toLowerCase().includes(q),
      )
    }
    if (typeFilter !== 'all') {
      list = list.filter((d) => d.doc_type === typeFilter)
    }
    list.sort((a, b) => {
      if (sortBy === 'name') return (a.filename || '').localeCompare(b.filename || '')
      if (sortBy === 'size') return (b.size_bytes || 0) - (a.size_bytes || 0)
      return new Date(b.uploaded_at || 0) - new Date(a.uploaded_at || 0)
    })
    return list
  }, [documents, search, typeFilter, sortBy])

  async function handleDownload(doc) {
    setStatus('')
    setError('')
    try {
      const savedName = await downloadDocument(doc.id, doc.filename)
      setStatus(`Downloaded "${savedName}".`)
    } catch (err) {
      setError(err.message || 'Could not download document.')
    }
  }

  async function handleDelete(doc) {
    const confirmed = window.confirm(
      `Permanently delete "${doc.filename}" and its associated index data? This cannot be undone.`,
    )
    if (!confirmed) return
    setStatus('')
    setError('')
    try {
      await deleteDocument(doc.id)
      setStatus(`Deleted "${doc.filename}".`)
      await refresh()
    } catch (err) {
      setError(err.message || 'Could not delete document.')
    }
  }

  return (
    <DashboardLayout
      title="My Documents"
      subtitle="Search, filter, sort, and manage documents private to your account"
      actions={
        <Link
          to="/dashboard/analysis"
          className="inline-flex items-center gap-1.5 rounded-lg bg-teal-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-teal-400"
        >
          <Upload className="h-3.5 w-3.5" />
          Upload New
        </Link>
      }
    >
      <div className="glass-card rounded-2xl p-6 space-y-5">
        <div className="grid gap-3 md:grid-cols-4">
          <div className="relative md:col-span-2">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by document name or type..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950/80 py-2 pl-9 pr-3 text-xs text-slate-100 placeholder-slate-500 focus:border-teal-400 focus:outline-none"
            />
          </div>

          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100"
            aria-label="Filter by document type"
          >
            <option value="all">All Document Types</option>
            {docTypes.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100"
            aria-label="Sort documents"
          >
            <option value="newest">Sort: Newest First</option>
            <option value="name">Sort: Name (A–Z)</option>
            <option value="size">Sort: Size (Largest)</option>
          </select>
        </div>

        {error && (
          <div role="alert" className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200">
            {error}
          </div>
        )}
        {status && (
          <div role="status" className="rounded-lg border border-teal-400/40 bg-teal-500/10 px-4 py-2.5 text-xs text-teal-200">
            {status}
          </div>
        )}

        {loading ? (
          <div className="flex items-center justify-center gap-2 py-10 text-xs text-slate-400">
            <Loader2 className="h-4 w-4 animate-spin text-teal-400" />
            Loading your documents...
          </div>
        ) : filtered.length === 0 ? (
          <p className="rounded-xl border border-dashed border-slate-700 bg-slate-950/50 py-10 text-center text-xs text-slate-400">
            No documents match your filter. Upload a document in Document Analysis to get started.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="py-3 pr-4">Document Name</th>
                  <th className="py-3 pr-4">Type</th>
                  <th className="py-3 pr-4">Upload Date</th>
                  <th className="py-3 pr-4">Processing Status</th>
                  <th className="py-3 pr-4">Parser</th>
                  <th className="py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {filtered.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-800/30">
                    <td className="py-3.5 pr-4 font-semibold text-white">{doc.filename}</td>
                    <td className="py-3.5 pr-4 text-slate-300">{doc.doc_type || 'General'}</td>
                    <td className="py-3.5 pr-4 text-slate-400">{formatDate(doc.uploaded_at)}</td>
                    <td className="py-3.5 pr-4">
                      <div className="flex flex-wrap gap-1.5">
                        {doc.has_summary && (
                          <span className="rounded-full border border-teal-400/30 bg-teal-500/15 px-2 py-0.5 text-[10px] text-teal-300">
                            Summarized
                          </span>
                        )}
                        {doc.has_index && (
                          <span className="rounded-full border border-cyan-400/30 bg-cyan-500/15 px-2 py-0.5 text-[10px] text-cyan-300">
                            Indexed ({doc.chunk_count})
                          </span>
                        )}
                        {!doc.has_summary && !doc.has_index && (
                          <span className="rounded-full border border-slate-700 bg-slate-900 px-2 py-0.5 text-[10px] text-slate-400">
                            Extracted
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="py-3.5 pr-4 text-[11px] text-slate-400">
                      {doc.extraction_method || 'text'}
                    </td>
                    <td className="py-3.5 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <Link
                          to={`/dashboard/analysis?doc=${doc.id}`}
                          className="rounded-md border border-slate-700 p-1.5 text-slate-300 hover:border-teal-400/50 hover:text-teal-300"
                          title="View & Analyze"
                        >
                          <FileSearch className="h-3.5 w-3.5" />
                        </Link>
                        <Link
                          to={`/dashboard/summarization?doc=${doc.id}`}
                          className="rounded-md border border-slate-700 p-1.5 text-slate-300 hover:border-cyan-400/50 hover:text-cyan-300"
                          title="Summarize"
                        >
                          <FileText className="h-3.5 w-3.5" />
                        </Link>
                        <Link
                          to="/dashboard/compare"
                          className="rounded-md border border-slate-700 p-1.5 text-slate-300 hover:border-indigo-400/50 hover:text-indigo-300"
                          title="Compare"
                        >
                          <GitCompareArrows className="h-3.5 w-3.5" />
                        </Link>
                        <button
                          type="button"
                          onClick={() => handleDownload(doc)}
                          className="rounded-md border border-slate-700 p-1.5 text-slate-300 hover:border-teal-400/50 hover:text-teal-300"
                          title="Download (Authorized)"
                          aria-label={`Download ${doc.filename}`}
                        >
                          <Download className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(doc)}
                          className="rounded-md border border-slate-700 p-1.5 text-slate-400 hover:border-rose-500/50 hover:text-rose-300"
                          title="Delete"
                          aria-label={`Delete ${doc.filename}`}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </DashboardLayout>
  )
}

export default MyDocuments
