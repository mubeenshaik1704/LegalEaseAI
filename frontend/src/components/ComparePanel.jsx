import { useState } from 'react'
import { compareDocuments } from '../api.js'

function ComparePanel({ documents }) {
  const [docAId, setDocAId] = useState('')
  const [docBId, setDocBId] = useState('')
  const [consent, setConsent] = useState(false)
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')

  async function handleCompare(event) {
    event.preventDefault()
    setError('')
    setResult(null)

    if (!docAId || !docBId) {
      setError('Please choose both Document A and Document B.')
      return
    }
    if (docAId === docBId) {
      setError('Please choose two different documents to compare.')
      return
    }
    if (!consent) {
      setError('Please confirm consent before sending documents to Groq Cloud API.')
      return
    }

    setLoading(true)
    try {
      const data = await compareDocuments(docAId, docBId, true)
      setResult(data)
    } catch (err) {
      setError(err.message || 'Could not compare documents.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="rounded-2xl border border-teal-500/20 bg-slate-900/70 p-6 md:p-8 shadow-xl shadow-slate-950/50 space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-white">
          Compare Agreements &amp; Contracts
        </h2>
        <p className="mt-1 text-sm text-slate-400">
          Select two uploaded documents to highlight key differences, added/removed clauses, missing details, and a review checklist.
        </p>
      </div>

      {documents.length < 2 ? (
        <p className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-sm text-slate-300">
          Upload at least <strong className="text-teal-300">2 documents</strong> in the Documents tab to compare versions side-by-side.
        </p>
      ) : (
        <form onSubmit={handleCompare} className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <label htmlFor="compare-doc-a" className="block text-xs font-medium text-slate-200 mb-1.5">
                Document A (Original / Version 1)
              </label>
              <select
                id="compare-doc-a"
                value={docAId}
                onChange={(e) => setDocAId(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 focus:border-teal-400 focus:outline-none"
              >
                <option value="">Select Document A...</option>
                {documents.map((doc) => (
                  <option key={doc.id} value={doc.id}>
                    {doc.filename} ({doc.characters.toLocaleString()} chars)
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="compare-doc-b" className="block text-xs font-medium text-slate-200 mb-1.5">
                Document B (Updated / Version 2)
              </label>
              <select
                id="compare-doc-b"
                value={docBId}
                onChange={(e) => setDocBId(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 focus:border-teal-400 focus:outline-none"
              >
                <option value="">Select Document B...</option>
                {documents.map((doc) => (
                  <option key={doc.id} value={doc.id}>
                    {doc.filename} ({doc.characters.toLocaleString()} chars)
                  </option>
                ))}
              </select>
            </div>
          </div>

          <label className="flex items-start gap-2.5 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-slate-600 bg-slate-950 text-teal-500 focus:ring-teal-400"
            />
            <span>
              I consent to sending excerpts of both documents to Groq Cloud API for comparison (metadata-only Langfuse tracing; not legal advice).
            </span>
          </label>

          {error && (
            <div role="alert" className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading || !docAId || !docBId || !consent}
            className="rounded-lg bg-teal-500 px-5 py-2.5 text-xs font-semibold text-slate-950 transition hover:bg-teal-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? 'Comparing Documents...' : 'Compare Documents'}
          </button>
        </form>
      )}

      {result && (
        <div className="rounded-xl border border-teal-400/30 bg-slate-950/80 p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-semibold text-teal-300">
              {result.doc_a_name} vs. {result.doc_b_name}
            </span>
            <span className="text-[11px] text-slate-400">
              Model: {result.model}
              {result.traced ? ' · Langfuse: traced' : ''}
            </span>
          </div>
          {result.truncated && (
            <p className="rounded-md border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
              Note: Long documents were trimmed to the first 10,000 characters each for comparison.
            </p>
          )}
          <pre className="max-h-[32rem] overflow-auto whitespace-pre-wrap text-xs leading-relaxed text-slate-200 font-sans">
            {result.comparison}
          </pre>
          <p className="pt-2 border-t border-slate-800 text-[11px] text-slate-400">
            {result.disclaimer}
          </p>
        </div>
      )}
    </section>
  )
}

export default ComparePanel
