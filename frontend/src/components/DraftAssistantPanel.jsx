import { useEffect, useState } from 'react'
import { Download, FileText, FileType2, Loader2 } from 'lucide-react'
import {
  createDraftLetter,
  deleteDraftLetter,
  exportDraftFile,
  listDrafts,
  listDraftTemplates,
  updateDraftLetter,
} from '../api.js'

const FALLBACK_TEMPLATES = [
  { id: 'rental_notice', label: 'Rental / Tenancy Notice', description: 'Formal notice regarding rent, repairs, deposit return, or vacating.' },
  { id: 'complaint_letter', label: 'Simple Complaint Draft', description: 'Polite complaint draft summarizing facts and requested resolution.' },
  { id: 'notice_response', label: 'Response to Official Notice', description: 'Structured draft response acknowledging a notice for review.' },
  { id: 'payment_reminder', label: 'Payment Reminder Letter', description: 'Professional reminder referencing an agreed amount and due date.' },
  { id: 'formal_request', label: 'Formal Information / Action Request', description: 'General template for requesting documents or clarity.' },
]

function DraftAssistantPanel() {
  const [templates, setTemplates] = useState(FALLBACK_TEMPLATES)
  const [drafts, setDrafts] = useState([])
  const [draftType, setDraftType] = useState('rental_notice')
  const [subject, setSubject] = useState('')
  const [senderName, setSenderName] = useState('')
  const [recipientName, setRecipientName] = useState('')
  const [referenceDate, setReferenceDate] = useState('')
  const [keyFacts, setKeyFacts] = useState('')
  const [desiredOutcome, setDesiredOutcome] = useState('')
  const [tone, setTone] = useState('polite_formal')
  const [consent, setConsent] = useState(false)

  const [generating, setGenerating] = useState(false)
  const [saving, setSaving] = useState(false)
  const [exportingFormat, setExportingFormat] = useState('')
  const [activeDraft, setActiveDraft] = useState(null)
  const [editedText, setEditedText] = useState('')
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const [exportStatus, setExportStatus] = useState('')
  const [exportError, setExportError] = useState('')

  async function refreshDrafts() {
    try {
      const data = await listDrafts()
      setDrafts(data.drafts || [])
    } catch {
      // Keep UI calm if backend is temporarily unreachable
    }
  }

  useEffect(() => {
    listDraftTemplates()
      .then((list) => {
        if (Array.isArray(list) && list.length > 0) setTemplates(list)
      })
      .catch(() => {})
    refreshDrafts()
  }, [])

  async function handleGenerate(event) {
    event.preventDefault()
    setError('')
    setStatus('')

    if (!consent) {
      setError('Please confirm consent before generating a draft with Groq Cloud API.')
      return
    }
    if (!subject.trim() || !senderName.trim() || !recipientName.trim() || !keyFacts.trim()) {
      setError('Please complete subject, sender name, recipient name, and key facts.')
      return
    }

    setGenerating(true)
    try {
      const created = await createDraftLetter({
        draft_type: draftType,
        subject: subject.trim(),
        sender_name: senderName.trim(),
        recipient_name: recipientName.trim(),
        reference_date: referenceDate.trim(),
        key_facts: keyFacts.trim(),
        desired_outcome: desiredOutcome.trim(),
        tone,
        consent: true,
      })
      setActiveDraft(created)
      setEditedText(created.draft_text)
      setStatus(`Draft "${created.subject}" generated and saved. Review carefully before sending.`)
      await refreshDrafts()
    } catch (err) {
      setError(err.message || 'Could not generate draft.')
    } finally {
      setGenerating(false)
    }
  }

  async function handleSaveEdits() {
    if (!activeDraft || !editedText.trim()) return
    setError('')
    setStatus('')
    setSaving(true)
    try {
      const updated = await updateDraftLetter(activeDraft.id, editedText, activeDraft.subject)
      setActiveDraft(updated)
      setStatus('Draft changes saved.')
      await refreshDrafts()
    } catch (err) {
      setError(err.message || 'Could not save draft edits.')
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete(draftId) {
    setError('')
    setStatus('')
    try {
      await deleteDraftLetter(draftId)
      if (activeDraft?.id === draftId) {
        setActiveDraft(null)
        setEditedText('')
      }
      setStatus('Draft deleted.')
      await refreshDrafts()
    } catch (err) {
      setError(err.message || 'Could not delete draft.')
    }
  }

  async function handleDownload(format) {
    if (!activeDraft) return
    const currentText = (editedText || '').trim()
    if (!currentText) {
      setExportError('Draft content cannot be empty before downloading.')
      setExportStatus('')
      return
    }

    setExportError('')
    setExportStatus('')
    setExportingFormat(format)

    try {
      const { blob, filename } = await exportDraftFile({
        format,
        subject: activeDraft.subject || subject || 'Legal Draft',
        templateLabel: activeDraft.template_label || 'Formal Draft',
        senderName: activeDraft.sender_name || senderName || '',
        recipientName: activeDraft.recipient_name || recipientName || '',
        draftText: editedText,
      })

      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      URL.revokeObjectURL(url)

      setExportStatus(`Downloaded "${filename}" (${format.toUpperCase()}) using your latest edited text.`)
    } catch (err) {
      setExportError(err.message || `Could not download ${format.toUpperCase()} file.`)
    } finally {
      setExportingFormat('')
    }
  }

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-teal-500/20 bg-slate-900/70 p-6 md:p-8 shadow-xl shadow-slate-950/50 space-y-5">
        <div>
          <h2 className="text-xl font-semibold text-white">
            Legal Notice &amp; Letter Draft Assistant
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            Generate editable formal drafts strictly from details you enter. Missing items use bracketed placeholders like <code className="text-teal-300">[Insert Date]</code>. Always review with a qualified lawyer before sending.
          </p>
        </div>

        <form onSubmit={handleGenerate} className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <label htmlFor="draft-type" className="block text-xs font-medium text-slate-200 mb-1">
                Draft template
              </label>
              <select
                id="draft-type"
                value={draftType}
                onChange={(e) => setDraftType(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 focus:border-teal-400 focus:outline-none"
              >
                {templates.map((tpl) => (
                  <option key={tpl.id} value={tpl.id}>
                    {tpl.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="draft-tone" className="block text-xs font-medium text-slate-200 mb-1">
                Tone
              </label>
              <select
                id="draft-tone"
                value={tone}
                onChange={(e) => setTone(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 focus:border-teal-400 focus:outline-none"
              >
                <option value="polite_formal">Polite &amp; Formal</option>
                <option value="firm_factual">Firm &amp; Factual</option>
                <option value="neutral_simple">Simple &amp; Neutral</option>
              </select>
            </div>

            <div>
              <label htmlFor="draft-sender" className="block text-xs font-medium text-slate-200 mb-1">
                Sender name
              </label>
              <input
                id="draft-sender"
                type="text"
                value={senderName}
                onChange={(e) => setSenderName(e.target.value)}
                placeholder="Your name"
                className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-teal-400 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="draft-recipient" className="block text-xs font-medium text-slate-200 mb-1">
                Recipient name
              </label>
              <input
                id="draft-recipient"
                type="text"
                value={recipientName}
                onChange={(e) => setRecipientName(e.target.value)}
                placeholder="Landlord / Organization / Authority"
                className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-teal-400 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="draft-subject" className="block text-xs font-medium text-slate-200 mb-1">
                Subject
              </label>
              <input
                id="draft-subject"
                type="text"
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                placeholder="e.g., Request for Security Deposit Refund"
                className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-teal-400 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="draft-date" className="block text-xs font-medium text-slate-200 mb-1">
                Reference date (optional)
              </label>
              <input
                id="draft-date"
                type="text"
                value={referenceDate}
                onChange={(e) => setReferenceDate(e.target.value)}
                placeholder="e.g., 15 December 2026"
                className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-teal-400 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label htmlFor="draft-facts" className="block text-xs font-medium text-slate-200 mb-1">
              Key facts (use only factual details)
            </label>
            <textarea
              id="draft-facts"
              rows={3}
              value={keyFacts}
              onChange={(e) => setKeyFacts(e.target.value)}
              placeholder="Summarize dates, amounts, and what happened..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-teal-400 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="draft-outcome" className="block text-xs font-medium text-slate-200 mb-1">
              Requested resolution / outcome (optional)
            </label>
            <input
              id="draft-outcome"
              type="text"
              value={desiredOutcome}
              onChange={(e) => setDesiredOutcome(e.target.value)}
              placeholder="e.g., Refund deposit within 14 days"
              className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-teal-400 focus:outline-none"
            />
          </div>

          <label className="flex items-start gap-2.5 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-slate-600 bg-slate-950 text-teal-500 focus:ring-teal-400"
            />
            <span>
              I consent to sending these details to Groq Cloud API to create an editable draft (for review only — not legal advice).
            </span>
          </label>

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

          <button
            type="submit"
            disabled={generating || !consent}
            className="rounded-lg bg-teal-500 px-5 py-2.5 text-xs font-semibold text-slate-950 transition hover:bg-teal-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {generating ? 'Generating Draft...' : 'Generate Draft'}
          </button>
        </form>
      </section>

      <section className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-4 rounded-2xl border border-teal-500/20 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/50">
          <h3 className="text-base font-semibold text-white">Saved Drafts ({drafts.length})</h3>
          {drafts.length === 0 ? (
            <p className="mt-4 text-xs text-slate-400">No drafts saved yet.</p>
          ) : (
            <ul className="mt-4 space-y-2.5">
              {drafts.map((d) => (
                <li
                  key={d.id}
                  className={`rounded-xl border p-3 ${
                    activeDraft?.id === d.id
                      ? 'border-teal-400/60 bg-teal-500/10'
                      : 'border-slate-800 bg-slate-950/60'
                  }`}
                >
                  <p className="truncate text-xs font-semibold text-white">{d.subject}</p>
                  <p className="mt-0.5 text-[11px] text-slate-400">{d.template_label}</p>
                  <div className="mt-2 flex gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setActiveDraft(d)
                        setEditedText(d.draft_text)
                        setExportStatus('')
                        setExportError('')
                      }}
                      className="rounded border border-teal-400/40 bg-teal-500/10 px-2.5 py-1 text-[11px] text-teal-300 hover:bg-teal-500/20"
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(d.id)}
                      className="rounded border border-rose-500/40 bg-rose-500/10 px-2.5 py-1 text-[11px] text-rose-300 hover:bg-rose-500/20"
                    >
                      Delete
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="lg:col-span-8 rounded-2xl border border-teal-500/20 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/50 space-y-3">
          <h3 className="text-base font-semibold text-white">Editable Draft Preview</h3>
          {activeDraft ? (
            <>
              <textarea
                rows={16}
                value={editedText}
                onChange={(e) => setEditedText(e.target.value)}
                className="w-full rounded-xl border border-slate-800 bg-slate-950/80 p-4 text-xs leading-relaxed text-slate-100 font-sans focus:border-teal-400 focus:outline-none"
              />
              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  onClick={handleSaveEdits}
                  disabled={saving}
                  className="rounded-lg bg-teal-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-teal-400 disabled:opacity-50"
                >
                  {saving ? 'Saving...' : 'Save Changes'}
                </button>

                <button
                  type="button"
                  onClick={() => handleDownload('pdf')}
                  disabled={Boolean(exportingFormat)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-rose-400/50 bg-rose-500/15 px-3.5 py-2 text-xs font-semibold text-rose-200 transition hover:bg-rose-500/25 disabled:opacity-50"
                >
                  {exportingFormat === 'pdf' ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  Download PDF
                </button>

                <button
                  type="button"
                  onClick={() => handleDownload('docx')}
                  disabled={Boolean(exportingFormat)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-sky-400/50 bg-sky-500/15 px-3.5 py-2 text-xs font-semibold text-sky-200 transition hover:bg-sky-500/25 disabled:opacity-50"
                >
                  {exportingFormat === 'docx' ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <FileType2 className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  Download DOCX
                </button>

                <button
                  type="button"
                  onClick={() => handleDownload('txt')}
                  disabled={Boolean(exportingFormat)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-600 bg-slate-800/80 px-3.5 py-2 text-xs font-semibold text-slate-200 transition hover:border-teal-400/50 hover:text-teal-200 disabled:opacity-50"
                >
                  {exportingFormat === 'txt' ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  Download TXT
                </button>
              </div>

              {exportError && (
                <div role="alert" className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3.5 py-2 text-xs text-rose-200">
                  {exportError}
                </div>
              )}
              {exportStatus && (
                <div role="status" className="rounded-lg border border-teal-400/40 bg-teal-500/10 px-3.5 py-2 text-xs text-teal-200">
                  {exportStatus}
                </div>
              )}

              <p className="text-[11px] text-slate-400">
                Downloads use your latest edited draft text and always include the legal disclaimer.
                PDF is formatted on A4 paper; DOCX is editable in Microsoft Word.
              </p>
            </>
          ) : (
            <p className="text-xs text-slate-400">
              Generate a draft above or select <strong className="text-slate-200">Edit</strong> on a saved draft.
            </p>
          )}
        </div>
      </section>
    </div>
  )
}

export default DraftAssistantPanel
