import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Copy, Download, Languages, Loader2, Sparkles } from 'lucide-react'
import DashboardLayout from '../components/DashboardLayout.jsx'
import {
  explainDocumentLanguage,
  getDocument,
  listDocuments,
  summarizeDocument,
} from '../services/documentService.js'

const LANGUAGES = [
  { value: 'Telugu', label: 'Telugu (తెలుగు)' },
  { value: 'Hindi', label: 'Hindi (हिन्दी)' },
  { value: 'Tamil', label: 'Tamil (தமிழ்)' },
  { value: 'Kannada', label: 'Kannada (ಕನ್ನಡ)' },
  { value: 'English', label: 'English' },
]

function DocumentSummarization() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [documents, setDocuments] = useState([])
  const [selectedId, setSelectedId] = useState(searchParams.get('doc') || '')
  const [activeDoc, setActiveDoc] = useState(null)
  const [consent, setConsent] = useState(false)
  const [language, setLanguage] = useState('Telugu')
  const [loading, setLoading] = useState(false)
  const [summarizing, setSummarizing] = useState(false)
  const [explaining, setExplaining] = useState(false)
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    listDocuments()
      .then((res) => {
        const items = res.documents || []
        setDocuments(items)
        if (!selectedId && items.length > 0) {
          setSelectedId(items[0].id)
        }
      })
      .catch((err) => setError(err.message || 'Could not load documents.'))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (!selectedId) {
      setActiveDoc(null)
      return
    }
    setLoading(true)
    getDocument(selectedId)
      .then((doc) => setActiveDoc(doc))
      .catch((err) => setError(err.message || 'Could not load document.'))
      .finally(() => setLoading(false))
  }, [selectedId])

  async function handleSummarize() {
    if (!activeDoc || !consent) return
    setSummarizing(true)
    setError('')
    setStatus('')
    try {
      const res = await summarizeDocument(activeDoc.id, true)
      setActiveDoc((prev) =>
        prev
          ? {
              ...prev,
              summary: res.summary,
              summary_model: res.model,
              summary_traced: res.traced,
              summarized_at: res.summarized_at,
            }
          : prev,
      )
      setStatus(`Summary generated using ${res.model}.`)
    } catch (err) {
      setError(err.message || 'Could not generate summary.')
    } finally {
      setSummarizing(false)
    }
  }

  async function handleExplainLanguage() {
    if (!activeDoc || !consent) return
    setExplaining(true)
    setError('')
    setStatus('')
    try {
      const res = await explainDocumentLanguage(activeDoc.id, language, 'auto', true)
      setActiveDoc((prev) => {
        if (!prev) return prev
        const rest = (prev.language_explanations || []).filter(
          (e) => e.language.toLowerCase() !== res.language.toLowerCase(),
        )
        return { ...prev, language_explanations: [...rest, res] }
      })
      setStatus(`Explanation generated in ${res.language} (${res.native_name}).`)
    } catch (err) {
      setError(err.message || 'Could not generate regional explanation.')
    } finally {
      setExplaining(false)
    }
  }

  function handleCopy(text) {
    navigator.clipboard?.writeText(text)
    setStatus('Copied to clipboard.')
  }

  function handleDownload(text, nameSuffix) {
    const blob = new Blob([text], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${(activeDoc?.filename || 'document').replace(/\.[^.]+$/, '')}-${nameSuffix}.txt`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }

  return (
    <DashboardLayout
      title="AI Legal Document Summarization"
      subtitle="Plain-English summaries and regional-language explanations (including Telugu)"
    >
      <div className="glass-card rounded-2xl p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-semibold text-white">Choose Document</h2>
          <select
            value={selectedId}
            onChange={(e) => {
              setSelectedId(e.target.value)
              setSearchParams(e.target.value ? { doc: e.target.value } : {})
            }}
            className="rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100"
          >
            <option value="">Select a document...</option>
            {documents.map((d) => (
              <option key={d.id} value={d.id}>
                {d.filename} {d.has_summary ? '(Summarized)' : ''}
              </option>
            ))}
          </select>
        </div>

        <label className="flex items-start gap-2.5 rounded-xl border border-teal-500/20 bg-slate-950/60 p-4 text-xs text-slate-300 cursor-pointer">
          <input
            type="checkbox"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
            className="mt-0.5 h-4 w-4 rounded border-slate-600 bg-slate-950 text-teal-500"
          />
          <span>
            I consent to sending this document&apos;s text to Groq Cloud API for plain-language summarization and regional explanation (metadata-only Langfuse tracing).
          </span>
        </label>

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={handleSummarize}
            disabled={!activeDoc || !consent || summarizing}
            className="inline-flex items-center gap-1.5 rounded-lg bg-teal-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-teal-400 disabled:opacity-50"
          >
            {summarizing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
            {activeDoc?.summary ? 'Regenerate Summary' : 'Generate Summary'}
          </button>

          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100"
          >
            {LANGUAGES.map((l) => (
              <option key={l.value} value={l.value}>
                {l.label}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={handleExplainLanguage}
            disabled={!activeDoc || !consent || explaining}
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-400/50 bg-indigo-500/15 px-4 py-2 text-xs font-semibold text-indigo-200 hover:bg-indigo-500/25 disabled:opacity-50"
          >
            {explaining ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Languages className="h-3.5 w-3.5" />}
            Explain in {language}
          </button>
        </div>

        {error && <p role="alert" className="text-xs text-rose-300">{error}</p>}
        {status && <p role="status" className="text-xs text-teal-300">{status}</p>}

        {loading ? (
          <p className="text-xs text-slate-400">Loading document...</p>
        ) : activeDoc?.summary ? (
          <details open className="rounded-xl border border-teal-400/30 bg-slate-950/75 p-5">
            <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-2 text-sm font-semibold text-teal-300">
              <span>AI Plain-English Summary — {activeDoc.filename}</span>
              <span className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={(e) => {
                    e.preventDefault()
                    handleCopy(activeDoc.summary)
                  }}
                  className="inline-flex items-center gap-1 rounded border border-slate-700 px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:border-teal-400/50"
                >
                  <Copy className="h-3 w-3" /> Copy
                </button>
                <button
                  type="button"
                  onClick={(e) => {
                    e.preventDefault()
                    handleDownload(activeDoc.summary, 'summary')
                  }}
                  className="inline-flex items-center gap-1 rounded border border-slate-700 px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:border-teal-400/50"
                >
                  <Download className="h-3 w-3" /> Download
                </button>
              </span>
            </summary>
            <pre className="mt-4 max-h-[30rem] overflow-auto whitespace-pre-wrap text-xs leading-relaxed text-slate-200 font-sans">
              {activeDoc.summary}
            </pre>
          </details>
        ) : (
          <p className="text-xs text-slate-400">
            No summary generated yet for this document. Check consent above and click Generate Summary.
          </p>
        )}

        {(activeDoc?.language_explanations || []).length > 0 && (
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-white">Regional Language Explanations</h3>
            {activeDoc.language_explanations.map((item) => (
              <details key={item.language} open className="rounded-xl border border-indigo-400/30 bg-slate-950/75 p-4">
                <summary className="flex cursor-pointer items-center justify-between text-xs font-semibold text-indigo-300">
                  <span>
                    {item.language} ({item.native_name}) · Source: {item.source_used}
                  </span>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.preventDefault()
                      handleCopy(item.explanation)
                    }}
                    className="rounded border border-slate-700 px-2 py-0.5 text-[10px] text-slate-200"
                  >
                    Copy
                  </button>
                </summary>
                <pre className="mt-3 max-h-80 overflow-auto whitespace-pre-wrap text-xs leading-relaxed text-slate-200 font-sans">
                  {item.explanation}
                </pre>
              </details>
            ))}
          </div>
        )}
      </div>
    </DashboardLayout>
  )
}

export default DocumentSummarization
