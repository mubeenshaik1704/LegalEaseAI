import { useEffect, useState } from 'react'
import { BellRing, Calendar, Check, CheckCircle2, Edit3, Loader2, Plus, Save, Trash2, X } from 'lucide-react'
import DashboardLayout from '../components/DashboardLayout.jsx'
import { getDocument, listDocuments } from '../services/documentService.js'
import {
  createReminder,
  deleteReminder,
  listReminders,
  updateReminder,
} from '../services/legalService.js'

function Reminders() {
  const [reminders, setReminders] = useState([])
  const [extractedDates, setExtractedDates] = useState([])
  const [title, setTitle] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [category, setCategory] = useState('Deadline')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [notifyInApp, setNotifyInApp] = useState(true)
  const [editingId, setEditingId] = useState('')
  const [editTitle, setEditTitle] = useState('')
  const [editDueDate, setEditDueDate] = useState('')
  const [editCategory, setEditCategory] = useState('Deadline')
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')

  async function refreshReminders() {
    setLoading(true)
    try {
      const data = await listReminders()
      setReminders(data.reminders || [])
    } catch (err) {
      setError(err.message || 'Could not load reminders from server.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refreshReminders()
    listDocuments()
      .then(async (res) => {
        const docs = res.documents || []
        const details = await Promise.all(
          docs.slice(0, 8).map((d) => getDocument(d.id).catch(() => null)),
        )
        const found = []
        details.forEach((doc) => {
          if (!doc) return
          ;(doc.deadlines_and_renewals || []).forEach((item, idx) => {
            found.push({
              id: `${doc.id}-${idx}`,
              docId: doc.id,
              docName: doc.filename,
              label: item.event_name || item.label || 'Important Date',
              timing: item.extracted_date || item.date_or_timing || 'Not stated / ambiguous',
              clause: item.related_clause || '',
              page: item.source_page_number || null,
              warning: item.warning || '',
            })
          })
        })
        setExtractedDates(found)
      })
      .catch(() => {})
  }, [])

  async function handleAdd(event) {
    event.preventDefault()
    if (!title.trim() || !dueDate) return
    setSaving(true)
    setError('')
    setStatus('')
    try {
      await createReminder({ title: title.trim(), due_date: dueDate, category })
      setTitle('')
      setDueDate('')
      setStatus('Reminder saved to your account.')
      await refreshReminders()
    } catch (err) {
      setError(err.message || 'Could not save reminder.')
    } finally {
      setSaving(false)
    }
  }

  function startEdit(r) {
    setEditingId(r.id)
    setEditTitle(r.title)
    setEditDueDate(r.due_date)
    setEditCategory(r.category)
  }

  async function handleSaveEdit(reminderId) {
    if (!editTitle.trim() || !editDueDate.trim()) return
    setError('')
    setStatus('')
    try {
      await updateReminder(reminderId, {
        title: editTitle.trim(),
        due_date: editDueDate.trim(),
        category: editCategory,
      })
      setEditingId('')
      setStatus('Reminder updated.')
      await refreshReminders()
    } catch (err) {
      setError(err.message || 'Could not update reminder.')
    }
  }

  async function handleConfirmExtracted(item) {
    setError('')
    setStatus('')
    try {
      await createReminder({
        title: `${item.label} (${item.docName})`,
        due_date: item.timing,
        category: 'Extracted Date',
        source_document_id: item.docId,
        notes: item.clause ? `Clause: ${item.clause}${item.page ? ` (Page ${item.page})` : ''}` : '',
      })
      setStatus(`Confirmed reminder for "${item.label}".`)
      await refreshReminders()
    } catch (err) {
      setError(err.message || 'Could not confirm extracted date.')
    }
  }

  async function handleToggleComplete(reminder) {
    setError('')
    try {
      await updateReminder(reminder.id, { completed: !reminder.completed })
      await refreshReminders()
    } catch (err) {
      setError(err.message || 'Could not update reminder.')
    }
  }

  async function handleDelete(id) {
    setError('')
    setStatus('')
    try {
      await deleteReminder(id)
      setStatus('Reminder deleted.')
      await refreshReminders()
    } catch (err) {
      setError(err.message || 'Could not delete reminder.')
    }
  }

  return (
    <DashboardLayout
      title="Deadline & Renewal Reminders"
      subtitle="Create, edit, complete, and delete reminders — confirm AI-extracted dates before saving"
    >
      <div className="grid gap-6 lg:grid-cols-12">
        <section className="glass-card rounded-2xl p-6 lg:col-span-5 space-y-4">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
            <Plus className="h-4 w-4 text-teal-400" /> Add Custom Reminder
          </h2>
          <form onSubmit={handleAdd} className="space-y-3">
            <div>
              <label htmlFor="rem-title" className="mb-1 block text-xs text-slate-300">
                Reminder Title
              </label>
              <input
                id="rem-title"
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., Pay monthly rent or submit notice"
                className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100"
              />
            </div>

            <div>
              <label htmlFor="rem-date" className="mb-1 block text-xs text-slate-300">
                Date
              </label>
              <input
                id="rem-date"
                type="date"
                required
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100"
              />
            </div>

            <div>
              <label htmlFor="rem-cat" className="mb-1 block text-xs text-slate-300">
                Category
              </label>
              <select
                id="rem-cat"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-xs text-slate-100"
              >
                <option value="Deadline">Payment / Legal Deadline</option>
                <option value="Renewal">Contract Renewal</option>
                <option value="Expiration">Agreement Expiration</option>
                <option value="Review">Lawyer Review Reminder</option>
              </select>
            </div>

            <button
              type="submit"
              disabled={saving}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-teal-500 py-2 text-xs font-semibold text-slate-950 hover:bg-teal-400 disabled:opacity-50"
            >
              {saving && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Save Reminder
            </button>
          </form>

          <label className="flex items-center gap-2.5 border-t border-slate-800 pt-4 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={notifyInApp}
              onChange={(e) => setNotifyInApp(e.target.checked)}
              className="h-4 w-4 rounded border-slate-600 bg-slate-950 text-teal-500"
            />
            Show in-app reminders (email alerts await SMTP config)
          </label>
          {error && <p role="alert" className="text-xs text-rose-300">{error}</p>}
          {status && <p role="status" className="text-xs text-teal-300">{status}</p>}
        </section>

        <section className="space-y-6 lg:col-span-7">
          <div className="glass-card rounded-2xl p-6 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <BellRing className="h-4 w-4 text-amber-300" />
              Upcoming Confirmed Reminders ({reminders.length})
            </h2>
            {loading ? (
              <p className="text-xs text-slate-400">Loading reminders...</p>
            ) : reminders.length === 0 ? (
              <p className="text-xs text-slate-400">No confirmed reminders saved yet.</p>
            ) : (
              <ul className="space-y-2.5">
                {reminders.map((r) => (
                  <li
                    key={r.id}
                    className="rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-3"
                  >
                    {editingId === r.id ? (
                      <div className="space-y-2.5">
                        <input
                          type="text"
                          value={editTitle}
                          onChange={(e) => setEditTitle(e.target.value)}
                          className="w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-1.5 text-xs text-slate-100"
                        />
                        <div className="grid gap-2 sm:grid-cols-2">
                          <input
                            type="text"
                            value={editDueDate}
                            onChange={(e) => setEditDueDate(e.target.value)}
                            className="rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-1.5 text-xs text-slate-100"
                          />
                          <select
                            value={editCategory}
                            onChange={(e) => setEditCategory(e.target.value)}
                            className="rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-1.5 text-xs text-slate-100"
                          >
                            <option value="Deadline">Payment / Legal Deadline</option>
                            <option value="Renewal">Contract Renewal</option>
                            <option value="Expiration">Agreement Expiration</option>
                            <option value="Review">Lawyer Review Reminder</option>
                            <option value="Extracted Date">Extracted Date</option>
                          </select>
                        </div>
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={() => handleSaveEdit(r.id)}
                            className="inline-flex items-center gap-1 rounded-md bg-teal-500 px-3 py-1 text-[11px] font-semibold text-slate-950"
                          >
                            <Save className="h-3 w-3" /> Save
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingId('')}
                            className="inline-flex items-center gap-1 rounded-md border border-slate-700 px-3 py-1 text-[11px] text-slate-300"
                          >
                            <X className="h-3 w-3" /> Cancel
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="flex items-center justify-between gap-3">
                        <div className="flex min-w-0 items-center gap-3">
                          <button
                            type="button"
                            onClick={() => handleToggleComplete(r)}
                            className={`rounded-full p-1 transition ${
                              r.completed ? 'text-teal-400' : 'text-slate-500 hover:text-teal-300'
                            }`}
                            aria-label={r.completed ? 'Mark incomplete' : 'Mark complete'}
                          >
                            <CheckCircle2 className="h-4 w-4" />
                          </button>
                          <div className="min-w-0">
                            <p
                              className={`truncate text-xs font-semibold ${
                                r.completed ? 'line-through text-slate-500' : 'text-white'
                              }`}
                            >
                              {r.title}
                            </p>
                            <p className="mt-0.5 text-[11px] text-teal-300">
                              {r.category} · {r.due_date}
                            </p>
                            {r.notes && (
                              <p className="mt-0.5 text-[10px] text-slate-400">{r.notes}</p>
                            )}
                          </div>
                        </div>
                        <div className="flex shrink-0 items-center gap-1">
                          <button
                            type="button"
                            onClick={() => startEdit(r)}
                            className="rounded-lg p-1.5 text-slate-400 hover:bg-teal-500/10 hover:text-teal-300"
                            aria-label="Edit reminder"
                          >
                            <Edit3 className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDelete(r.id)}
                            className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-500/10 hover:text-rose-300"
                            aria-label="Delete reminder"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="glass-card rounded-2xl p-6 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Calendar className="h-4 w-4 text-cyan-300" />
              Dates Extracted from Your Documents ({extractedDates.length})
            </h2>
            <p className="text-[11px] text-slate-400">
              AI-extracted dates are NOT treated as confirmed legal deadlines automatically. Review and click Confirm to save a reminder.
            </p>
            {extractedDates.length === 0 ? (
              <p className="text-xs text-slate-400">
                Run &quot;Run Smart Risk &amp; Date Analysis&quot; in Document Analysis to surface dates here.
              </p>
            ) : (
              <ul className="space-y-2.5">
                {extractedDates.map((item) => (
                  <li
                    key={item.id}
                    className="flex items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-3"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-xs font-semibold text-white">
                        {item.label}{' '}
                        <span className="font-normal text-slate-400">({item.docName})</span>
                      </p>
                      <p className="mt-0.5 text-[11px] text-cyan-300">
                        {item.timing}
                        {item.clause ? ` · ${item.clause}` : ''}
                        {item.page ? ` · Page ${item.page}` : ''}
                      </p>
                      {item.warning && (
                        <p className="mt-0.5 text-[10px] text-amber-300">{item.warning}</p>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => handleConfirmExtracted(item)}
                      className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-teal-400/40 bg-teal-500/10 px-3 py-1.5 text-[11px] font-semibold text-teal-300 hover:bg-teal-500/20"
                    >
                      <Check className="h-3.5 w-3.5" /> Confirm
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>
    </DashboardLayout>
  )
}

export default Reminders
