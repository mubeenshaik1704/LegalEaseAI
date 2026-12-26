import { useEffect, useState } from 'react'
import {
  addKBResource,
  askKB,
  listKBResources,
  reindexKB,
} from '../api.js'

function KnowledgeBasePanel() {
  const [resources, setResources] = useState([])
  const [topics, setTopics] = useState([])
  const [selectedTopic, setSelectedTopic] = useState('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [loading, setLoading] = useState(false)
  const [reindexing, setReindexing] = useState(false)
  const [asking, setAsking] = useState(false)
  const [question, setQuestion] = useState('')
  const [consent, setConsent] = useState(false)
  const [qaResult, setQaResult] = useState(null)

  const [newTitle, setNewTitle] = useState('')
  const [newTopic, setNewTopic] = useState('')
  const [newAuthority, setNewAuthority] = useState('')
  const [newUrl, setNewUrl] = useState('')
  const [newSummary, setNewSummary] = useState('')

  const [status, setStatus] = useState('')
  const [error, setError] = useState('')

  async function refresh(topic = selectedTopic, q = searchQuery) {
    setLoading(true)
    setError('')
    try {
      const data = await listKBResources(topic, q)
      setResources(data.resources || [])
      setTopics(data.topics || [])
    } catch (err) {
      setError(err.message || 'Could not load knowledge base resources.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refresh('all', '')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function handleReindex() {
    setError('')
    setStatus('')
    setReindexing(true)
    try {
      const res = await reindexKB()
      setStatus(`Rebuilt local FAISS KB index (${res.indexed_count} resources indexed).`)
    } catch (err) {
      setError(err.message || 'Could not rebuild KB index.')
    } finally {
      setReindexing(false)
    }
  }

  async function handleAsk(event) {
    event.preventDefault()
    if (!question.trim() || !consent) return
    setError('')
    setStatus('')
    setAsking(true)
    try {
      const res = await askKB(question.trim(), selectedTopic, true)
      setQaResult(res)
      setQuestion('')
    } catch (err) {
      setError(err.message || 'Could not query the knowledge base.')
    } finally {
      setAsking(false)
    }
  }

  async function handleAddResource(event) {
    event.preventDefault()
    setError('')
    setStatus('')
    try {
      const added = await addKBResource({
        title: newTitle.trim(),
        topic: newTopic.trim() || 'General',
        authority: newAuthority.trim() || 'User-submitted reference',
        official_url: newUrl.trim(),
        summary: newSummary.trim(),
      })
      setNewTitle('')
      setNewTopic('')
      setNewAuthority('')
      setNewUrl('')
      setNewSummary('')
      setStatus(`Added "${added.title}" (marked Unverified until checked against an official source).`)
      await refresh(selectedTopic, searchQuery)
    } catch (err) {
      setError(err.message || 'Could not add resource.')
    }
  }

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-teal-500/20 bg-slate-900/70 p-6 md:p-8 shadow-xl shadow-slate-950/50 space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-xl font-semibold text-white">Verified Legal Knowledge Base</h2>
            <p className="mt-1 text-sm text-slate-400">
              Browse verified official Government of India legal portals and run RAG questions with direct source links.
              Entries are only marked <span className="text-teal-300 font-medium">Verified Official</span> after checking their official `.gov.in` / `.nic.in` source.
            </p>
          </div>
          <button
            type="button"
            onClick={handleReindex}
            disabled={reindexing}
            className="rounded-lg border border-sky-400/50 bg-sky-500/15 px-4 py-2 text-xs font-semibold text-sky-200 hover:bg-sky-500/25 disabled:opacity-50"
          >
            {reindexing ? 'Indexing...' : 'Rebuild KB FAISS Index'}
          </button>
        </div>

        <form onSubmit={handleAsk} className="rounded-xl border border-sky-500/25 bg-slate-950/50 p-4 space-y-3">
          <label htmlFor="kb-question" className="block text-xs font-semibold text-white">
            Ask the Knowledge Base (FAISS + Groq)
          </label>
          <input
            id="kb-question"
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="e.g., Where can I get free legal aid or file a consumer complaint in India?"
            className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-teal-400 focus:outline-none"
          />
          <label className="flex items-start gap-2.5 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              aria-label="Consent to send knowledge base question to Groq Cloud API"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-slate-600 bg-slate-950 text-teal-500 focus:ring-teal-400"
            />
            <span>
              I consent to sending my question and matching knowledge base entries to Groq Cloud API (legal information, not legal advice).
            </span>
          </label>
          <button
            type="submit"
            disabled={asking || !question.trim() || !consent}
            className="rounded-lg bg-teal-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-teal-400 disabled:opacity-50"
          >
            {asking ? 'Searching...' : 'Ask Knowledge Base'}
          </button>

          {qaResult && (
            <div className="mt-3 rounded-lg border border-teal-400/30 bg-slate-950/80 p-4 space-y-2">
              <pre className="whitespace-pre-wrap text-xs leading-relaxed text-slate-200 font-sans">
                {qaResult.answer}
              </pre>
              <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-800">
                {(qaResult.sources || []).map((src) => (
                  <a
                    key={src.id}
                    href={src.official_url}
                    target="_blank"
                    rel="noreferrer"
                    className="rounded-full border border-teal-400/40 bg-teal-500/10 px-3 py-1 text-[11px] text-teal-300 hover:bg-teal-500/20"
                  >
                    {src.title}
                  </a>
                ))}
              </div>
            </div>
          )}
        </form>

        <div className="flex flex-wrap gap-3 items-end">
          <div>
            <label htmlFor="kb-topic" className="block text-xs font-medium text-slate-300 mb-1">
              Filter by topic
            </label>
            <select
              id="kb-topic"
              value={selectedTopic}
              onChange={(e) => {
                setSelectedTopic(e.target.value)
                refresh(e.target.value, searchQuery)
              }}
              className="rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 focus:border-teal-400 focus:outline-none"
            >
              <option value="all">All Topics</option>
              {topics.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </div>

          <div className="flex-1 min-w-[200px]">
            <label htmlFor="kb-search" className="block text-xs font-medium text-slate-300 mb-1">
              Keyword filter
            </label>
            <input
              id="kb-search"
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search acts, helplines, portals..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-teal-400 focus:outline-none"
            />
          </div>

          <button
            type="button"
            onClick={() => refresh(selectedTopic, searchQuery)}
            disabled={loading}
            className="rounded-lg border border-slate-700 bg-slate-950/60 px-4 py-2 text-xs font-medium text-slate-200 hover:border-teal-400/50"
          >
            {loading ? 'Filtering...' : 'Apply Filter'}
          </button>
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

        <div className="grid gap-4 md:grid-cols-2">
          {resources.map((res) => (
            <article key={res.id} className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-2">
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-sm font-semibold text-white">{res.title}</h3>
                <span
                  className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-medium uppercase ${
                    res.verified
                      ? 'border-teal-400/40 bg-teal-500/15 text-teal-300'
                      : 'border-amber-400/40 bg-amber-500/15 text-amber-200'
                  }`}
                >
                  {res.verified ? 'Verified Official' : 'Unverified'}
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                {res.topic} · {res.authority}
              </p>
              <p className="text-xs leading-relaxed text-slate-300">{res.summary}</p>
              <a
                href={res.official_url}
                target="_blank"
                rel="noreferrer"
                className="inline-block text-xs font-medium text-teal-300 hover:text-teal-200 underline underline-offset-2"
              >
                {res.official_url}
              </a>
            </article>
          ))}
        </div>
      </section>

      <section className="rounded-2xl border border-teal-500/20 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/50 space-y-4">
        <h3 className="text-base font-semibold text-white">Add Custom Reference Note</h3>
        <p className="text-xs text-slate-400">
          Custom entries are saved as <strong className="text-amber-200">Unverified</strong> until manually confirmed against an official source.
        </p>
        <form onSubmit={handleAddResource} className="grid gap-3 md:grid-cols-2">
          <input
            type="text"
            required
            placeholder="Title"
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 placeholder-slate-500"
          />
          <input
            type="text"
            placeholder="Topic (e.g., Tenancy, Cyber Law)"
            value={newTopic}
            onChange={(e) => setNewTopic(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 placeholder-slate-500"
          />
          <input
            type="text"
            placeholder="Authority / Publisher"
            value={newAuthority}
            onChange={(e) => setNewAuthority(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 placeholder-slate-500"
          />
          <input
            type="url"
            required
            placeholder="https://official-source.gov.in"
            value={newUrl}
            onChange={(e) => setNewUrl(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 placeholder-slate-500"
          />
          <textarea
            required
            rows={2}
            placeholder="Short factual summary..."
            value={newSummary}
            onChange={(e) => setNewSummary(e.target.value)}
            className="md:col-span-2 rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 placeholder-slate-500"
          />
          <div>
            <button
              type="submit"
              className="rounded-lg border border-teal-400/50 bg-teal-500/15 px-4 py-2 text-xs font-semibold text-teal-200 hover:bg-teal-500/25"
            >
              Save Reference (Unverified)
            </button>
          </div>
        </form>
      </section>
    </div>
  )
}

export default KnowledgeBasePanel
