import { API_BASE_URL, apiRequest, authHeaders, handleResponse } from './api.js'

export function listDocuments() {
  return apiRequest('/api/documents')
}

export function uploadDocument(file) {
  const formData = new FormData()
  formData.append('file', file)
  return apiRequest('/api/documents/upload', {
    method: 'POST',
    body: formData,
  })
}

export function getDocument(documentId) {
  return apiRequest(`/api/documents/${documentId}`)
}

export async function downloadDocument(documentId, fallbackFilename = 'document') {
  let response
  try {
    response = await fetch(`${API_BASE_URL}/api/documents/${documentId}/download`, {
      headers: authHeaders(),
    })
  } catch {
    throw new Error('Unable to connect to the server. Please try again.')
  }
  if (!response.ok) {
    await handleResponse(response)
  }
  const blob = await response.blob()
  const disposition = response.headers.get('Content-Disposition') || ''
  const match = disposition.match(/filename="([^"]+)"/i)
  const filename = (match && match[1]) || fallbackFilename
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
  return filename
}

export function deleteDocument(documentId) {
  return apiRequest(`/api/documents/${documentId}`, {
    method: 'DELETE',
  })
}

export function summarizeDocument(documentId, consent) {
  return apiRequest(`/api/documents/${documentId}/summarize`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ consent: Boolean(consent) }),
  })
}

export function indexDocument(documentId) {
  return apiRequest(`/api/documents/${documentId}/index`, {
    method: 'POST',
  })
}

export function askDocumentQuestion(documentId, question, consent) {
  return apiRequest(`/api/documents/${documentId}/ask`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      question,
      consent: Boolean(consent),
    }),
  })
}

export function explainDocumentLanguage(documentId, language, source, consent) {
  return apiRequest(`/api/documents/${documentId}/explain`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      language,
      source,
      consent: Boolean(consent),
    }),
  })
}
