import { useEffect, useState } from 'react'
import {
  BookOpen,
  Copy,
  ExternalLink,
  FileText,
  Loader2,
  Mic,
  Plus,
  Send,
  Trash2,
} from 'lucide-react'
import DashboardLayout from '../components/DashboardLayout.jsx'
import {
  askDocumentQuestion,
  getDocument,
  indexDocument,
  listDocuments,
} from '../services/documentService.js'
import { askKB } from '../services/legalService.js'

const SUGGESTED_DOC_QUESTIONS = [
  'What are the payment terms and due dates?',
  'What is the notice period to terminate this agreement?',
  'Are there any late fees or penalties mentioned?',
]

const SUGGESTED_KB_QUESTIONS = [
  'Where can I get free legal aid in India?',
  'How do I register a consumer complaint?',
  'Where can I check court case status online?',
]

function LegalChatbot() {
  const [mode, setMode] = useState('document') // 'document' | 'kb'
  const [documents, setDocuments] = useState([])
  const [selectedId, setSelectedId] = useState('')
  const [activeDoc, setActiveDoc] = useState(null)
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [consent, setConsent] = useState(false)
  const [sending, setSending] = useState(false)
  const [indexing, setIndexing] = useState(false)
  const [listening, setListening] = useState(false)
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')

  const speechSupported =
    typeof window !== 'undefined' &&
    Boolean(window.SpeechRecognition || window.webkitSpeechRecognition)

  useEffect(() => {
    listDocuments()
      .then((res) => {
        const items = res.documents || []
        setDocuments(items)
        if (items.length > 0) setSelectedId(items[0].id)
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    if (mode !== 'document' || !selectedId) return
    getDocument(selectedId)
      .then((doc) => {
        setActiveDoc(doc)
        setMessages(
          (doc.qa_history || []).flatMap((item) => [
            { role: 'user', text: item.question },
            {
              role: 'assistant',
              text: item.answer,
              citations: item.citations || [],
            },
          ]),
        )
      })
      .catch((err) => setError(err.message || 'Could not load document chat history.'))
  }, [mode, selectedId])

  async function handleIndex() {
    if (!activeDoc) return
    setIndexing(true)
    setError('')
    setStatus('')
    try {
      const res = await indexDocument(activeDoc.id)
      setActiveDoc((prev) =>
        prev ? { ...prev, chunk_count: res.chunk_count } : prev,
      )
      setStatus(`Indexed locally into ${res.chunk_count} FAISS chunk(s). Ready for Q&A!`)
    } catch (err) {
      setError(err.message || 'Could not build FAISS index.')
    } finally {
      setIndexing(false)
    }
  }

  function handleVoice() {
    if (!speechSupported) return
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition
    const rec = new SpeechRec()
    rec.lang = 'en-IN'
    setListening(true)
    rec.onresult = (e) => {
      const transcript = e.results?.[0]?.[0]?.transcript || ''
      if (transcript) setInput((prev) => (prev ? `${prev} ${transcript}` : transcript))
    }
    rec.onerror = () => setListening(false)
    rec.onend = () => setListening(false)
    rec.start()
  }

  async function handleSend(event) {
    event.preventDefault()
    const question = input.trim()
    if (!question || !consent) return
    if (mode === 'document' && !activeDoc) {
      setError('Please select a document first.')
      return
    }

    setError('')
    setStatus('')
    setSending(true)
    setInput('')

    try {
      if (mode === 'document') {
        const res = await askDocumentQuestion(activeDoc.id, question, true)
        setMessages((prev) => [
          ...prev,
          { role: 'user', text: question },
          { role: 'assistant', text: res.answer, citations: res.citations || [] },
        ])
      } else {
        const res = await askKB(question, 'all', true)
        setMessages((prev) => [
          ...prev,
          { role: 'user', text: question },
          { role: 'assistant', text: res.answer, sources: res.sources || [] },
        ])
      }
    } catch (err) {
      setError(err.message || 'Could not generate an answer.')
    } finally {
      setSending(false)
    }
  }

  function handleNewChat() {
    setMessages([])
    setStatus('Started a new chat view.')
  }

  const isIndexed = Boolean(activeDoc?.chunk_count > 0)
  const suggestions = mode === 'document' ? SUGGESTED_DOC_QUESTIONS : SUGGESTED_KB_QUESTIONS

  return (
    <DashboardLayout
      title="Legal AI Chatbot"
      subtitle="Switch between uploaded-document RAG Q&A and the verified legal knowledge base"
      actions={
        <div className="flex gap-2">
          <button
            type="button"
            onClick={handleNewChat}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:border-teal-400/50"
          >
            <Plus className="h-3.5 w-3.5" /> New
          </button>
          <button
            type="button"
            onClick={() => setMessages([])}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:border-rose-400/50 hover:text-rose-200"
          >
            <Trash2 className="h-3.5 w-3.5" /> Clear View
          </button>
        </div>
      }
    >
      <div className="glass-card rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex rounded-xl border border-slate-800 bg-slate-950/70 p-1">
            <button
              type="button"
              onClick={() => {
                setMode('document')
                setError('')
              }}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                mode === 'document' ? 'bg-teal-500 text-slate-950' : 'text-slate-300'
              }`}
            >
              <FileText className="h-3.5 w-3.5" /> Document-Based (RAG)
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('kb')
                setMessages([])
                setError('')
              }}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                mode === 'kb' ? 'bg-teal-500 text-slate-950' : 'text-slate-300'
              }`}
            >
              <BookOpen className="h-3.5 w-3.5" /> Verified Knowledge Base
            </button>
          </div>

          {mode === 'document' && (
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={selectedId}
                onChange={(e) => setSelectedId(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-1.5 text-xs text-slate-100"
              >
                <option value="">Select document...</option>
                {documents.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.filename} {d.has_index ? `(${d.chunk_count} chunks)` : '(not indexed)'}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={handleIndex}
                disabled={!activeDoc || indexing}
                className="rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
              >
                {indexing ? 'Indexing...' : isIndexed ? 'Reindex FAISS' : 'Build FAISS Index'}
              </button>
            </div>
          )}
        </div>

        {/* Messages Area */}
        <div className="min-h-[20rem] max-h-[30rem] space-y-3 overflow-y-auto rounded-xl border border-slate-800/80 bg-slate-950/70 p-4">
          {messages.length === 0 ? (
            <div className="space-y-4 py-8 text-center">
              <p className="text-xs text-slate-400">
                {mode === 'document'
                  ? isIndexed
                    ? `Ask a question about "${activeDoc?.filename}". Answers cite exact FAISS chunks.`
                    : 'Build the FAISS search index for your selected document, then ask a question.'
                  : 'Ask general legal questions grounded in our Verified Official Knowledge Base.'}
              </p>
              <div className="flex flex-wrap justify-center gap-2">
                {suggestions.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => setInput(q)}
                    className="rounded-full border border-slate-700 bg-slate-900/70 px-3.5 py-1.5 text-[11px] text-slate-300 hover:border-teal-400/50 hover:text-teal-200"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg, idx) => (
              <div
                key={idx}
                className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-xs leading-relaxed ${
                    msg.role === 'user'
                      ? 'bg-teal-500 text-slate-950 font-medium'
                      : 'border border-slate-800 bg-slate-900/85 text-slate-200 space-y-2'
                  }`}
                >
                  <pre className="whitespace-pre-wrap font-sans">{msg.text}</pre>

                  {msg.role === 'assistant' && (
                    <div className="flex flex-wrap items-center gap-2 border-t border-slate-800 pt-2">
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard?.writeText(msg.text)
                          setStatus('Response copied.')
                        }}
                        className="inline-flex items-center gap-1 text-[10px] text-slate-400 hover:text-teal-300"
                      >
                        <Copy className="h-3 w-3" /> Copy
                      </button>

                      {(msg.sources || []).map((s) => (
                        <a
                          key={s.id}
                          href={s.official_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded-full border border-teal-400/30 bg-teal-500/10 px-2 py-0.5 text-[10px] text-teal-300"
                        >
                          {s.title}
                          <ExternalLink className="h-2.5 w-2.5" />
                        </a>
                      ))}
                    </div>
                  )}

                  {(msg.citations || []).length > 0 && (
                    <details className="pt-1">
                      <summary className="cursor-pointer text-[10px] font-semibold text-cyan-300">
                        View {msg.citations.length} cited chunk(s)
                      </summary>
                      <ul className="mt-1.5 space-y-1.5">
                        {msg.citations.map((c) => (
                          <li
                            key={c.chunk_id}
                            className="rounded-lg border border-slate-800 bg-slate-950/70 p-2 text-[10px] text-slate-300"
                          >
                            <p className="font-semibold text-cyan-300">
                              Chunk {c.chunk_id} · score {c.score}
                            </p>
                            <p className="mt-0.5 whitespace-pre-wrap">{c.text}</p>
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </div>
              </div>
            ))
          )}
        </div>

        <label className="flex items-start gap-2.5 text-xs text-slate-300 cursor-pointer">
          <input
            type="checkbox"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
            className="mt-0.5 h-4 w-4 rounded border-slate-600 bg-slate-950 text-teal-500"
          />
          <span>
            I consent to sending my question and matching excerpts to Groq Cloud API (AI answers are informational only, not guaranteed legal advice).
          </span>
        </label>

        {error && <p role="alert" className="text-xs text-rose-300">{error}</p>}
        {status && <p role="status" className="text-xs text-teal-300">{status}</p>}

        <form onSubmit={handleSend} className="flex gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Type your legal information question..."
            disabled={sending || (mode === 'document' && !isIndexed)}
            className="flex-1 rounded-xl border border-slate-700 bg-slate-950/80 px-4 py-2.5 text-xs text-slate-100 placeholder-slate-500 focus:border-teal-400 focus:outline-none disabled:opacity-50"
          />
          {speechSupported && (
            <button
              type="button"
              onClick={handleVoice}
              disabled={listening}
              className="rounded-xl border border-cyan-400/40 bg-cyan-500/10 px-3 py-2.5 text-cyan-200 hover:bg-cyan-500/20 disabled:opacity-50"
              aria-label="Voice input"
              title="Voice input (browser Speech Recognition)"
            >
              <Mic className="h-4 w-4" />
            </button>
          )}
          <button
            type="submit"
            disabled={sending || !input.trim() || !consent || (mode === 'document' && !isIndexed)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-teal-500 px-5 py-2.5 text-xs font-semibold text-slate-950 hover:bg-teal-400 disabled:opacity-50"
          >
            {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            Send
          </button>
        </form>
      </div>
    </DashboardLayout>
  )
}

export default LegalChatbot
