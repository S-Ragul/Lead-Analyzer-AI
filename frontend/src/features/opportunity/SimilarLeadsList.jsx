import { Link } from 'react-router-dom'

function MatchBar({ score }) {
  const pct = Math.round(score * 100)
  const color = pct >= 70 ? 'bg-emerald-500' : pct >= 40 ? 'bg-amber-500' : 'bg-rose-400'
  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 h-1.5 bg-gray-100 rounded-full overflow-hidden">
        <div className={`h-full ${color} rounded-full`} style={{ width: `${pct}%` }} />
      </div>
      <span className={`text-xs font-semibold tabular-nums ${
        pct >= 70 ? 'text-emerald-600' : pct >= 40 ? 'text-amber-600' : 'text-rose-500'
      }`}>{pct}%</span>
    </div>
  )
}

export default function SimilarLeadsList({ leads = [] }) {
  if (!leads.length) return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-6 text-center">
      <p className="text-gray-400 text-sm">No similar leads found.</p>
    </div>
  )

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
      {leads.map((lead, i) => {
        const wonColor = lead.status === 'won'
          ? 'bg-emerald-50 text-emerald-700 border-emerald-100'
          : lead.status === 'lost'
            ? 'bg-rose-50 text-rose-700 border-rose-100'
            : 'bg-gray-100 text-gray-600 border-gray-200'

        return (
          <div key={lead.lead_id || i} className="bg-white rounded-xl border border-gray-100 shadow-sm p-4">
            <div className="flex items-start justify-between mb-3">
              <div>
                <p className="text-sm font-semibold text-gray-900">{lead.company_name || lead.lead_id || `Lead #${i + 1}`}</p>
                <p className="text-xs text-gray-400 mt-0.5">{lead.industry} · {lead.region}</p>
              </div>
              <span className={`text-xs font-medium px-2 py-0.5 rounded-full border capitalize ${wonColor}`}>
                {lead.status || 'unknown'}
              </span>
            </div>

            <div className="mb-3">
              <p className="text-xs text-gray-400 mb-1.5">Match score</p>
              <MatchBar score={lead.match_score || 0} />
            </div>

            {lead.match_reasons?.length > 0 && (
              <div className="flex flex-wrap gap-1 mb-3">
                {lead.match_reasons.map((r, j) => (
                  <span key={j} className="text-xs px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">{r}</span>
                ))}
              </div>
            )}

            <div className="flex items-center justify-between pt-2.5 border-t border-gray-50">
              <div className="flex items-center gap-1.5">
                <span className="text-xs text-gray-400">Score:</span>
                <span className={`text-xs font-bold ${
                  (lead.opportunity_score || 0) >= 70 ? 'text-emerald-600' :
                  (lead.opportunity_score || 0) >= 40 ? 'text-amber-600' : 'text-rose-500'
                }`}>{lead.opportunity_score ?? '—'}</span>
              </div>
              {lead.lead_id && (
                <Link
                  to={`/results/lead/${lead.lead_id}`}
                  className="text-xs text-indigo-500 hover:text-indigo-700 font-medium transition-colors"
                >
                  View report →
                </Link>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}
