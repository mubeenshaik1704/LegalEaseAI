import { apiRequest } from './api.js'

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
