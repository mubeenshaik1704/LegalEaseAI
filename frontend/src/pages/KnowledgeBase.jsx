import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  BadgeCheck,
  BookOpen,
  Database,
  ExternalLink,
  Loader2,
  RefreshCw,
  Scale,
  Search,
  Send,
  Sparkles,
  Trash2,
} from 'lucide-react'
import Navbar from '../components/Navbar.jsx'
import Footer from '../components/Footer.jsx'
import Disclaimer from '../components/Disclaimer.jsx'
import { useAuth } from '../context/AuthContext.jsx'
import {
  askKB,
  explainKBSection,
  listKBActs,
  listKBResources,
  reindexKB,
} from '../services/legalService.js'

const TOPIC_CATEGORIES = [
  'All Topics',
  'Acts & Legislation',
  'Constitutional Law',
  'Criminal Law',
  'Civil Law',
  'Consumer Protection',
  'Labour and Employment',
  'Property and Rental Law',
  'Contract Law',
  'Legal Aid and Access to Justice',
  'Courts & Case Tracking',
]

function KnowledgeBase() {
  const { isAuthenticated } = useAuth()

  // Official sources state
  const [resources, setResources] = useState([])
  const [topics, setTopics] = useState(TOPIC_CATEGORIES)
  const [selectedTopic, setSelectedTopic] = useState('All Topics')
  const [searchQuery, setSearchQuery] = useState('')
  const [indexStatus, setIndexStatus] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  // Act Explorer state
  const [acts, setActs] = useState([])
  const [actsLoading, setActsLoading] = useState(true)
  const [actsError, setActsError] = useState('')
  const [selectedActId, setSelectedActId] = useState('')
  const [selectedSection, setSelectedSection] = useState(null)
  const [sectionConsent, setSectionConsent] = useState(false)
  const [explainingSection, setExplainingSection] = useState(false)
  const [sectionExplanation, setSectionExplanation] = useState(null)
  const [sectionError, setSectionError] = useState('')

  // Public RAG Q&A state (supports follow-ups)
  const [question, setQuestion] = useState('')
  const [ragConsent, setRagConsent] = useState(false)
  const [asking, setAsking] = useState(false)
  const [chatHistory, setChatHistory] = useState([])
  const [aiError, setAiError] = useState('')

  // FAISS rebuild state
  const [reindexing, setReindexing] = useState(false)
  const [reindexStatus, setReindexStatus] = useState('')

  async function loadAll(topic = selectedTopic, q = searchQuery) {
    const apiParam = topic === 'All Topics' ? 'all' : topic
    setLoading(true)
    setActsLoading(true)
    setError('')
    setActsError('')

    const [resResult, actResult] = await Promise.allSettled([
      listKBResources(apiParam, q),
      listKBActs(apiParam, q),
    ])

    if (resResult.status === 'fulfilled') {
      const data = resResult.value
      setResources(data.resources || [])
      setIndexStatus(data.index_status || null)
      const merged = Array.from(new Set([...TOPIC_CATEGORIES, ...(data.topics || [])]))
      setTopics(merged)
    } else {
      setError(resResult.reason?.message || 'Failed to fetch official legal resources.')
    }
    setLoading(false)

    if (actResult.status === 'fulfilled') {
      const loadedActs = actResult.value.acts || []
      setActs(loadedActs)
      if (loadedActs.length > 0) {
        const currentAct = loadedActs.find((a) => a.id === selectedActId) || loadedActs[0]
        setSelectedActId(currentAct.id)
        const firstSection = currentAct.chapters?.[0]?.sections?.[0] || null
        if (!selectedSection || !loadedActs.some((a) => a.chapters?.some((c) => c.sections?.some((s) => s.section_id === selectedSection.section_id)))) {
          setSelectedSection(firstSection)
          setSectionExplanation(null)
        }
      } else {
        setSelectedActId('')
        setSelectedSection(null)
        setSectionExplanation(null)
      }
    } else {
      setActsError(actResult.reason?.message || 'Failed to fetch Legal Acts.')
    }
    setActsLoading(false)
  }

  useEffect(() => {
    loadAll('All Topics', '')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  function handleSelectSection(act, chapter, sec) {
    setSelectedActId(act.id)
    setSelectedSection({
      ...sec,
      act_name: act.act_name,
      act_number: act.act_number,
      category: act.category,
      chapter_title: chapter.chapter_title,
    })
    setSectionExplanation(null)
    setSectionError('')
  }

  async function handleExplainSection() {
    if (!selectedSection || !sectionConsent) return
    setExplainingSection(true)
    setSectionError('')
    try {
      const res = await explainKBSection(selectedSection.section_id, true)
      setSectionExplanation(res)
    } catch (err) {
      setSectionError(err.message || 'Could not generate explanation.')
    } finally {
      setExplainingSection(false)
    }
  }

  async function handleAskKB(event) {
    event.preventDefault()
    const trimmed = question.trim()
    if (!trimmed || !ragConsent) return
    setAiError('')
    setAsking(true)
    try {
      const topicParam = selectedTopic === 'All Topics' ? 'all' : selectedTopic
      const historyPayload = chatHistory.map((t) => ({
        question: t.question,
        answer: t.answer,
      }))
      const res = await askKB(trimmed, topicParam, true, historyPayload)
      setChatHistory((prev) => [
        ...prev,
        {
          question: trimmed,
          answer: res.answer,
          sources: res.sources || [],
          low_confidence: Boolean(res.low_confidence),
        },
      ])
      setQuestion('')
    } catch (err) {
      setAiError(err.message || 'Could not query the knowledge base.')
    } finally {
      setAsking(false)
    }
  }

  async function handleReindex() {
    setAiError('')
    setReindexStatus('')
    setReindexing(true)
    try {
      const res = await reindexKB()
      setIndexStatus({
        exists: true,
        indexed_chunks: res.indexed_count,
        embedding_model: res.embedding_model,
      })
      setReindexStatus(
        `FAISS index rebuilt: ${res.indexed_count} chunk(s) from ${res.resources_count} portal(s) & ${res.sections_count} Act chunk(s) using ${res.embedding_model}.`,
      )
    } catch (err) {
      setAiError(err.message || 'Could not rebuild FAISS index.')
    } finally {
      setReindexing(false)
    }
  }

  const activeAct = acts.find((a) => a.id === selectedActId) || null

  return (
    <div className="flex min-h-screen flex-col navy-grid-bg text-slate-100">
      <Navbar />

      <main className="mx-auto w-full max-w-7xl flex-1 space-y-8 px-4 py-10 sm:px-6 lg:px-8">
        {/* Header + Search + Category Filter */}
        <section className="glass-card rounded-3xl p-7 md:p-10">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="max-w-2xl">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-400/30 bg-teal-500/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-teal-300">
                <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
                Public Access — No Login Required
              </span>
              <h1 className="mt-3 text-3xl font-bold text-white">
                Verified Legal Knowledge Base
              </h1>
              <p className="mt-2 text-sm leading-relaxed text-slate-300">
                Search verified official Government of India portals, explore legal Acts and
                sections side-by-side with plain-English AI explanations, and run grounded
                RAG questions with direct source citations.
              </p>
            </div>

            <div className="flex flex-col items-end gap-2">
              {indexStatus && (
                <div className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700/80 bg-slate-950/70 px-3 py-1.5 text-[11px] text-slate-300">
                  <Database className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
                  <span>
                    FAISS Index:{' '}
                    {indexStatus.exists
                      ? `${indexStatus.indexed_chunks} chunk(s) ready`
                      : 'Not built yet'}
                  </span>
                </div>
              )}

              {isAuthenticated && (
                <button
                  type="button"
                  onClick={handleReindex}
                  disabled={reindexing}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/40 bg-cyan-500/10 px-4 py-2 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/20 disabled:opacity-50"
                >
                  {reindexing ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <RefreshCw className="h-3.5 w-3.5" />
                  )}
                  {reindexing ? 'Rebuilding Index...' : 'Rebuild KB FAISS Index'}
                </button>
              )}
            </div>
          </div>

          {reindexStatus && (
            <div role="status" className="mt-4 rounded-xl border border-teal-400/40 bg-teal-500/10 px-4 py-2.5 text-xs text-teal-200">
              {reindexStatus}
            </div>
          )}

          <div className="mt-6 flex flex-col gap-3 sm:flex-row">
            <div className="relative flex-1">
              <Search
                className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') loadAll(selectedTopic, searchQuery)
                }}
                placeholder="Search official portals, Acts, chapters, sections, or helplines..."
                className="w-full rounded-xl border border-slate-700 bg-slate-950/80 py-2.5 pl-10 pr-4 text-xs text-slate-100 placeholder-slate-500 focus:border-teal-400 focus:outline-none"
              />
            </div>

            <button
              type="button"
              onClick={() => loadAll(selectedTopic, searchQuery)}
              className="rounded-xl bg-teal-500 px-5 py-2.5 text-xs font-semibold text-slate-950 transition hover:bg-teal-400"
            >
              Search
            </button>
          </div>

          <div className="mt-4 flex flex-wrap gap-2">
            {topics.map((topic) => (
              <button
                key={topic}
                type="button"
                onClick={() => {
                  setSelectedTopic(topic)
                  loadAll(topic, searchQuery)
                }}
                className={`rounded-full px-3.5 py-1.5 text-[11px] font-medium transition ${
                  selectedTopic === topic
                    ? 'bg-teal-500 text-slate-950'
                    : 'border border-slate-700 bg-slate-950/60 text-slate-300 hover:border-teal-400/50 hover:text-teal-200'
                }`}
              >
                {topic}
              </button>
            ))}
          </div>
        </section>

        {/* PHASE 2: Official Source References */}
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold text-white">
              Official Source References ({resources.length})
            </h2>
            <span className="text-[11px] text-slate-400">
              Only sources checked against official .gov.in / .nic.in portals are marked Verified.
            </span>
          </div>

          {error && (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200"
            >
              <div className="flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
              <button
                type="button"
                onClick={() => loadAll(selectedTopic, searchQuery)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-rose-400/40 bg-rose-500/15 px-3 py-1.5 font-semibold text-rose-100 hover:bg-rose-500/25"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Retry
              </button>
            </div>
          )}

          {loading ? (
            <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-400">
              <Loader2 className="h-5 w-5 animate-spin text-teal-400" />
              Loading official sources...
            </div>
          ) : !error && resources.length === 0 ? (
            <div className="glass-card rounded-2xl p-8 text-center text-sm text-slate-400">
              No verified official portals match{' '}
              <strong className="text-white">{selectedTopic}</strong>
              {searchQuery ? ` for "${searchQuery}"` : ''}. Try{' '}
              <strong className="text-teal-300">All Topics</strong> or visit{' '}
              <a
                href="https://www.indiacode.nic.in"
                target="_blank"
                rel="noreferrer"
                className="text-teal-300 underline"
              >
                India Code
              </a>
              .
            </div>
          ) : (
            <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
              {resources.map((item) => (
                <article
                  key={item.id}
                  className="glass-card flex flex-col justify-between rounded-2xl p-5 shadow-lg shadow-slate-950/40"
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="text-sm font-semibold text-white">{item.title}</h3>
                      <span
                        className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${
                          item.verified
                            ? 'border-teal-400/40 bg-teal-500/15 text-teal-300'
                            : 'border-amber-400/40 bg-amber-500/15 text-amber-200'
                        }`}
                      >
                        {item.verified && <BadgeCheck className="h-3 w-3" aria-hidden="true" />}
                        {item.verified ? 'Verified Official' : 'Unverified'}
                      </span>
                    </div>

                    <p className="mt-1 text-[11px] text-cyan-300">{item.topic}</p>
                    <p className="mt-0.5 text-[10px] text-slate-400">{item.authority}</p>
                    <p className="mt-3 text-xs leading-relaxed text-slate-300">{item.summary}</p>
                  </div>

                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-3">
                    <a
                      href={item.official_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-xs font-semibold text-teal-300 hover:text-teal-200"
                    >
                      Official Portal
                      <ExternalLink className="h-3 w-3" />
                    </a>
                    {item.verified_date && (
                      <span className="text-[10px] text-slate-500">
                        Last checked: {item.verified_date}
                      </span>
                    )}
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        {/* PHASE 3 & 4: Legal Act Explorer + Side-by-Side Original Text & AI Explanation */}
        <section className="glass-card rounded-3xl p-6 md:p-8 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
                <Scale className="h-5 w-5 text-teal-400" />
                Legal Act Explorer
              </h2>
              <p className="mt-1 text-xs text-slate-400">
                Browse verified Acts, chapters, and sections. Select a section to view official text side-by-side with a simple-English AI explanation.
              </p>
            </div>
          </div>

          {actsError && (
            <div role="alert" className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
              {actsError}
            </div>
          )}

          {actsLoading ? (
            <div className="flex items-center gap-2 py-8 text-xs text-slate-400">
              <Loader2 className="h-4 w-4 animate-spin text-teal-400" />
              Loading verified Acts...
            </div>
          ) : acts.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-700 bg-slate-950/60 p-6 text-center text-xs text-slate-400">
              No Act sections currently loaded for <strong className="text-white">{selectedTopic}</strong>.
              LegalEase AI never invents statutory provisions — browse the official consolidated Acts on{' '}
              <a
                href="https://www.indiacode.nic.in"
                target="_blank"
                rel="noreferrer"
                className="text-teal-300 underline"
              >
                India Code
              </a>
              .
            </div>
          ) : (
            <div className="space-y-5">
              {/* Act Tabs */}
              <div className="flex flex-wrap gap-2">
                {acts.map((act) => (
                  <button
                    key={act.id}
                    type="button"
                    onClick={() => {
                      const firstChap = act.chapters?.[0]
                      const firstSec = firstChap?.sections?.[0]
                      if (firstSec) {
                        handleSelectSection(act, firstChap, firstSec)
                      } else {
                        setSelectedActId(act.id)
                      }
                    }}
                    className={`rounded-xl px-4 py-2 text-xs font-semibold transition ${
                      selectedActId === act.id
                        ? 'bg-teal-500 text-slate-950'
                        : 'border border-slate-700 bg-slate-950/70 text-slate-300 hover:border-teal-400/50'
                    }`}
                  >
                    {act.act_name}
                  </button>
                ))}
              </div>

              {activeAct && (
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div>
                      <span className="font-semibold text-white">{activeAct.act_name}</span>{' '}
                      <span className="text-slate-400">({activeAct.act_number})</span>
                    </div>
                    <span className="text-[11px] text-teal-300">{activeAct.category}</span>
                  </div>
                  <p className="text-[11px] text-slate-400">
                    <strong className="text-slate-300">Amendment Info:</strong>{' '}
                    {activeAct.amendment_info}
                  </p>

                  <div className="space-y-2">
                    {activeAct.chapters.map((ch) => (
                      <div key={ch.chapter_title} className="space-y-1.5">
                        <p className="text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
                          {ch.chapter_title}
                        </p>
                        <div className="flex flex-wrap gap-2">
                          {ch.sections.map((sec) => (
                            <button
                              key={sec.section_id}
                              type="button"
                              onClick={() => handleSelectSection(activeAct, ch, sec)}
                              className={`rounded-lg border px-3 py-1.5 text-xs transition ${
                                selectedSection?.section_id === sec.section_id
                                  ? 'border-teal-400 bg-teal-500/20 font-semibold text-teal-200'
                                  : 'border-slate-700 bg-slate-900/70 text-slate-300 hover:border-teal-400/40'
                              }`}
                            >
                              {sec.section_number}: {sec.title}
                            </button>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Side-by-Side Original Legal Text vs AI Explanation */}
              {selectedSection && (
                <div className="grid gap-5 lg:grid-cols-2">
                  {/* LEFT PANEL: Original Official Text */}
                  <div className="flex flex-col rounded-2xl border border-teal-500/30 bg-slate-950/80 p-5 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="rounded-full border border-teal-400/40 bg-teal-500/15 px-2.5 py-0.5 text-[10px] font-semibold uppercase text-teal-300">
                        {selectedSection.text_type === 'verbatim_provision'
                          ? 'Original Official Legal Text'
                          : 'Verified Official Summary Note'}
                      </span>
                      <span className="text-[10px] text-slate-500">
                        Checked: {selectedSection.last_checked}
                      </span>
                    </div>

                    <h3 className="text-sm font-bold text-white">
                      {selectedSection.act_name} — {selectedSection.section_number}:{' '}
                      {selectedSection.title}
                    </h3>

                    <pre className="flex-1 whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs leading-relaxed text-slate-200 font-sans">
                      {selectedSection.original_text}
                    </pre>

                    <p className="text-[11px] text-slate-400">
                      <strong className="text-slate-300">Note:</strong>{' '}
                      {selectedSection.amendment_note}
                    </p>

                    <a
                      href={selectedSection.official_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-300 hover:text-teal-200"
                    >
                      Verify on Official Source
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  </div>

                  {/* RIGHT PANEL: AI-Generated Simple-English Explanation */}
                  <div className="flex flex-col rounded-2xl border border-cyan-500/30 bg-slate-950/80 p-5 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1 rounded-full border border-cyan-400/40 bg-cyan-500/15 px-2.5 py-0.5 text-[10px] font-semibold uppercase text-cyan-200">
                        <Sparkles className="h-3 w-3" />
                        AI-Generated Explanation
                      </span>
                      <span className="text-[10px] text-slate-500">Not official statutory text</span>
                    </div>

                    <p className="text-xs text-slate-400">
                      Get a plain-English breakdown of meaning, important points, practical examples, and related references (works publicly without login).
                    </p>

                    <label className="flex items-start gap-2 text-[11px] text-slate-300 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={sectionConsent}
                        onChange={(e) => setSectionConsent(e.target.checked)}
                        className="mt-0.5 h-3.5 w-3.5 rounded border-slate-600 bg-slate-950 text-teal-500"
                      />
                      <span>
                        I consent to sending this public legal provision to Groq Cloud API for an informational explanation.
                      </span>
                    </label>

                    <button
                      type="button"
                      onClick={handleExplainSection}
                      disabled={!sectionConsent || explainingSection}
                      className="inline-flex w-fit items-center gap-1.5 rounded-lg bg-cyan-400 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-300 disabled:opacity-50"
                    >
                      {explainingSection ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Sparkles className="h-3.5 w-3.5" />
                      )}
                      {explainingSection
                        ? 'Explaining...'
                        : 'Explain This Section in Simple English'}
                    </button>

                    {sectionError && (
                      <p role="alert" className="text-xs text-rose-300">
                        {sectionError}
                      </p>
                    )}

                    {sectionExplanation ? (
                      <pre className="flex-1 max-h-80 overflow-auto whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs leading-relaxed text-slate-200 font-sans">
                        {sectionExplanation.explanation}
                      </pre>
                    ) : (
                      <div className="flex-1 rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-5 text-xs text-slate-500">
                        Check consent above and click{' '}
                        <strong className="text-slate-300">Explain This Section in Simple English</strong>{' '}
                        to generate an AI explanation alongside the official text.
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
        </section>

        {/* PHASE 5 & 8: Public RAG Q&A with Follow-Up Support */}
        <section className="glass-card rounded-3xl p-6 md:p-8 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
                <Sparkles className="h-5 w-5 text-cyan-300" aria-hidden="true" />
                Ask the Verified Knowledge Base (Public RAG Q&amp;A)
              </h2>
              <p className="mt-1 text-xs text-slate-400">
                Retrieves relevant FAISS chunks from verified official resources &amp; Acts, answers via Groq LLM, supports follow-up questions, and shows official source citations — no login required.
              </p>
            </div>
            {chatHistory.length > 0 && (
              <button
                type="button"
                onClick={() => setChatHistory([])}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:border-rose-400/50 hover:text-rose-200"
              >
                <Trash2 className="h-3.5 w-3.5" /> Clear Chat
              </button>
            )}
          </div>

          {chatHistory.length > 0 && (
            <div className="max-h-96 space-y-3 overflow-y-auto rounded-xl border border-slate-800 bg-slate-950/70 p-4">
              {chatHistory.map((turn, idx) => (
                <div key={idx} className="space-y-2 border-b border-slate-800/80 pb-3 last:border-0 last:pb-0">
                  <p className="text-xs font-semibold text-teal-200">Q: {turn.question}</p>
                  {turn.low_confidence && (
                    <p className="rounded-md border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-[11px] text-amber-200">
                      Limited verified coverage found for this query. Please verify directly on official portals or consult a qualified lawyer.
                    </p>
                  )}
                  <pre className="whitespace-pre-wrap text-xs leading-relaxed text-slate-200 font-sans">
                    {turn.answer}
                  </pre>
                  <div className="flex flex-wrap gap-2">
                    {(turn.sources || []).map((s) => (
                      <a
                        key={s.id}
                        href={s.official_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-full border border-teal-400/40 bg-teal-500/10 px-2.5 py-0.5 text-[10px] text-teal-300 hover:bg-teal-500/20"
                      >
                        {s.act_name ? `${s.act_name} (${s.section_number})` : s.title}
                        <ExternalLink className="h-2.5 w-2.5" />
                      </a>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}

          <form onSubmit={handleAskKB} className="space-y-3">
            <label className="flex items-start gap-2.5 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={ragConsent}
                onChange={(e) => setRagConsent(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-slate-600 bg-slate-950 text-teal-500"
              />
              <span>
                I consent to sending my question and matching verified KB chunks to Groq Cloud API (AI explanation, not official legal advice).
              </span>
            </label>

            <div className="flex gap-2">
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask about free legal aid, consumer rights, Section 10 Contract Act, Article 21, or follow up..."
                className="flex-1 rounded-xl border border-slate-700 bg-slate-950/80 px-4 py-2.5 text-xs text-slate-100 placeholder-slate-500 focus:border-teal-400 focus:outline-none"
              />
              <button
                type="submit"
                disabled={asking || !question.trim() || !ragConsent}
                className="inline-flex items-center gap-1.5 rounded-xl bg-teal-500 px-5 py-2.5 text-xs font-semibold text-slate-950 hover:bg-teal-400 disabled:opacity-50"
              >
                {asking ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
                {asking ? 'Searching...' : 'Ask'}
              </button>
            </div>

            {aiError && <p role="alert" className="text-xs text-rose-300">{aiError}</p>}
          </form>
        </section>

        <Disclaimer />
      </main>

      <Footer />
    </div>
  )
}

export default KnowledgeBase
