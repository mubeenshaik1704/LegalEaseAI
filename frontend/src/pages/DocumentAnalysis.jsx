import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  AlertTriangle,
  BellPlus,
  Calendar,
  CheckCircle2,
  FileWarning,
  Loader2,
  MessageSquareText,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import DashboardLayout from '../components/DashboardLayout.jsx'
import DocumentUpload from '../components/DocumentUpload.jsx'
import {
  getDocument,
  indexDocument,
  listDocuments,
} from '../services/documentService.js'
import {
  createReminder,
  extractDocumentInsights,
  generateTermsAndFaqs,
} from '../services/legalService.js'

const PIPELINE_STAGES = [
  'Document uploaded',
  'Text extraction',
  'OCR if required',
  'Document classification',
  'AI analysis',
  'Results generated',
]

function normalizeStatus(item) {
  const raw = String(item?.status || '').toUpperCase()
  if (raw === 'CLEAR' || raw === 'REVIEW REQUIRED' || raw === 'MISSING / UNCLEAR') {
    return raw
  }
  const sev = String(item?.severity || '').toLowerCase()
  if (sev === 'high') return 'MISSING / UNCLEAR'
  if (sev === 'low') return 'CLEAR'
  return 'REVIEW REQUIRED'
}

function statusStyles(status) {
  if (status === 'CLEAR') {
    return {
      badge: 'border-teal-400/40 bg-teal-500/15 text-teal-300',
      border: 'border-teal-500/25',
      Icon: ShieldCheck,
    }
  }
  if (status === 'MISSING / UNCLEAR') {
    return {
      badge: 'border-rose-500/40 bg-rose-500/15 text-rose-200',
      border: 'border-rose-500/30',
      Icon: AlertTriangle,
    }
  }
  return {
    badge: 'border-amber-500/40 bg-amber-500/15 text-amber-200',
    border: 'border-amber-500/25',
    Icon: FileWarning,
  }
}

function DocumentAnalysis() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [documents, setDocuments] = useState([])
  const [selectedId, setSelectedId] = useState(searchParams.get('doc') || '')
  const [activeDoc, setActiveDoc] = useState(null)
  const [stage, setStage] = useState(0)
  const [consent, setConsent] = useState(false)
  const [loadingDoc, setLoadingDoc] = useState(false)
  const [runningInsights, setRunningInsights] = useState(false)
  const [runningTerms, setRunningTerms] = useState(false)
  const [indexing, setIndexing] = useState(false)
  const [addedReminderIdx, setAddedReminderIdx] = useState({})
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')

  async function refreshList(pickId) {
    try {
      const res = await listDocuments()
      const items = res.documents || []
      setDocuments(items)
      if (pickId) {
        setSelectedId(pickId)
        setSearchParams({ doc: pickId })
      } else if (!selectedId && items.length > 0) {
        setSelectedId(items[0].id)
      }
    } catch (err) {
      setError(err.message || 'Could not load documents.')
    }
  }

  useEffect(() => {
    refreshList(searchParams.get('doc') || '')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (!selectedId) {
      setActiveDoc(null)
      return
    }
    setLoadingDoc(true)
    setError('')
    setAddedReminderIdx({})
    getDocument(selectedId)
      .then((doc) => {
        setActiveDoc(doc)
        setStage(doc.insights_at || doc.terms_faqs ? 6 : 4)
      })
      .catch((err) => setError(err.message || 'Could not load document.'))
      .finally(() => setLoadingDoc(false))
  }, [selectedId])

  async function handleRunInsights() {
    if (!activeDoc || !consent) return
    setRunningInsights(true)
    setError('')
    setStatus('')
    setStage(5)
    try {
      const res = await extractDocumentInsights(activeDoc.id, true)
      setActiveDoc((prev) =>
        prev
          ? {
              ...prev,
              doc_type: res.document_type,
              deadlines_and_renewals: res.deadlines_and_renewals,
              risk_indicators: res.risk_indicators,
              insights_at: res.analyzed_at,
            }
          : prev,
      )
      setStage(6)
      setStatus(
        `Smart Risk & Date Analysis complete: detected "${res.document_type}" with ${(res.risk_indicators || []).length} clause check(s) and ${(res.deadlines_and_renewals || []).length} date(s).`,
      )
    } catch (err) {
      setError(err.message || 'Analysis failed.')
    } finally {
      setRunningInsights(false)
    }
  }

  async function handleRunTerms() {
    if (!activeDoc || !consent) return
    setRunningTerms(true)
    setError('')
    setStatus('')
    setStage(5)
    try {
      const res = await generateTermsAndFaqs(activeDoc.id, true)
      setActiveDoc((prev) =>
        prev ? { ...prev, terms_faqs: res.content, terms_faqs_at: res.generated_at } : prev,
      )
      setStage(6)
      setStatus('Legal terms, practical examples, and FAQs generated.')
    } catch (err) {
      setError(err.message || 'Could not generate terminology & FAQs.')
    } finally {
      setRunningTerms(false)
    }
  }

  async function handleBuildIndex() {
    if (!activeDoc) return
    setIndexing(true)
    setError('')
    setStatus('')
    try {
      const res = await indexDocument(activeDoc.id)
      setActiveDoc((prev) =>
        prev ? { ...prev, chunk_count: res.chunk_count, indexed_at: res.indexed_at } : prev,
      )
      setStatus(`Indexed locally into ${res.chunk_count} FAISS chunk(s) for RAG Q&A.`)
    } catch (err) {
      setError(err.message || 'Could not build FAISS index.')
    } finally {
      setIndexing(false)
    }
  }

  async function handleCreateReminderFromDate(item, idx) {
    if (!activeDoc) return
    setError('')
    try {
      const eventName = item.event_name || item.label || 'Important Date'
      const extractedDate = item.extracted_date || item.date_or_timing || 'Verify date'
      await createReminder({
        title: `${eventName} (${activeDoc.filename})`,
        due_date: extractedDate,
        category: 'Extracted Date',
        source_document_id: activeDoc.id,
        notes: item.related_clause
          ? `Clause: ${item.related_clause}${item.source_page_number ? ` (Page ${item.source_page_number})` : ''}`
          : '',
      })
      setAddedReminderIdx((prev) => ({ ...prev, [idx]: true }))
      setStatus(`Added reminder for "${eventName}". Manage it anytime on the Reminders page.`)
    } catch (err) {
      setError(err.message || 'Could not add reminder.')
    }
  }

  const risks = activeDoc?.risk_indicators || []
  const deadlines = activeDoc?.deadlines_and_renewals || []
  const summaryCounts = risks.reduce(
    (acc, item) => {
      const s = normalizeStatus(item)
      if (s === 'CLEAR') acc.clear += 1
      else if (s === 'MISSING / UNCLEAR') acc.missing += 1
      else acc.review += 1
      return acc
    },
    { clear: 0, review: 0, missing: 0 },
  )

  return (
    <DashboardLayout
      title="Document Analysis"
      subtitle="Smart clause attention analysis (CLEAR / REVIEW REQUIRED / MISSING) & structured date extraction"
    >
      <section className="glass-card rounded-2xl p-6 space-y-5">
        <h2 className="text-base font-semibold text-white">1. Upload Document</h2>
        <DocumentUpload
          onStageChange={setStage}
          onUploaded={(res) => refreshList(res.document_id)}
        />

        <div className="border-t border-slate-800/80 pt-5">
          <p className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
            Processing Pipeline
          </p>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-6">
            {PIPELINE_STAGES.map((label, idx) => {
              const done = stage >= idx + 1
              return (
                <div
                  key={label}
                  className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-[11px] font-medium ${
                    done
                      ? 'border-teal-400/40 bg-teal-500/10 text-teal-200'
                      : 'border-slate-800 bg-slate-950/50 text-slate-500'
                  }`}
                >
                  <CheckCircle2
                    className={`h-3.5 w-3.5 shrink-0 ${done ? 'text-teal-400' : 'text-slate-600'}`}
                  />
                  <span>{label}</span>
                </div>
              )
            })}
          </div>
        </div>
      </section>

      <section className="glass-card rounded-2xl p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-semibold text-white">2. Inspect &amp; Run Smart Analysis</h2>
          <select
            value={selectedId}
            onChange={(e) => {
              setSelectedId(e.target.value)
              setSearchParams(e.target.value ? { doc: e.target.value } : {})
            }}
            className="rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100"
          >
            <option value="">Select an uploaded document...</option>
            {documents.map((d) => (
              <option key={d.id} value={d.id}>
                {d.filename} ({d.doc_type || 'General'})
              </option>
            ))}
          </select>
        </div>

        {loadingDoc ? (
          <div className="flex items-center gap-2 py-8 text-xs text-slate-400">
            <Loader2 className="h-4 w-4 animate-spin text-teal-400" />
            Loading document text...
          </div>
        ) : !activeDoc ? (
          <p className="text-xs text-slate-400">
            Upload or select a document above to run smart risk &amp; deadline analysis.
          </p>
        ) : (
          <>
            <div className="rounded-xl border border-teal-500/20 bg-slate-950/60 p-4 space-y-3">
              <label className="flex items-start gap-2.5 text-xs text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => setConsent(e.target.checked)}
                  className="mt-0.5 h-4 w-4 rounded border-slate-600 bg-slate-950 text-teal-500"
                />
                <span>
                  I consent to sending this document&apos;s extracted text to Groq Cloud API to analyze attention points, extract dates, and explain terminology (does not claim legal validity or enforceability).
                </span>
              </label>

              <div className="flex flex-wrap gap-2.5">
                <button
                  type="button"
                  onClick={handleRunInsights}
                  disabled={!consent || runningInsights}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-teal-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-teal-400 disabled:opacity-50"
                >
                  {runningInsights ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Sparkles className="h-3.5 w-3.5" />
                  )}
                  Run Smart Risk &amp; Date Analysis
                </button>
                <button
                  type="button"
                  onClick={handleRunTerms}
                  disabled={!consent || runningTerms}
                  className="rounded-lg border border-cyan-400/50 bg-cyan-500/15 px-4 py-2 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
                >
                  {runningTerms ? 'Generating...' : 'Explain Terms & FAQs'}
                </button>
                <button
                  type="button"
                  onClick={handleBuildIndex}
                  disabled={indexing}
                  className="rounded-lg border border-indigo-400/50 bg-indigo-500/15 px-4 py-2 text-xs font-semibold text-indigo-200 hover:bg-indigo-500/25 disabled:opacity-50"
                >
                  {indexing
                    ? 'Indexing...'
                    : activeDoc.chunk_count > 0
                      ? `Rebuild FAISS Index (${activeDoc.chunk_count})`
                      : 'Build FAISS Search Index'}
                </button>
              </div>
            </div>

            {error && <p role="alert" className="text-xs text-rose-300">{error}</p>}
            {status && <p role="status" className="text-xs text-teal-300">{status}</p>}

            {/* PHASE 1: Summary Counters */}
            {risks.length > 0 && (
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-xl border border-teal-500/30 bg-teal-500/10 p-4">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-teal-300">
                    CLEAR
                  </p>
                  <p className="mt-1 text-2xl font-bold text-white">{summaryCounts.clear}</p>
                  <p className="text-[11px] text-slate-300">Information clearly specified</p>
                </div>
                <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-amber-200">
                    REVIEW REQUIRED
                  </p>
                  <p className="mt-1 text-2xl font-bold text-white">{summaryCounts.review}</p>
                  <p className="text-[11px] text-slate-300">Requires additional attention</p>
                </div>
                <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-rose-200">
                    MISSING / UNCLEAR
                  </p>
                  <p className="mt-1 text-2xl font-bold text-white">{summaryCounts.missing}</p>
                  <p className="text-[11px] text-slate-300">Missing or ambiguous wording</p>
                </div>
              </div>
            )}

            {/* PHASE 1: Smart Risk & Attention Cards */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-white">
                  Smart Risk &amp; Attention Analysis ({risks.length})
                </h3>
                <span className="text-[11px] text-slate-400">
                  For human review only — does not determine legal validity or enforceability.
                </span>
              </div>

              {risks.length === 0 ? (
                <p className="rounded-xl border border-dashed border-slate-700 bg-slate-950/60 p-5 text-xs text-slate-400">
                  Run <strong className="text-teal-300">Run Smart Risk &amp; Date Analysis</strong> above to inspect clauses for clarity, missing details, payment terms, penalties, renewals, and responsibilities.
                </p>
              ) : (
                <div className="grid gap-4 md:grid-cols-2">
                  {risks.map((r, i) => {
                    const st = normalizeStatus(r)
                    const ui = statusStyles(st)
                    const Icon = ui.Icon
                    return (
                      <article
                        key={i}
                        className={`rounded-2xl border bg-slate-950/75 p-4 space-y-2.5 ${ui.border}`}
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <h4 className="text-sm font-semibold text-white">
                            {r.clause_name || r.area}
                          </h4>
                          <div className="flex items-center gap-1.5">
                            {r.page_number && (
                              <span className="rounded-full border border-slate-700 bg-slate-900 px-2 py-0.5 text-[10px] text-slate-300">
                                Page {r.page_number}
                              </span>
                            )}
                            <span
                              className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${ui.badge}`}
                            >
                              <Icon className="h-3 w-3" aria-hidden="true" />
                              {st}
                            </span>
                          </div>
                        </div>

                        {r.original_text && (
                          <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5">
                            <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                              Original Document Text
                            </p>
                            <p className="mt-1 text-[11px] leading-relaxed text-slate-300 italic">
                              &ldquo;{r.original_text}&rdquo;
                            </p>
                          </div>
                        )}

                        <p className="text-xs text-slate-200">
                          <strong className="text-slate-100">Reason:</strong>{' '}
                          {r.reason || r.note}
                        </p>

                        {r.simple_explanation && r.simple_explanation !== (r.reason || r.note) && (
                          <p className="text-xs text-teal-200/90">
                            <strong className="text-teal-300">In simple words:</strong>{' '}
                            {r.simple_explanation}
                          </p>
                        )}

                        {(r.suggested_questions || []).length > 0 && (
                          <div className="space-y-1.5 pt-1">
                            <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                              Suggested Questions to Ask
                            </p>
                            <div className="flex flex-wrap gap-1.5">
                              {r.suggested_questions.map((sq, qi) => (
                                <Link
                                  key={qi}
                                  to={`/dashboard/chatbot?doc=${activeDoc.id}&q=${encodeURIComponent(sq)}`}
                                  className="inline-flex items-center gap-1 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 text-[10px] text-cyan-200 hover:bg-cyan-500/20"
                                >
                                  <MessageSquareText className="h-2.5 w-2.5 shrink-0" />
                                  {sq}
                                </Link>
                              ))}
                            </div>
                          </div>
                        )}
                      </article>
                    )
                  })}
                </div>
              )}
            </div>

            {/* PHASE 2: Structured Important Dates & Deadlines Table */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
                  <Calendar className="h-4 w-4 text-teal-400" />
                  Important Dates &amp; Deadlines Table ({deadlines.length})
                </h3>
                <Link
                  to="/dashboard/reminders"
                  className="text-xs font-medium text-teal-300 hover:text-teal-200"
                >
                  Open Reminders →
                </Link>
              </div>

              {deadlines.length === 0 ? (
                <p className="rounded-xl border border-dashed border-slate-700 bg-slate-950/60 p-5 text-xs text-slate-400">
                  No dates extracted yet. Missing or ambiguous dates are never invented.
                </p>
              ) : (
                <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-950/75">
                  <table className="w-full min-w-[760px] text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-400">
                        <th className="px-4 py-3">Event Name</th>
                        <th className="px-4 py-3">Extracted Date / Timing</th>
                        <th className="px-4 py-3">Related Clause</th>
                        <th className="px-4 py-3">Page</th>
                        <th className="px-4 py-3">Warning / Note</th>
                        <th className="px-4 py-3 text-right">Reminder</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {deadlines.map((d, idx) => (
                        <tr key={idx} className="hover:bg-slate-900/50">
                          <td className="px-4 py-3 font-semibold text-white">
                            {d.event_name || d.label}
                          </td>
                          <td className="px-4 py-3 text-teal-200">
                            {d.extracted_date || d.date_or_timing}
                          </td>
                          <td className="px-4 py-3 text-slate-300">
                            {d.related_clause || 'General'}
                          </td>
                          <td className="px-4 py-3 text-slate-400">
                            {d.source_page_number ? `Page ${d.source_page_number}` : '—'}
                          </td>
                          <td className="px-4 py-3">
                            {d.is_ambiguous || d.warning ? (
                              <span className="inline-flex items-center gap-1 rounded-md border border-amber-500/30 bg-amber-500/10 px-2 py-1 text-[10px] text-amber-200">
                                <AlertTriangle className="h-3 w-3 shrink-0" />
                                {d.warning || 'Ambiguous date — verify carefully.'}
                              </span>
                            ) : (
                              <span className="text-[11px] text-slate-500">Clear</span>
                            )}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <button
                              type="button"
                              disabled={Boolean(addedReminderIdx[idx])}
                              onClick={() => handleCreateReminderFromDate(d, idx)}
                              className="inline-flex items-center gap-1 rounded-lg border border-teal-400/40 bg-teal-500/10 px-3 py-1.5 text-[11px] font-semibold text-teal-300 hover:bg-teal-500/20 disabled:opacity-60"
                            >
                              <BellPlus className="h-3.5 w-3.5" />
                              {addedReminderIdx[idx] ? 'Added' : 'Add Reminder'}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* Original Text & Terms/FAQs side-by-side */}
            <div className="grid gap-5 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-white">Original Extracted Text</span>
                  <span className="text-[11px] text-slate-400">
                    {activeDoc.doc_type || 'General'} · {activeDoc.extraction_method || 'text'}
                  </span>
                </div>
                <pre className="max-h-72 overflow-auto whitespace-pre-wrap text-xs leading-relaxed text-slate-300 font-sans">
                  {activeDoc.text}
                </pre>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-2">
                <h3 className="text-xs font-semibold text-cyan-300">
                  Legal Terms, Practical Examples &amp; FAQs
                </h3>
                {activeDoc.terms_faqs ? (
                  <pre className="max-h-72 overflow-auto whitespace-pre-wrap text-xs leading-relaxed text-slate-200 font-sans">
                    {activeDoc.terms_faqs}
                  </pre>
                ) : (
                  <p className="text-xs text-slate-400">
                    Click <strong className="text-cyan-200">Explain Terms &amp; FAQs</strong> above to generate plain-English terminology explanations and FAQs.
                  </p>
                )}
              </div>
            </div>
          </>
        )}
      </section>
    </DashboardLayout>
  )
}

export default DocumentAnalysis
