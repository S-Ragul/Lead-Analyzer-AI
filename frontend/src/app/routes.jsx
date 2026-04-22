import { Routes, Route, Navigate } from 'react-router-dom'
import LeadForm from '../features/lead/LeadForm.jsx'
import LeadReport from '../features/lead/LeadReport.jsx'
import LeadsDashboard from '../features/leads/LeadsDashboard.jsx'
import ProspectForm from '../features/prospect/ProspectForm.jsx'
import ProspectReport from '../features/prospect/ProspectReport.jsx'
import OpportunityDashboard from '../features/opportunity/OpportunityDashboard.jsx'

export default function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<LeadForm />} />
      <Route path="/leads" element={<LeadsDashboard />} />
      <Route path="/results/lead/:id" element={<LeadReport />} />
      <Route path="/prospect" element={<ProspectForm />} />
      <Route path="/results/prospect/:id" element={<ProspectReport />} />
      <Route path="/opportunity/:id" element={<OpportunityDashboard />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
