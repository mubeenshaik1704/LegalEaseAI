import { API_BASE_URL, apiRequest, authHeaders, handleResponse } from './api.js'

export function compareDocuments(docAId, docBId, consent) {
  return apiRequest('/api/tools/compare', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      doc_a_id: docAId,
      doc_b_id: docBId,
      consent: Boolean(consent),
    }),
  })
}

export async function listDraftTemplates() {
  const response = await fetch(`${API_BASE_URL}/api/tools/draft-templates`)
  return handleResponse(response)
}

export function listDrafts() {
  return apiRequest('/api/tools/drafts')
}

export function createDraftLetter(payload) {
  return apiRequest('/api/tools/draft-letter', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function updateDraftLetter(draftId, draftText, subject) {
  return apiRequest(`/api/tools/drafts/${draftId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ draft_text: draftText, subject }),
  })
}

export function deleteDraftLetter(draftId) {
  return apiRequest(`/api/tools/drafts/${draftId}`, {
    method: 'DELETE',
  })
}

export async function exportDraftFile({
  format,
  subject,
  templateLabel,
  senderName,
  recipientName,
  draftText,
}) {
  const response = await fetch(`${API_BASE_URL}/api/tools/drafts/export`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({
      format,
      subject: subject || 'Legal Draft',
      template_label: templateLabel || 'Formal Draft',
      sender_name: senderName || '',
      recipient_name: recipientName || '',
      draft_text: draftText,
    }),
  })

  if (!response.ok) {
    let detail = `Export failed with status ${response.status}.`
    try {
      const errData = await response.json()
      if (errData && errData.detail) detail = errData.detail
    } catch {
      // Keep fallback error message
    }
    throw new Error(detail)
  }

  const blob = await response.blob()
  const disposition = response.headers.get('Content-Disposition') || ''
  const match = disposition.match(/filename="?([^"]+)"?/i)
  const fallbackSlug = (subject || 'legal-draft')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '') || 'legal-draft'
  const filename = match ? match[1] : `${fallbackSlug}.${format}`
  return { blob, filename }
}

export function generateTermsAndFaqs(documentId, consent) {
  return apiRequest(`/api/tools/documents/${documentId}/terms-faqs`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ consent: Boolean(consent) }),
  })
}

export function extractDocumentInsights(documentId, consent) {
  return apiRequest(`/api/tools/documents/${documentId}/insights`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ consent: Boolean(consent) }),
  })
}

export async function listKBResources(topic = 'all', q = '') {
  const params = new URLSearchParams()
  if (topic && topic !== 'all') params.set('topic', topic)
  if (q && q.trim()) params.set('q', q.trim())
  const query = params.toString() ? `?${params.toString()}` : ''
  try {
    const response = await fetch(`${API_BASE_URL}/api/kb/resources${query}`)
    return handleResponse(response)
  } catch (err) {
    throw new Error(
      err.message === 'Failed to fetch'
        ? 'Could not reach the LegalEase AI backend server. If hosted on Render Free tier it may be waking up—wait a few seconds, then click Retry.'
        : err.message || 'Could not load official legal resources.',
    )
  }
}

export async function listKBActs(category = 'all', q = '') {
  const params = new URLSearchParams()
  if (category && category !== 'all') params.set('category', category)
  if (q && q.trim()) params.set('q', q.trim())
  const query = params.toString() ? `?${params.toString()}` : ''
  try {
    const response = await fetch(`${API_BASE_URL}/api/kb/acts${query}`)
    return handleResponse(response)
  } catch (err) {
    throw new Error(
      err.message === 'Failed to fetch'
        ? 'Could not reach the LegalEase AI backend server to load Acts. If hosted on Render Free tier it may be waking up—wait a few seconds, then click Retry.'
        : err.message || 'Could not load Legal Acts.',
    )
  }
}

export async function explainKBSection(sectionId, consent) {
  const response = await fetch(`${API_BASE_URL}/api/kb/explain-section`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      section_id: sectionId,
      consent: Boolean(consent),
    }),
  })
  return handleResponse(response)
}

export function addKBResource(payload) {
  return apiRequest('/api/kb/resources', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function reindexKB() {
  return apiRequest('/api/kb/reindex', {
    method: 'POST',
  })
}

export async function askKB(question, topic, consent, history = []) {
  const response = await fetch(`${API_BASE_URL}/api/kb/ask`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      question,
      topic: topic && topic !== 'all' ? topic : null,
      history,
      consent: Boolean(consent),
    }),
  })
  return handleResponse(response)
}

export function listReminders() {
  return apiRequest('/api/reminders')
}

export function createReminder(payload) {
  return apiRequest('/api/reminders', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function updateReminder(reminderId, payload) {
  return apiRequest(`/api/reminders/${reminderId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function deleteReminder(reminderId) {
  return apiRequest(`/api/reminders/${reminderId}`, {
    method: 'DELETE',
  })
}
