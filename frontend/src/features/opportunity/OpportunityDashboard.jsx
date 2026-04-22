import { useEffect } from 'react'
import { useParams, useLocation, Link } from 'react-router-dom'
import { useGetOpportunity } from '../../shared/hooks/useAnalysis.js'
import ScoreGauge from '../../shared/components/ScoreGauge.jsx'
import SimilarLeadsList from './SimilarLeadsList.jsx'

const INSIGHT_KEYS = [
  { key: 'market_positioning', label: 'Market Positioning' },
  { key: 'key_differentiators', label: 'Key Differentiators' },
  { key: 'recommended_talk_tracks', label: 'Talk Tracks' },
  { key: 'objection_handlers', label: 'Objection Handlers' },
  { key: 'competitive_threats', label: 'Competitive Threats' },
  { key: 'win_patterns', label: 'Win Patterns' },
]

function InsightSection({ label, value }) {
  if (!value) return null
  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4">
      <h4 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-3">{label}</h4>
      {Array.isArray(value) ? (
        <ul className="space-y-2">
          {value.map((item, i) => (
            <li key={i} className="flex items-start gap-2 text-sm text-gray-700">
              <span className="text-emerald-400 mt-0.5 flex-shrink-0">›</span>
              <span>{typeof item === 'object' ? JSON.stringify(item) : String(item)}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-gray-700">
          {typeof value === 'object' ? JSON.stringify(value) : String(value)}
        </p>
      )}
    </div>
  )
}

export default function OpportunityDashboard() {
  const { id } = useParams()
  const { state } = useLocation()
  const stateReport = state?.report

  const { data: report, isLoading, error } = useGetOpportunity(id, { initialData: stateReport })

  useEffect(() => {
    if (id) localStorage.setItem('lastOpportunityId', id)
  }, [id])

  if (isLoading && !report) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="text-center">
          <div className="w-8 h-8 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p className="text-gray-500 text-sm">Loading opportunity…</p>
        </div>
      </div>
    )
  }

  if (error && !report) {
    return (
      <div className="flex items-center justify-center min-h-[60vh] text-center">
        <p className="text-gray-800 font-medium">Failed to load opportunity<br /><span className="text-gray-400 text-sm font-normal">{error.message}</span></p>
      </div>
    )
  }

  if (!report) return null

  const companyName = report.company_info?.name || report.metadata?.resolved_domain || id
  const score = report.opportunity_score?.normalized_score ?? report.opportunity_score
  const scoreBreakdown = typeof report.opportunity_score === 'object' ? report.opportunity_score?.breakdown : null
  const insights = report.market_insights || {}
  const ragQueries = report.rag_queries_used || []
  const similarLeads = report.similar_leads || []
  const errors = report.errors || []
  const cached = report.metadata?.cached || report.cache_hit
  const sourcesUsed = report.sources_used || report.metadata?.sources_used || []

  return (
    <div>
      {/* Hero */}
      <div className="bg-gradient-to-br from-slate-900 via-slate-900 to-emerald-950 px-8 py-8">
        <div className="max-w-5xl">
          <div className="flex items-center gap-2 mb-5 text-xs">
            <Link to="/" className="text-slate-500 hover:text-slate-300 transition-colors">Lead</Link>
            <span className="text-slate-700">›</span>
            <Link to="/prospect" className="text-slate-500 hover:text-slate-300 transition-colors">Prospect</Link>
            <span className="text-slate-700">›</span>
            <span className="text-emerald-400 font-medium">Opportunity: {id}</span>
          </div>

          <div className="flex items-start justify-between gap-8">
            <div className="flex-1">
              <div className="flex items-center gap-2 mb-2">
                <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                  Stage 3 · Opportunity Map
                </span>
                {cached && (
                  <span className="text-xs px-2.5 py-1 rounded-full bg-slate-500/20 text-slate-300 border border-slate-500/30">Cached</span>
                )}
              </div>
              <h1 className="text-3xl font-bold text-white">{companyName}</h1>
              <div className="flex gap-2 mt-2 flex-wrap">
                {report.lead_id && <span className="text-xs text-slate-500 font-mono">lead: {report.lead_id}</span>}
                {report.prospect_id && <span className="text-xs text-slate-500 font-mono">· prospect: {report.prospect_id}</span>}
              </div>

              <div className="flex items-center gap-3 mt-4 flex-wrap">
                {similarLeads.length > 0 && (
                  <div className="flex flex-col items-center px-4 py-2 rounded-xl bg-white/10 border border-white/10">
                    <span className="text-white text-sm font-semibold">{similarLeads.length}</span>
                    <span className="text-slate-400 text-xs mt-0.5">Similar leads</span>
                  </div>
                )}
                {ragQueries.length > 0 && (
                  <div className="flex flex-col items-center px-4 py-2 rounded-xl bg-white/10 border border-white/10">
                    <span className="text-white text-sm font-semibold">{ragQueries.length}</span>
                    <span className="text-slate-400 text-xs mt-0.5">RAG queries</span>
                  </div>
                )}
                {sourcesUsed.length > 0 && (
                  <div className="flex flex-col items-center px-4 py-2 rounded-xl bg-white/10 border border-white/10">
                    <span className="text-white text-sm font-semibold">{sourcesUsed.length}</span>
                    <span className="text-slate-400 text-xs mt-0.5">Sources</span>
                  </div>
                )}
              </div>

              {errors.length > 0 && (
                <div className="mt-4 p-3 rounded-xl bg-amber-500/10 border border-amber-500/20">
                  <p className="text-xs font-semibold text-amber-300 mb-1">Partial results</p>
                  {errors.map((e, i) => <p key={i} className="text-xs text-amber-400">• {e}</p>)}
                </div>
              )}
            </div>

            {score != null && <ScoreGauge score={typeof score === 'object' ? score?.normalized_score : score} />}
          </div>
        </div>
      </div>

      <div className="px-8 py-7 max-w-5xl mx-auto space-y-8">
        {/* Score breakdown */}
        {scoreBreakdown && Object.keys(scoreBreakdown).length > 0 && (
          <div>
            <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-widest mb-3">Score Breakdown</h2>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {Object.entries(scoreBreakdown).map(([key, val]) => (
                <div key={key} className="bg-white rounded-xl border border-gray-100 shadow-sm p-3 text-center">
                  <p className="text-xl font-bold text-gray-900">{val}</p>
                  <p className="text-xs text-gray-400 mt-0.5">{key.replace(/_/g, ' ')}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Market Insights */}
        {Object.keys(insights).length > 0 && (
          <div>
            <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-widest mb-3">Market Intelligence</h2>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
              {INSIGHT_KEYS.map(({ key, label }) =>
                insights[key] ? <InsightSection key={key} label={label} value={insights[key]} /> : null
              )}
            </div>
            {insights.confidence != null && (
              <p className="text-xs text-gray-400 mt-2">Confidence: {Math.round(insights.confidence * 100)}%</p>
            )}
          </div>
        )}

        {/* Similar Leads */}
        {similarLeads.length > 0 && (
          <div>
            <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-widest mb-3">Similar Leads</h2>
            <SimilarLeadsList leads={similarLeads} />
          </div>
        )}

        {/* RAG Queries */}
        {ragQueries.length > 0 && (
          <div>
            <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-widest mb-3">RAG Queries Used</h2>
            <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4">
              <ul className="space-y-2">
                {ragQueries.map((q, i) => (
                  <li key={i} className="flex items-start gap-2.5 text-sm text-gray-600">
                    <span className="text-xs font-mono text-gray-300 mt-0.5 flex-shrink-0">{String(i + 1).padStart(2, '0')}</span>
                    <span>{q}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
