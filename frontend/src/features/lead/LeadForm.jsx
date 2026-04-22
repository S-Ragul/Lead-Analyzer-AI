import { useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { useAnalyzeLead } from '../../shared/hooks/useAnalysis.js'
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
        type={type}
        name={name}
        value={value}
        onChange={onChange}
        placeholder={placeholder}
        className="w-full px-3 py-2.5 text-sm bg-white border border-gray-200 rounded-lg text-gray-900 placeholder:text-gray-300 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-colors"
      />
      {hint && <p className="text-xs text-gray-400 mt-1">{hint}</p>}
    </div>
  )
}

function SectionHeader({ title, description }) {
  return (
    <div className="mb-4">
      <h3 className="text-sm font-semibold text-gray-800">{title}</h3>
      {description && <p className="text-xs text-gray-400 mt-0.5">{description}</p>}
    </div>
  )
}

const ANALYZE_ITEMS = [
  { label: 'Company research', sub: 'Industry, size, funding, tech stack' },
  { label: 'Prospect profile', sub: 'Role, seniority, background' },
  { label: 'Signal detection', sub: 'Hiring, growth, product launches' },
  { label: 'Decision hierarchy', sub: 'Champions, blockers, budget owners' },
  { label: 'Engagement history', sub: 'Past interactions via RAG' },
  { label: 'Opportunity scoring', sub: 'Weighted 0–100 signal score' },
]

export default function LeadForm() {
  const navigate = useNavigate()
  const { state: locationState } = useLocation()
  const { mutateAsync, isPending, error } = useAnalyzeLead()
  const [form, setForm] = useState(() => {
    const defaults = {
      lead_id: '', company_url: '', contact_email: '',
      linkedin_url: '', company_name: '', prospect_name: '', job_title: '',
      force_refresh: false,
    }
    return locationState?.prefill ? { ...defaults, ...locationState.prefill } : defaults
  })
  const [step] = useState(0)

  const handleChange = (e) => setForm(f => ({ ...f, [e.target.name]: e.target.value }))

  const handleSubmit = async (e) => {
    e.preventDefault()
    const payload = Object.fromEntries(
      Object.entries(form).filter(([k, v]) => {
        if (k === 'force_refresh') return true
        return typeof v === 'string' && v.trim()
      })
    )
    const result = await mutateAsync(payload)
    const id = result?.lead_id || result?.formatted_response?.lead_id || form.lead_id
    navigate(`/results/lead/${id}`, { state: { report: result } })
  }

  if (isPending) return <LoadingPipeline stage="lead" activeStep={step} />

  return (
    <div className="px-8 py-8 max-w-5xl mx-auto">
      {/* Welcome banner — shown only when form is empty */}
      {!form.lead_id && (
        <div className="mb-7 rounded-2xl bg-gradient-to-r from-indigo-600 via-violet-600 to-indigo-700 p-6 text-white shadow-lg shadow-indigo-500/20 overflow-hidden relative">
          <div className="absolute inset-0 opacity-10" style={{ backgroundImage: 'radial-gradient(circle at 80% 50%, white 0%, transparent 60%)' }} />
          <p className="text-xs font-semibold uppercase tracking-widest text-indigo-200 mb-2">3-Stage Intelligence Pipeline</p>
          <h2 className="text-xl font-bold mb-1">Lead → Prospect → Opportunity</h2>
          <p className="text-sm text-indigo-200 max-w-xl">
            Enter a lead below. 4 parallel AI agents will run company research, prospect profiling, signal detection, and decision hierarchy analysis — then score the opportunity 0–100.
          </p>
          <div className="flex items-center gap-6 mt-4">
            {[
              { num: '4', label: 'Parallel Agents' },
              { num: '8', label: 'Intel Categories' },
              { num: '0–100', label: 'Signal Score' },
            ].map(s => (
              <div key={s.label}>
                <p className="text-lg font-bold">{s.num}</p>
                <p className="text-xs text-indigo-300">{s.label}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="mb-7">
        <h1 className="text-xl font-bold text-gray-900">Lead Analysis</h1>
        <p className="text-sm text-gray-400 mt-0.5">Run 4 parallel agents to generate a full 8-category intelligence report.</p>
      </div>

      <div className="grid grid-cols-3 gap-6">
        {/* Form */}
        <div className="col-span-2 bg-white rounded-2xl border border-gray-100 shadow-sm overflow-hidden">
          <div className="h-1 bg-gradient-to-r from-indigo-500 via-violet-500 to-indigo-400" />
          <div className="p-6">
          <form onSubmit={handleSubmit} className="space-y-7">
            {/* Required */}
            <div>
              <SectionHeader
                title="Identifier"
                description="A unique ID to track this lead through the pipeline."
              />
              <InputField
                label="Lead ID" name="lead_id" value={form.lead_id}
                onChange={handleChange} placeholder="lead_acme_2026" required
                hint="Use a stable slug — this ID links Lead → Prospect → Opportunity."
              />
            </div>

            <div className="border-t border-gray-50" />

            {/* Company */}
            <div>
              <SectionHeader title="Company Details" description="Help the agents find the right company." />
              <div className="grid grid-cols-2 gap-4">
                <InputField label="Company Name" name="company_name" value={form.company_name}
                  onChange={handleChange} placeholder="Acme Corp" />
                <InputField label="Company URL" name="company_url" value={form.company_url}
                  onChange={handleChange} placeholder="https://acme.com" type="url" />
              </div>
            </div>

            <div className="border-t border-gray-50" />

            {/* Contact */}
            <div>
              <SectionHeader title="Contact Details" description="Provide at least one identifier for prospect profiling." />
              <div className="grid grid-cols-2 gap-4">
                <InputField label="Prospect Name" name="prospect_name" value={form.prospect_name}
                  onChange={handleChange} placeholder="Jane Smith" />
                <InputField label="Job Title" name="job_title" value={form.job_title}
                  onChange={handleChange} placeholder="VP of Revenue Operations" />
                <InputField label="Contact Email" name="contact_email" value={form.contact_email}
                  onChange={handleChange} placeholder="jane@acme.com" type="email" />
                <InputField label="LinkedIn URL" name="linkedin_url" value={form.linkedin_url}
                  onChange={handleChange} placeholder="https://linkedin.com/in/..." type="url" />
              </div>
            </div>

            <div className="border-t border-gray-50" />

            {/* Options */}
            <div>
              <SectionHeader title="Options" />
              <label className="flex items-center gap-3 cursor-pointer group">
                <input
                  type="checkbox"
                  checked={form.force_refresh}
                  onChange={(e) => setForm(f => ({ ...f, force_refresh: e.target.checked }))}
                  className="w-4 h-4 rounded border-gray-300 text-indigo-600 focus:ring-indigo-500/20 accent-indigo-600"
                />
                <div>
                  <span className="text-sm text-gray-700 font-medium group-hover:text-gray-900 transition-colors">
                    Force re-analyze
                  </span>
                  <p className="text-xs text-gray-400 mt-0.5">Bypass cache and re-run all 4 agents with fresh data.</p>
                </div>
              </label>
            </div>

            {error && (
              <div className="rounded-lg bg-rose-50 border border-rose-100 px-4 py-3 text-sm text-rose-700">
                {error.message || 'Analysis failed. Please try again.'}
              </div>
            )}

            <button
              type="submit"
              disabled={!form.lead_id.trim()}
              className="w-full flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:bg-gray-200 disabled:text-gray-400 text-white text-sm font-semibold transition-colors shadow-sm"
            >
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 13.5l10.5-11.25L12 10.5h8.25L9.75 21.75 12 13.5H3.75z" />
              </svg>
              Run Lead Analysis
            </button>
          </form>
          </div>
        </div>

        {/* Info panel */}
        <div className="space-y-4">
          <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5">
            <h3 className="text-sm font-semibold text-gray-800 mb-4">What we'll analyze</h3>
            <ul className="space-y-3">
              {ANALYZE_ITEMS.map((item) => (
                <li key={item.label} className="flex items-start gap-2.5">
                  <div className="w-4 h-4 rounded-full bg-indigo-100 flex items-center justify-center flex-shrink-0 mt-0.5">
                    <svg className="w-2.5 h-2.5 text-indigo-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={3}>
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

          <div className="bg-indigo-50 rounded-2xl border border-indigo-100 p-5">
            <div className="flex items-center gap-2 mb-2">
              <svg className="w-4 h-4 text-indigo-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M12 6v6h4.5m4.5 0a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              <span className="text-xs font-semibold text-indigo-700">Est. time</span>
            </div>
            <p className="text-xs text-indigo-600">30–60 seconds for a full 8-category report with 4 parallel agents.</p>
          </div>
        </div>
      </div>
    </div>
  )
}
