import DashboardLayout from '../components/DashboardLayout.jsx'
import DraftAssistantPanel from '../components/DraftAssistantPanel.jsx'

function LegalDraftAssistant() {
  return (
    <DashboardLayout
      title="Legal Draft Assistant"
      subtitle="Generate, edit, save, and download formal draft letters and notices for human review"
    >
      <DraftAssistantPanel />
    </DashboardLayout>
  )
}

export default LegalDraftAssistant
