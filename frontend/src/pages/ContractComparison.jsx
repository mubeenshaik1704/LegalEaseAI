import { useEffect, useState } from 'react'
import DashboardLayout from '../components/DashboardLayout.jsx'
import ComparePanel from '../components/ComparePanel.jsx'
import { listDocuments } from '../services/documentService.js'

function ContractComparison() {
  const [documents, setDocuments] = useState([])

  useEffect(() => {
    listDocuments()
      .then((res) => setDocuments(res.documents || []))
      .catch(() => {})
  }, [])

  return (
    <DashboardLayout
      title="Contract Comparison"
      subtitle="Compare two uploaded agreements to review added, removed, and modified clauses"
    >
      <ComparePanel documents={documents} />
    </DashboardLayout>
  )
}

export default ContractComparison
