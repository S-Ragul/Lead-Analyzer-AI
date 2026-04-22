import { useParams, useLocation, Link, useNavigate } from 'react-router-dom'
import { useGetProspect, useAnalyzeOpportunity } from '../../shared/hooks/useAnalysis.js'
import IntelligenceCard from '../../shared/components/IntelligenceCard.jsx'
import ScoreGauge from '../../shared/components/ScoreGauge.jsx'

const CATEGORIES = [
  'company_info', 'prospect_profile', 'recent_activity', 'buying_signals',
  'decision_hierarchy', 'competitive_context', 'engagement_history', 'personal_interests',
]

export default function ProspectReport() {
  const { id } = useParams()
  const { state } = useLocation()
  const navigate = useNavigate()
  const stateReport = state?.report

  const { data: report, isLoading, error } = useGetProspect(id, { initialData: stateReport })
  const { mutateAsync: analyzeOpportunity, isPending: oppPending } = useAnalyzeOpportunity()

  if (isLoading && !report) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="text-center">
          <div className="w-8 h-8 border-2 border-violet-500 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p className="text-gray-500 text-sm">Loading report…</p>
        </div>
      </div>
    )
  }

  if (error && !report) {
    return (
      <div className="flex items-center justify-center min-h-[60vh] text-center">
        <p className="text-gray-800 font-medium">Failed to load report<br /><span className="text-gray-400 text-sm font-normal">{error.message}</span></p>
      </div>
    )
  }

  if (!report) return null

  const fmt = report.formatted_response || report
  const companyName = report.company_info?.name || fmt.domain || id
  const domain = report.metadata?.resolved_domain || fmt.domain || ''
  const score = report.opportunity_score?.normalized_score ?? fmt.opportunity_score
  const confidence = report.metadata?.confidence
  const cached = report.metadata?.cached || fmt.cache_hit
  const errors = fmt.errors || []
  const leadId = report.lead_id || fmt.lead_id || state?.lead_id || ''
  const prospectId = report.prospect_id || fmt.prospect_id || id
  const gapsFilled = report.gaps_filled ?? fmt.gaps_filled ?? 0
  const enrichedCategories = report.enriched_categories || fmt.enriched_categories || []
  const jdAnalysis = report.jd_analysis || fmt.jd_analysis

  const handleAnalyzeOpportunity = async () => {
    const oppId = `opp_${prospectId}_${Date.now()}`
    const result = await analyzeOpportunity({ lead_id: leadId, prospect_id: prospectId, opportunity_id: oppId })
    const resolvedId = result?.opportunity_id || result?.formatted_response?.opportunity_id || oppId
    navigate(`/opportunity/${resolvedId}`, { state: { report: result } })
  }

  return (
    <div>
      {/* Hero */}
      <div className="bg-gradient-to-br from-slate-900 via-slate-900 to-violet-950 px-8 py-8">
        <div className="max-w-5xl">
          <div className="flex items-center gap-2 mb-5 text-xs">
            <Link to="/" className="text-slate-500 hover:text-slate-300 transition-colors">Lead Analysis</Link>
            <span className="text-slate-700">›</span>
            <Link to="/prospect" className="text-slate-500 hover:text-slate-300 transition-colors">Prospect Intel</Link>
            <span className="text-slate-700">›</span>
            <span className="text-violet-400 font-medium">Report: {prospectId}</span>
          </div>

          <div className="flex items-start justify-between gap-8">
            <div className="flex-1">
              <div className="flex items-center gap-2 mb-2">
                <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-violet-500/20 text-violet-300 border border-violet-500/30">
                  Stage 2 · Prospect Intel
                </span>
                {cached && (
                  <span className="text-xs px-2.5 py-1 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">Cached</span>
                )}
              </div>
              <h1 className="text-3xl font-bold text-white">{companyName}</h1>
              {domain && <p className="text-slate-400 text-sm mt-1">{domain}</p>}

              <div className="flex items-center gap-3 mt-4 flex-wrap">
                {gapsFilled > 0 && (
                  <div className="flex flex-col items-center px-4 py-2 rounded-xl bg-white/10 border border-white/10">
                    <span className="text-white text-sm font-semibold">{gapsFilled}</span>
                    <span className="text-slate-400 text-xs mt-0.5">Gaps filled</span>
                  </div>
                )}
                {enrichedCategories.length > 0 && (
                  <div className="flex flex-col items-center px-4 py-2 rounded-xl bg-white/10 border border-white/10">
                    <span className="text-white text-sm font-semibold">{enrichedCategories.length}</span>
                    <span className="text-slate-400 text-xs mt-0.5">Enriched</span>
                  </div>
                )}
                {confidence && (
                  <div className="flex flex-col items-center px-4 py-2 rounded-xl bg-white/10 border border-white/10">
                    <span className="text-white text-sm font-semibold">{Math.round(confidence * 100)}%</span>
                    <span className="text-slate-400 text-xs mt-0.5">Confidence</span>
                  </div>
                )}
              </div>
            </div>

            {score != null && <ScoreGauge score={score} />}
          </div>

          <div className="mt-6 pt-5 border-t border-white/5 flex items-center justify-between">
            <p className="text-xs text-slate-500">Ready to generate an opportunity intelligence map?</p>
            <button
              onClick={handleAnalyzeOpportunity}
              disabled={!leadId || oppPending}
              className="flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:bg-slate-700 disabled:text-slate-500 text-white text-xs font-semibold transition-colors"
            >
              {oppPending ? (
                <><div className="w-3.5 h-3.5 border border-white/50 border-t-white rounded-full animate-spin" /> Analyzing…</>
              ) : (
                <>
                  <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09z" />
                  </svg>
                  Analyze Opportunity
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Content */}
      <div className="px-8 py-7 max-w-5xl mx-auto space-y-6">
        {/* JD Analysis */}
        {jdAnalysis && (
          <div>
            <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-widest mb-3">JD Analysis</h2>
            <IntelligenceCard category="jd_analysis" data={jdAnalysis} defaultOpen />
          </div>
        )}

        {/* Intelligence grid */}
        <div>
          <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-widest mb-3">Intelligence Report</h2>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            {CATEGORIES.map((cat) => (
              <IntelligenceCard
                key={cat}
                category={cat}
                data={report[cat]}
                confidence={report[cat]?.confidence}
                defaultOpen={cat === 'company_info'}
              />
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
