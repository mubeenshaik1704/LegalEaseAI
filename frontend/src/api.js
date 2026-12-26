// Compatibility re-export module so any existing component imports keep working.
export { getStoredToken, setStoredToken, API_BASE_URL } from './services/api.js'
export {
  registerUser,
  loginUser,
  fetchCurrentUser,
  logoutUser,
} from './services/authService.js'
export {
  listDocuments,
  uploadDocument,
  getDocument,
  deleteDocument,
  summarizeDocument,
  indexDocument,
  askDocumentQuestion,
  explainDocumentLanguage,
} from './services/documentService.js'
export {
  compareDocuments,
  listDraftTemplates,
  listDrafts,
  createDraftLetter,
  updateDraftLetter,
  deleteDraftLetter,
  exportDraftFile,
  generateTermsAndFaqs,
  extractDocumentInsights,
  listKBResources,
  addKBResource,
  reindexKB,
  askKB,
} from './services/legalService.js'
