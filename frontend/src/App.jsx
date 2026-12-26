import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './context/AuthContext.jsx'
import ProtectedRoute from './components/ProtectedRoute.jsx'

import Home from './pages/Home.jsx'
import Login from './pages/Login.jsx'
import Register from './pages/Register.jsx'
import KnowledgeBase from './pages/KnowledgeBase.jsx'
import Dashboard from './pages/Dashboard.jsx'
import DocumentAnalysis from './pages/DocumentAnalysis.jsx'
import DocumentSummarization from './pages/DocumentSummarization.jsx'
import MyDocuments from './pages/MyDocuments.jsx'
import LegalChatbot from './pages/LegalChatbot.jsx'
import ContractComparison from './pages/ContractComparison.jsx'
import LegalDraftAssistant from './pages/LegalDraftAssistant.jsx'
import Reminders from './pages/Reminders.jsx'
import Profile from './pages/Profile.jsx'

function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          {/* Public routes */}
          <Route path="/" element={<Home />} />
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/knowledge-base" element={<KnowledgeBase />} />

          {/* Protected authenticated dashboard routes */}
          <Route
            path="/dashboard"
            element={
              <ProtectedRoute>
                <Dashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/dashboard/analysis"
            element={
              <ProtectedRoute>
                <DocumentAnalysis />
              </ProtectedRoute>
            }
          />
          <Route
            path="/dashboard/summarization"
            element={
              <ProtectedRoute>
                <DocumentSummarization />
              </ProtectedRoute>
            }
          />
          <Route
            path="/dashboard/documents"
            element={
              <ProtectedRoute>
                <MyDocuments />
              </ProtectedRoute>
            }
          />
          <Route
            path="/dashboard/chatbot"
            element={
              <ProtectedRoute>
                <LegalChatbot />
              </ProtectedRoute>
            }
          />
          <Route
            path="/dashboard/compare"
            element={
              <ProtectedRoute>
                <ContractComparison />
              </ProtectedRoute>
            }
          />
          <Route
            path="/dashboard/drafts"
            element={
              <ProtectedRoute>
                <LegalDraftAssistant />
              </ProtectedRoute>
            }
          />
          <Route
            path="/dashboard/reminders"
            element={
              <ProtectedRoute>
                <Reminders />
              </ProtectedRoute>
            }
          />
          <Route
            path="/dashboard/profile"
            element={
              <ProtectedRoute>
                <Profile />
              </ProtectedRoute>
            }
          />

          {/* Fallback */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}

export default App
