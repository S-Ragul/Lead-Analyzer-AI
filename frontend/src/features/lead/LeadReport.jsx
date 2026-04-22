import { useState } from 'react'
import { useParams, useLocation, Link } from 'react-router-dom'
import { useGetLead } from '../../shared/hooks/useAnalysis.js'
import IntelligenceCard from '../../shared/components/IntelligenceCard.jsx'
import ScoreGauge from '../../shared/components/ScoreGauge.jsx'

const CATEGORIES = [
  'company_info', 'prospect_profile', 'recent_activity', 'buying_signals',
  'decision_hierarchy', 'competitive_context', 'engagement_history', 'personal_interests',
]

const TOOL_META = {
  perplexity: { label: 'Perplexity', color: 'bg-indigo-500' },
  tavily:     { label: 'Tavily',     color: 'bg-violet-500' },
  firecrawl:  { label: 'Firecrawl', color: 'bg-slate-500'  },
}

function getHostname(url) {
  try { return new URL(url).hostname } catch { return '' }
}

/**
 * Validates that a URL uses only the http or https protocol.
 * Returns the original URL if safe, or '#' if the protocol is missing,
 * unrecognised, or potentially dangerous (javascript:, data:, vbscript:, etc.).
 * React escapes href attribute values as strings, but that does NOT prevent
 * javascript: URIs from executing when a user clicks the link — this guard is
 * therefore mandatory before any href rendered from untrusted external data.
 */
function safeUrl(url) {
  if (!url) return '#'
  try {
    const parsed = new URL(url)
    return parsed.protocol === 'http:' || parsed.protocol === 'https:' ? url : '#'
  } catch {
    return '#'
  }
}

function RelevancePill({ score }) {
  if (!score || score === 0) return null
  const cls =
    score >= 0.7 ? 'bg-green-100 text-green-700' :
    score >= 0.4 ? 'bg-amber-100 text-amber-700' :
                   'bg-slate-100 text-slate-500'
  return (
    <span className={`inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium ${cls}`}>
      {Math.round(score * 100)}%
    </span>
  )
}

export function SourcesPanel({ citations }) {
  const [expanded, setExpanded] = useState(false)

  const list = citations ?? []
  if (list.length === 0) return null

  const grouped = list.reduce((acc, c) => {
    const key = (c.tool || 'unknown').toLowerCase()
    ;(acc[key] = acc[key] || []).push(c)
    return acc
  }, {})

  return (
    <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
      {/* Header */}
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="w-full flex items-center justify-between px-5 py-3.5 hover:bg-gray-50 transition-colors"
      >
        <div className="flex items-center gap-2.5">
          <span className="text-sm font-semibold text-gray-800">Sources</span>
          <span className="inline-flex items-center justify-center px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-600 text-xs font-semibold border border-indigo-100">
            {list.length}
          </span>
        </div>
        <svg
          className={`w-4 h-4 text-gray-400 transition-transform duration-200 ${expanded ? 'rotate-180' : ''}`}
          fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}
        >
          <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {/* Body */}
      {expanded && (
        <div className="divide-y divide-gray-100 border-t border-gray-100">
          {Object.entries(grouped).map(([tool, items]) => {
            const meta = TOOL_META[tool] || { label: tool, color: 'bg-gray-400' }
            return (
              <div key={tool} className="px-5 py-3">
                {/* Tool group header */}
                <div className="flex items-center gap-2 mb-2">
                  <span className={`w-2 h-2 rounded-full flex-shrink-0 ${meta.color}`} />
                  <span className="text-xs font-semibold uppercase tracking-wide text-gray-500">
                    {meta.label}
                  </span>
                  <span className="inline-flex items-center justify-center px-1.5 py-0.5 rounded-full bg-gray-100 text-gray-500 text-xs font-medium">
                    {items.length}
                  </span>
                </div>

                {/* Citation rows */}
                <ul className="space-y-1">
                  {items.map((c, idx) => {
                    const host = getHostname(c.url)
                    const displayTitle = c.title || c.url
                    return (
                      <li
                        key={idx}
                        title={c.snippet || undefined}
                        className="flex items-center gap-2.5 px-2 py-1.5 rounded-lg hover:bg-gray-50 transition-colors group"
                      >
                        {host && (
                          <img
                            src={`https://www.google.com/s2/favicons?domain=${encodeURIComponent(host)}&sz=16`}
                            alt=""
                            className="w-4 h-4 flex-shrink-0 rounded-sm"
                          />
                        )}
                        <span className="text-xs text-gray-400 flex-shrink-0 font-mono">{host}</span>
                        <span className="text-xs text-gray-700 flex-1 min-w-0 truncate">{displayTitle}</span>
                        <RelevancePill score={c.relevance_score} />
                        <a
                          href={safeUrl(c.url)}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="flex-shrink-0 text-gray-300 hover:text-indigo-500 transition-colors"
                          aria-label={`Open ${host}`}
                        >
                          ↗
                        </a>
                      </li>
                    )
                  })}
                </ul>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

function MetaPill({ icon, value, label }) {
  if (!value) return null
  return (
    <div className="flex flex-col items-center px-4 py-2 rounded-xl bg-white/10 backdrop-blur-sm border border-white/10">
      <span className="text-white text-sm font-semibold">{value}</span>
      <span className="text-slate-400 text-xs mt-0.5">{label}</span>
    </div>
  )
}

export default function LeadReport() {
  const { id } = useParams()
  const { state } = useLocation()
  const stateReport = state?.report

  const { data: report, isLoading, error } = useGetLead(id, { initialData: stateReport })

  if (isLoading && !report) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="text-center">
          <div className="w-8 h-8 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p className="text-gray-500 text-sm">Loading report…</p>
        </div>
      </div>
    )
  }

  if (error && !report) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="text-center max-w-sm">
          <div className="w-12 h-12 rounded-full bg-rose-50 flex items-center justify-center mx-auto mb-3">
            <svg className="w-6 h-6 text-rose-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z" />
            </svg>
          </div>
          <p className="text-gray-800 font-medium">Failed to load report</p>
          <p className="text-gray-400 text-sm mt-1">{error.message}</p>
        </div>
      </div>
    )
  }

  if (!report) return null

  const fmt = report.formatted_response || report
  const companyName = report.company_info?.name || fmt.domain || id
  const domain = report.metadata?.resolved_domain || fmt.domain || ''
  const score = report.opportunity_score?.normalized_score ?? fmt.opportunity_score
  const confidence = report.metadata?.confidence
  const sourcesUsed = report.metadata?.sources_used || fmt.sources_used || []
  const cached = report.metadata?.cached || fmt.cache_hit
  const errors = fmt.errors || []
  const leadId = report.lead_id || fmt.lead_id || id

  return (
    <div>
      {/* Hero */}
      <div className="bg-gradient-to-br from-slate-900 via-slate-900 to-indigo-950 px-8 py-8">
        <div className="max-w-5xl">
          {/* Breadcrumb */}
          <div className="flex items-center gap-2 mb-5 text-xs">
            <Link to="/" className="text-slate-500 hover:text-slate-300 transition-colors">Lead Analysis</Link>
            <span className="text-slate-700">›</span>
            <span className="text-indigo-400 font-medium">Report: {leadId}</span>
          </div>

          <div className="flex items-start justify-between gap-8">
            <div className="flex-1">
              <div className="flex items-center gap-2 mb-2">
                <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
                  Stage 1 · Lead Analysis
                </span>
                {cached && (
                  <span className="text-xs px-2.5 py-1 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                    Cached
                  </span>
                )}
              </div>
              <h1 className="text-3xl font-bold text-white">{companyName}</h1>
              {domain && <p className="text-slate-400 text-sm mt-1">{domain}</p>}

              <div className="flex items-center gap-3 mt-5 flex-wrap">
                <MetaPill value={confidence ? `${Math.round(confidence * 100)}%` : null} label="Confidence" />
                <MetaPill value={sourcesUsed.length || null} label="Sources" />
                <MetaPill value={errors.length > 0 ? errors.length : null} label="Errors" />
              </div>

              {errors.length > 0 && (
                <div className="mt-4 p-3 rounded-xl bg-amber-500/10 border border-amber-500/20">
                  <p className="text-xs font-semibold text-amber-300 mb-1">Partial results</p>
                  {errors.map((e, i) => (
                    <p key={i} className="text-xs text-amber-400">• {e}</p>
                  ))}
                </div>
              )}
            </div>

            {score != null && <ScoreGauge score={score} />}
          </div>

          {/* CTA */}
          <div className="mt-6 pt-5 border-t border-white/5 flex items-center justify-between gap-3 flex-wrap">
            <p className="text-xs text-slate-500">Ready to go deeper on the prospect?</p>
            <div className="flex items-center gap-2">
              {cached && (
                <Link
                  to="/"
                  state={{
                    prefill: {
                      lead_id: leadId,
                      company_name: companyName !== domain ? companyName : '',
                      company_url: domain ? `https://${domain}` : '',
                      prospect_name: report.prospect_profile?.full_name || '',
                      job_title: report.prospect_profile?.current_title || '',
                      force_refresh: true,
                    }
                  }}
                  className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 text-amber-300 border border-amber-500/30 text-xs font-semibold transition-colors"
                >
                  <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M16.023 9.348h4.992v-.001M2.985 19.644v-4.992m0 0h4.992m-4.993 0l3.181 3.183a8.25 8.25 0 0013.803-3.7M4.031 9.865a8.25 8.25 0 0113.803-3.7l3.181 3.182" />
                  </svg>
                  Re-analyze (fresh)
                </Link>
              )}
              <Link
                to="/prospect"
                state={{ lead_id: leadId }}
                className="flex items-center gap-2 px-4 py-2 rounded-lg bg-violet-600 hover:bg-violet-500 text-white text-xs font-semibold transition-colors"
              >
                Analyze Prospect
                <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M13.5 4.5L21 12m0 0l-7.5 7.5M21 12H3" />
                </svg>
              </Link>
            </div>
          </div>
        </div>
      </div>

      {/* Intelligence grid */}
      <div className="px-8 py-7 max-w-5xl mx-auto">
        <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-widest mb-4">Intelligence Report</h2>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
          {CATEGORIES.map((cat) => (
            <IntelligenceCard
              key={cat}
              category={cat}
              data={report[cat]}
              confidence={report[cat]?.confidence}
              defaultOpen={cat === 'company_info'}
              field_sources={report[cat]?.field_sources || {}}
            />
          ))}
        </div>

        <div className="mt-4">
          <SourcesPanel citations={report?.source_citations ?? []} />
        </div>
      </div>
    </div>
  )
}
