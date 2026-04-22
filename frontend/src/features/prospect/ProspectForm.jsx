import { useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { useAnalyzeProspect } from '../../shared/hooks/useAnalysis.js'
import LoadingPipeline from '../../shared/components/LoadingPipeline.jsx'

function InputField({ label, name, value, onChange, placeholder, required, type = 'text', hint }) {
  return (
    <div>
      <label className="flex items-center gap-1.5 text-xs font-medium text-gray-600 mb-1.5">
        {label}
        {required
          ? <span className="text-rose-500 text-xs">*</span>
          : <span className="text-gray-300 text-xs font-normal">(optional)</span>}
      </label>
      <input
        type={type} name={name} value={value} onChange={onChange}
        placeholder={placeholder}
        className="w-full px-3 py-2.5 text-sm bg-white border border-gray-200 rounded-lg text-gray-900 placeholder:text-gray-300 focus:outline-none focus:ring-2 focus:ring-violet-500/20 focus:border-violet-400 transition-colors"
      />
      {hint && <p className="text-xs text-gray-400 mt-1">{hint}</p>}
    </div>
  )
}

const ANALYZE_ITEMS = [
  { label: 'Gap analysis', sub: 'Identify missing lead data fields' },
  { label: 'JD analysis', sub: 'Parse job description for signals' },
  { label: 'Deep enrichment', sub: 'Fill gaps via agents + web search' },
  { label: 'Cross-validation', sub: 'Verify data across sources' },
  { label: 'RAG retrieval', sub: 'Retrieve similar historical leads' },
  { label: 'Opportunity scoring', sub: 'Updated weighted score' },
]

export default function ProspectForm() {
  const navigate = useNavigate()
  const { state } = useLocation()
  const { mutateAsync, isPending, error } = useAnalyzeProspect()

  const [form, setForm] = useState({
    lead_id: state?.lead_id || '',
    prospect_id: '',
    contact_name: '',
    contact_phone: '',
    contact_linkedin: '',
    job_description: '',
    company_url: '',
    linkedin_url: '',
  })

  const handleChange = (e) => setForm(f => ({ ...f, [e.target.name]: e.target.value }))

  const handleSubmit = async (e) => {
    e.preventDefault()
    const payload = Object.fromEntries(Object.entries(form).filter(([, v]) => String(v).trim()))
    if (form.contact_name || form.contact_phone || form.contact_linkedin) {
      payload.additional_contact = {
        ...(form.contact_name && { name: form.contact_name }),
        ...(form.contact_phone && { phone: form.contact_phone }),
        ...(form.contact_linkedin && { linkedin: form.contact_linkedin }),
      }
    }
    const result = await mutateAsync(payload)
    const id = result?.prospect_id || result?.formatted_response?.prospect_id || form.prospect_id
    navigate(`/results/prospect/${id}`, { state: { report: result, lead_id: form.lead_id } })
  }

  if (isPending) return <LoadingPipeline stage="prospect" activeStep={0} />

  return (
    <div className="px-8 py-8 max-w-5xl mx-auto">
      <div className="mb-8">
        <div className="flex items-center gap-2 mb-3">
          <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-200 text-slate-500 border border-slate-300">
            Stage 1
          </span>
          <span className="text-gray-300">›</span>
          <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-violet-100 text-violet-700 border border-violet-200">
            Stage 2 of 3
          </span>
          <span className="text-gray-300">›</span>
          <span className="text-xs text-gray-400 font-medium">Opportunity</span>
        </div>
        <h1 className="text-2xl font-bold text-gray-900">Prospect Intelligence</h1>
        <p className="text-sm text-gray-500 mt-1">Deep enrichment pass — gap analysis, JD parsing, and cross-validation via 5 agents.</p>
      </div>

      <div className="grid grid-cols-3 gap-6">
        <div className="col-span-2 bg-white rounded-2xl border border-gray-100 shadow-sm overflow-hidden">
          <div className="h-1 bg-gradient-to-r from-violet-500 via-indigo-500 to-violet-400" />
          <div className="p-6">
          <form onSubmit={handleSubmit} className="space-y-6">
            {/* IDs */}
            <div>
              <h3 className="text-sm font-semibold text-gray-800 mb-4">Pipeline IDs</h3>
              <div className="grid grid-cols-2 gap-4">
                <InputField label="Lead ID" name="lead_id" value={form.lead_id}
                  onChange={handleChange} placeholder="lead_acme_2026" required
                  hint="Must match the lead you already analyzed." />
                <InputField label="Prospect ID" name="prospect_id" value={form.prospect_id}
                  onChange={handleChange} placeholder="prospect_acme_jane" required />
              </div>
            </div>

            <div className="border-t border-gray-50" />

            {/* Contact */}
            <div>
              <h3 className="text-sm font-semibold text-gray-800 mb-1">Contact Details</h3>
              <p className="text-xs text-gray-400 mb-4">Additional data points improve enrichment quality.</p>
              <div className="grid grid-cols-2 gap-4">
                <InputField label="Contact Name" name="contact_name" value={form.contact_name}
                  onChange={handleChange} placeholder="Jane Smith" />
                <InputField label="Phone" name="contact_phone" value={form.contact_phone}
                  onChange={handleChange} placeholder="+1 555 000 0000" />
                <InputField label="LinkedIn URL" name="contact_linkedin" value={form.contact_linkedin}
                  onChange={handleChange} placeholder="https://linkedin.com/in/..." type="url" />
                <InputField label="Company URL" name="company_url" value={form.company_url}
                  onChange={handleChange} placeholder="https://acme.com" type="url" />
              </div>
            </div>

            <div className="border-t border-gray-50" />

            {/* JD */}
            <div>
              <h3 className="text-sm font-semibold text-gray-800 mb-1">Job Description</h3>
              <p className="text-xs text-gray-400 mb-3">Paste a job posting to unlock JD signal analysis.</p>
              <textarea
                name="job_description"
                value={form.job_description}
                onChange={handleChange}
                placeholder="Paste the prospect's job description here…"
                rows={5}
                className="w-full px-3 py-2.5 text-sm bg-white border border-gray-200 rounded-lg text-gray-900 placeholder:text-gray-300 focus:outline-none focus:ring-2 focus:ring-violet-500/20 focus:border-violet-400 transition-colors resize-none"
              />
            </div>

            {error && (
              <div className="rounded-lg bg-rose-50 border border-rose-100 px-4 py-3 text-sm text-rose-700">
                {error.message || 'Analysis failed. Please try again.'}
              </div>
            )}

            <button
              type="submit"
              disabled={!form.lead_id.trim() || !form.prospect_id.trim()}
              className="w-full flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-violet-600 hover:bg-violet-700 disabled:bg-gray-200 disabled:text-gray-400 text-white text-sm font-semibold transition-colors shadow-sm"
            >
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0A17.933 17.933 0 0112 21.75c-2.676 0-5.216-.584-7.499-1.632z" />
              </svg>
              Run Prospect Intelligence
            </button>
          </form>
          </div>
        </div>

        <div className="space-y-4">
          <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5">
            <h3 className="text-sm font-semibold text-gray-800 mb-4">What we'll analyze</h3>
            <ul className="space-y-3">
              {ANALYZE_ITEMS.map((item) => (
                <li key={item.label} className="flex items-start gap-2.5">
                  <div className="w-4 h-4 rounded-full bg-violet-100 flex items-center justify-center flex-shrink-0 mt-0.5">
                    <svg className="w-2.5 h-2.5 text-violet-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={3}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                    </svg>
                  </div>
                  <div>
                    <p className="text-xs font-medium text-gray-700">{item.label}</p>
                    <p className="text-xs text-gray-400">{item.sub}</p>
                  </div>
                </li>
              ))}
            </ul>
          </div>

          <div className="bg-violet-50 rounded-2xl border border-violet-100 p-5">
            <div className="flex items-center gap-2 mb-2">
              <svg className="w-4 h-4 text-violet-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M12 6v6h4.5m4.5 0a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              <span className="text-xs font-semibold text-violet-700">Est. time</span>
            </div>
            <p className="text-xs text-violet-600">45–90 seconds for deep enrichment with 5 parallel agents and JD parsing.</p>
          </div>
        </div>
      </div>
    </div>
  )
}
